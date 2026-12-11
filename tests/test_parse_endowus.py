"""build/parse_endowus.py — transaction-line parsing for both statement layouts.

Gates `parse_txns` (later "DD Mon YYYY" layout A with a Buy/Sell column and funding
source; the two-line fee and November buy layouts; earlier "DD/MM/YYYY" layout B where the
type alone sets the sign and the funding is EARLY_FUNDING) and `read_statements`, which
`main()` also calls. Inline lines are fabricated. One test reads the statement files on
disk when this machine has them, and skips in CI.

Run: PYTHONPATH=. .venv/bin/python -m pytest tests/test_parse_endowus.py -q
"""
import glob
import os

import pytest

import build.parse_endowus as pe


def test_iso_helpers_read_each_layouts_date():
    assert pe.isoA("09 Apr 2025") == "2025-04-09"
    assert pe.isoB("27/04/2023") == "2023-04-27"      # day first, not month first
    with pytest.raises(ValueError):
        pe.isoB("2023-04-27")


def test_layout_a_buy_is_positive_units_with_price_and_amount():
    txt = "12 Mar 2024  Investment  Buy  Test Growth   Fund  CPF OA  1,001.2345  S$1.23  S$1,231.52\n"
    assert pe.parse_txns(txt) == [
        ("2024-03-12", "Investment", "Test Growth Fund", 1001.2345, 1.23, 1231.52, "CPF OA", "SGD")]


def test_layout_a_sell_is_negative_units_whatever_the_type():
    txt = ("15 Jul 2025  Endowus Fee  Sell Test Growth Fund  CPF OA    0.30560  S$198.66     S$60.71\n"
           "16 Jul 2025  Rebalancing  Sell Test Growth Fund  SRS    2.00000  S$10.00     S$20.00\n")
    rows = pe.parse_txns(txt)
    assert [(r[1], r[3]) for r in rows] == [("Endowus Fee", -0.3056), ("Rebalancing", -2.0)]
    # amount stays unsigned — only units carry the direction
    assert [r[5] for r in rows] == [60.71, 20.0]
    assert [r[6] for r in rows] == ["CPF OA", "SRS"]


def test_layout_a_needs_a_known_funding_source():
    txt = "12 Mar 2024  Investment  Buy  Test Fund  Wallet  1.0000  S$1.00  S$1.00\n"
    assert pe.parse_txns(txt) == []


def test_layout_b_investment_positive_redemption_and_fee_negative():
    # layout B prints the amount twice; the first one is taken
    txt = ("27/04/2023 Investment  Test Growth  393.2710  S$131.85  S$51,852.90 S$51,852.90\n"
           "26/07/2023 Redemption   Test Growth   0.2850  S$145.62      S$41.47    S$41.47\n"
           "26/07/2023 Endowus Fee   Test Growth   0.1000  S$145.62      S$14.56    S$14.56\n"
           "28/07/2023 Subscription   Test Growth   1.0000  S$145.00      S$145.00    S$145.00\n")
    assert pe.parse_txns(txt) == [
        ("2023-04-27", "Investment", "Test Growth", 393.271, 131.85, 51852.9, pe.EARLY_FUNDING, "SGD"),
        ("2023-07-26", "Redemption", "Test Growth", -0.285, 145.62, 41.47, pe.EARLY_FUNDING, "SGD"),
        ("2023-07-26", "Endowus Fee", "Test Growth", -0.1, 145.62, 14.56, pe.EARLY_FUNDING, "SGD"),
        ("2023-07-28", "Subscription", "Test Growth", 1.0, 145.0, 145.0, pe.EARLY_FUNDING, "SGD"),
    ]


def test_a_mixed_statement_lists_layout_a_rows_before_layout_b_rows():
    txt = ("27/04/2023 Investment  Old Fund  1.0000  S$1.00  S$1.00 S$1.00\n"
           "12 Mar 2024  Investment  Buy  New Fund  Cash  2.0000  S$1.00  S$2.00\n")
    assert [r[2] for r in pe.parse_txns(txt)] == ["New Fund", "Old Fund"]


def test_non_transaction_lines_are_ignored():
    txt = ("Transactions\nDate  Type  Fund  Units  Price  Amount\n"
           "Test Growth Fund  Equity  CPF OA  12.34500  S$1,000.00\n")
    assert pe.parse_txns(txt) == []


