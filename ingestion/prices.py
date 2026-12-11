"""Phase 3: latest prices + FX into the DB.

Stocks  -> Yahoo Finance (SG: <code>.SI, HK: <4-digit>.HK, MY: <code>.KL, US: <ticker>)
Fund    -> latest Endowus NAV (Amundi Prime USA)
FX      -> Yahoo (<CCY>SGD=X) for every non-SGD currency the ledger has ever held (security,
           txn, dividend — open or closed), so a closed foreign-currency position is never
           left without a rate; SGD = 1
Only prices held securities (current_position). Run:
  PYTHONPATH=. .venv/bin/python -m ingestion.prices
"""
import glob
import json
import os
import re
import urllib.request

from sqlalchemy import text

from build._pdf import raw_text
from portfolio import clock
from portfolio.db import SessionLocal
from portfolio.models import FxRate, Price

ROOT = os.path.dirname(os.path.dirname(__file__))
UA = {"User-Agent": "Mozilla/5.0"}


def yahoo_price(sym):
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1d&range=5d"
    req = urllib.request.Request(u, headers=UA)
    d = json.load(urllib.request.urlopen(req, timeout=10))
    m = d["chart"]["result"][0]["meta"]
    return float(m["regularMarketPrice"]), m.get("currency")


# "Equity Fund" through July 2026; "Equities" from August. The first S$ after units is
# the per-unit price; the later S$ figures are average price and market value.
_NAV = re.compile(
    r"Amundi Prime USA Fund\s+Equit(?:y|ies)(?:\s+Fund)?\s+\w[\w ]*?\s+[\d,]+\.\d+\s+S\$([\d,]+\.\d+)")

def nav_from_statement(txt):
    m = _NAV.search(txt)
    return float(m.group(1).replace(",", "")) if m else None

def endowus_nav():
    """latest Amundi Prime USA NAV per unit from the most recent Endowus statement.

    No statement file means this host does not carry them (the cloud cron): return None
    and leave the stored price alone. A statement that does not yield a NAV is a layout
    the reader missed, and must fail the price run instead of freezing the last NAV.
    """
    files = sorted(glob.glob(os.path.join(ROOT, "data", "endowus statement", "endowus_*.pdf")))
    if not files:
        return None
    nav = nav_from_statement(raw_text(files[-1]))
    if nav is None:
        raise RuntimeError("latest endowus statement has no Amundi NAV")
    return nav


def upsert_price(s, security_id, d, close, ccy):
    s.merge(Price(security_id=security_id, date=d, close=close, currency=ccy, source="yahoo"))


def ledger_currencies(s):
    """Every non-SGD currency the ledger has ever booked money in — security, txn, and
    dividend — open or closed positions alike. performance.fold_positions builds a row for
    every position it has EVER held, not only current_position, and portfolio.money.
    rate_to_sgd fails loud on any currency `fx_map()` has no rate for, so a currency that
    only ever appeared on a now-closed position still needs a rate or the whole shared fold
    (overview/positions/performance) 500s over that one row."""
    return sorted({c for c, in s.execute(text(
        "SELECT currency FROM security WHERE currency IS NOT NULL "
        "UNION SELECT currency FROM txn WHERE currency IS NOT NULL "
        "UNION SELECT currency FROM dividend WHERE currency IS NOT NULL")).all()} - {"SGD"})


def main(today=None):
    s = SessionLocal()
    today = today or clock.sg_today()
    held = s.execute(text(
        "SELECT DISTINCT security_id, canonical_ticker, market, asset_type "
        "FROM current_position WHERE units > 0")).all()
    ok = fail = 0
    failed, fx_failed = [], []
    for sid, tk, market, atype in held:
        try:
            if atype == "fund":
                nav = endowus_nav()
                if nav:
                    upsert_price(s, sid, today, nav, "SGD"); ok += 1
                continue
            px, ccy = yahoo_price(clock.yahoo_symbol(tk, market))
            upsert_price(s, sid, today, px, ccy); ok += 1
        except Exception as e:
            fail += 1
            failed.append(tk)
            print(f"  price fail {tk} ({market}): {type(e).__name__}")
    # FX -> SGD, for every currency the ledger has ever held (see ledger_currencies).
    s.merge(FxRate(date=today, currency="SGD", rate_to_sgd=1))
    for ccy in ledger_currencies(s):
        try:
            rate, _ = yahoo_price(f"{ccy}SGD=X")
            s.merge(FxRate(date=today, currency=ccy, rate_to_sgd=rate))
        except Exception as e:
            fx_failed.append(ccy)
            print(f"  fx fail {ccy}: {type(e).__name__}")
    s.commit()
    print(f"prices: {ok} ok, {fail} fail; fx loaded for {today}")
    s.close()
    return {"ok": ok, "fail": fail, "date": str(today),
            "failed": failed, "fx_failed": fx_failed}


if __name__ == "__main__":
    main()
