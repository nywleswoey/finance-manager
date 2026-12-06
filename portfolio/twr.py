"""Portfolio-level time-weighted return (TWR) from daily price + FX history.

Fetches daily closes (Yahoo) for held securities + daily FX -> values the whole portfolio
each trading day -> links daily sub-period returns excluding external cash flows (buys/sells).
Dividends count as return (not a flow), credited on ex-date because Yahoo's `close` is
unadjusted. TWR strips out contribution timing -> comparable to an index.

The same unit-delta contribution series feeds the money-weighted XIRR, so a position that
arrives without a txn price (transfer, snapshot-diff open, fund switch) still carries a cost
basis instead of landing in the terminal value for free.

The daily series comes from Yahoo on every call, NOT from the `price` table (ADR 0001 keeps
that split deliberate) — so an unchanged database does not pin this module's output, and it
can value the book differently from /api/positions, which reads the table. `_returns` takes
the clock and the fetch as arguments so the two can be told apart; see it and issue #52.
Run: PYTHONPATH=. .venv/bin/python -m portfolio.twr
"""
import bisect
import datetime as dt
import json
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import text

from portfolio.clock import sg_today, yahoo_symbol

from .db import latest_close, session_scope
from .flows import EXTERNAL, flow_kind
from .nullable import rounded
from .xirr import xirr as solve_xirr

UA = {"User-Agent": "Mozilla/5.0"}

# Each `daily()` call is one blocking Yahoo round-trip; fetched serially across ~30-40 held
# securities + FX pairs, /api/return's cold path was mostly network wait. A modest worker
# cap, not one thread per symbol: Yahoo is the shared bottleneck, not CPU.
MAX_FETCH_WORKERS = 12


def _fetch_concurrent(items, fetch):
    """Run fetch(symbol) for every (key, symbol) in `items` concurrently; returns {key: series}.

    A failed fetch yields {} for that key, same as the serial `except Exception: {}` it
    replaces — a Yahoo outage on one symbol must not take down the others. Assignment back
    to `key` happens after the call returns, so which thread finishes first never matters;
    only `items`' order (the caller's) decides which series lands on which key."""
    out = {}
    if not items:
        return out
    with ThreadPoolExecutor(max_workers=min(MAX_FETCH_WORKERS, len(items))) as ex:
        futures = {ex.submit(fetch, sym): key for key, sym in items}
        for fut, key in futures.items():
            try:
                out[key] = fut.result()
            except Exception:
                out[key] = {}
    return out


def daily(sym, rng="10y"):
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1d&range={rng}"
    d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=15))
    res = d["chart"]["result"][0]
    ts = res["timestamp"]
    cl = res["indicators"]["quote"][0]["close"]
    out = {}
    for t, c in zip(ts, cl, strict=False):
        if c is not None:
            out[dt.date.fromtimestamp(t)] = float(c)
    return out


def ffill(series, days):
    out, last = {}, None
    for d in days:
        if d in series:
            last = series[d]
        if last is not None:
            out[d] = last
    return out


def fx_on(fx, ccy, day):
    """SGD rate for `ccy` on `day`. Clamps to the nearest end of the series rather than silently
    falling back to 1.0 (a missing HKD rate defaulting to 1.0 overstates by ~6x). None if the
    currency has no series at all."""
    if ccy in (None, "SGD"):
        return 1.0
    ser = fx.get(ccy)
    if not ser:
        return None
    r = ser.get(day)
    if r is not None:
        return r
    ks = sorted(ser)
    return ser[ks[0]] if day < ks[0] else ser[ks[-1]]


def running_units(txns, sids):
    """sid -> (sorted trade dates, running unit total) for bisect lookup."""
    cum = {}
    for sid in sids:
        evs = sorted((t["trade_date"], float(t["qty_signed"])) for t in txns if t["security_id"] == sid)
        d_, u_, run = [], [], 0.0
        for dd, q in evs:
            run += q
            d_.append(dd)
            u_.append(run)
        cum[sid] = (d_, u_)
    return cum


def units_on(cum, sid, day):
    d_, u_ = cum[sid]
    i = bisect.bisect_right(d_, day) - 1
    return u_[i] if i >= 0 else 0.0


