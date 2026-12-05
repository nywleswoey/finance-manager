"""`pgtest._drop_database` is the one DROP DATABASE in the test scaffolding, and the plan for
parallel-safe tests requires that it refuse any name outside `<app db>_test_<run id>`: a stand-in
connection proves nothing is executed for the app database or the old shared test database."""
import pytest

from tests import pgtest


class _Conn:
    def __init__(self):
        self.executed = []

    def execute(self, stmt):
        self.executed.append(str(stmt))


@pytest.mark.parametrize("name", ["portfolio", "portfolio_test", "portfolio_test_keepme",
                                  "portfolio_test_123", "postgres", 'portfolio_test_1_2"; x'])
def test_refuses_names_outside_the_run_pattern(name):
    conn = _Conn()
    with pytest.raises(ValueError):
        pgtest._drop_database(conn, name, force=True)
    assert conn.executed == []


def test_drops_a_run_database():
    conn = _Conn()
    pgtest._drop_database(conn, "portfolio_test_1733400000_4242", force=False)
    assert conn.executed == ['DROP DATABASE IF EXISTS "portfolio_test_1733400000_4242"']
