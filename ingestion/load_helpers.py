"""Shared loader primitives, so the loaders can import one another without a cycle.

`ingestion.load` runs `load_options` and `load_cdp_cost`. Those modules need the dedup
hash, the blank-is-None number parser and the upsert helpers. Keeping those here, rather
than on `ingestion.load`, is what lets `load` import them at the top of the file.
`pdate` is `build._dates.pdate`, re-exported so every loader parses dates the same way.
`num` is the None-sentinel sibling of `build._ledgercommon.num`: a blank cell is NULL,
not 0.0, because it feeds a nullable column.
"""
import hashlib

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from build._dates import (
    pdate,  # noqa: F401  (re-exported: every loader parses dates through here)
)
from portfolio.models import Account, ImportBatch, Security, SecurityAlias


def h(*parts):
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()


def occ_hash(occ, key):
    """Occurrence-disambiguated dedup hash. `occ` (a Counter) tracks how many times this exact
    natural `key` tuple has been seen in the current file, so the nth identical row hashes
    distinctly (genuine repeats stay distinct) yet stably on re-ingest."""
    occ[key] += 1
    return h(*key, occ[key])


def num(s):
    """The None-sentinel sibling of build._ledgercommon.num: a blank or unparseable cell is
    NULL, not 0.0, because it feeds nullable DB columns (a missing price is not a free trade).
    Same cell grammar otherwise: thousands separators and `$` stripped, `(1.23)` is -1.23."""
    s = str(s or "").replace(",", "").replace("$", "").strip()
    if s in ("", "-"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    try:
        v = float(s.strip("()"))
    except ValueError:
        return None
    return -v if neg else v


def maps(session):
    acct = {a.name: a for a in session.scalars(select(Account))}
    alias = {al.alias: al.security_id for al in session.scalars(select(SecurityAlias))}
    # also map canonical_ticker directly
    for sec in session.scalars(select(Security)):
        alias.setdefault(sec.canonical_ticker, sec.id)
    return acct, alias


def batch(session, source, name, rows_in):
    fh = h(source, name)
    b = session.scalar(select(ImportBatch).filter_by(file_hash=fh))
    if not b:
        b = ImportBatch(source=source, filename=name, file_hash=fh, rows_in=rows_in)
        session.add(b)
        session.flush()
    return b


def prune_stale(session, model, keep_hashes, **scope):
    """Delete `model` rows in `scope` (e.g. batch_id=… or account_id=…) whose dedup_hash isn't
    in `keep_hashes` — removes entries that vanished from the source on re-ingest. Flushes."""
    for old in session.scalars(select(model).filter_by(**scope)).all():
        if old.dedup_hash not in keep_hashes:
            session.delete(old)
    session.flush()


def count(session, model, where=None):
    """Row count for `model` (optionally filtered by `where`), used by loaders for the
    +N-new / total tallies they print."""
    stmt = select(func.count()).select_from(model)
    if where is not None:
        stmt = stmt.where(where)
    return session.scalar(stmt)


def upsert(session, model, payload, update_cols):
    """Idempotent on dedup_hash; `update_cols` are refreshed so re-ingesting a corrected row
    updates it in place. A field that is part of the dedup key can't change this way: a new
    value is a new hash, hence a new row. Returns count of NEW rows."""
    if not payload:
        return 0
    before = count(session, model)
    stmt = pg_insert(model).values(payload)
    stmt = stmt.on_conflict_do_update(
        index_elements=["dedup_hash"],
        set_={c: getattr(stmt.excluded, c) for c in update_cols})
    session.execute(stmt)
    session.flush()
    return count(session, model) - before
