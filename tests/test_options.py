"""Option reconciliation from Tiger flex legs -> contracts. Pure-function tests (no DB).

Run: PYTHONPATH=. .venv/bin/python -m pytest tests/test_options.py -q
"""
import datetime as dt
import unittest

from build.parse_options import _SYM, _expiry, _und
from ingestion import load_options as LO
from ingestion.load_helpers import num as money
from ingestion.load_options import _reconcile


def _groups(text):
    """The symbol regex's groups for `text`, which every case here expects to match."""
    m = _SYM.search(text)
    assert m is not None, text
    return m.groups()


class _Acct:
    id = 1


def leg(**kw):
    base = dict(underlying="PLTR", expiry=dt.date(2099, 1, 1), option_type="put", strike=10.0,
                market="US", mult=100, qty=1.0, price=1.0, fees=1.0, realized=0.0,
                trade_date=dt.date(2024, 1, 1), is_open=True)
    base.update(kw)
    return base


class HelperTest(unittest.TestCase):
    def test_money(self):
        self.assertEqual(money("$15.50"), 15.5)
        self.assertEqual(money("($6.80)"), -6.8)      # parens => negative
        self.assertEqual(money(" $0.00   "), 0.0)
        self.assertIsNone(money(""))

    def test_und_hk_suffix(self):
        self.assertEqual(_und("lnk.hk"), "LNK")       # HK counter suffix stripped
        self.assertEqual(_und("AMD"), "AMD")

    def test_expiry_yyyymmdd(self):
        self.assertEqual(_expiry("20260710"), dt.date(2026, 7, 10))
        self.assertIsNone(_expiry("bad"))

    def test_symbol_regex_both_forms(self):
        bare = _groups("AMD 20210917 PUT 77.5")
        self.assertEqual(bare, ("AMD", "20210917", "PUT", "77.5"))
        wrapped = _groups("Advanced Micro Devices (AMD 20260109 PUT 205.0)")
        self.assertEqual(wrapped, ("AMD", "20260109", "PUT", "205.0"))
        hk = _groups("LNK.HK 20240927 PUT 35.0")
        self.assertEqual(hk[0], "LNK.HK")


class ReconcileTest(unittest.TestCase):
    def one(self, legs):
        rows = _reconcile(legs, _Acct(), {})
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_expired_worthless_keeps_premium(self):
        # sold 2 puts @ $1.50, $3 fees, expired (past expiry, no close leg)
        r = self.one([leg(qty=2.0, price=1.5, fees=3.0, is_open=True,
                          expiry=dt.date(2024, 1, 19))])
        self.assertEqual(r["outcome"], "expired")
        self.assertEqual(r["contracts"], 2.0)
        # premium_open is 1.5 per share; realized is 1.5 * 2 * 100 less 3
        self.assertAlmostEqual(r["premium_open"], 1.5)
        self.assertAlmostEqual(r["realized_pl"], 1.5 * 2 * 100 - 3.0)

    def test_closed_uses_tiger_realized(self):
        open_leg = leg(qty=1.0, price=2.0, fees=1.0, is_open=True, trade_date=dt.date(2024, 1, 1),
                       expiry=dt.date(2024, 3, 15))
        close_leg = leg(qty=1.0, price=0.5, fees=1.0, is_open=False, realized=148.0,
                        trade_date=dt.date(2024, 2, 1), expiry=dt.date(2024, 3, 15))
        r = self.one([open_leg, close_leg])
        self.assertEqual(r["outcome"], "closed")
        self.assertAlmostEqual(r["realized_pl"], 148.0)          # Tiger's figure, not recomputed
        self.assertAlmostEqual(r["premium_close"], 0.5)
        self.assertEqual(r["close_date"], dt.date(2024, 2, 1))

    def test_open_unexpired_is_none(self):
        r = self.one([leg(is_open=True, expiry=dt.date(2099, 12, 31))])
        self.assertEqual(r["outcome"], "open")
        self.assertIsNone(r["realized_pl"])

    def test_activity_split_by_contract_key(self):
        # two different strikes -> two contracts
        rows = _reconcile([leg(strike=10.0), leg(strike=12.0)], _Acct(), {})
        self.assertEqual(len(rows), 2)

    def test_weighted_premium_across_multiple_opens(self):
        r = self.one([leg(qty=1.0, price=1.0, expiry=dt.date(2024, 1, 19)),
                      leg(qty=3.0, price=2.0, expiry=dt.date(2024, 1, 19))])
        self.assertEqual(r["contracts"], 4.0)
        self.assertAlmostEqual(r["premium_open"], (1.0 * 1 + 2.0 * 3) / 4)   # weighted = 1.75

    def test_currency_from_market_else_the_option_default(self):
        self.assertEqual(self.one([leg(market="HK", underlying="LNK")])["currency"], "HKD")
        self.assertEqual(self.one([leg(market="US")])["currency"], "USD")
        # a market with no currency mapping falls back to option_currency(): LNK is HKD
        self.assertEqual(self.one([leg(market="", underlying="LNK")])["currency"], "HKD")
        self.assertEqual(self.one([leg(market="", underlying="PLTR")])["currency"], "USD")


def test_the_ibkr_options_file_is_not_loaded(monkeypatch):
    """The 2022 IBKR file stays on disk, and its 8 database rows stay, because nothing
    prunes them once this loader stops reading the file."""

    monkeypatch.setattr(LO, "flex_option_legs", lambda: [])
    payloads = []

    class Batch:
        id = 4

    monkeypatch.setattr(LO, "batch", lambda *a, **k: Batch())
    monkeypatch.setattr(LO, "prune_stale", lambda *a, **k: None)

    def upsert(session, model, payload, cols):
        payloads.extend(payload)
        return len(payload)

    monkeypatch.setattr(LO, "upsert", upsert)

    class Account:
        def __init__(self, id):
            self.id = id

    LO.load_options(None, {"Tiger Prime": Account(7), "IBKR": Account(8)}, {})
    assert not any(p.get("source_file") == "ibkr-options/options.csv" for p in payloads)
    assert not any(p.get("account_id") == 8 for p in payloads)


def test_tiger_legs_still_load_when_the_account_map_has_no_other_broker(monkeypatch):
    """Removing a dormant broker loader must not stop Tiger flex legs becoming contracts."""


    monkeypatch.setattr(LO, "flex_option_legs", lambda: [leg(
        underlying="MSCI", expiry=dt.date(2024, 1, 19), trade_date=dt.date(2024, 1, 2),
    )])
    pruned = {}

    class Batch:
        id = 4

    monkeypatch.setattr(LO, "batch", lambda *a, **k: Batch())
    def capture_prune(session, model, hashes, **scope):
        pruned["hashes"] = set(hashes)
        pruned.update(scope)

    monkeypatch.setattr(LO, "prune_stale", capture_prune)
    seen = {}

    def upsert(session, model, payload, cols):
        seen["payload"] = payload
        return len(payload)

    monkeypatch.setattr(LO, "upsert", upsert)

    class Account:
        id = 7

    n = LO.load_options(None, {"Tiger Prime": Account()}, {})
    assert n == 1
    assert seen["payload"][0]["underlying"] == "MSCI"
    assert seen["payload"][0]["account_id"] == 7
    assert pruned["account_id"] == 7
    assert pruned["hashes"] == {seen["payload"][0]["dedup_hash"]}


if __name__ == "__main__":
    unittest.main()
