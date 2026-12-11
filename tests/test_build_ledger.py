"""build/build_ledger.py row rules, on synthetic rows.

data/ is gitignored, so CI cannot run the builder end to end. These pin the rules that
change positions: the FSM nil-paid skip, the S51 consolidation sign, and the two custody-move
repairs (synthesize_transfer_ins, reconcile_transfer_amounts).

The script runs as `python build/build_ledger.py` and imports its siblings by bare name.
Load it the same way; importing it runs nothing.

Run: PYTHONPATH=. .venv/bin/python -m pytest tests/test_build_ledger.py -q
"""
import csv

import pytest

import build.build_ledger as BL

FSM_COLS = ["Transaction Date", "Transaction Type", "Product Name", "Payment Method",
            "Quantity", "Product Currency", "Transaction Price", "Product Amount",
            "Investment Amount", "Redemption Amount", "Total Fee", "Contract No"]


@pytest.fixture(autouse=True)
def empty_ledger():
    BL.LEDGER.clear()
    yield
    BL.LEDGER.clear()


def _fsm(tmp_path, monkeypatch, rows):
    (tmp_path / "fsm").mkdir()
    with open(tmp_path / "fsm" / "ifast_historical.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, FSM_COLS)
        w.writeheader()
        for r in rows:
            w.writerow({"Transaction Date": "01 Jun 2023", "Payment Method": "Cash",
                        "Product Currency": "SGD", "Transaction Price": "1",
                        "Product Amount": "100", "Investment Amount": "100",
                        "Total Fee": "0", **r})
    monkeypatch.setattr(BL, "DATA", str(tmp_path))
    BL.load_fsm()
    return [(r["ticker"], r["action"], r["qty_signed"]) for r in BL.LEDGER]


def test_fsm_nil_paid_rights_placeholders_are_skipped(tmp_path, monkeypatch):
    """"NRO (...)" / "R (...)" rows convert away; the share delivery is the Corp Action."""
    rows = _fsm(tmp_path, monkeypatch, [
        {"Transaction Type": "Corp Action", "Product Name": "IREIT NRO (8U7)", "Quantity": "500"},
        {"Transaction Type": "Corp Action", "Product Name": "IREIT R (8U7R)", "Quantity": "500"},
        {"Transaction Type": "Corp Action", "Product Name": "IREIT Global (UD1U)",
         "Quantity": "500"},
    ])
    assert rows == [("UD1U", "corp action", 500.0)]


def test_seatrium_s51_corp_action_retires_the_old_counter(tmp_path, monkeypatch):
    """The Seatrium consolidation books the OLD S51 shares out and the NEW 5E2 shares in.
    S51 rights under the SembCorp Marine name stay a delivery (+)."""
    rows = _fsm(tmp_path, monkeypatch, [
        {"Transaction Type": "Corp Action", "Product Name": "SembCorp Marine (S51)",
         "Quantity": "2000"},
        {"Transaction Type": "Corp Action", "Product Name": "Seatrium Ltd (S51)",
         "Quantity": "4000"},
        {"Transaction Type": "Corp Action", "Product Name": "Seatrium Ltd (5E2)",
         "Quantity": "200"},
    ])
    assert rows == [("S51", "corp action", 2000.0), ("S51", "corp action", -4000.0),
                    ("5E2", "corp action", 200.0)]


def test_a_receiver_short_by_a_matching_transfer_out_gets_the_missing_leg():
    BL.add(date="2020-01-01", account="CDP", market="SG", ticker="D05",
           action="buy", qty_signed=100.0, source="cdp")
    BL.add(date="2021-03-01", account="CDP", market="SG", ticker="D05",
           action="transfer_out", qty_signed=-100.0, source="cdp")
    BL.add(date="2021-04-01", account="FSM", market="SG", ticker="D05",
           action="sell", qty_signed=-100.0, source="fsm")
    BL.synthesize_transfer_ins()
    synth = [r for r in BL.LEDGER if r["source"] == "synthesized (custody move)"]
    assert len(synth) == 1
    s = synth[0]
    assert (s["account"], s["ticker"], s["action"], s["qty_signed"], s["date"]) == \
        ("FSM", "D05", "transfer_in", 100.0, "2021-03-01")


def test_no_leg_is_synthesized_without_a_same_quantity_transfer_out():
    BL.add(date="2020-01-01", account="CDP", market="SG", ticker="D05",
           action="buy", qty_signed=60.0, source="cdp")
    BL.add(date="2021-03-01", account="CDP", market="SG", ticker="D05",
           action="transfer_out", qty_signed=-60.0, source="cdp")
    BL.add(date="2021-04-01", account="FSM", market="SG", ticker="D05",
           action="sell", qty_signed=-100.0, source="fsm")
    BL.add(date="2021-04-01", account="SRS(via-iFast-dup)", market="SG", ticker="D05",
           action="sell", qty_signed=-60.0, source="fsm")     # not a real account
    BL.synthesize_transfer_ins()
    assert not [r for r in BL.LEDGER if r["source"] == "synthesized (custody move)"]


def test_a_transfer_in_carries_the_sending_legs_cost():
    """The receiver stamps market value on the move date; cost basis travels with the shares."""
    BL.add(date="2021-03-01", account="CDP", market="SG", ticker="D05",
           action="transfer_out", qty_signed=-100.0, amount=-2000.0, price="20", source="cdp")
    BL.add(date="2021-03-02", account="FSM", market="SG", ticker="D05",
           action="transfer in", qty_signed=100.0, amount=2600.0, price="26", source="fsm")
    BL.reconcile_transfer_amounts()
    tin = BL.LEDGER[1]
    assert (tin["amount"], tin["price"]) == (-2000.0, "20")


def test_fx_cash_transfers_keep_their_own_amounts():
    """No ticker means a currency conversion, whose two legs genuinely differ."""
    BL.add(date="2021-03-01", account="Tiger Prime", ticker="", asset_type="cash",
           action="transfer_out", qty_signed=0, amount=-1000.0, source="tiger")
    BL.add(date="2021-03-01", account="Tiger Prime", ticker="", asset_type="cash",
           action="transfer_in", qty_signed=0, amount=740.0, source="tiger")
    BL.reconcile_transfer_amounts()
    assert BL.LEDGER[1]["amount"] == 740.0


def test_fsm_reads_a_dated_export_alongside_the_historical_file(tmp_path, monkeypatch):
    """iFast's dated catch-up export (`ifast_<from>_<to>.csv`) sits beside
    ifast_historical.csv and must be read too, not silently skipped."""
    (tmp_path / "fsm").mkdir()
    with open(tmp_path / "fsm" / "ifast_historical.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, FSM_COLS)
        w.writeheader()
        w.writerow({"Transaction Date": "01 Jun 2023", "Transaction Type": "Corp Action",
                    "Product Name": "IREIT Global (UD1U)", "Payment Method": "Cash",
                    "Quantity": "500", "Product Currency": "SGD", "Transaction Price": "1",
                    "Product Amount": "100", "Investment Amount": "100", "Total Fee": "0",
                    "Contract No": "TTN1"})
    with open(tmp_path / "fsm" / "ifast_20260420_20260709.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, FSM_COLS)
        w.writeheader()
        w.writerow({"Transaction Date": "09 Jul 2026", "Transaction Type": "Corp Action",
                    "Product Name": "DBS Group Holdings Ltd (D05)", "Payment Method": "Cash",
                    "Quantity": "10", "Product Currency": "SGD", "Transaction Price": "1",
                    "Product Amount": "100", "Investment Amount": "100", "Total Fee": "0",
                    "Contract No": "TTN2"})
    monkeypatch.setattr(BL, "DATA", str(tmp_path))
    BL.load_fsm()
    assert [(r["ticker"], r["action"], r["qty_signed"]) for r in BL.LEDGER] == \
        [("D05", "corp action", 10.0), ("UD1U", "corp action", 500.0)]


def test_fsm_does_not_double_count_a_row_both_files_share(tmp_path, monkeypatch):
    """Dated export ranges overlap the historical file -> the shared row (same Contract
    No) must land once, not twice."""
    shared = {"Transaction Date": "08 Jun 2026", "Transaction Type": "Corp Action",
              "Product Name": "DBS Group Holdings Ltd (D05)", "Payment Method": "Cash",
              "Quantity": "10", "Product Currency": "SGD", "Transaction Price": "1",
              "Product Amount": "100", "Investment Amount": "100", "Total Fee": "0",
              "Contract No": "TTN-SHARED"}
    (tmp_path / "fsm").mkdir()
    with open(tmp_path / "fsm" / "ifast_historical.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, FSM_COLS)
        w.writeheader()
        w.writerow(shared)
    with open(tmp_path / "fsm" / "ifast_20260420_20260709.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, FSM_COLS)
        w.writeheader()
        w.writerow(shared)
    monkeypatch.setattr(BL, "DATA", str(tmp_path))
    BL.load_fsm()
    assert [(r["ticker"], r["action"], r["qty_signed"]) for r in BL.LEDGER] == \
        [("D05", "corp action", 10.0)]


def test_endowus_funding_maps_to_its_account_and_an_unknown_one_stops_the_build():
    assert BL.endowus_account("CPF OA") == "CPF"
    assert BL.endowus_account("SRS") == "SRS"
    assert BL.endowus_account("USD Cash") == "Endowus"
    with pytest.raises(SystemExit, match="Cash"):
        BL.endowus_account("Cash")


def test_endowus_srs_and_cash_rows_are_not_booked_as_the_cpf_fund():
    """The captain's SRS and cash Endowus holdings are different funds from the CPF
    Amundi fund. Booking every row as that one ticker hides them and prices them wrong."""
    BL.add_endowus({"date": "2026-11-25", "src": "SRS", "fund": "Fidelity Global Technology Fund",
                    "action": "buy", "qty_signed": "1657.92", "price": "3.619", "amount": "6000",
                    "ticker": "LU1823568750", "market": "SG", "currency": "SGD"})
    BL.add_endowus({"date": "2026-11-27", "src": "USD Cash", "fund": "Xtrackers NASDAQ 100 UCITS ETF",
                    "action": "buy", "qty_signed": "164.311535", "price": "60.86", "amount": "10000",
                    "ticker": "XNAS", "market": "LN", "currency": "USD"})
    assert [(r["account"], r["ticker"], r["currency"], r["qty_signed"]) for r in BL.LEDGER] == [
        ("SRS", "LU1823568750", "SGD", 1657.92),
        ("Endowus", "XNAS", "USD", 164.311535),
    ]


SIMPLE_COLS = ["Market", "Date", "Stock Name", "Code", "Qty", "Action",
               "Unit Price", "Amount", "Currency"]


def _simple_csv(folder, name, rows):
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / name, "w", newline="") as fh:
        w = csv.DictWriter(fh, SIMPLE_COLS)
        w.writeheader()
        for r in rows:
            w.writerow({"Market": "SG", "Date": "1-Jan-20", "Stock Name": "DBS",
                        "Code": "D05", "Qty": "100", "Action": "open market",
                        "Unit Price": "20", "Amount": "-2000", "Currency": "SGD", **r})


def test_the_cdp_cost_csv_still_feeds_the_ledger(tmp_path, monkeypatch):
    """FSM's D05 and O5RU cost is copied off the CDP cost CSV at build time. Dropping
    that read would rebuild those transfer-ins at market value."""
    _simple_csv(tmp_path / "cdp-stocks", "transactions.csv", [
        {"Code": "D05", "Qty": "-1000", "Action": "transfer out", "Amount": "-73289"},
    ])
    _simple_csv(tmp_path / "cpf-stocks", "transactions.csv", [
        {"Code": "C52", "Qty": "200", "Action": "open market"},
    ])
    monkeypatch.setattr(BL, "DATA", str(tmp_path))
    BL.load_simple()
    got = {(r["account"], r["ticker"], r["qty_signed"], r["source"]) for r in BL.LEDGER}
    assert ("CDP-csv(superseded)", "D05", -1000.0, "cdp-stocks/transactions.csv") in got
    assert ("CPF", "C52", 200.0, "cpf-stocks/transactions.csv") in got


def test_vickers_and_the_tiger_archive_are_not_read(tmp_path, monkeypatch):
    """Those two files are already dropped at load. Reading them only to throw the rows
    away still fed display names into the daily seed."""
    _simple_csv(tmp_path / "vickers-stocks", "transactions.csv", [
        {"Market": "HK", "Code": "101", "Stock Name": "Hang Lung Properties HKD"},
    ])
    _simple_csv(tmp_path / ".archive" / "tiger-stocks", "transactions.csv", [
        {"Market": "US", "Code": "PLTR", "Stock Name": "Palantir"},
    ])
    _simple_csv(tmp_path / "srs-stocks", "transactions.csv", [
        {"Code": "D05"},
    ])
    monkeypatch.setattr(BL, "DATA", str(tmp_path))
    BL.load_simple()
    accounts = {r["account"] for r in BL.LEDGER}
    sources = {r["source"] for r in BL.LEDGER}
    assert "SRS" in accounts
    assert "vickers-stocks/transactions.csv" not in sources
    assert ".archive/tiger-stocks/transactions.csv" not in sources
    assert not any("Vickers" in a or "Tiger-archive" in a for a in accounts)
