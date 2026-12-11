#!/usr/bin/env python3
"""Parse Endowus monthly statements -> fund unit transactions WITH cost.

Each statement has a Transactions section. Three layouts seen:
  later ("DD Mon YYYY"), fund and funding on the same line:
    09 Apr 2025  Investment   Buy Amundi Prime USA Fund   CPF OA   16.62603  S$180.44  S$3,000.00
    15 Jul 2025  Endowus Fee  Sell Amundi Prime USA Fund  CPF OA    0.30560  S$198.66     S$60.71
  November 2026+, fund name on the following Buy line, amount in S$ or US$:
    25 Nov 2026  Investment – SRS                         SRS      19.44601  S$231.41  S$4,500.00
    24 Nov 2026  Buy Amundi Prime USA Fund (LU2420246055)
  earlier ("DD/MM/YYYY", no funding column, amount printed twice):
    27/04/2023 Investment  Amundi Prime USA  393.2710  S$131.85  S$51,852.90 S$51,852.90

We emit price + amount (the cost the snapshot-diff approach threw away) so each fund
gets a real cost basis. Action mapping:
  Investment / Buy   -> buy        (cash in; cost booked)
  Redemption / Sell  -> fee        (Amundi redemptions here are trailer-fee deductions)
  Endowus Fee        -> fee
  Fee                -> fee        (July 2026 heading for the same advisory redemption)
  Redemption for fee -> fee        (August 2026+ heading; fund name is on the next Sell line)
A switch-IN (Amundi Investment whose amount equals a same-period redemption of ANOTHER
fund — the 2023 LionGlobal Infinity -> Amundi switch) is emitted as `switch_in` with NO
price/amount: it is internal, not new capital. Its cost carries from the predecessor via
the `switch` corporate_action (see performance/carry.py / seed.py), so booking it here would
double-count. Infinity itself stays in cpf-stocks/transactions.csv (authoritative cost).

Only funds in FUND_ID are booked. A fund FUND_ID does not name stops the parse, except the
LionGlobal predecessor already booked in cpf-stocks: that holding would otherwise vanish.
A funding source the ledger does not map stops the build the same way
(see build_ledger.ENDOWUS_BUCKET).
"""
import glob
import os
import re
from datetime import datetime

from build._csvout import write_rows
from build._ledgercommon import num
from build._pdf import raw_text

DATA = os.path.join(os.path.dirname(__file__), "..", "data", "endowus statement")
# S$ or US$. The two currencies are not interchangeable: a row's price and amount
# must be the same one, and it must be the currency FUND_ID books that fund in.
MONEY = r"(S\$|US\$)([\d,]+\.\d+)"
CCY = {"S$": "SGD", "US$": "USD"}

# The funding column, as the statement prints it. USD Cash is its own source, not Cash.
FUNDING = ("CPF OA", "CPF SA", "SRS", "USD Cash", "Cash")
FUNDING_RE = "|".join(FUNDING)

# later format: date  type  Buy|Sell  <fund>  <funding>  units  price  amount
# "Fee" is the July 2026 name for the advisory redemption ("Endowus Fee" before that).
TXN_A = re.compile(
    r"(\d{1,2} \w{3} \d{4})\s+"
    r"(Investment|Endowus Fee|Rebalancing|Redemption|Subscription|Fee)\s+"
    r"(Buy|Sell)\s+(.+?)\s+(" + FUNDING_RE + r")\s+([\d,]+\.\d+)\s+" + MONEY + r"\s+" + MONEY)
# August 2026+: the fee redemption splits across lines. Units and price are on the first
# line; the fund name is on the following Sell line. A cash "Withdrawal for Endowus Fee"
# has no units, so this pattern does not match it.
TXN_C = re.compile(
    r"(\d{1,2} \w{3} \d{4})[ \t]+Redemption for fee\b[^\n]*?"
    r"[ \t](" + FUNDING_RE + r")[ \t]+([\d,]+\.\d+)[ \t]+"
    + MONEY + r"[ \t]+" + MONEY
    + r"\n(?:[^\n]*\n){0,4}?[ \t]*Sell[ \t]+(.+?)[ \t]+\(")
