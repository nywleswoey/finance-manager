"""scripts.seed.names_from_ledger() — a display name must come from the instrument, never
from whichever row happened to create the security.

AMZN's only ledger rows are gifted-stock-in transfers with no real instrument name in `raw`,
so the loader promoted the row's own action description ("Gifted Stock In") to the security's
name and SecurityDetail rendered "GIFTED STOCK IN" as AMZN's heading (#145).

Run: PYTHONPATH=. .venv/bin/python -m pytest tests/test_seed_names.py -q
"""
import csv

import scripts.seed as seed

FIELDS = ["date", "account", "market", "ticker", "asset_type", "action", "qty_signed",
          "price", "amount", "currency", "fees", "source", "raw"]


def _write_ledger(tmp_path, rows):
    build_dir = tmp_path / "build"
    build_dir.mkdir()
    with open(build_dir / "ledger.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({**dict.fromkeys(FIELDS, ""), **r})
    return str(tmp_path)


def _row(**k):
    return dict(date="2024-01-01", account="Moomoo", market="US", asset_type="stock", **k)


def test_transfer_only_row_never_promotes_its_own_action_as_the_name(tmp_path, monkeypatch):
    monkeypatch.setattr(seed, "ROOT", _write_ledger(tmp_path, [
        _row(ticker="AMZN", action="gifted stock in", qty_signed="10", raw="Gifted Stock In"),
    ]))
    assert seed.names_from_ledger() == {}


def test_action_text_with_a_ticker_suffix_is_also_rejected(tmp_path, monkeypatch):
    """The Tiger transfer loader sometimes appends the code as '(CODE)'; that shape must not
    smuggle the action description past the exact-string guard."""
    monkeypatch.setattr(seed, "ROOT", _write_ledger(tmp_path, [
        _row(ticker="AMZN", action="gifted stock in", qty_signed="10",
             raw="Gifted Stock In (AMZN)"),
    ]))
    assert seed.names_from_ledger() == {}


def test_a_real_trade_row_still_yields_its_display_name(tmp_path, monkeypatch):
    monkeypatch.setattr(seed, "ROOT", _write_ledger(tmp_path, [
        _row(ticker="BABA", action="buy", qty_signed="5", raw="Alibaba Group Holding (BABA)"),
    ]))
    assert seed.names_from_ledger() == {"BABA": "Alibaba Group Holding"}


def test_a_real_name_alongside_a_later_gift_is_not_displaced(tmp_path, monkeypatch):
    monkeypatch.setattr(seed, "ROOT", _write_ledger(tmp_path, [
        _row(ticker="BABA", action="buy", qty_signed="5", raw="Alibaba Group Holding (BABA)"),
        _row(ticker="BABA", action="gifted stock in", qty_signed="1", raw="Gifted Stock In"),
    ]))
    assert seed.names_from_ledger() == {"BABA": "Alibaba Group Holding"}


def test_option_markets_still_come_from_flex_legs(monkeypatch):
    """An option underlying never traded as stock gets its market from a Tiger flex leg,
    so load_options can resolve security_id."""
    monkeypatch.setattr(
        "build.parse_options.flex_option_legs",
        lambda data_dir=None: [{"underlying": "MSCI", "market": "US"}],
    )
    assert seed.markets_from_options()["MSCI"] == "US"


def test_option_markets_do_not_come_from_the_ibkr_file(monkeypatch):
    """The IBKR file is no longer a seed source. A fresh setup does not gain WBA, GPS,
    HOG or ANF from it."""
    monkeypatch.setattr("build.parse_options.flex_option_legs", lambda data_dir=None: [])
    assert seed.markets_from_options() == {}


def test_seed_does_not_create_an_ibkr_account(tmp_path, monkeypatch):
    """The IBKR account row already in the database stays; a fresh seed no longer adds one."""
    d05 = _row(ticker="D05", action="buy", qty_signed="1", raw="DBS (D05)")
    d05["market"] = "SG"
    monkeypatch.setattr(seed, "ROOT", _write_ledger(tmp_path, [d05]))
    monkeypatch.setattr(seed, "markets_from_options", lambda: {})
    monkeypatch.setattr(seed, "load_symbols", lambda: {})

    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker

    from portfolio.models import Account, Base

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    monkeypatch.setattr(seed, "SessionLocal", Session)

    seed.main()

    with Session() as s:
        names = {a.name for a in s.scalars(select(Account))}
    assert "Tiger Prime" in names
    assert "IBKR" not in names


# Display names the deployed database already shows. The Vickers and Tiger-archive
# ledger rows were their only source; the daily seed rewrites security.name from the
# ledger, so these stay curated once those rows are gone.
PINNED_NAMES = {
    "00010": "Hang Lung Group",
    "00101": "Hang Lung Properties",
    "00468": "Greatview Aseptic Packaging",
    "01038": "Cheung Kong Infrastructure",
    "01523": "Plover Bay Tech",
    "01883": "CITIC Telecom",
    "AMD": "AMD",
    "BIDU": "Baidu",
    "HUYA": "Huya Inc",
    "PLTR": "Palantir",
    "RIVN": "Rivian",
}


def test_pinned_names_win_over_a_ledger_that_no_longer_names_them(tmp_path, monkeypatch):
    """Without the dropped reads, eight of these would fall back to the bare code and
    three would take a different remaining-ledger name. The daily seed must keep
    the names already stored, and must not insert the display name as a new alias."""
    rows = []
    for ticker, wrong in (
        ("00010", "00010"),
        ("00101", "00101"),
        ("00468", "00468"),
        ("01038", "01038"),
        ("01523", "PLOVER BAY TECH (01523)"),
        ("01883", "01883"),
        ("AMD", "Advanced Micro Devices (AMD)"),
        ("BIDU", "BIDU"),
        ("HUYA", "HUYA"),
        ("PLTR", "PLTR"),
        ("RIVN", "Rivian Automotive, Inc (RIVN)"),
    ):
        row = _row(ticker=ticker, action="buy", qty_signed="1", raw=wrong)
        row["market"] = "HK" if ticker.isdigit() else "US"
        rows.append(row)
    monkeypatch.setattr(seed, "ROOT", _write_ledger(tmp_path, rows))
    monkeypatch.setattr(seed, "markets_from_options", lambda: {})
    monkeypatch.setattr(seed, "load_symbols", lambda: {})

    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker

    from portfolio.models import Base, Security, SecurityAlias

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    monkeypatch.setattr(seed, "SessionLocal", Session)

    seed.main()

    with Session() as s:
        got = {sec.canonical_ticker: sec.name
               for sec in s.scalars(select(Security))
               if sec.canonical_ticker in PINNED_NAMES}
        aliases = {a.alias for a in s.scalars(select(SecurityAlias))}
    assert got == PINNED_NAMES
    assert set(PINNED_NAMES.values()).isdisjoint(aliases - set(PINNED_NAMES))


def test_main_seeds_amzn_with_the_curated_name_not_the_gift_action(tmp_path, monkeypatch):
    root = _write_ledger(tmp_path, [
        _row(ticker="AMZN", action="gifted stock in", qty_signed="10", raw="Gifted Stock In"),
    ])
    monkeypatch.setattr(seed, "ROOT", root)
    monkeypatch.setattr(seed, "markets_from_options", lambda: {})
    monkeypatch.setattr(seed, "load_symbols", lambda: {})

    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker

    from portfolio.models import Base, Security

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    monkeypatch.setattr(seed, "SessionLocal", Session)

    seed.main()

    with Session() as s:
        sec = s.scalar(select(Security).filter_by(canonical_ticker="AMZN"))
        assert sec.name == "Amazon.com, Inc."
        assert sec.name != "Gifted Stock In"