def test_fee_type_sell_is_read_as_a_negative_unit_row():
    """The July 2026 statement names the advisory redemption "Fee", not "Endowus Fee".
    Missing it leaves the ledger long the redeemed units."""
    txt = "14 Jul 2026         Fee                Sell Test Growth Fund   CPF OA           0.25000   S$10.00             S$2.50\n"
    assert pe.parse_txns(txt) == [
        ("2026-07-14", "Fee", "Test Growth Fund", -0.25, 10.0, 2.5, "CPF OA", "SGD")]
    assert pe.ledger_action("Fee", 2.5, set()) == "fee"


def test_redemption_for_fee_is_read_from_the_two_line_layout():
    """From August 2026 the fee redemption is two lines: the units on the first, the
    fund on the Sell line below. A cash withdrawal of the same amount is not a unit row."""
    txt = (
        "21 Oct 2026          Redemption for fee \u2013 Retirement                              CPF OA           0.10000     S$10.00              S$1.00\n"
        "20 Oct 2026          01 Jul 2026 to 30 Sep 2026                                                              20 Oct 2026\n"
        "                     Sell Test Growth Fund (LU0000000000)\n"
        "22 Oct 2026          Withdrawal for Endowus Fee \u2013 Retirement                      CPF OA                 -             -             S$1.00\n"
    )
    assert pe.parse_txns(txt) == [
        ("2026-10-21", "Redemption for fee", "Test Growth Fund", -0.1, 10.0, 1.0, "CPF OA", "SGD")]
    assert pe.ledger_action("Redemption for fee", 1.0, set()) == "fee"


def test_fee_redemption_reads_an_etf_sell_line_and_not_the_next_fund():
    """A Sell line that does not end in Fund is still that fee's fund. Matching the next
    Fund line would book the ETF's units onto the other fund and drop its fee."""
    txt = (
        "27 Nov 2026          Redemption for fee \u2013 Example                                      USD Cash           0.25000     US$8.00              US$2.00\n"
        "                     Sell Example NASDAQ ETF (XNAS LN)\n"
        "28 Nov 2026          Redemption for fee \u2013 Example                                      CPF OA             0.10000     S$10.00              S$1.00\n"
        "                     Sell Test Growth Fund (LU0000000000)\n"
    )
    assert pe.parse_txns(txt) == [
        ("2026-11-27", "Redemption for fee", "Example NASDAQ ETF", -0.25, 8.0, 2.0, "USD Cash", "USD"),
        ("2026-11-28", "Redemption for fee", "Test Growth Fund", -0.1, 10.0, 1.0, "CPF OA", "SGD"),
    ]


def test_holdings_read_equities_as_well_as_equity_fund():
    """The unit snapshot said \"Equity Fund\" through July 2026 and \"Equities\" after.
    The later wording is the one the reconstructed-units check has to compare against."""
    old = "Test Growth Fund             Equity Fund      CPF OA              10.50000         S$11.00\n"
    new = "Test Growth Fund                                                Equities                 CPF OA                             10.25000             S$12.00\n"
    assert pe.holdings_from_text(old) == {("Test Growth Fund", "CPF OA"): 10.5}
    assert pe.holdings_from_text(new) == {("Test Growth Fund", "CPF OA"): 10.25}


def test_november_layout_reads_each_funding_source_and_its_currency():
    """From November 2026 the buy is two lines, and a cash goal is priced in US$.
    Missing either line leaves that portfolio out of the ledger."""
    txt = (
        "25 Nov 2026          Investment \u2013 SRS                                             SRS               4.25000      S$10.00            S$1,200.00\n"
        "24 Nov 2026          Buy Amundi Prime USA Fund (LU2420246055)                                                   24 Nov 2026\n"
        "27 Nov 2026          Investment \u2013 Example ETF                                      USD Cash         12.50000     US$8.00         US$1,500.00\n"
        "26 Nov 2026          Buy Example NASDAQ ETF (XNAS LN)                                        26 Nov 2026\n"
    )
    assert pe.parse_txns(txt) == [
        ("2026-11-25", "Investment", "Amundi Prime USA Fund", 4.25, 10.0, 1200.0, "SRS", "SGD"),
        ("2026-11-27", "Investment", "Example NASDAQ ETF", 12.5, 8.0, 1500.0, "USD Cash", "USD"),
    ]


