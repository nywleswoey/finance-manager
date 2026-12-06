"""Build a net-worth snapshot from broker/bank statements.

Sources (authoritative for the listed nw_item codes):
  tiger-prime CSV (IBKR-style Activity Statement)
    - Cash Report -> Ending Cash per currency: tiger_usd / tiger_sgd / tiger_hkd
    - Holdings/Fund TOTAL -> Phillip MMF value + ccy: tiger_vault
  dbs-consolidated-statements PDF (DBS Consolidated Statement)
    - Account Summary -> DBS Multiplier SGD balance: dbs_multiplier
    - SRS Account cash balance: srs   (cash only, excludes SRS-invested funds)

All other catalogue items (posb, ibkr_sgd, cpf_*, hdb, home_loan*) are carried
forward unchanged from the most recent existing snapshot.

Provenance: every written value carries its `nw_value.source` — `statement`, `carried` or
`default_zero`. This script is the only writer that names one, because it is the only writer
that *knows*: it decided between the three itself. The snapshot form and the API write NULL,
because a user leaving an unchanged field alone has confirmed the figure, not carried it.

FX: create_snapshot freezes rate_to_sgd via networth.rate_for(date), which needs an
fx_rate row dated <= the snapshot date. If none exists for a needed currency, `ensure_fx`
writes one AT the snapshot date carrying the nearest LATER rate. fx_rate has no provenance
column, so that row is indistinguishable from a real observation afterwards; the dry-run's
"fx backfill" line is the only record. See `ensure_fx`.

Usage:
  PYTHONPATH=. .venv/bin/python scripts/snapshot_from_statements.py --date YYYY-MM-DD            # dry-run preview
  PYTHONPATH=. .venv/bin/python scripts/snapshot_from_statements.py --date YYYY-MM-DD --commit   # write to DB
  PYTHONPATH=. .venv/bin/python scripts/snapshot_from_statements.py --all-new --commit  # delta ingest

Options:
  --date YYYY-MM-DD    snapshot date (required unless --all-new)
  --dbs YYYYMM         DBS statement month (default: latest available)
  --all-new            ingest the one DBS month that closes after the latest snapshot,
                       dated to its month-end, when that month-end is at most
                       CATCHUP_MAX_LAG_DAYS before today. Two pending months, or one
                       older than that, are refused: the portfolio is valued on the
                       run day and Tiger cash comes from the newest Tiger file, and both
                       would be stamped statement-sourced on the wrong date. The
                       snapshot note records the portfolio valuation date.
                       Ignores --date/--dbs. Older months are not backfilled
                       (tiger/FX/portfolio can't be reconstructed historically).
  --commit             persist the snapshot(s) (otherwise dry-run)
"""
from __future__ import annotations

import argparse
import calendar
import datetime as dt
import glob
import os
import re
import sys
from decimal import Decimal

from sqlalchemy import select, text

from build import tiger_flex
from build._pdf import raw_text
from portfolio import networth
from portfolio.clock import sg_today
from portfolio.db import SessionLocal
from portfolio.models import FxRate, NwItem, NwSnapshot

DBS_DIR = "data/dbs-consolidated-statements"
TIGER_GLOB = "data/tiger-prime/tiger_prime_*.csv"

# Catalogue codes sourced from statements; everything else carries forward. Single source of
# truth in portfolio.networth so the UI's manual/auto flag and this ingest never drift apart.
STATEMENT_CODES = networth.AUTO_CODES


def _num(s: str) -> Decimal:
    return Decimal(s.replace(",", "").strip())


def _overview_fund_end(rows: list[list[str]]) -> Decimal | None:
    """The Account Overview's end-of-period Fund figure (base currency), or None if absent."""
    col = None
    for r in rows:
        if r[:1] != ["Account Overview"]:
            continue
        # not tiger_flex.is_header: this section's header has a blank first column name
        if len(r) > 3 and r[3] == "" and "Fund" in r:
            col = r.index("Fund")
        elif col is not None and len(r) > col and r[3] == "DATA" and r[4] == "End Of The Period":
            return _num(r[col])
    return None


