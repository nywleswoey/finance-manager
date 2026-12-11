"""ingestion.prices — the FX currency set, and each Endowus fund's own statement price.

ledger_currencies must cover every currency the ledger has ever booked money in, including
a position that is now fully closed: performance.fold_positions folds every position it has
ever held, not only current_position, so a closed position's currency still needs an FX rate
or the shared overview/positions/performance fold raises on it (portfolio.money.rate_to_sgd
fails loud on a miss). The Endowus tests cover prices_from_text, endowus_fund_navs and
held_fund_price. Their statement lines are fabricated.

Run: PYTHONPATH=. .venv/bin/python -m pytest tests/test_prices_ingest.py -q
"""
import datetime as dt

import pytest

import ingestion.prices as prices
from build.parse_endowus import prices_from_text
from ingestion.prices import held_fund_price, ledger_currencies
from portfolio.models import Account, Dividend, Security, Txn
from tests.sqlitetest import make_session

D = dt.date


def _account(s):
    s.add(Account(id=1, name="CDP", funding_bucket="cash"))
    s.flush()


def test_no_ledger_data_is_no_currencies():
    s = make_session()
    assert ledger_currencies(s) == []


def test_sgd_is_never_included():
    s = make_session()
    _account(s)
    s.add(Security(id=1, canonical_ticker="D05", name="DBS", market="SG", currency="SGD"))
    s.flush()
    s.add(Txn(account_id=1, security_id=1, trade_date=D(2024, 1, 1), action="buy",
              qty_signed=100, currency="SGD", dedup_hash="h1"))
    s.flush()
    assert ledger_currencies(s) == []


def test_a_closed_positions_currency_is_still_covered():
    # the regression this guards: a fully sold-out position (no row in current_position)
    # still needs an FX rate, because the shared performance fold builds a row for it too.
    s = make_session()
    _account(s)
    s.add(Security(id=1, canonical_ticker="JPYSEC", name="Closed JPY Co", market="JP",
                   currency="JPY"))
    s.flush()
    s.add_all([
        Txn(account_id=1, security_id=1, trade_date=D(2019, 1, 1), action="buy",
            qty_signed=100, currency="JPY", dedup_hash="h1"),
        Txn(account_id=1, security_id=1, trade_date=D(2019, 6, 1), action="sell",
            qty_signed=-100, currency="JPY", dedup_hash="h2"),
    ])
    s.flush()
    assert ledger_currencies(s) == ["JPY"]


def test_a_dividend_only_currency_is_covered_even_with_no_matching_security_currency():
    s = make_session()
    _account(s)
    s.add(Security(id=1, canonical_ticker="X", name="X Corp", market="US", currency="USD"))
    s.flush()
    s.add(Dividend(account_id=1, security_id=1, pay_date=D(2024, 1, 1), kind="cash",
                   gross=10, currency="EUR", dedup_hash="d1"))
    s.flush()
    assert ledger_currencies(s) == ["EUR", "USD"]


def test_statement_price_reads_equities_and_equity_fund():
    """Statements through July 2026 say \"Equity Fund\"; from August they say \"Equities\".
    The later wording is the fund's current price, so a miss freezes the old NAV."""
    old = "Amundi Prime USA Fund             Equity Fund      CPF OA              10.50000         S$11.00\n"
    new = ("Amundi Prime USA Fund                                                Equities                 "
           "CPF OA                             10.25000             S$12.00          S$1.0000      S$1,200.00\n")
    assert prices_from_text(old)["0P0001OOJG"] == (11.0, "SGD")
    assert prices_from_text(new)["0P0001OOJG"] == (12.0, "SGD")
    assert prices_from_text("no fund table") == {}


def test_each_fund_keeps_its_own_statement_price():
    """One Amundi NAV applied to every fund prices a S$3 fund at S$236.
    The cash ETF is USD; folding it as SGD would drop the exchange rate."""
    txt = (
        "  Amundi Prime USA Fund                                               Equities                 "
        "CPF OA                             12.50000                      S$20.00\n"
        "  Fidelity Global Technology Fund                                     Equities                 "
        "SRS                                  8.00000                      S$4.50\n"
        "  Xtrackers NASDAQ 100 UCITS ETF                                      Equities                 "
        "USD Cash                         12.50000                      US$9.50\n"
    )
    assert prices_from_text(txt) == {
        "0P0001OOJG": (20.0, "SGD"),
        "LU1823568750": (4.5, "SGD"),
        "XNAS": (9.5, "USD"),
    }


def test_each_held_fund_is_looked_up_by_its_own_ticker():
    """The price run used to apply one NAV to every fund. The lookup must refuse a held
    fund the statement did not price, and must not substitute another fund's price."""
    navs = {"0P0001OOJG": (20.0, "SGD"), "XNAS": (9.5, "USD")}
    assert held_fund_price(navs, "XNAS") == (9.5, "USD")
    assert held_fund_price(None, "XNAS") is None
    with pytest.raises(RuntimeError, match="XNAS"):
        held_fund_price({"0P0001OOJG": (20.0, "SGD")}, "XNAS")


def test_a_statement_without_a_nav_fails_the_price_read(tmp_path, monkeypatch):
    """A present statement that yields no NAV used to return None and leave the last
    price in place, so the fund looked priced. That miss has to fail the price run."""
    pdf = tmp_path / "endowus_202610.pdf"
    pdf.write_bytes(b"not a pdf")
    monkeypatch.setattr(prices.glob, "glob", lambda _pattern: [str(pdf)])
    monkeypatch.setattr(prices, "raw_text", lambda _path: "no fund table")
    with pytest.raises(RuntimeError):
        prices.endowus_fund_navs()
