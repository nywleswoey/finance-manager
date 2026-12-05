"""Load sold-option trades (wheel strategy) into option_trade (the loader half).

One source, reconciled to one row per contract (underlying, expiry, strike, type):

  Tiger — the legs build/parse_options.py reads out of the flex Activity Statements
  (data/tiger-prime/*.csv, data/tiger-cash-boost/*.csv): open/close classified, fees summed
  by column name, Tiger's own `Realized P/L` carried for closed legs.

data/ibkr-options/options.csv is not read. Its account row and the 8 option rows already
in the database stay, because prune below is scoped to Tiger Prime.

Realized P&L (native ccy) per contract:
    closed:  sum(Tiger Realized P/L of close legs) + expired credit of any un-closed remainder
    expired: premium_open * contracts * multiplier - fees_open   (full credit kept; assignment's
             stock leg lives in txn and is lumped with expired, as the old archive loader did)
    open:    None (unrealised)

Idempotent via dedup_hash. Run:  PYTHONPATH=. .venv/bin/python -m ingestion.load_options
"""
from collections import Counter, defaultdict

from build._ledgercommon import MARKET_CCY
from build.parse_options import flex_option_legs
from ingestion.load_helpers import batch, count, maps, occ_hash, prune_stale, upsert
from portfolio.clock import sg_today
from portfolio.db import SessionLocal
from portfolio.models import OptionTrade
from portfolio.options import option_currency


def _reconcile(legs, a, alias):
    """Group legs by contract key -> one OptionTrade payload dict each."""
    grp = defaultdict(lambda: {
        "open_ct": 0.0, "open_val": 0.0, "open_fees": 0.0, "open_dates": [],
        "close_ct": 0.0, "close_val": 0.0, "close_fees": 0.0, "close_dates": [],
        "tiger_real": 0.0, "mult": 100, "market": "US",
    })
    for lg in legs:
        k = (lg["underlying"], lg["expiry"], lg["option_type"], lg["strike"])
        d = grp[k]
        d["mult"], d["market"] = lg["mult"], lg["market"]
        val = lg["price"] * lg["qty"] * lg["mult"]
        if lg["is_open"]:
            d["open_ct"] += lg["qty"]; d["open_val"] += val; d["open_fees"] += lg["fees"]
            if lg["trade_date"]:
                d["open_dates"].append(lg["trade_date"])
        else:
            d["close_ct"] += lg["qty"]; d["close_val"] += val; d["close_fees"] += lg["fees"]
            d["tiger_real"] += lg["realized"]
            if lg["trade_date"]:
                d["close_dates"].append(lg["trade_date"])

    # the book's one "today" (SGT), the date the price rows and the fold read
    today = sg_today()
    payload, occ = [], Counter()
    for (und, exp, typ, strike), d in grp.items():
        oc, cc = d["open_ct"], d["close_ct"]
        if oc < 1e-9:
            continue                                     # close with no open -> skip (shouldn't happen)
        mult = d["mult"]
        prem_open = d["open_val"] / (oc * mult)
        prem_close = (d["close_val"] / (cc * mult)) if cc > 1e-9 else 0.0
        open_d = min(d["open_dates"]) if d["open_dates"] else None
        close_d = max(d["close_dates"]) if d["close_dates"] else None
        rem = oc - cc                                    # contracts opened but never closed
        if cc > 1e-9:
            outcome = "closed"
            realized = d["tiger_real"]                   # Tiger figure nets the closed round-trips
            if rem > 1e-6:                               # remainder expired worthless -> credit kept
                realized += (d["open_val"] / oc) * rem - (d["open_fees"] / oc) * rem
        elif exp and exp <= today:
            outcome = "expired"                          # incl. assigned (stock leg is in txn)
            realized = d["open_val"] - d["open_fees"]
        else:
            outcome = "open"
            realized = None
        key = (und, typ, str(strike), str(exp), str(open_d))
        payload.append(dict(
            account_id=a.id, security_id=alias.get(und), underlying=und,
            market=d["market"], option_type=typ, contracts=oc, strike=strike, multiplier=mult,
            open_date=open_d, expiry_date=exp, close_date=close_d,
            premium_open=prem_open, premium_close=prem_close,
            fees_open=d["open_fees"], fees_close=d["close_fees"], realized_pl=realized,
            currency=MARKET_CCY.get(d["market"]) or option_currency(und), outcome=outcome,
            source_file="tiger-flex/options", dedup_hash=occ_hash(occ, key),
        ))
    return payload


_UPSERT_COLS = ["premium_open", "premium_close", "fees_open", "fees_close", "close_date",
                "contracts", "realized_pl", "outcome", "security_id", "open_date"]


def load_options(session, acct, alias):
    tiger = acct.get("Tiger Prime")
    if not tiger:
        raise RuntimeError("account 'Tiger Prime' not seeded")
    n = 0
    # Tiger — reconciled from flex statements (replaces the retired archive rows on this account)
    flex = _reconcile(flex_option_legs(), tiger, alias)
    b = batch(session, "options", "tiger-flex/options", len(flex))
    for p in flex:
        p["batch_id"] = b.id
    # replaces the retired archive rows on this account + any contract gone from the source
    prune_stale(session, OptionTrade, {p["dedup_hash"] for p in flex}, account_id=tiger.id)
    n += upsert(session, OptionTrade, flex, _UPSERT_COLS)
    return n


def main():
    s = SessionLocal()
    acct, alias = maps(s)
    n = load_options(s, acct, alias)
    s.commit()
    total = count(s, OptionTrade)
    print(f"option_trade: +{n} new (total {total})")
    s.close()


if __name__ == "__main__":
    main()