def traded_vwap(txns):
    """sid -> sorted [(date, vwap)] from priced txn rows.

    Volume-weights same-day priced rows into one price per (security, day), so securities
    Yahoo has no daily series for (funds, delisted tickers) still get a nearest-dated cost
    basis. Zero-qty priced rows carry no vwap and are dropped."""
    day_px, day_qty = defaultdict(float), defaultdict(float)
    for t in txns:
        if t["price"] is not None:
            q = abs(float(t["qty_signed"]))
            day_px[(t["security_id"], t["trade_date"])] += q * float(t["price"])
            day_qty[(t["security_id"], t["trade_date"])] += q
    txn_px = defaultdict(list)
    for (sid, day), q in sorted(day_qty.items()):
        if q > 1e-9:
            txn_px[sid].append((day, day_px[(sid, day)] / q))
    return txn_px


def contributions(txns, sids, px, ccy_of, fx):
    """day -> net external contribution (SGD, positive = units in).

    Values that day's net unit change at `px(sid, day)` — the same price used to value MV — so a
    new position nets out instead of registering as return. Valuing by unit delta rather than by
    txn price is what lets price-less rows (transfers, opens, snapshot-diff buys) carry a real
    cost basis. Only `flow_kind` EXTERNAL rows count — a gift included, at market on the day;
    return-in-kind and cost-in-kind unit changes are not flows (portfolio/flows.py)."""
    contrib = defaultdict(float)
    for sid in sids:
        per = defaultdict(float)
        for t in txns:
            if t["security_id"] == sid and flow_kind(t["action"]) == EXTERNAL:
                per[t["trade_date"]] += float(t["qty_signed"])
        for day, dq in per.items():
            if abs(dq) < 1e-9:
                continue
            p = px(sid, day)
            rate = fx_on(fx, ccy_of[sid], day)
            if p is None or rate is None:
                continue
            contrib[day] += dq * p * rate
    return contrib


def _twr(days, txns, prices, ccy_of, fx, contrib, div_by_day=None):  # noqa: C901
    """True time-weighted return: chain-linked daily sub-period returns over the daily-priced
    sleeve. Each day r_t = (MV_t + D_t - C_t) / MV_{t-1}, where C_t is the net external
    contribution and D_t the dividends going ex that day.

    D_t is needed because Yahoo's `close` is unadjusted: the ex-date price drop lands in MV and
    the cash never returns to the series. Without it TWR understates by roughly the yield.
    Returns (cumulative, annualised)."""
    div_by_day = div_by_day or {}
    price_sids = [sid for sid, p in prices.items() if p]
    cum = running_units(txns, price_sids)

    def mv(day):
        tot = 0.0
        for sid in price_sids:
            u = units_on(cum, sid, day)
            if u <= 1e-9:
                continue
            px = prices[sid].get(day)
            rate = fx_on(fx, ccy_of[sid], day)
            if px is None or rate is None:
                continue
            tot += u * px * rate
        return tot

    factor, prev_mv, first_live = 1.0, None, None
    for day in days:
        m = mv(day)
        if prev_mv is not None and prev_mv > 1e-6:
            r = (m + div_by_day.get(day, 0.0) - contrib.get(day, 0.0)) / prev_mv
            if r > 0:                                   # guard against bad/gap data
                factor *= r
        if m > 1e-6:
            prev_mv = m
            if first_live is None:
                first_live = day
        elif prev_mv is not None:
            prev_mv = m                                 # went flat; keep chaining from here

    if first_live is None:
        return None, None
    yrs = max((days[-1] - first_live).days / 365.0, 0.1)
    ann = factor ** (1 / yrs) - 1
    return factor - 1, ann