def _base_currency(rows: list[list[str]]) -> str:
    """The statement's base currency, from its Account Information section."""
    col = None
    for r in rows:
        if r[:1] != ["Account Information"]:
            continue
        if tiger_flex.is_header(r) and "Base Currency" in r:
            col = r.index("Base Currency")
        elif col is not None and len(r) > col and r[3] == "DATA":
            return r[col].strip()
    raise ValueError("tiger parse: no Base Currency in Account Information")


def parse_tiger(path: str) -> dict[str, dict]:  # noqa: C901
    """Return {code: {native_value, currency}} from a tiger-prime Activity Statement CSV."""
    out: dict[str, dict] = {}
    ccy_to_code = {"USD": "tiger_usd", "SGD": "tiger_sgd", "HKD": "tiger_hkd"}
    fund_base: dict | None = None       # the "Total(In Base)" row, if the statement has one
    fund_totals: list[dict] = []        # one per fund, in the fund's own currency
    rows = tiger_flex.read(path)
    for r in rows:
        if (r[:1] == ["Cash Report"] and len(r) > 5 and r[4] == "Ending Cash"
                and r[2].startswith("Currency: ") and r[2] != "Currency: Base Currency Summary"):
            ccy = r[2].split("Currency: ", 1)[1].strip()
            if ccy in ccy_to_code:
                out[ccy_to_code[ccy]] = {"native_value": _num(r[5]), "currency": ccy}
        # Holdings/Fund carries one TOTAL row per fund, then a "Total(In Base)" row combining
        # them. Take the base-currency row explicitly. Letting the loop overwrite until the last
        # TOTAL wins gives the right answer only because that row happens to come last — reorder
        # the statement and tiger_vault silently becomes a single fund, losing six figures.
        if r[:2] == ["Holdings", "Fund"] and len(r) > 8 and r[3] == "TOTAL":
            if r[4].strip().startswith("Total(In Base)"):
                fund_base = {"native_value": _num(r[8]), "currency": r[-1].strip()}
            else:
                fund_totals.append({"native_value": _num(r[8]), "currency": r[-1].strip()})
    if fund_base is not None:
        out["tiger_vault"] = fund_base              # combined, already in the statement's base ccy
    elif len(fund_totals) == 1:
        out["tiger_vault"] = fund_totals[0]         # single fund: its own total IS the total
    elif len(fund_totals) > 1:
        # Multiple funds in different currencies and no base-currency total to combine them.
        # Summing would need an FX rate we don't have here; picking one would silently under-count.
        raise ValueError(
            f"tiger parse: {len(fund_totals)} fund totals but no 'Total(In Base)' row in {path} "
            f"— cannot combine {[f['currency'] for f in fund_totals]} without an FX rate")

    else:
        # No Holdings/Fund section at all: Tiger omits it when the vault is empty. Take that as
        # zero only when the Account Overview says so too; a non-zero Fund column with no
        # holdings rows is a statement this parser does not understand, and stays "missing".
        fund_end = _overview_fund_end(rows)
        if fund_end is not None and fund_end == 0:
            out["tiger_vault"] = {"native_value": Decimal(0), "currency": _base_currency(rows)}

    missing = {"tiger_usd", "tiger_sgd", "tiger_hkd", "tiger_vault"} - out.keys()
    if missing:
        raise ValueError(f"tiger parse missing {missing} in {path}")
    return out


# An account row: the product name, its account number (any digits-and-hyphens), then the
# balance. The number is matched, never named — an account number does not belong in the repo.
DBS_MULTIPLIER_RE = re.compile(r"DBS Multiplier Account\s+(\d[\d-]*)\s+SGD\s+([\d,]+\.\d{2})")
DBS_SRS_RE = re.compile(r"SRS Account\s+(\d[\d-]*)\s+([\d,]+\.\d{2})")


def _one_account(rx: re.Pattern, txt: str, what: str, path: str) -> Decimal | None:
    """The balance of the one account `rx` matches, or None when it matches none.

    Raises when the statement holds more than one such account: with no account number to pick
    by, taking the first would silently value whichever the PDF happens to list first."""
    found = rx.findall(txt)
    if len({acct for acct, _ in found}) > 1:
        raise ValueError(f"DBS parse: {len({a for a, _ in found})} {what} accounts in {path}; "
                         "cannot tell which one the catalogue item is")
    return _num(found[0][1]) if found else None


