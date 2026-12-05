"""Ledger loader guards: a trade the DB cannot place must never vanish quietly.

An FSM Bursa buy (HEIM/3255) once disappeared because the statement introduced a ticker
seed.py had never registered, and load_ledger dropped it with no output at all.
"""
import csv
from collections import Counter

import ingestion.load as L

LEDGER_FIELDS = ["date", "account", "market", "ticker", "asset_type", "action",
                 "qty_signed", "price", "amount", "currency", "fees", "source", "raw"]


def test_tbill_counters_are_skipped_before_the_alias_lookup():
    """CPF T-bills redeem at par on maturity, carry no price source, and are not holdings.
    They must not reach the unresolved-ticker warning and drown a real new ticker."""
    assert "SGXZ18842542" in L.SKIP_TICKERS
    assert "SGXZ17686775" in L.SKIP_TICKERS
    assert "SGXZ87559985" in L.SKIP_TICKERS
    assert "3255" not in L.SKIP_TICKERS
    assert "D05" not in L.SKIP_TICKERS


def test_skip_is_by_exact_code_not_by_sgxz_prefix():
    """Tiger's money-market funds share the SGXZ prefix with CPF T-bills. A prefix rule would
    swallow a real position the day those stop being classified as cash sweeps."""
    for tiger_fund in ("SGXZ40088619.SGD", "SGXZ99103178.USD", "SGXZ75661421.USD"):
        assert tiger_fund not in L.SKIP_TICKERS, tiger_fund
        assert tiger_fund.startswith("SGXZ")     # the trap a prefix rule would fall into


def test_report_dropped_is_silent_when_nothing_dropped(capsys):
    L._report_dropped(Counter())
    assert capsys.readouterr().out == ""


def test_report_dropped_names_the_unseeded_ticker_and_the_fix(capsys):
    L._report_dropped(Counter({("ticker", "3255"): 1}))
    out = capsys.readouterr().out
    assert "3255" in out
    assert "seed" in out                       # tells the reader what to do about it
    assert "dropped 1 row" in out


def test_report_dropped_separates_tickers_from_accounts(capsys):
    L._report_dropped(Counter({("ticker", "9999"): 3, ("account", "Weird Broker"): 1}))
    out = capsys.readouterr().out
    assert "dropped 4 row(s)" in out
    assert "unseeded ticker(s): 9999" in out
    assert "unknown account(s): Weird Broker" in out


def _ledger(root, rows):
    build = root / "build"
    build.mkdir()
    with open(build / "ledger.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, LEDGER_FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({**dict.fromkeys(LEDGER_FIELDS, ""), **r})


def test_superseded_and_dup_rows_never_reach_the_database(tmp_path, monkeypatch):
    """CDP's cost CSV and the SRS/CPF copies inside Tiger and iFast files are tagged
    superseded or dup. Those tags hide the copies; the real accounts still load."""
    _ledger(tmp_path, [
        {"date": "2020-01-01", "account": "FSM", "market": "SG", "ticker": "D05",
         "asset_type": "stock", "action": "buy", "qty_signed": "10", "source": "fsm"},
        {"date": "2020-01-01", "account": "CDP-csv(superseded)", "market": "SG",
         "ticker": "D05", "asset_type": "stock", "action": "transfer out",
         "qty_signed": "-10", "source": "cdp-stocks/transactions.csv"},
        {"date": "2020-01-01", "account": "SRS(via-Tiger-dup)", "market": "SG",
         "ticker": "D05", "asset_type": "stock", "action": "buy", "qty_signed": "5",
         "source": "tiger"},
    ])
    monkeypatch.setattr(L, "ROOT", str(tmp_path))
    seen = {}

    class Batch:
        id = 1

    monkeypatch.setattr(L, "batch", lambda *a, **k: Batch())

    def upsert(session, model, payload, cols):
        seen["payload"] = payload
        return len(payload)

    monkeypatch.setattr(L, "upsert", upsert)

    class Account:
        id = 3

    n = L.load_ledger(None, {"FSM": Account()}, {"D05": 9})
    assert n == 1
    assert [(p["account_id"], p["action"], p["qty_signed"]) for p in seen["payload"]] == \
        [(3, "buy", 10.0)]