def test_holdings_read_a_usd_cash_etf_that_is_not_named_fund():
    """The cash portfolio's row is an ETF priced in US$, funded by USD Cash.
    A reader that only accepts a name ending in Fund, or an S$ price, drops it."""
    txt = ("  Example NASDAQ ETF                                      Equities                 "
           "USD Cash                         12.50000                      US$9.50\n")
    assert pe.holdings_from_text(txt) == {("Example NASDAQ ETF", "USD Cash"): 12.5}


def test_every_statement_holding_matches_its_transactions():
    """Every booked fund on every statement this machine has: signed units through
    that month equal the statement's unit count. CI has no statements, so it skips.
    It calls read_statements, the same path main writes."""
    files = sorted(glob.glob(os.path.join(pe.DATA, "endowus_*.pdf")))
    if not files:
        pytest.skip("no endowus statements on this machine")
    events, snaps = pe.read_statements(files)
    assert pe.reconcile(events, snaps) == []


def test_booked_events_keeps_each_fund_and_stops_on_an_unnamed_one():
    """FUND_ID order, the USD ETF, a currency mismatch and the switch-in are the booking
    rules. An unnamed fund stops. The LionGlobal predecessor does not: it stays in cpf-stocks."""
    rows = [
        ("2023-04-24", "Redemption", "LionGlobal Infinity U.S", -10.0, 2.0, 2000.0, "CPF OA", "SGD"),
        ("2023-04-24", "Redemption", "S&P 500 LionGlobal", -1.0, 2.0, 2.0, "CPF OA", "SGD"),
        ("2023-04-24", "Investment", "Amundi Prime USA Fund", 8.0, 10.0, 2000.0, "CPF OA", "SGD"),
        ("2026-11-25", "Investment", "Amundi Index MSCI World Fund", 2.0, 10.0, 20.0, "SRS", "SGD"),
        ("2026-11-27", "Investment", "Xtrackers NASDAQ 100 UCITS ETF", 3.0, 8.0, 24.0, "USD Cash", "USD"),
    ]
    ev = pe.booked_events(rows)
    by_fund = {row[2]: row for row in ev}
    assert "LionGlobal Infinity U.S" not in by_fund
    assert "S&P 500 LionGlobal" not in by_fund
    assert by_fund["Amundi Index MSCI World Fund"][7] == "LU2420245917"
    assert by_fund["Xtrackers NASDAQ 100 UCITS ETF"][7:] == ("XNAS", "LN", "USD")
    switch = by_fund["Amundi Prime USA Fund"]
    assert switch[3] == "switch_in"
    assert switch[5] == "" and switch[6] == ""
    with pytest.raises(SystemExit, match="Example Bond Fund"):
        pe.booked_events([
            ("2026-11-01", "Investment", "Example Bond Fund", 1.0, 1.0, 1.0, "SRS", "SGD")])
    with pytest.raises(SystemExit, match="booked as USD"):
        pe.booked_events([
            ("2026-11-27", "Investment", "Xtrackers NASDAQ 100 UCITS ETF",
             1.0, 8.0, 8.0, "USD Cash", "SGD")])


def test_reconstructed_units_fail_when_a_fee_row_is_missing():
    """The parts have to add up to the statement. A fee the reader skipped is a
    different book, not a rounding difference."""
    events = [
        ("2026-10-01", "CPF OA", "Amundi Prime USA Fund", "buy", 10.0, 1.0, 10.0, "0P0001OOJG", "SG", "SGD"),
        ("2026-10-21", "CPF OA", "Amundi Prime USA Fund", "fee", -0.3, 1.0, 0.3, "0P0001OOJG", "SG", "SGD"),
    ]
    snaps = {"2026-10": {("Amundi Prime USA Fund", "CPF OA"): 9.7}}
    assert pe.reconcile(events, snaps) == []
    assert pe.reconcile(events[:1], snaps) == [
        ("2026-10", "Amundi Prime USA Fund", "CPF OA", 10.0, 9.7)]