def parse_dbs(path: str) -> tuple[dict[str, dict], str]:
    """Return ({code: {native_value, currency}}, as_at_str) from a DBS consolidated PDF."""
    txt = raw_text(path)
    mult = _one_account(DBS_MULTIPLIER_RE, txt, "DBS Multiplier", path)
    srs = _one_account(DBS_SRS_RE, txt, "SRS", path)
    m_date = re.search(r"Account Summary as at\s+(\d{1,2} \w+ \d{4})", txt)
    if mult is None or srs is None:
        raise ValueError(f"DBS parse failed (multiplier={mult is not None} "
                         f"srs={srs is not None}) in {path}")
    out = {
        "dbs_multiplier": {"native_value": mult, "currency": "SGD"},
        "srs": {"native_value": srs, "currency": "SGD"},
    }
    return out, (m_date.group(1) if m_date else "?")


def ensure_fx(s, currencies: set[str], on_date: dt.date) -> list[str]:
    """Backfill fx_rate at on_date for currencies lacking a rate <= on_date, using the
    nearest later rate. Returns human-readable notes for what was backfilled.

    The written row is a plain fx_rate row: nothing marks it as carried back, so every later
    reader — `networth.rate_for` included — takes it for a rate observed on `on_date`. It values
    the snapshot at a later day's FX. The returned notes are the only trace, which is why the
    dry-run prints them."""
    notes = []
    for ccy in sorted(currencies):
        if ccy == "SGD":
            continue
        have = s.execute(text("SELECT 1 FROM fx_rate WHERE currency=:c AND date<=:d LIMIT 1"),
                         {"c": ccy, "d": on_date}).first()
        if have:
            continue
        nxt = s.execute(text("SELECT date,rate_to_sgd FROM fx_rate WHERE currency=:c AND date>:d "
                             "ORDER BY date ASC LIMIT 1"), {"c": ccy, "d": on_date}).first()
        if not nxt:
            raise ValueError(f"no fx_rate anywhere for {ccy}; cannot value snapshot")
        s.merge(FxRate(date=on_date, currency=ccy, rate_to_sgd=nxt[1]))
        notes.append(f"fx backfill {ccy} {on_date} = {nxt[1]} (from {nxt[0]})")
    return notes


def plan_values(items: dict, statement_vals: dict, carry: dict) -> list[dict]:
    """One entry per active catalogue item: the figure to write and where it came from.

    `source` is a `nw_value.source` value, not display text (networth.VALUE_SOURCES). The script
    has computed this decision since it was written and used to print it into the dry-run table
    and drop it — so a committed snapshot could not say which of its numbers a bank had actually
    reported and which were last month's carried forward untouched. `statement` outranks `carry`
    for the same item: the statement is the fresher measurement, and recording it as carried
    would understate what is confirmed."""
    out = []
    for code, it in items.items():
        if code in statement_vals:
            source, d = "statement", statement_vals[code]
        elif code in carry:
            source, d = "carried", carry[code]
        else:
            source, d = "default_zero", {"native_value": Decimal(0),
                                         "currency": it.currency_default or "SGD"}
        out.append({"code": code, "native_value": d["native_value"],
                    "currency": d["currency"], "source": source})
    return out


# One new DBS month is the nightly case: the statement usually lands during the
# next month, and the portfolio is valued that run day (beside the newest Tiger
# file) on purpose. Further back than this, the run-day book is a different month.
CATCHUP_MAX_LAG_DAYS = 40


def month_end(yyyymm: str) -> dt.date:
    y, m = int(yyyymm[:4]), int(yyyymm[4:6])
    return dt.date(y, m, calendar.monthrange(y, m)[1])


def dbs_month(path: str) -> str:
    """'.../dbs_202606.pdf' -> '202606'."""
    m = re.search(r"dbs_(\d{6})", os.path.basename(path))
    assert m, path
    return m.group(1)