# November 2026+: the completed-date line carries units, price and amount; the fund
# name is on the next Buy line. A cash-balance "Investment / Bought" line has no units
# in this shape, so it does not match.
TXN_D = re.compile(
    r"(\d{1,2} \w{3} \d{4})[ \t]+Investment\s+[\u2013\-]\s+.+?[ \t]+"
    r"(" + FUNDING_RE + r")[ \t]+([\d,]+\.\d+)[ \t]+"
    + MONEY + r"[ \t]+" + MONEY
    + r"(?:\n[ \t]*){1,3}\d{1,2} \w{3} \d{4}[ \t]+Buy[ \t]+(.+?)[ \t]+\(")
# earlier format: date  type  <fund>  units  price  amount [amount]
# It has no funding column. Every statement in that layout (2023) is the CPF OA portfolio.
EARLY_FUNDING = "CPF OA"
TXN_B = re.compile(
    r"(\d{2}/\d{2}/\d{4})\s+(Investment|Endowus Fee|Redemption|Subscription)\s+"
    r"(.+?)\s+([\d,]+\.\d+)\s+" + MONEY + r"\s+" + MONEY)

def isoA(d): return datetime.strptime(d, "%d %b %Y").date().isoformat()
def isoB(d): return datetime.strptime(d, "%d/%m/%Y").date().isoformat()

# "Equity" / "Equity Fund" through July 2026; "Equities" from August. The later word
# is what the latest statement uses, so the unit check has to accept all three or it
# compares against July.
HOLDINGS = re.compile(
    r"^[ \t]*(.+?)[ \t]{2,}Equit(?:y|ies)(?:[ \t]+Fund)?[ \t]+"
    r"(" + FUNDING_RE + r")[ \t]+([\d,]+\.\d+)[ \t]+(S\$|US\$)([\d,]+\.\d+)",
    re.M)

# Statement fund name -> (ticker, market, currency). The early layout prints
# "Amundi Prime USA" without "Fund"; holdings print the full name. One fund, one ticker.
# A name that matches none is not booked (LionGlobal Infinity stays in cpf-stocks).
# Order matters: "Amundi Prime USA" must not swallow "Amundi Index MSCI World".
FUND_ID = (
    ("Amundi Prime USA", ("0P0001OOJG", "SG", "SGD")),
    ("Amundi Index MSCI World", ("LU2420245917", "SG", "SGD")),
    ("Fidelity Global Technology", ("LU1823568750", "SG", "SGD")),
    ("Xtrackers NASDAQ 100", ("XNAS", "LN", "USD")),
)
# The switch detector still keys on this prefix: a redemption of a non-Amundi fund
# (LionGlobal) funds the Amundi switch-in. An Amundi-to-Amundi move is not that case.
FUND = "Amundi"
# A missed fee row is tenths of a unit. The running sum of the statement's own printed
# units can drift by 0.00002 (half-up across years). This sits between the two.
UNIT_TOL = 0.001

def fund_identity(name):
    n = re.sub(r"\s+", " ", name).strip()
    for prefix, ident in FUND_ID:
        if n.startswith(prefix):
            return ident
    return None

def _money(sym, amount):
    ccy = CCY.get(sym)
    if ccy is None:
        raise ValueError(f"unknown money symbol {sym!r}")
    return ccy, num(amount)

def _row(date, typ, fund, qty, px_sym, price, amt_sym, amt, funding):
    px_ccy, px = _money(px_sym, price)
    amt_ccy, amount = _money(amt_sym, amt)
    if px_ccy != amt_ccy:
        raise ValueError(f"{fund} price is {px_ccy} but amount is {amt_ccy}")
    fund = re.sub(r"\s+", " ", fund).strip()
    return (date, typ, fund, qty, px, amount, funding, amt_ccy)

def holdings_from_text(txt):
    """(fund, funding) -> units from the asset-allocation table. Sanity-check only."""
    out = {}
    for name, funding, units, _sym, _price in HOLDINGS.findall(txt):
        key = (re.sub(r"\s+", " ", name).strip(), funding)
        out[key] = num(units)
    return out

