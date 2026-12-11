#!/usr/bin/env python3
"""Parse Endowus monthly statements -> fund unit transactions WITH cost (CPF fund: Amundi Prime USA).

Each statement has a Transactions section. Two layouts seen:
  later ("DD Mon YYYY"):
    09 Apr 2025  Investment   Buy Amundi Prime USA Fund   CPF OA   16.62603  S$180.44  S$3,000.00
    15 Jul 2025  Endowus Fee  Sell Amundi Prime USA Fund  CPF OA    0.30560  S$198.66     S$60.71
  earlier ("DD/MM/YYYY", no funding column, amount printed twice):
    27/04/2023 Investment  Amundi Prime USA  393.2710  S$131.85  S$51,852.90 S$51,852.90
    26/07/2023 Redemption   Amundi Prime USA   0.2850  S$145.62      S$41.47    S$41.47

We emit price + amount (the cost the snapshot-diff approach threw away) so the fund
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
"""
import glob
import os
import re
from datetime import datetime

from build._csvout import write_rows
from build._ledgercommon import num
from build._pdf import raw_text

DATA = os.path.join(os.path.dirname(__file__), "..", "data", "endowus statement")
FUND = "Amundi"                     # the fund Endowus is authoritative for (others come from cpf-stocks)
M = r"S\$([\d,]+\.\d+)"            # money

# The funding column, as the later format prints it. build_ledger's ENDOWUS_BUCKET maps each
# to a ledger account and refuses one it does not know.
FUNDING = ("CPF OA", "CPF SA", "SRS", "Cash")
# later format: date  type  Buy|Sell  <fund>  <funding>  units  price  amount
# "Fee" is the July 2026 name for the advisory redemption ("Endowus Fee" before that).
TXN_A = re.compile(
    r"(\d{1,2} \w{3} \d{4})\s+"
    r"(Investment|Endowus Fee|Rebalancing|Redemption|Subscription|Fee)\s+"
    r"(Buy|Sell)\s+(.+?)\s+(" + "|".join(FUNDING) + r")\s+([\d,]+\.\d+)\s+" + M + r"\s+" + M)
# August 2026+: the fee redemption splits across lines. Units and price are on the first
# line; the fund name is on the following Sell line. A cash "Withdrawal for Endowus Fee"
# has no units, so this pattern does not match it.
TXN_C = re.compile(
    r"(\d{1,2} \w{3} \d{4})[ \t]+Redemption for fee\b[^\n]*?"
    r"[ \t](" + "|".join(FUNDING) + r")[ \t]+([\d,]+\.\d+)[ \t]+"
    + M + r"[ \t]+" + M
    + r"\n(?:[^\n]*\n){0,4}?[ \t]*Sell[ \t]+(.+?Fund)")
# earlier format: date  type  <fund>  units  price  amount [amount]
# It has no funding column. Every statement in that layout (2023) is the CPF OA portfolio.
EARLY_FUNDING = "CPF OA"
TXN_B = re.compile(
    r"(\d{2}/\d{2}/\d{4})\s+(Investment|Endowus Fee|Redemption|Subscription)\s+"
    r"(.+?)\s+([\d,]+\.\d+)\s+" + M + r"\s+" + M)

def isoA(d): return datetime.strptime(d, "%d %b %Y").date().isoformat()
def isoB(d): return datetime.strptime(d, "%d/%m/%Y").date().isoformat()

# "Equity Fund" through July 2026; "Equities" from August. The later word is what the
# latest statement uses, so the unit check has to accept both or it compares against July.
HOLDINGS = re.compile(
    r"(.+?Fund)\s+Equit(?:y|ies)(?:\s+Fund)?\s+(CPF OA|CPF SA|SRS|Cash)\s+([\d,]+\.\d+)\s+S\$")

def holdings_from_text(txt):
    """fund unit snapshot from the asset-allocation table — used only to sanity-check units."""
    out = {}
    for m in HOLDINGS.finditer(txt):
        out[(re.sub(r"\s+", " ", m.group(1)).strip(), m.group(2))] = num(m.group(3))
    return out