def catchup_misdate(pending_yyyymm: list[str], today: dt.date,
                    max_lag_days: int = CATCHUP_MAX_LAG_DAYS) -> str | None:
    """None when --all-new may write these months. Otherwise the refusal text.

    A pending month closes after the latest snapshot. The portfolio is valued on
    `today` and Tiger cash comes from the newest Tiger file, whatever its month.
    Dating more than one of them, or one whose month-end is more than
    `max_lag_days` before `today`, stamps that book onto the month-end and marks
    the rows statement-sourced.
    """
    if not pending_yyyymm:
        return None
    lags = [(ym, month_end(ym), (today - month_end(ym)).days) for ym in pending_yyyymm]
    too_many = len(lags) > 1
    too_old = [row for row in lags if row[2] > max_lag_days]
    if not too_many and not too_old:
        return None
    lines = [
        f"REFUSING --all-new: the portfolio is valued on {today.isoformat()} (run day) "
        "and Tiger cash comes from the newest Tiger file; both would be stamped "
        "source=statement on a DBS month-end they do not describe.",
    ]
    if too_many:
        lines.append(
            f"{len(lags)} DBS months are pending; each would carry that same book:")
    elif too_old:
        lines.append(
            f"The month-end is more than {max_lag_days} days before the run day.")
    for ym, end, lag in lags:
        lines.append(f"  {ym} -> {end.isoformat()} ({lag} days before {today.isoformat()})")
    lines.append(
        "Nothing written. To accept a run-day valuation on one month: "
        "--dbs YYYYMM --date YYYY-MM-DD")
    return "\n".join(lines)


def snapshot_note(tiger_path: str, dbs_path: str, dbs_asat: str, valued_on: dt.date) -> str:
    """Note stored on the snapshot. The row's date is the DBS month-end; the portfolio
    was valued on `valued_on` and Tiger cash is as of the named Tiger file.
    `nw_snapshot.note` is varchar(256)."""
    note = (
        f"statements: tiger {os.path.basename(tiger_path)} + "
        f"dbs {os.path.basename(dbs_path)} (as at {dbs_asat}); "
        f"portfolio valued {valued_on.isoformat()}"
    )
    # Raising here beats a driver error after ensure_fx has already committed.
    if len(note) > 256:
        raise ValueError(f"snapshot note is {len(note)} chars; nw_snapshot.note holds 256")
    return note


def ingest_all_new(pending_paths: list[str], today: dt.date, build) -> int:
    """Write each pending DBS month, or refuse before `build` when that would mis-date.

    `build(path)` returns a process status for one month. `pending_paths` are already
    the forward delta (month-end after the latest snapshot).
    """
    months = [dbs_month(p) for p in pending_paths]
    refusal = catchup_misdate(months, today)
    if refusal:
        print(refusal)
        return 1
    print(f"delta: {len(pending_paths)} new DBS month(s) -> {months}\n")
    rc = 0
    for p in pending_paths:
        print("=" * 64)
        rc |= build(p)
    return rc


def latest_snapshot_date(s) -> dt.date | None:
    """Date of the most recent snapshot, or None if the DB has none.

    This — not the snapshot's note — is what bounds the forward delta. Each ingested DBS month
    yields a snapshot dated to its month-end, so "a snapshot exists at or after month_end(M)"
    is exactly "M is already covered". Matching `dbs_YYYYMM` in the note instead made any
    snapshot created outside this script (the API's manual entry writes no note) read as "no
    snapshot at all", which aborted --all-new and took `make ingest-all` down with it.
    """
    return s.scalar(select(NwSnapshot.date).order_by(NwSnapshot.date.desc()).limit(1))