def prices_from_text(txt):
    """ticker -> (price, currency) for every booked fund on the statement.

    Two rows of one fund (CPF OA and SRS) must print the same price. A booked fund
    priced in a currency other than the one it is booked in is a reader bug, not a
    conversion to guess.
    """
    out = {}
    for name, _funding, _units, sym, price in HOLDINGS.findall(txt):
        ident = fund_identity(name)
        if ident is None:
            continue
        ticker, _market, ccy = ident
        got = CCY[sym]
        if got != ccy:
            raise ValueError(f"{name} is priced in {got}, booked as {ccy}")
        px = num(price)
        prev = out.get(ticker)
        if prev is not None and abs(prev[0] - px) > 1e-9:
            raise ValueError(f"{ticker} printed at {prev[0]} and {px}")
        out[ticker] = (px, ccy)
    return out

def unknown_holdings(txt):
    """Fund names on the asset-allocation table that FUND_ID does not book."""
    names = []
    for name, _funding, _units, _sym, _price in HOLDINGS.findall(txt):
        n = re.sub(r"\s+", " ", name).strip()
        if fund_identity(n) is None and n not in names:
            names.append(n)
    return names

# Amundi redemptions on these statements are trailer-fee deductions, not cash outs.
# "Fee" and "Redemption for fee" are the same deduction under later statement headings.
FEE_TYPES = ("Endowus Fee", "Redemption", "Fee", "Redemption for fee")

def ledger_action(typ, amt, month_redemptions):
    if typ in FEE_TYPES:
        return "fee"
    if round(amt, 2) in month_redemptions:
        return "switch_in"
    return "buy"

def parse_txns(txt):
    """All transactions in one statement.

    (date, type, fund, units, price, amount, funding, currency). units signed
    (Buy/Investment +, Sell/Redemption -). funding is the statement's funding column,
    or EARLY_FUNDING for the layout that has none. currency is the row's own, SGD or USD.
    """
    rows = []
    for m in TXN_A.finditer(txt):
        date, typ, side, fund, funding, units, px_sym, price, amt_sym, amt = m.groups()
        q = num(units) * (1 if side == "Buy" else -1)
        rows.append(_row(isoA(date), typ, fund, q, px_sym, price, amt_sym, amt, funding))
    for m in TXN_B.finditer(txt):
        date, typ, fund, units, px_sym, price, amt_sym, amt = m.groups()
        q = num(units) * (-1 if typ in ("Redemption", "Endowus Fee") else 1)
        rows.append(_row(isoB(date), typ, fund, q, px_sym, price, amt_sym, amt, EARLY_FUNDING))
    for m in TXN_C.finditer(txt):
        date, funding, units, px_sym, price, amt_sym, amt, fund = m.groups()
        rows.append(_row(isoA(date), "Redemption for fee", fund, -num(units),
                         px_sym, price, amt_sym, amt, funding))
    for m in TXN_D.finditer(txt):
        date, funding, units, px_sym, price, amt_sym, amt, fund = m.groups()
        rows.append(_row(isoA(date), "Investment", fund, num(units),
                         px_sym, price, amt_sym, amt, funding))
    return rows

def reconcile(events, snaps, tol=UNIT_TOL):
    """(month, fund, funding, booked, statement) for every booked holding whose
    transactions through that month do not add up to the statement's units.

    An unbooked fund (LionGlobal, still in cpf-stocks) is not this check's. A booked
    fund missing from events shows as booked 0 against the statement's units.
    """
    bad = []
    for month, snap in sorted(snaps.items()):
        for (fund, src), units in snap.items():
            ident = fund_identity(fund)
            if ident is None:
                continue
            ticker = ident[0]
            booked = 0.0
            for date, s, name, _act, qty, *_rest in events:
                held = fund_identity(name)
                if held is not None and s == src and date[:7] <= month and held[0] == ticker:
                    booked += qty
            if abs(booked - units) > tol:
                bad.append((month, fund, src, booked, units))
    return bad

