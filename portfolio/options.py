"""Options-trading analytics: realized return from the sold-option (wheel) book.

Realized P&L is stored per trade in native currency (option_trade.realized_pl). Here we
roll it up to SGD (latest FX, matching the rest of the app) and slice by year / ticker /
type, with win-rate and premium-collected. Money-weighted return isn't meaningful for
cash-secured premium selling (no stable capital base), so we report realized P&L, premium
collected, and yield-style ratios instead.
"""
from sqlalchemy import select

from .db import fx_map, session_scope
from .models import OptionTrade, Security
from .money import rate_to_sgd
from .nullable import iso, num

# Option underlyings that trade in HKD. Every other option trades in USD. Link REIT's contracts
# carry HKEX's option code, not the stock's 00823.
HKD_UNDERLYINGS = frozenset({"LNK"})


def option_currency(underlying, currency=None):
    """The currency an option trade is valued in: its own if recorded, else the default for its
    underlying (HKD for HKD_UNDERLYINGS, otherwise USD). The one default every reader of
    option_trade.currency applies, so a NULL is never SGD in one view and USD in another."""
    return currency or ("HKD" if underlying in HKD_UNDERLYINGS else "USD")


def _ccy(t):
    return option_currency(t.underlying, t.currency)


def _fx(s):
    return fx_map(s)      # SGD is 1:1 inside rate_to_sgd; nothing to add here


def _sgd(v, ccy, fx):
    # None premium/realized -> 0.0 (this book's convention); otherwise convert through the
    # one money policy, which raises on a missing foreign rate instead of silently using 1.0.
    return 0.0 if v is None else float(v) * rate_to_sgd(ccy, fx)


def _is_open(t):
    """A contract is open only until it resolves. Expired-worthless legs carry
    outcome='expired' with close_date=None (never bought back) — those are REALIZED,
    not open. Fall back to close_date/realized_pl when outcome is unrecorded."""
    if t.outcome == "open":
        return True
    if t.outcome:                                  # expired | closed | assigned
        return False
    return t.close_date is None and t.realized_pl is None


def _realized_date(t):
    """When the P/L was realized: buy-to-close date, else expiry (expired worthless)."""
    return t.close_date or t.expiry_date


def compute():
    with session_scope() as s:
        fx = _fx(s)
        trades = s.scalars(select(OptionTrade)).all()

    by_year, by_month, by_ticker, by_type, by_ccy = {}, {}, {}, {}, {}
    total_pl = total_prem = 0.0
    wins = losses = closed = 0
    open_trades = []

    def bucket(d, k):
        d.setdefault(k, {"trades": 0, "wins": 0, "premium_sgd": 0.0, "pl_sgd": 0.0, "pl_native": 0.0, "currency": None})
        return d[k]

    for t in trades:
        ccy = _ccy(t)
        pl_n = float(t.realized_pl or 0)
        pl = _sgd(t.realized_pl, ccy, fx)
        prem = _sgd((t.premium_open or 0) * (t.contracts or 0) * (t.multiplier or 100), ccy, fx)
        if _is_open(t):
            open_trades.append(t)
            continue
        total_pl += pl
        total_prem += prem
        closed += 1
        if pl_n > 0:
            wins += 1
        elif pl_n < 0:
            losses += 1

        yr = t.open_date.year if t.open_date else 0
        rd = _realized_date(t)
        mo = f"{rd.year:04d}-{rd.month:02d}" if rd else "—"
        for d, key in ((by_year, yr), (by_month, mo), (by_ticker, t.underlying), (by_type, t.option_type), (by_ccy, ccy)):
            row = bucket(d, key)
            row["trades"] += 1
            row["wins"] += 1 if pl_n > 0 else 0
            row["premium_sgd"] += prem
            row["pl_sgd"] += pl
            row["pl_native"] += pl_n
            row["currency"] = ccy if d is by_ticker or d is by_ccy else None

    def listify(d, sort_key="pl_sgd"):
        out = []
        for k, v in d.items():
            v = dict(v)
            v["key"] = k
            v["win_rate"] = (v["wins"] / v["trades"]) if v["trades"] else None
            out.append(v)
        out.sort(key=lambda r: r[sort_key], reverse=True)
        return out

    return {
        "total_pl_sgd": round(total_pl, 2),
        "total_premium_sgd": round(total_prem, 2),
        "trades_closed": closed,
        "wins": wins,
        "losses": losses,
        "win_rate": round(wins / closed, 4) if closed else None,
        "open_trades": len(open_trades),
        "by_year": sorted(listify(by_year), key=lambda r: r["key"], reverse=True),
        "by_month": sorted(listify(by_month), key=lambda r: r["key"]),
        "by_ticker": listify(by_ticker),
        "by_type": listify(by_type),
        "by_currency": listify(by_ccy),
    }


def _closed_trades():
    """Yield (trade, fx) for each closed (realized) trade — expired legs ARE realized.
    Opens the session and loads FX once; the session stays open until iteration finishes."""
    with session_scope() as s:
        fx = _fx(s)
        for t in s.scalars(select(OptionTrade)).all():
            if not _is_open(t):
                yield t, fx


