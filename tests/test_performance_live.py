"""The fold against the LIVE book — the half of #148's acceptance the fabricated shapes in
tests/test_performance_fold.py cannot reach.

Two claims, deliberately gated differently:

  - **The invariants** — tests/fold_invariants.py: the partition sums, the cost-basis family
    answers together, Net is the sum of its components, … — are true of any book, so they run
    against whatever ledger is loaded here. They are not only here: tests/test_fold_invariants.py
    runs the same suite over a fabricated ledger and over the committed web fixture, which is
    what CI sees, since CI has no ledger and every test in this file skips there.

The figures read off one book are recorded in docs/runbooks/BACKEND-HISTORY.md with
the ledger they were read from, and are not asserted here.

Skips cleanly when no Postgres answers — the normal state of a checkout that has not run
`make db-up`, and the same bargain tests/pgtest.py strikes. Run: `pytest -m pg -rs`, which names
every skip and why.

    PYTHONPATH=. .venv/bin/python -m pytest tests/test_performance_live.py -q -rs
"""
import unittest

import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from portfolio.db import session_scope
from portfolio.options import realized_by_ticker
from portfolio.performance import compute
from tests.fold_invariants import FoldInvariants


def _rows_or_skip():
    """The loaded ledger, or a skip. Three ways there is nothing to measure, and all three are
    the normal state of a machine that is not the one holding the book:

      - no server answers (`OperationalError`) — a checkout that has not run `make db-up`;
      - the server answers but the app database has no schema (`ProgrammingError`,
        `relation "txn" does not exist`) — which is CI, where the Postgres service exists for
        the `*_pg.py` tests and those build their own throwaway schema;
      - the schema is there and empty.

    Caught as `SQLAlchemyError` rather than the two exact classes because the question this
    asks is "is there a book here", and every negative answer to it arrives as a database
    error. A real book that then fails to fold is a genuine failure and propagates."""
    try:
        with session_scope() as s:
            n = s.execute(text("SELECT count(*) FROM txn")).scalar()
    except SQLAlchemyError as e:
        raise unittest.SkipTest(f"no ledger to measure (start one with `make db-up` and "
                                f"`make ingest`): {type(e).__name__}") from None
    if not n:
        raise unittest.SkipTest("database has no txn rows — nothing to measure")
    return compute()


@pytest.mark.pg
class TestLiveBook(FoldInvariants, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = _rows_or_skip()
        cls.traded = set(realized_by_ticker())

    # -- two verdicts on two axes, and Net on the wire (#150) -----------------------------

    def test_the_six_cost_unknown_positions_do_not_share_a_verdict(self):
        """#143 §8 names the six positions its `cost_known` read false on: the refusal, the
        three free names and the two emptied predecessors. If `cost_known` were the verdict
        signal they would all carry one verdict; a husk has a clean costed partition and nothing
        to refuse, and a free lot has no unknown units, so only ASTREA6B refuses."""
        want = {"ASTREA6B": "refuse", "AAPL": "hero", "HMN": "hero", "AMZN": "hero",
                "C31": "hero", "0P00006FYT": "hero"}
        got = {r["ticker"]: r["net_verdict"] for r in self.rows if r["ticker"] in want}
        if set(got) != set(want):
            raise unittest.SkipTest(f"this book lacks {sorted(set(want) - set(got))}")
        self.assertEqual(got, want)
        self.assertGreater(len(set(got.values())), 1)

    # -- the dated carry, `bounded`, and provenance (#151) ---------------------------------

    def test_exactly_one_predecessor_has_more_than_one_successor(self):
        """An INVARIANT, not a reading: the query returns one row, and the fold's split set is
        whatever that row says — never a literal. A second row is the named trigger for bound
        directions that might conflict on one name (#143 Further Notes), so it fails loudly."""
        with session_scope() as s:
            found = [r[0] for r in s.execute(text(
                "SELECT from_ticker FROM corporate_action GROUP BY from_ticker "
                "HAVING count(*) > 1")).all()]
            succ = {r[0] for r in s.execute(text(
                "SELECT to_ticker FROM corporate_action WHERE from_ticker = ANY(:f)"),
                {"f": found}).all()}
        self.assertEqual(len(found), 1, found)
        bounded = {r["ticker"] for r in self.rows if r["provenance"] and r["provenance"]["bound"]}
        self.assertEqual(bounded, succ & {r["ticker"] for r in self.rows})
        self.assertTrue(all(r["provenance"]["from_ticker"] == found[0] for r in self.rows
                            if r["ticker"] in bounded))

    def test_the_three_carried_pages_disclose(self):
        """#143 §12's three pages, the exact 1:1 carry included. A reading of this book's
        corporate actions, so it skips where one is missing rather than failing."""
        want = {"9CI": ("C31", "lower"), "C38U": ("C31", "upper"),
                "0P0001OOJG": ("0P00006FYT", None)}
        got = {r["ticker"]: r for r in self.rows if r["ticker"] in want}
        if set(got) != set(want):
            raise unittest.SkipTest(f"this book lacks {sorted(set(want) - set(got))}")
        for tk, (frm, bound) in want.items():
            p = got[tk]["provenance"]
            self.assertEqual((p["from_ticker"], p["bound"]), (frm, bound), tk)
        self.assertEqual(got["9CI"]["net_verdict"], "bounded")
        self.assertEqual(got["C38U"]["net_verdict"], "bounded")
        self.assertEqual(got["0P0001OOJG"]["net_verdict"], "hero")
        self.assertIsNotNone(got["9CI"]["avg_cost"])            # bounded keeps its tiles


if __name__ == "__main__":
    unittest.main()