def _returns(held, txns, divs, last_px, as_of, fetch=daily):  # noqa: C901
    """The whole return calculation, once the database rows are in hand.

    Split out from `compute_twr` so the clock and the price source are both arguments: hold
    `fetch` still and advancing `as_of` is the only moving input, which is the only way to
    say which output fields the clock actually owns. See tests/test_twr.py and issue #52.

    What `as_of` legitimately moves: `years`; `twr_annualised`, which raises a fixed `factor`
    to `1/years`; and `xirr_annualised`, which re-solves with the terminal inflow discounted
    over a longer span. All three decay on a book standing still. What it must not move:
    `twr_cumulative`, `value_plus_income_sgd`, `invested_sgd`, `from` — but only while no
    close lands between the two dates. "No new close" is the real condition, not "same
    `fetch`": `ffill` truncates the series at `as_of`, so a later date picks up any close the
    series already held past the earlier one. Advancing the clock is therefore the trigger,
    while Yahoo remains the source.

    `as_of` (the output field, #56) belongs to neither list: it is the newest close at or
    before the clock, so advancing the clock moves it exactly when the clock reaches a close —
    the same condition that moves the levels, which is the point of reporting it."""
    ids = sorted({h[0] for h in held})
    start = min((t["trade_date"] for t in txns), default=as_of)
    days = [start + dt.timedelta(d) for d in range((as_of - start).days + 1)]

    # daily prices (native) + fx. `newest_close` is the latest date any fetched series actually
    # printed a close on or before `as_of` — read off the raw series, because `ffill` carries the
    # last close forward to every day up to `as_of` and would answer "today" unconditionally.
    #
    # The newest across securities, which #56 asked for, and therefore an upper bound rather than
    # a per-security fact: one SG name printing today reads as today while every US position is a
    # day behind it. It also leaves the FX series out, unlike /api/positions, which folds in the
    # `fx_rate` date — the two legs there are separate table writes that can and do land on
    # different days, where these come back from one Yahoo fetch in one call.
    ccy_of = {}
    sec_items = []                         # (sid, yahoo symbol) for every non-fund holding
    for sid, tk, market, atype, ccy in held:
        ccy_of[sid] = ccy or "SGD"
        if atype == "fund":
            continue  # fund: no daily series (Endowus monthly) -> skip from TWR
        sec_items.append((sid, yahoo_symbol(tk, market)))
    # Every currency converted below, not a fixed USD/HKD/EUR list. MYR had no series, so
    # fx_on returned None and every amount in that currency was skipped. Dividends and fees
    # carry their own currency: an SGD REIT can pay in EUR.
    ccys_of = defaultdict(set)
    for sid, c in ccy_of.items():
        ccys_of[sid].add(c)
    for d in divs:
        ccys_of[d["security_id"]].add(d["currency"])
    for t in txns:
        if t["fees"]:
            ccys_of[t["security_id"]].add(t["currency"])
    fx_ccys = sorted(set().union(*ccys_of.values()) - {None, "", "SGD"})
    fetched = _fetch_concurrent(
        [(("sec", sid), sym) for sid, sym in sec_items]
        + [(("fx", c), f"{c}SGD=X") for c in fx_ccys],
        fetch,
    )

    prices, newest_close = {}, None
    for sid, _sym in sec_items:
        series = fetched[("sec", sid)]
        prices[sid] = ffill(series, days)
        printed = [d for d in series if d <= as_of]
        if printed:
            newest_close = max(printed + ([newest_close] if newest_close else []))
    fx = {"SGD": {d: 1.0 for d in days}}
    for c in fx_ccys:
        fx[c] = ffill(fetched[("fx", c)], days)
    # No daily Yahoo series (a fund is skipped on purpose; see the note), or no FX series for
    # its currency or for a dividend or fee on it. Either one used to drop the amount with
    # nothing on the response.
    unpriced = [
        {"ticker": tk, "market": market, "currency": ccy_of[sid]}
        for sid, tk, market, atype, _ccy in held
        if (atype != "fund" and not prices.get(sid))
        or any(not fx.get(c or "SGD") for c in ccys_of[sid])
    ]
    unpriced.sort(key=lambda r: (r["ticker"] or "", r["market"] or ""))
    price_sids = [sid for sid, p in prices.items() if p]

    # traded price per (security, day), for securities Yahoo has no daily series for
    txn_px = traded_vwap(txns)

    def px_daily(sid, day):
        """Daily close, forward-filled for a pre-history buy."""
        ser = prices[sid]
        v = ser.get(day)
        if v is not None:
            return v
        fut = [d for d in ser if d >= day]
        return ser[min(fut)] if fut else None

    def px_any(sid, day):
        """As px_daily, falling back to the nearest-dated traded price (the Endowus fee rows carry
        quarterly NAV) and then the last known close, so a fund or a delisted ticker gets a cost
        basis instead of free units. Nearest-by-date, not latest — a 2023 switch must not be
        valued at today's NAV."""
        if prices.get(sid):
            return px_daily(sid, day)
        near = txn_px.get(sid)
        if near:
            return min(near, key=lambda dp: abs((dp[0] - day).days))[1]
        return last_px.get(sid)

    # one definition of external contribution feeds both metrics
    contrib_twr = contributions(txns, price_sids, px_daily, ccy_of, fx)
    contrib_all = contributions(txns, ids, px_any, ccy_of, fx)

    # dividends. TWR credits them on ex-date (when the price drops), scoped to the daily-priced
    # sleeve — crediting a fund's dividend whose MV is absent from the series would be free return.
    # XIRR takes them on pay-date (when the cash lands), clamped to the first trade so t0 doesn't
    # anchor on a pre-history dividend.
    div_by_day = defaultdict(float)
    div_flows = []
    for d in divs:
        if not d["gross"]:
            continue
        g, ccy = float(d["gross"]), d["currency"] or "SGD"
        if d["security_id"] in price_sids:
            rate = fx_on(fx, ccy, d["ex_date"])
            if rate is not None:
                div_by_day[d["ex_date"]] += g * rate
        rate = fx_on(fx, ccy, d["pay_date"])
        if rate is not None and d["pay_date"] >= start:
            div_flows.append((d["pay_date"], g * rate))

    # money-weighted (XIRR): units in => cash out, units out => cash in, valued at the same price
    # MV uses; brokerage fees are a real cost; current market value is the terminal inflow.
    flows = [(day, -c) for day, c in contrib_all.items()]
    for t in txns:
        if t["fees"]:
            rate = fx_on(fx, t["currency"] or "SGD", t["trade_date"])
            if rate is not None:
                flows.append((t["trade_date"], -abs(float(t["fees"])) * rate))
    flows.extend(div_flows)

    cum_all = running_units(txns, ids)
    mv = 0.0
    for sid in ids:
        u = units_on(cum_all, sid, as_of)
        px = prices[sid][max(prices[sid])] if prices.get(sid) else last_px.get(sid)
        rate = fx_on(fx, ccy_of[sid], as_of)
        if u > 1e-9 and px and rate is not None:
            mv += u * px * rate
    if mv > 0:
        flows.append((as_of, mv))
    xirr = solve_xirr(flows)
    twr_cum, twr_ann = _twr(days, txns, prices, ccy_of, fx, contrib_twr, div_by_day)
    invested = sum(-a for _, a in flows if a < 0)
    received = sum(a for _, a in flows if a > 0)
    years = max((as_of - start).days / 365.0, 0.1)
    return {"xirr_annualised": rounded(xirr, 4),
            "twr_annualised": rounded(twr_ann, 4),
            "twr_cumulative": rounded(twr_cum, 4),
            "invested_sgd": round(invested, 0), "value_plus_income_sgd": round(received, 0),
            "years": round(years, 1), "from": str(start),
            # Yahoo's newest close, which is not /api/positions' date (the `price` table's) and
            # is not meant to be — see the loop above for what this date does and does not
            # cover. None when no security has a daily series at all, i.e. nothing came from
            # Yahoo and the terminal value is the stored close instead.
            "as_of": str(newest_close) if newest_close else None,
            "unpriced": unpriced,
            "note": "money-weighted (XIRR, pay-date dividends) + time-weighted (TWR, ex-date "
                    "dividends); fund excluded from the daily series but not from XIRR"}


