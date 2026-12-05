"""A throwaway Postgres for the tests whose SQL is Postgres-only — or a skip.

Most of this suite runs on in-memory SQLite, which is portable, fast and needs nothing
installed. Some SQL is not portable: `portfolio.spending.summary()` and `trends()` bucket by
month with `to_char`, which SQLite has never had, so those two functions had no test that ran
their `SELECT` at all (issue #53). This module is what a `*_pg.py` test imports to get a real
Postgres session, and what lets it skip cleanly on a machine that has none.

    class TestFoo(pgtest.Case):
        TABLES = ("cash_txn",)              # emptied before each test; skips when no pg

NEVER the app database, and not by convention: the database is `<app db>_test_<unix time>_<pid>`
(`portfolio` -> `portfolio_test_1733400000_4242`), derived from `settings.database_url` with no
env var to point it anywhere else. Each pytest session creates its own and drops it at the end
(`drop_session_database`, called from conftest's `pytest_sessionfinish`), so two checkouts can run
these tests at once without truncating each other's rows. `reset()` truncates, so the one thing
worth making impossible is aiming that at the real ledger: every DROP goes through
`_drop_database`, which refuses any name that does not match the pattern above.

A killed session leaves its database behind; the next session's `_sweep_stale` drops matching
databases whose embedded timestamp is over a day old. The timestamp says only when a session
started, not whether it is alive: a run over a day old is spared because the sweep drops without
FORCE and Postgres refuses to drop a database that still has connections.

Schema comes from `Base.metadata`, not from alembic: the tests assert on query behaviour
(`to_char` output, GROUP BY cardinality, numeric arithmetic), which the model definitions
carry, and running migrations per test-session would tie the suite to migration history it
does not exercise. That is only sound while the two agree, which CI's `alembic check` step
enforces (.github/workflows/ci.yml).

`make db-up` is the Postgres these tests expect. Without it they skip, and the default run is
unchanged — deselect them explicitly with `-m "not pg"`.
"""
import os
import re
import time
import unittest

from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from portfolio.config import settings
from portfolio.models import Base

_engine = None
_RUN_ID = f"{int(time.time())}_{os.getpid()}"
STALE_AFTER_SECONDS = 24 * 3600


def _app_name():
    return make_url(settings.database_url).database or "portfolio"


def throwaway_url():
    """The app's URL with `_test_<run id>` on the database name — see the module docstring."""
    return make_url(settings.database_url).set(database=f"{_app_name()}_test_{_RUN_ID}")


def _name_pattern():
    return re.compile(rf"^{re.escape(_app_name())}_test_(\d+)_\d+$")


def _admin(url):
    """An autocommit engine on `postgres`, the maintenance database every server has: CREATE and
    DROP DATABASE are forbidden inside a transaction."""
    return create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT", future=True)


def _create_database(url):
    admin = _admin(url)
    try:
        with admin.connect() as c:
            c.execute(text(f'CREATE DATABASE "{url.database}"'))
    finally:
        admin.dispose()


def _drop_database(conn, name, force):
    if not _name_pattern().match(name):
        raise ValueError(f"refusing to drop {name!r}: not a {_app_name()}_test_<run id> database")
    # FORCE (PG 13+) ends our own pooled connections; a sweep omits it so another live
    # session's database is never pulled out from under it.
    conn.execute(text(f'DROP DATABASE IF EXISTS "{name}"' + (" WITH (FORCE)" if force else "")))


def _sweep_stale(url):
    admin = _admin(url)
    try:
        with admin.connect() as c:
            names = c.execute(text("SELECT datname FROM pg_database WHERE datname LIKE :p"),
                              {"p": _app_name().replace("_", r"\_") + r"\_test\_%"}).scalars().all()
            for name in names:
                m = _name_pattern().match(name)
                if m and int(m.group(1)) < time.time() - STALE_AFTER_SECONDS:
                    try:
                        _drop_database(c, name, force=False)
                    except Exception:
                        pass  # still has connections (a live session): leave it
    finally:
        admin.dispose()


def drop_session_database():
    """Drop this session's database, if it created one. Idempotent."""
    global _engine
    if _engine is None:
        return
    url = _engine.url
    _engine.dispose()
    _engine = None
    admin = _admin(url)
    try:
        with admin.connect() as c:
            _drop_database(c, url.database, force=True)
    finally:
        admin.dispose()


def engine_or_skip():
    """An engine on the throwaway database, its schema created — or SkipTest if no server.

    SkipTest rather than an error: no Postgres is the normal state of a checkout that has not
    run `make db-up`, and this suite's whole point is to stay optional. A server that IS
    reachable but rejects the work is a real failure and propagates."""
    global _engine
    if _engine is not None:
        return _engine
    url = throwaway_url()
    if not url.get_backend_name().startswith("postgresql"):
        # DATABASE_URL points somewhere that has no `to_char` and no numeric — the very
        # assumptions these tests exist to check. Skip rather than assert against a dialect
        # that would answer differently.
        raise unittest.SkipTest(f"not a Postgres DATABASE_URL: {url.get_backend_name()}")
    try:
        _sweep_stale(url)
        _create_database(url)
        eng = create_engine(url, future=True)
        with eng.connect() as c:
            c.execute(text("SELECT 1"))
    except OperationalError as e:
        raise unittest.SkipTest(
            f"no Postgres at {url.render_as_string(hide_password=True)} "
            f"(start one with `make db-up`): {e.orig}") from None
    _engine = eng
    Base.metadata.create_all(eng)
    return eng


def session(engine):
    return sessionmaker(bind=engine, future=True)()


def reset(engine, *tables):
    """Empty `tables` between tests. TRUNCATE, not DELETE: it also resets the identity
    sequences, so `ORDER BY id` ties break the same way in every test."""
    names = ", ".join(tables)
    with engine.begin() as c:
        c.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))


class Case(unittest.TestCase):
    """Base for the `*_pg.py` cases: `self.s` on the throwaway database, `TABLES` empty.

    The skip lives in setUp rather than a setUpModule so a module needs no engine global of
    its own; engine_or_skip() memoizes, so it costs one dict lookup per test after the first.
    Subclasses that override setUp/tearDown must call super()."""

    TABLES: tuple[str, ...] = ()

    def setUp(self):
        self.engine = engine_or_skip()
        reset(self.engine, *self.TABLES)
        self.s = session(self.engine)

    def tearDown(self):
        self.s.close()
