"""Phase 3: latest prices + FX into the DB.

Stocks  -> Yahoo Finance (SG: <code>.SI, HK: <4-digit>.HK, MY: <code>.KL, US: <ticker>)
Fund    -> that fund's own latest Endowus NAV (not one NAV applied to every fund)
FX      -> Yahoo (<CCY>SGD=X) for every non-SGD currency the ledger has ever held (security,
           txn, dividend — open or closed), so a closed foreign-currency position is never
           left without a rate; SGD = 1
Only prices held securities (current_position). Run:
  PYTHONPATH=. .venv/bin/python -m ingestion.prices
"""
import glob
import json
import os
import urllib.request

from sqlalchemy import text

from build._pdf import raw_text
from build.parse_endowus import prices_from_text, unknown_holdings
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


def nav_from_statement(txt):
    """Amundi Prime USA NAV per unit, or None. Other funds are prices_from_text."""
    hit = prices_from_text(txt).get("0P0001OOJG")
    return hit[0] if hit else None

def endowus_fund_navs():
    """ticker -> (price, currency) from the latest Endowus statement.

    No statement file means this host does not carry them (the cloud cron): return None
    and leave the stored price alone. A statement that does not yield the Amundi NAV, or
    that holds a fund this book does not know, is a layout the reader missed. That must
    fail the price run instead of freezing the last NAV, or of pricing every fund at
    the Amundi one.
    """
    files = sorted(glob.glob(os.path.join(ROOT, "data", "endowus statement", "endowus_*.pdf")))
    if not files:
        return None
    txt = raw_text(files[-1])
    unknown = unknown_holdings(txt)
    if unknown:
        raise RuntimeError(f"latest endowus statement holds an unmapped fund: {unknown[0]}")
    navs = prices_from_text(txt)
    if "0P0001OOJG" not in navs:
        raise RuntimeError("latest endowus statement has no Amundi NAV")
    return navs

def endowus_nav():
    """latest Amundi Prime USA NAV per unit. See endowus_fund_navs for the miss policy."""
    navs = endowus_fund_navs()
    if navs is None:
        return None
    return navs["0P0001OOJG"][0]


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
    fund_navs = None
    for sid, tk, market, atype in held:
        try:
            if atype == "fund":
                if fund_navs is None:
                    fund_navs = endowus_fund_navs()
                if fund_navs is None:
                    continue
                hit = fund_navs.get(tk)
                if not hit:
                    raise RuntimeError(f"latest endowus statement has no NAV for {tk}")
                upsert_price(s, sid, today, hit[0], hit[1]); ok += 1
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