# The 2022 statements print the cpf-stocks predecessor as "S&P 500 LionGlobal". Later
# ones print "LionGlobal Infinity U.S". Any other unnamed fund is a holding the book
# would drop, so it stops instead of being skipped.
UNBOOKED_PREDECESSOR = ("LionGlobal Infinity", "S&P 500 LionGlobal")

def booked_events(rows):
    """Rows the ledger keeps. The LionGlobal predecessor stays in cpf-stocks. Any other
    fund FUND_ID does not name stops the parse. A booked fund priced in another currency
    stops too: converting it here would invent a rate the statement did not print."""
    redemptions = {}
    for date, typ, fund, _q, _price, amt, _src, _ccy in rows:
        if typ in ("Redemption",) and FUND not in fund and amt > 1000:
            redemptions.setdefault(date[:7], set()).add(round(amt, 2))
    ev = []
    for date, typ, fund, q, price, amt, src, ccy in rows:
        ident = fund_identity(fund)
        if ident is None:
            if fund.startswith(UNBOOKED_PREDECESSOR):
                continue
            raise SystemExit(f"{date} {fund!r} has no ticker")
        ticker, market, booked_ccy = ident
        if ccy != booked_ccy:
            raise SystemExit(f"{date} {fund} is {ccy} on the statement, booked as {booked_ccy}")
        act = ledger_action(typ, amt, redemptions.get(date[:7], set()))
        ev.append((date, src, fund, act, q, ("" if act == "switch_in" else price),
                   ("" if act == "switch_in" else amt), ticker, market, ccy))
    return ev

def _deduped(rows):
    seen, out = set(), []
    for r in rows:
        k = (r[0], r[1], r[2], round(r[3], 5), round(r[5], 2), r[6])
        if k not in seen:
            seen.add(k)
            out.append(r)
    out.sort()
    return out

def read_statements(files):
    """(events, snaps) from statement paths. main and the unit check both call this,
    so the check cannot drift from the writer."""
    allrows, snaps = [], {}
    for path in files:
        txt = raw_text(path)
        allrows += parse_txns(txt)
        h = holdings_from_text(txt)
        if h:
            mo_m = re.search(r"(\d{6})", path); assert mo_m, path; mo = mo_m.group(1)
            snaps[f"{mo[:4]}-{mo[4:]}"] = h
    if files:
        unknown = unknown_holdings(raw_text(files[-1]))
        if unknown:
            raise SystemExit(f"latest endowus statement holds {unknown[0]!r}, which has no ticker")
    return booked_events(_deduped(allrows)), snaps

def main():
    files = sorted(glob.glob(os.path.join(DATA, "endowus_*.pdf")))
    ev, snaps = read_statements(files)

    print(f"Endowus statements: {len(files)}")
    print("\n=== transaction timeline ===")
    for date, src, fund, act, q, _price, _amt, ticker, _market, ccy in ev:
        print(f"  {date}  {src:8} {act:10} {q:>+12.5f}  {ticker:12} {ccy}  {fund}")
    bad = reconcile(ev, snaps)
    if bad:
        for month, fund, src, booked, units in bad:
            print(f"  MISMATCH {month} {fund} {src}: booked {booked:.5f} statement {units:.5f}")
        raise SystemExit(f"{len(bad)} holding(s) do not match the statement units")
    last = max((mo for mo in snaps), default=None)
    print(f"\nunits match every booked holding through {last}")
    invested_sgd = sum(amt for _d, _s, _f, act, _q, _p, amt, _t, _m, ccy in ev
                       if act == "buy" and ccy == "SGD" and amt != "")
    invested_usd = sum(amt for _d, _s, _f, act, _q, _p, amt, _t, _m, ccy in ev
                       if act == "buy" and ccy == "USD" and amt != "")
    print(f"external cash booked (buys only): S${invested_sgd:,.2f}  US${invested_usd:,.2f}"
          "  (switch-in excluded)")

    out = os.path.join(os.path.dirname(__file__), "endowus_events.csv")
    write_rows(out, ["date", "src", "fund", "action", "qty_signed", "price", "amount",
                     "ticker", "market", "currency"],
               [list(e) for e in ev])
    print(f"\nwrote {out}")

if __name__ == "__main__":
    main()