def build_snapshot(s, snap_date: dt.date, dbs_path: str, tiger_path: str, commit: bool,  # noqa: C901
                   valued_on: dt.date | None = None) -> int:
    """Preview (and optionally commit) one snapshot. Returns 0 ok, 1 skipped/error.

    `valued_on` is the day the portfolio was valued. It is the run day, which is
    not `snap_date` when the row is dated to a DBS month-end.
    """
    if valued_on is None:
        valued_on = sg_today()
    if s.scalar(select(NwSnapshot).where(NwSnapshot.date == snap_date)):
        print(f"SKIP {snap_date}: snapshot already exists for that date (BR1).")
        return 1

    tiger_vals = parse_tiger(tiger_path)
    dbs_vals, dbs_asat = parse_dbs(dbs_path)
    statement_vals = {**tiger_vals, **dbs_vals}

    # carry forward non-statement items from the most recent prior snapshot
    prev = s.scalars(select(NwSnapshot).order_by(NwSnapshot.date.desc()).limit(1)).first()
    carry = {}
    if prev:
        for v in prev.values:
            if v.item.code not in STATEMENT_CODES:
                carry[v.item.code] = {"native_value": v.native_value, "currency": v.currency}

    items = {i.code: i for i in s.scalars(select(NwItem).where(NwItem.active)).all()}
    values = plan_values(items, statement_vals, carry)

    fx_notes = ensure_fx(s, {v["currency"] for v in values}, snap_date)

    note = snapshot_note(tiger_path, dbs_path, dbs_asat, valued_on)
    print(f"tiger source : {tiger_path}")
    print(f"dbs source   : {dbs_path}  (as at {dbs_asat})")
    print(f"snapshot date: {snap_date}")
    print(f"note         : {note}")
    if prev:
        print(f"carry-forward base: snapshot {prev.date}")
    for n in fx_notes:
        print(f"  ! {n}")
    print(f"\n{'code':<18}{'native':>16} {'ccy':<4} {'source'}")
    print("-" * 60)
    for v in sorted(values, key=lambda v: items[v["code"]].sort_order):
        # The column records the provenance; the preview also names *which* snapshot a carry came
        # from — the one thing a dry-run reader wants that the column deliberately omits. `prev`
        # is never None here: `carry` is only populated when there is one.
        src = f"carried <- {prev.date}" if v["source"] == "carried" else v["source"]
        print(f"{v['code']:<18}{float(v['native_value']):>16,.2f} {v['currency']:<4} {src}")

    if not commit:
        print("\nDRY-RUN. Re-run with --commit to write.")
        return 0

    s.commit()  # persist any fx backfill before create_snapshot opens its own work
    # `values` is passed straight through rather than re-projected: the projection that used to
    # sit here existed only to strip a display-only key, and it is exactly the shape that dropped
    # the provenance on the floor for as long as this script has run.
    res = networth.create_snapshot(snap_date, values, note=note, s=s)
    print("\nCOMMITTED. Snapshot metrics:")
    for k in ("net_worth", "total_assets", "total_liabilities", "liquid_assets",
              "net_worth_excl_housing", "net_worth_excl_housing_cpf", "portfolio_value_sgd"):
        print(f"  {k:<28}{res[k]:>16,.2f}")
    return 0


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="snapshot date YYYY-MM-DD (required unless --all-new)")
    ap.add_argument("--dbs", default=None, help="DBS statement YYYYMM (default latest)")
    ap.add_argument("--all-new", action="store_true",
                    help="ingest the one DBS month newer than the latest snapshot, dated to its "
                         f"month-end, if that month-end is within {CATCHUP_MAX_LAG_DAYS} days. "
                         "Refuses a multi-month or older catch-up.")
    ap.add_argument("--commit", action="store_true")
    args = ap.parse_args(argv)
    if not args.all_new and args.date is None:
        ap.error("--date is required unless --all-new")

    tiger_path = sorted(glob.glob(TIGER_GLOB))[-1]
    today = sg_today()
    s = SessionLocal()
    try:
        if args.all_new:
            latest = latest_snapshot_date(s)
            if latest is None:
                print("No snapshot exists yet. Seed one explicitly first "
                      "(--dbs YYYYMM --date ...), then --all-new picks up newer months.")
                return 1
            # forward delta only: months whose month-end falls after the latest snapshot.
            # (Older un-ingested statements are NOT backfilled — tiger/FX/portfolio can't be
            # reconstructed historically, so they'd be garbage.) A gap of more than one
            # month, or one month-end older than CATCHUP_MAX_LAG_DAYS, is refused rather
            # than written: those rows would all carry today's book.
            pending = [p for p in sorted(glob.glob(os.path.join(DBS_DIR, "dbs_*.pdf")))
                       if month_end(dbs_month(p)) > latest]
            if not pending:
                print(f"Nothing new: latest snapshot is {latest}, "
                      "no DBS statement closes after it.")
                return 0
            return ingest_all_new(
                pending, today,
                lambda p: build_snapshot(
                    s, month_end(dbs_month(p)), p, tiger_path, args.commit, valued_on=today))

        dbs_path = (os.path.join(DBS_DIR, f"dbs_{args.dbs}.pdf") if args.dbs
                    else sorted(glob.glob(os.path.join(DBS_DIR, "dbs_*.pdf")))[-1])
        return build_snapshot(
            s, dt.date.fromisoformat(args.date), dbs_path, tiger_path, args.commit,
            valued_on=today)
    finally:
        s.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