def realized_by_ticker():
    """Closed-trade realized P/L (SGD + native) keyed by underlying ticker.
    For folding the options income stream into per-security (Holdings) views."""
    out = {}
    for t, fx in _closed_trades():
        r = out.setdefault(t.underlying, {"pl_sgd": 0.0, "pl_native": 0.0, "trades": 0,
                                          "currency": _ccy(t), "market": t.market})
        r["pl_sgd"] += _sgd(t.realized_pl, _ccy(t), fx)
        r["pl_native"] += float(t.realized_pl or 0)
        r["trades"] += 1
    return {k: {**v, "pl_sgd": round(v["pl_sgd"], 2), "pl_native": round(v["pl_native"], 2)}
            for k, v in out.items()}


def contracts_by_ticker():
    """Every option contract keyed by underlying, in the shape peak capital-at-risk folds.

    Distinct from `realized_by_ticker()` and deliberately not derived from it: that one is a
    realized-P/L rollup over CLOSED trades, and a denominator needs the strike, the size, the
    multiplier and both dates of every contract — the open ones most of all, since their
    collateral is locked right now.

    `open` is `_is_open()`'s answer, carried as data. The fold decides release from
    `close_date or expiry_date` itself (that rule is its own gate), but it must not re-derive
    resolved-vs-open: `SecurityDetail.jsx` re-deriving exactly that from `close_date` is the
    defect this whole page is being rebuilt around.
    """
    with session_scope() as s:
        out = {}
        for t in s.scalars(select(OptionTrade)).all():
            out.setdefault(t.underlying, []).append({
                "type": t.option_type, "contracts": float(t.contracts or 0),
                "strike": num(t.strike), "multiplier": int(t.multiplier or 100),
                "currency": _ccy(t), "open_date": t.open_date,
                "expiry_date": t.expiry_date, "close_date": t.close_date,
                "open": _is_open(t)})
        return out


def realized_by(dim):
    """Closed-trade realized P/L (SGD) grouped by dimension: 'market' | 'bucket' | 'account' |
    'asset_type'. Options trade on the Tiger Prime cash account, so bucket='cash',
    account='Tiger Prime'. Asset type is the underlying's own, read off `security` by the same
    ticker `realized_by_ticker()` attaches the stream to a Holdings row by; an underlying with
    no security row lands under '—', as an unmarketed one does under 'market'."""
    kinds: dict[str, str] = _asset_types() if dim == "asset_type" else {}
    agg: dict[str, float] = {}
    for t, fx in _closed_trades():
        if dim == "market":
            key = t.market or "—"
        elif dim == "bucket":
            key = "cash"
        elif dim == "asset_type":
            key = kinds.get(t.underlying) or "—"
        else:                                          # account
            key = "Tiger Prime"
        agg[key] = agg.get(key, 0.0) + _sgd(t.realized_pl, _ccy(t), fx)
    return {k: round(v, 2) for k, v in agg.items()}


def _asset_types():
    """canonical ticker -> asset_type, for `realized_by('asset_type')`."""
    with session_scope() as s:
        return {t: kind for t, kind in s.execute(select(Security.canonical_ticker, Security.asset_type)).all()}


def _trade_dicts(stmt):
    """Run `stmt` (an OptionTrade select) and serialize each row to a dict at latest FX."""
    with session_scope() as s:
        fx = _fx(s)
        return [_trade_dict(t, fx) for t in s.scalars(stmt).all()]


def trades_for(underlying):
    """Per-underlying option trade list (for the holding-detail view)."""
    return _trade_dicts(
        select(OptionTrade).filter(OptionTrade.underlying == underlying.upper())
        .order_by(OptionTrade.open_date.desc().nullslast()))


def _trade_dict(t, fx):
    return {
        "underlying": t.underlying, "type": t.option_type,
        "contracts": float(t.contracts or 0), "strike": num(t.strike),
        "open_date": iso(t.open_date),
        "expiry": iso(t.expiry_date),
        "close_date": iso(t.close_date),
        "premium_open": num(t.premium_open),
        "premium_close": num(t.premium_close),
        "realized_native": num(t.realized_pl),
        "realized_sgd": round(_sgd(t.realized_pl, _ccy(t), fx), 2),
        "currency": _ccy(t), "outcome": t.outcome,
        # `_is_open()`'s ANSWER, not its inputs. `outcome` and `close_date` stay on the wire and
        # stay reconstructible, and re-deriving realised-vs-open from `close_date` is how every
        # expired-worthless leg fell out of the detail page's options P/L (#144).
        "realised": not _is_open(t),
    }


def recent(limit=200):
    return _trade_dicts(
        select(OptionTrade).order_by(OptionTrade.open_date.desc().nullslast()).limit(limit))


if __name__ == "__main__":
    import json
    print(json.dumps(compute(), indent=2))