def compute_twr(as_of=None, fetch=daily):
    """Read the held book out of the database and hand it to `_returns`."""
    with session_scope() as s:
        # one row per (account, security): the same counter can sit in FSM and CPF at once
        held = s.execute(text(
            "SELECT DISTINCT security_id, canonical_ticker, market, asset_type, currency "
            "FROM current_position WHERE units > 0")).all()
        ids = sorted({h[0] for h in held})
        # txns for held securities (units over time + external cash flows)
        txns = s.execute(text(
            "SELECT security_id, trade_date, action, qty_signed, price, fees, currency FROM txn "
            "WHERE trade_date IS NOT NULL AND security_id = ANY(:ids)"),
            {"ids": ids}).mappings().all()
        # dividends scoped to held securities: a dividend whose purchase cost never entered
        # `flows` (sold-out position) is a free inflow that inflates XIRR.
        divs = s.execute(text(
            "SELECT security_id, COALESCE(ex_date, pay_date) AS ex_date, pay_date, gross, currency "
            "FROM dividend WHERE pay_date IS NOT NULL AND security_id = ANY(:ids)"),
            {"ids": ids}).mappings().all()
        # last known close per security — covers what Yahoo can't price (funds, delisted tickers)
        last_px = latest_close(s)
    return _returns(held, txns, divs, last_px, as_of or sg_today(), fetch)

if __name__ == "__main__":
    print(compute_twr())