def holdings(path):
    return holdings_from_text(raw_text(path))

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
    """All transactions in one statement: list of (date, type, fund, units, price, amount, funding).
    units signed (Buy/Investment +, Sell/Redemption -). funding is the statement's funding
    column, or EARLY_FUNDING for the layout that has none."""
    rows = []
    for m in TXN_A.finditer(txt):
        date, typ, side, fund, funding, units, price, amt = m.groups()
        q = num(units) * (1 if side == "Buy" else -1)
        rows.append((isoA(date), typ, re.sub(r"\s+", " ", fund).strip(), q, num(price), num(amt),
                     funding))
    for m in TXN_B.finditer(txt):
        date, typ, fund, units, price, amt = m.groups()
        q = num(units) * (-1 if typ in ("Redemption", "Endowus Fee") else 1)
        rows.append((isoB(date), typ, re.sub(r"\s+", " ", fund).strip(), q, num(price), num(amt),
                     EARLY_FUNDING))
    for m in TXN_C.finditer(txt):
        date, funding, units, price, amt, fund = m.groups()
        fund = re.sub(r"\s+", " ", fund).strip()
        rows.append((isoA(date), "Redemption for fee", fund, -num(units), num(price), num(amt), funding))
    return rows

def main():
    files = sorted(glob.glob(os.path.join(DATA, "endowus_*.pdf")))
    allrows, snaps = [], {}
    for path in files:
        txt = raw_text(path)
        allrows += parse_txns(txt)
        h = holdings(path)
        if h:
            mo_m = re.search(r"(\d{6})", path); assert mo_m, path; mo = mo_m.group(1); snaps[f"{mo[:4]}-{mo[4:]}"] = h
    # dedup identical (date, type, fund, qty, amount, funding) across statements
    seen, rows = set(), []
    for r in allrows:
        k = (r[0], r[1], r[2], round(r[3], 5), round(r[5], 2), r[6])
        if k not in seen:
            seen.add(k); rows.append(r)
    rows.sort()

    # switch-IN detection: an Amundi Investment whose amount matches a same-period (same month)
    # redemption of a DIFFERENT fund => it was funded by a switch, not new capital.
    redemptions = {}            # month -> set of redemption amounts of non-target funds (material)
    for date, typ, fund, _q, _price, amt, _src in rows:
        if typ in ("Redemption",) and FUND not in fund and amt > 1000:
            redemptions.setdefault(date[:7], set()).add(round(amt, 2))

    ev = []                     # (date, src, fund, action, qty_signed, price, amount)
    for date, typ, fund, q, price, amt, src in rows:
        if FUND not in fund:
            continue            # only Amundi; other funds (Infinity) come from cpf-stocks
        act = ledger_action(typ, amt, redemptions.get(date[:7], set()))
        ev.append((date, src, fund, act, q, ("" if act == "switch_in" else price),
                   ("" if act == "switch_in" else amt)))

    print(f"Endowus statements: {len(files)}")
    print("\n=== transaction timeline (Amundi) ===")
    for date, src, _fund, act, q, price, amt in ev:
        print(f"  {date}  {src:6} {act:10} {q:>+12.5f}  price={price or '-':>8}  amt={amt or '-':>10}")
    net = sum(q for _, _, _, _, q, _, _ in ev)
    last = max((mo for mo in snaps), default=None)
    stmt_units = next(iter(snaps[last].values())) if last else "?"
    print(f"\nreconstructed units={net:.5f}   latest-stmt units={stmt_units}  (as of {last})")
    invested = sum(amt for _, _, _, act, _, _, amt in ev if act == "buy")
    print(f"external cash booked (buys only): S${invested:,.2f}  (switch-in excluded)")

    out = os.path.join(os.path.dirname(__file__), "endowus_events.csv")
    write_rows(out, ["date", "src", "fund", "action", "qty_signed", "price", "amount"],
               [list(e) for e in ev])
    print(f"\nwrote {out}")

if __name__ == "__main__":
    main()
