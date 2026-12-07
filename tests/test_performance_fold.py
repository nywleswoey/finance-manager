"""performance.fold_positions — the pure cost-basis fold, exercised with fabricated rows.

The point of splitting fetch from fold: compute() used to weave a 6-table SELECT, an
options fold that opened its own session, and a corporate-action query through the
accumulation, so none of the cost-basis rules could be unit-tested (test_networth patched
compute() out). fold_positions() takes every input as plain data, so the rules that used to
need a live Postgres are now checkable here with hand-built rows.

Run: PYTHONPATH=. .venv/bin/python -m pytest tests/test_performance_fold.py -q
"""
import datetime as dt
import logging
from typing import Any

from portfolio import performance as perf
from portfolio.xirr import xirr

D = dt.date
TODAY = D(2024, 1, 1)


def _txn(**over) -> dict[str, Any]:
    """One txn mapping-row with sensible defaults (SG stock, cash bucket, security_id 10)."""
    r = dict(account_id=1, account="FSM", funding_bucket="cash", security_id=10,
             canonical_ticker="D05", name="DBS", market="SG", asset_type="stock",
             currency="SGD", trade_date=D(2020, 1, 1), action="buy", qty_signed=100,
             price=10.0, gross_amount=None, fees=None)
    r.update(over)
    return r


def _fold(txns, *, divs=None, cdp=None, corp=None, options=None, fx=None, price=None):
    # Every shape this suite fabricates is also a gate on the dated series the fold keeps beside
    # its scalars (#147): the criterion is terminal equality on *every* shape, so it is asserted
    # here rather than only in the tests written for it. See _assert_terminal_equal below.
    _assert_terminal_equal(_acc(txns, divs=divs, cdp=cdp, corp=corp, fx=fx))
    return perf.fold_positions(txns, divs or [], cdp or {}, corp or [], options or {},
                               fx or {}, price or {}, TODAY)


def _only(rows):
    held = [r for r in rows if r["units"] > 1e-6] or rows
    assert len(held) == 1, [r["ticker"] for r in held]
    return held[0]


def test_buy_and_hold_unrealised_pl():
    r = _only(_fold([_txn(qty_signed=100, price=10.0)], price={10: 12.0}))
    assert r["units"] == 100.0
    assert r["mv_native"] == 1200.0
    assert r["cost_basis_native"] == 1000.0
    assert r["unrealised_pl_sgd"] == 200.0          # (12-10)*100, rate 1.0
    assert r["realised_pl_sgd"] == 0.0


def test_partial_sell_books_realised_pl():
    txns = [_txn(action="buy", qty_signed=100, price=10.0, trade_date=D(2020, 1, 1)),
            _txn(action="sell", qty_signed=-40, price=15.0, trade_date=D(2021, 1, 1))]
    r = _only(_fold(txns, price={10: 12.0}))
    assert r["units"] == 60.0
    assert r["realised_pl_sgd"] == 200.0            # sold 40 @ cost 10 for 15 -> (15-10)*40
    assert r["unrealised_pl_sgd"] == 120.0          # (12-10)*60


def test_transfer_legs_do_not_book_proceeds_or_pl():
    """CDP->FSM style move: transfer_out at market value + its paired transfer_in net to a still
    fully-held position. The transfer must not read as a sale (no proceeds, no realised P/L)."""
    # the ledger's own spellings, which matter now that the partition reads them (#148): the
    # out leg is the cover the in leg draws on, so the re-entering units are costed rather than
    # a second unpriced lot — and the components stay knowable (#149). The spaced
    # `transfer out` is zero cash; this row uses the slash spelling.
    txns = [_txn(action="buy", qty_signed=100, price=10.0),
            _txn(action="sell/transfer_out", qty_signed=-100, price=15.0),  # positive-value move
            _txn(action="transfer_in", qty_signed=100, price=15.0)]
    r = _only(_fold(txns, price={10: 12.0}))
    assert r["units"] == 100.0
    assert r["realised_pl_sgd"] == 0.0              # nothing was actually sold
    assert r["unrealised_pl_sgd"] == 200.0          # cost basis survived the round trip


def test_spaced_transfer_out_is_not_an_unclassified_warning(caplog):
    """CPF/SRS CSVs emit `transfer out`. classify_action() used to return unknown, and
    every compute then logged `unclassified txn action(s)`. The units already
    moved through STOCK_MOVING_LEG; the cash leg is zero either way."""
    with caplog.at_level(logging.WARNING, logger="portfolio.performance"):
        r = _only(_fold([
            _txn(action="buy", qty_signed=100, price=10.0),
            _txn(action="transfer out", qty_signed=-100, price=15.0,
                 trade_date=D(2020, 6, 1)),
        ], price={10: 12.0}))
    assert r["units"] == 0.0
    # A sale of the same 100 at 15 would realise +500. Zero cash writes the cost
    # off with the units instead of booking the 15 as proceeds — same cash as
    # the old `unknown` classification, without the warning.
    assert r["realised_pl_sgd"] == -1000.0
    assert not any("unclassified" in m for m in caplog.messages)


def test_dividend_income_folds_in():
    r = _only(_fold([_txn(qty_signed=100, price=10.0)],
                    divs=[{"account_id": 1, "security_id": 10, "pay_date": D(2021, 6, 1), "gross": 50}],
                    price={10: 10.0}))
    assert r["income_native"] == 50.0
    assert r["income_sgd"] == 50.0


def test_a_eur_dividend_on_an_sgd_name_converts_at_the_dividends_rate():
    """UD1U and SET are quoted in SGD and also paid in EUR. Summing every gross and
    converting once at the security's rate (1:1) drops the FX: the live book shipped
    UD1U 5,134.49 short and SET 307.08 short. 100 SGD + 80 EUR at 1.50 is 220 SGD,
    not 180."""
    fx = {"EUR": 1.50}
    common = dict(account_id=1, security_id=10)
    divs = [{**common, "pay_date": D(2021, 6, 1), "gross": 100.0, "currency": "SGD"},
            {**common, "pay_date": D(2022, 6, 1), "gross": 80.0, "currency": "EUR"}]
    labelled_sgd = [{**d, "currency": "SGD"} for d in divs]
    txns = [_txn(qty_signed=100, price=10.0)]
    r = _only(_fold(txns, divs=divs, fx=fx, price={10: 10.0}))
    wrong = _only(_fold(txns, divs=labelled_sgd, fx=fx, price={10: 10.0}))
    assert r["income_native"] == 220.0          # EUR restated into SGD, not summed as SGD
    assert wrong["income_sgd"] == 180.0         # the bug: EUR gross counted as SGD
    assert r["income_sgd"] == 220.0             # 100 + 80 * 1.50
    assert r["pl_sgd"] == 220.0                 # price == cost, so P/L is the income
    assert r["net_pl_sgd"] == 220.0
    assert r["breakeven_price"] == 7.8          # (1000 - 220) / 100; the bug quotes 8.2
    assert wrong["breakeven_price"] == 8.2
    assert r["xirr"] > wrong["xirr"]
    assert r["return_pct"] > wrong["return_pct"]
    flows = _acc(txns, divs=divs, fx=fx)[("cash", 10)]["flows"]
    assert [fl for fl in flows if fl[1] > 0] == [(D(2021, 6, 1), 100.0), (D(2022, 6, 1), 120.0)]


def test_native_fields_reconcile_on_a_mixed_currency_holding():
    """UD1U: SGD-quoted, paid in SGD and EUR. `income_native` must be in the holding's
    currency, the same income `total_pl_native` uses, so the native identity holds and
    the Holdings tooltip is one currency."""
    fx = {"EUR": 1.50}
    common = dict(account_id=1, security_id=10, currency="SGD")
    txns = [_txn(canonical_ticker="UD1U", qty_signed=100, price=10.0),
            _txn(canonical_ticker="UD1U", action="sell", qty_signed=-40, price=12.0,
                 trade_date=D(2021, 1, 1))]
    divs = [{**common, "pay_date": D(2021, 6, 1), "gross": 100.0},
            {**common, "pay_date": D(2022, 6, 1), "gross": 80.0, "currency": "EUR"}]
    r = _only(_fold(txns, divs=divs, fx=fx, price={10: 11.0}))
    proceeds = 40 * 12.0
    assert r["income_native"] == 220.0
    assert r["total_pl_native"] == round(
        r["mv_native"] + proceeds + r["income_native"] - r["invested_native"], 2)
    assert r["income_sgd"] == r["income_native"]


def test_xirr_flow_converts_a_foreign_dividend_into_the_security_currency():
    """Flows are in the security's currency, same as -qty*price. 80 EUR on a USD name
    at EUR 1.50 / USD 1.30 is 120 SGD of income and 80 * 1.50 / 1.30 USD in the flow."""
    fx = {"USD": 1.30, "EUR": 1.50}
    txns = [_txn(currency="USD", canonical_ticker="AAPL", market="US", qty_signed=100, price=10.0)]
    divs = [{"account_id": 1, "security_id": 10, "pay_date": D(2022, 6, 1),
             "gross": 80.0, "currency": "EUR"}]
    r = _only(_fold(txns, divs=divs, fx=fx, price={10: 10.0}))
    assert r["income_native"] == 92.31          # 80 EUR * 1.50 / 1.30, in USD
    assert r["income_sgd"] == 120.0
    flows = _acc(txns, divs=divs, fx=fx)[("cash", 10)]["flows"]
    # 80 EUR * 1.50 / 1.30 USD-per-SGD, worked out beside the fold.
    assert [round(a, 10) for _, a in flows if a > 0] == [round(92.3076923077, 10)]
    assert [d for d, a in flows if a > 0] == [D(2022, 6, 1)]


def test_options_income_attaches_to_cash_bucket_only():
    rows = _fold([_txn(qty_signed=100, price=10.0)],
                 options={"D05": {"pl_sgd": 123.45}}, price={10: 10.0})
    assert _only(rows)["options_pl_sgd"] == 123.45
    # a non-cash bucket position for the same ticker must NOT pick up the cash-account options P/L
    cpf = _fold([_txn(funding_bucket="cpf", account="CPF", qty_signed=100, price=10.0)],
                options={"D05": {"pl_sgd": 123.45}}, price={10: 10.0})
    # null, not 0.0: at leg level "no options stream here" is all this row knows. The `—`
    # state §6 draws for a non-cash leg of an OPTIONED name is reconstructed one level up,
    # where the ticker's own option book is in view; a leg cannot tell the two apart alone.
    assert _only(cpf)["options_pl_sgd"] is None


def test_switch_carries_cost_and_rebases_qty():
    """A cash fund-switch: the closed predecessor's cost carries onto the successor, and because
    a switch rebases units, the carried buy_qty is reset to the successor's held units so avg
    cost stays sane (cost_basis == invested, realised == 0)."""
    txns = [
        # predecessor OLD (sid 1): bought then fully redeemed (closed, still carries invested)
        _txn(security_id=1, canonical_ticker="OLD", name="Old Fund", asset_type="fund",
             action="buy", qty_signed=100, price=10.0, trade_date=D(2020, 1, 1)),
        _txn(security_id=1, canonical_ticker="OLD", name="Old Fund", asset_type="fund",
             action="sell", qty_signed=-100, price=11.0, trade_date=D(2021, 1, 1)),
        # successor NEW (sid 2): units arrive via a zero-cash switch_in (cost comes from OLD)
        _txn(security_id=2, canonical_ticker="NEW", name="New Fund", asset_type="fund",
             action="switch_in", qty_signed=90, price=None, trade_date=D(2021, 1, 1)),
    ]
    rows = _fold(txns, corp=[("OLD", "NEW", "switch")], price={2: 13.0})
    new = next(r for r in rows if r["ticker"] == "NEW")
    assert new["units"] == 90.0
    assert new["invested_native"] == 1000.0         # OLD's cost carried across
    assert new["cost_basis_native"] == 1000.0       # buy_qty rebased to 90 -> avg cost * 90
    assert new["realised_pl_sgd"] == 0.0            # a switch is not a sale
    assert new["unrealised_pl_sgd"] == 170.0        # 90*13 - 1000
    # predecessor was zeroed out and no longer carries cost. NOT `cost_known is False`:
    # cost_known now reads the partition, and OLD's 100 units entered on a priced buy — they
    # are `costed` and always were. What the carry moved is the money, not the knowledge.
    old = next(r for r in rows if r["ticker"] == "OLD")
    assert old["invested_native"] == 0.0
    # 0.0, not None: the carry took OLD's money, not the knowledge that its 100 units were
    # bought at a price. It holds nothing, so its basis is a measured zero (#149 §6) — `null`
    # here would say `not known` of a leg whose every unit entered priced.
    assert old["cost_basis_native"] == 0.0
    assert old["simple_return"] is None             # no denominator left to divide by
    assert old["cost_partition"]["costed"] == 100.0


def test_foreign_currency_converts_at_fx():
    r = _only(_fold([_txn(currency="HKD", qty_signed=100, price=10.0)],
                    fx={"HKD": 0.17}, price={10: 12.0}))
    assert r["mv_native"] == 1200.0
    assert r["mv_sgd"] == 204.0                     # 1200 * 0.17


def test_a_position_whose_currency_has_no_fx_rate_is_left_out_not_raised():
    # A closed JPY position (e.g. a long-sold holding ingestion.prices never priced because
    # it isn't in current_position) must not 500 the whole fold — overview/positions/
    # performance all share this one call. It's left out of the result with a warning,
    # same policy as an orphan dividend matching no position.
    txns = [_txn(security_id=10, canonical_ticker="JPYSEC", currency="JPY",
                 action="buy", qty_signed=100, price=500.0, trade_date=D(2019, 1, 1)),
            _txn(security_id=10, canonical_ticker="JPYSEC", currency="JPY",
                 action="sell", qty_signed=-100, price=600.0, trade_date=D(2019, 6, 1)),
            _txn(security_id=11, canonical_ticker="D05", currency="SGD",
                 qty_signed=100, price=10.0)]
    rows = _fold(txns, fx={}, price={10: 700.0, 11: 12.0})   # no JPY rate in fx
    tickers = {r["ticker"] for r in rows}
    assert "JPYSEC" not in tickers
    assert tickers == {"D05"}                       # the SGD position still folds fine


def test_a_dividend_or_put_whose_currency_has_no_fx_rate_is_left_out_not_raised():
    # the same missing rate reached through a dividend paid in another currency, or a put's
    # collateral, must not 500 the fold either.
    txns = [_txn(security_id=11, canonical_ticker="D05", currency="SGD",
                 qty_signed=100, price=10.0)]
    divs = [{"account_id": 1, "security_id": 11, "pay_date": D(2021, 6, 1), "gross": 50,
             "currency": "EUR"}]
    contracts = {"D05": [{"type": "put", "open_date": D(2021, 1, 1), "open": True,
                          "strike": 10.0, "contracts": 1, "currency": "JPY"}]}
    r = _only(perf.fold_positions(txns, divs, {}, [], {}, {}, {11: 12.0}, TODAY,
                                  contracts=contracts))
    assert r["ticker"] == "D05"
    assert r["income_sgd"] == 0


# ---------------------------------------------------------------------------
# Dated accumulators (#147). The fold keeps a dated unit series and a dated cost series
# beside the undated scalars it already kept, so peak capital-at-risk (#143 §9) and the
# dated corporate-action carry (§12) can replay them in date order. Those two read them
# (`ticker_car`, `_carry_leg`); what these tests pin is that the series mirror the scalars
# exactly, carry the right dates, and reach no endpoint as raw fields.
# ---------------------------------------------------------------------------

def _acc(txns, *, divs=None, cdp=None, corp=None, annotations=None, fx=None):
    """The fold's accumulators, before _build_row flattens them into output rows."""
    return perf._accumulate_positions(txns, divs or [], cdp or {}, corp or [], TODAY,
                                      {} if annotations is None else annotations,
                                      fx=fx or {})[0]


def _cdp(*legs):
    """A cdp_cost()-shaped group: legs are (date, cash, qty) with cash negative on a buy."""
    g = {"flows": [], "invested": 0.0, "buy_cost": 0.0, "buy_qty": 0.0, "cost_events": []}
    for d, cash, qty in legs:
        g["flows"].append((d, cash))
        if cash < 0:
            g["invested"] += -cash; g["buy_cost"] += -cash; g["buy_qty"] += qty
            g["cost_events"].append(perf.CostEvent(d, -cash, qty))
    return g


def _assert_terminal_equal(pos):
    """Every dated series ends where the scalar it mirrors ends."""
    for k, p in pos.items():
        assert abs(sum(e.qty for e in p["unit_events"]) - p["units"]) < 1e-6, k
        assert abs(sum(e.cost for e in p["cost_events"]) - p["buy_cost"]) < 1e-6, k
        assert abs(sum(e.qty for e in p["cost_events"]) - p["buy_qty"]) < 1e-6, k


def test_unit_events_are_dated_and_sum_to_units():
    pos = _acc([_txn(action="buy", qty_signed=100, price=10.0, trade_date=D(2020, 1, 1)),
                _txn(action="sell", qty_signed=-40, price=15.0, trade_date=D(2021, 1, 1))])
    p = pos[("cash", 10)]
    assert [(e.date, e.qty) for e in p["unit_events"]] == [(D(2020, 1, 1), 100.0),
                                                           (D(2021, 1, 1), -40.0)]
    _assert_terminal_equal(pos)


def test_unit_events_tell_a_stock_moving_leg_from_a_trade():
    """#143 §9 rule 4 matches equal-and-opposite transfer legs, which means a replay has to
    recognise one. CDP rows carry units too (their cost arrives separately), so they appear."""
    pos = _acc([_txn(action="buy", qty_signed=100, price=10.0),
                _txn(account="CDP", action="sell/transfer_out", qty_signed=-100, price=15.0,
                     trade_date=D(2020, 3, 28)),
                _txn(action="transfer in", qty_signed=100, price=15.0, trade_date=D(2020, 3, 19))])
    p = pos[("cash", 10)]
    assert [e.moves_stock for e in p["unit_events"]] == [False, True, True]
    assert [e.action for e in p["unit_events"]] == ["buy", "transfer in", "sell/transfer_out"]
    _assert_terminal_equal(pos)


def test_unit_events_are_in_date_order():
    pos = _acc([_txn(action="buy", qty_signed=10, price=1.0, trade_date=D(2022, 1, 1)),
                _txn(action="buy", qty_signed=20, price=1.0, trade_date=D(2020, 1, 1))])
    dates = [e.date for e in pos[("cash", 10)]["unit_events"]]
    assert dates == [D(2020, 1, 1), D(2022, 1, 1)]


def test_cost_events_carry_the_date_the_cost_and_the_quantity():
    pos = _acc([_txn(action="buy", qty_signed=100, price=10.0, trade_date=D(2020, 1, 1), fees=7.0),
                _txn(action="sell", qty_signed=-40, price=15.0, trade_date=D(2021, 1, 1))])
    p = pos[("cash", 10)]
    assert [tuple(e) for e in p["cost_events"]] == [(D(2020, 1, 1), 1007.0, 100.0)]
    _assert_terminal_equal(pos)                      # a sell moves neither cost nor bought qty


def test_free_and_uncosted_units_book_no_cost():
    """Bonus shares and a priceless trade move units without moving cost, on both series.

    They part company on the DENOMINATOR (#148). A bonus lot is free — a measured zero — so it
    enters `buy_qty` and books a cost event whose cost really is 0.0, which is what dilutes the
    average the way a bonus issue should. A priceless buy is `unknown`, not free, so it enters
    neither: inventing a zero-cost lot there would hand the position units for nothing."""
    pos = _acc([_txn(action="bonus", qty_signed=280, price=None),
                _txn(action="buy", qty_signed=100, price=None)])
    p = pos[("cash", 10)]
    assert len(p["unit_events"]) == 2
    assert [tuple(e) for e in p["cost_events"]] == [(D(2020, 1, 1), 0.0, 280.0)]
    assert p["buy_cost"] == 0.0 and p["buy_qty"] == 280.0
    _assert_terminal_equal(pos)


def test_cdp_cost_attaches_its_legs_dated():
    """CDP units come from the txn ledger, its cost from cdp_cost_lot — so the cost events
    arrive from the attach, at the trade dates the CSV carries."""
    pos = _acc([_txn(account="CDP", action="open market", qty_signed=400, price=None,
                     trade_date=D(2018, 2, 12))],
               cdp={"D05": _cdp((D(2018, 2, 12), -10764.16, 400.0))})
    p = pos[("cash", 10)]
    assert [tuple(e) for e in p["cost_events"]] == [(D(2018, 2, 12), 10764.16, 400.0)]
    _assert_terminal_equal(pos)


def test_cdp_cost_is_not_attached_to_a_position_with_no_cdp_rows():
    """#146: H78 is held only at FSM, but a stray `cdp_cost_lot` row exists for its ticker.
    Attaching by ticker alone double-counted FSM's own priced buy on top of the CDP lot. The
    position has no CDP txn row (`accounts` never sees "CDP"), so the attach must be skipped
    and the FSM-priced cost must stand alone."""
    pos = _acc([_txn(canonical_ticker="H78", account="FSM", action="buy", qty_signed=100,
                     price=10.0, trade_date=D(2020, 1, 1))],
               cdp={"H78": _cdp((D(2020, 1, 1), -1000.0, 100.0))})
    p = pos[("cash", 10)]
    assert [tuple(e) for e in p["cost_events"]] == [(D(2020, 1, 1), 1000.0, 100.0)]
    assert p["buy_cost"] == 1000.0 and p["buy_qty"] == 100.0
    _assert_terminal_equal(pos)


def test_switch_carry_replays_the_predecessors_dates():
    """§12: the carried cost must land at the date it was actually paid, not at the switch —
    an undated scalar has no date to hang itself on, which is what puts 0P0001OOJG at
    '+1512% on capital of 2,984'."""
    txns = [
        _txn(security_id=1, canonical_ticker="OLD", asset_type="fund",
             action="buy", qty_signed=100, price=10.0, trade_date=D(2020, 1, 1)),
        _txn(security_id=1, canonical_ticker="OLD", asset_type="fund",
             action="sell", qty_signed=-100, price=11.0, trade_date=D(2021, 1, 1)),
        _txn(security_id=2, canonical_ticker="NEW", asset_type="fund",
             action="switch_in", qty_signed=90, price=None, trade_date=D(2021, 1, 1)),
    ]
    pos = _acc(txns, corp=[("OLD", "NEW", "switch")])
    new, old = pos[("cash", 2)], pos[("cash", 1)]
    # the 2020 purchase, replayed onto NEW at its original date, with qty rebased to NEW's units
    assert [tuple(e) for e in new["cost_events"]] == [(D(2020, 1, 1), 1000.0, 90.0)]
    assert old["cost_events"] == []                  # the emptied predecessor keeps no cost
    _assert_terminal_equal(pos)


def test_a_switch_into_a_closed_successor_skips_the_rebase_and_still_agrees():
    """The rebase only fires on a successor that still holds units, so a switch into one that
    was since sold out keeps its carried cost dated at zero quantity — which is what buy_qty
    does too, so the series and the scalar still end in the same place."""
    txns = [
        _txn(security_id=1, canonical_ticker="OLD", asset_type="fund", action="buy",
             qty_signed=100, price=10.0, trade_date=D(2020, 1, 1)),
        _txn(security_id=1, canonical_ticker="OLD", asset_type="fund", action="sell",
             qty_signed=-100, price=11.0, trade_date=D(2021, 1, 1)),
        _txn(security_id=2, canonical_ticker="NEW", asset_type="fund", action="switch_in",
             qty_signed=90, price=None, trade_date=D(2021, 1, 1)),
        _txn(security_id=2, canonical_ticker="NEW", asset_type="fund", action="sell",
             qty_signed=-90, price=12.0, trade_date=D(2022, 1, 1)),
    ]
    pos = _acc(txns, corp=[("OLD", "NEW", "switch")])
    assert [tuple(e) for e in pos[("cash", 2)]["cost_events"]] == [(D(2020, 1, 1), 1000.0, 0.0)]
    _assert_terminal_equal(pos)


def test_non_cash_carry_replays_cost_and_quantity_at_the_original_dates():
    txns = [
        _txn(security_id=1, canonical_ticker="C31", action="buy", qty_signed=10071,
             price=3.73, trade_date=D(2021, 4, 28)),
        _txn(security_id=1, canonical_ticker="C31", action="sell/transfer_out",
             qty_signed=-10071, price=None, trade_date=D(2021, 9, 28)),
        _txn(security_id=2, canonical_ticker="9CI", action="open/transfer_in", qty_signed=2700,
             price=None, trade_date=D(2021, 9, 28)),
    ]
    pos = _acc(txns, corp=[("C31", "9CI", "split")])
    nine = pos[("cash", 2)]
    assert [(e.date, e.qty) for e in nine["cost_events"]] == [(D(2021, 4, 28), 10071.0)]
    _assert_terminal_equal(pos)


def _settling_switch(*extra):
    """0P00006FYT -> 0P0001OOJG's shape (#164): a switch's two legs are never same-day. The
    redemption closes the predecessor on 2021-01-01 and the switch-in it funds lands three
    days later — the arrival the carry exists to cover."""
    return [
        _txn(security_id=1, canonical_ticker="OLD", asset_type="fund", action="open market",
             qty_signed=100, price=10.0, trade_date=D(2020, 1, 1)),
        _txn(security_id=1, canonical_ticker="OLD", asset_type="fund", action="open market",
             qty_signed=-100, price=11.0, trade_date=D(2021, 1, 1)),
        _txn(security_id=2, canonical_ticker="NEW", asset_type="fund", action="switch_in",
             qty_signed=90, price=None, trade_date=D(2021, 1, 4)),
        *extra,
    ]


def test_a_switch_in_settling_after_the_redemption_is_the_carrys_own_leg():
    """The window's near edge admits the settlement gap without a constant: the carry's own
    leg is matched by shape — the first `switch_in` after the close — rather than by a
    `day <= close` bound that excludes exactly the arrival it exists for. Before the fix NEW
    read 90 of 90 units `unknown`, and OLD's cost stayed on a husk nobody can reach."""
    txns = _settling_switch()
    pos = _acc(txns, corp=[("OLD", "NEW", "switch")])
    new, old = pos[("cash", 2)], pos[("cash", 1)]
    assert new["invested"] == 1000.0 and old["invested"] == 0.0
    # the predecessor's costed event replays into the successor at its ORIGINAL date
    assert [(e.date, e.cost) for e in new["cost_events"]] == [(D(2020, 1, 1), 1000.0)]
    rows = _fold(txns, corp=[("OLD", "NEW", "switch")], price={2: 13.0})
    p = _sums(_part(rows, "NEW"))
    assert (p["costed"], p["unknown"]) == (90.0, 0.0)
    # capital at risk from when it was paid: the whole 1,000, not the zero an uncarried
    # switch-in leaves behind
    assert next(r for r in rows if r["ticker"] == "NEW")["peak_car_sgd"] == 1000.0


def test_the_date_still_bounds_what_follows_the_carrys_leg():
    """The intent of the bound survives: a LATER unpriced arrival into a carried holding is
    unrelated, even with the same shape (0P0001OOJG's own 2025 top-up is the live case)."""
    txns = _settling_switch(
        _txn(security_id=2, canonical_ticker="NEW", asset_type="fund", action="switch_in",
             qty_signed=10, price=None, trade_date=D(2022, 1, 1)))
    rows = _fold(txns, corp=[("OLD", "NEW", "switch")], price={2: 13.0})
    p = _sums(_part(rows, "NEW"))
    assert (p["costed"], p["unknown"]) == (90.0, 10.0)


def test_a_leg_that_landed_by_the_close_is_the_leg_and_a_later_arrival_is_not():
    """Where the carry's arrival is already in by the predecessor's close (9CI's same-day
    `open/transfer_in`), nothing after the close is looked for, and a later arrival with the
    pending shape is not the leg either way (see the `open` two years on, below)."""
    txns = [_txn(security_id=1, canonical_ticker="C31", action="buy", qty_signed=100,
                 price=10.0, trade_date=D(2020, 1, 1)),
            _txn(security_id=1, canonical_ticker="C31", action="sell/transfer",
                 qty_signed=-100, price=None, trade_date=D(2021, 1, 1)),
            _txn(security_id=2, canonical_ticker="9CI", action="open/transfer_in",
                 qty_signed=50, price=None, trade_date=D(2021, 1, 1)),
            _txn(security_id=2, canonical_ticker="9CI", action="open/transfer_in",
                 qty_signed=30, price=None, trade_date=D(2021, 2, 1))]
    rows = _fold(txns, corp=[("C31", "9CI", "split")], price={2: 25.0})
    p = _sums(_part(rows, "9CI"))
    assert (p["costed"], p["unknown"]) == (50.0, 30.0)


# /api/positions splats the fold's row wholesale (`{**r, "status": ...}`), so a field added to
# the row is a field added to the endpoint. This is the whole key set: #147's dated series is
# deliberately NOT in it, #148 traded `uncosted_units` for `cost_partition`, and #152 added the
# four return fields — and `peak_car_date` is deliberately not among them (#143 Further Notes:
# nothing on the page renders it, and absent beats null for a field with no consumer). #150
# added the Net and its verdict, so the frontend renders them rather than composing them. #151
# added `provenance` — null unless a corporate action carried onto the name. `ticker_xirr` is
# the name's one pooled XIRR, whole-ticker like the verdicts, for Holdings' ticker mode.
ROW_FIELDS = {
    "bucket", "accounts", "ticker", "name", "market", "asset_type", "currency", "units", "price",
    "mv_native", "avg_cost", "cost_basis_native", "cost_basis_sgd", "unrealised_pl_sgd",
    "realised_pl_sgd", "stock_pl_sgd", "invested_native", "income_native", "fees_sgd",
    "cost_known",
    "cost_partition", "total_pl_native", "invested_sgd", "mv_sgd", "income_sgd", "pl_sgd",
    "xirr", "ticker_xirr", "simple_return", "options_pl_sgd",
    "peak_car_sgd", "return_span_days", "return_pct", "return_verdict",
    "net_pl_sgd", "net_verdict", "provenance", "breakeven_price",
}


def test_the_dated_series_reach_no_output_row():
    """`No field on any endpoint moves` — the accumulators stay behind _build_row."""
    r = _only(_fold([_txn(qty_signed=100, price=10.0)], price={10: 12.0}))
    assert set(r) == ROW_FIELDS


# --------------------------------------------------------------------------------------
# cost_partition — every entering unit lands in exactly one of costed / free / unknown
# --------------------------------------------------------------------------------------

def _part(rows, ticker=None):
    r = next(x for x in rows if ticker is None or x["ticker"] == ticker)
    return r["cost_partition"]


def _sums(p):
    assert round(p["costed"] + p["free"] + p["unknown"], 4) == p["units_in"], p
    return p


def test_partition_sums_to_units_in_and_precomputes_the_pct():
    """The self-check the nested object exists to make visible: Σ == units_in, and the
    frontend does no arithmetic to learn how much of that is unknown."""
    txns = [_txn(action="buy", qty_signed=100, price=10.0),
            _txn(action="buy", qty_signed=300, price=None)]      # unpriced -> unknown
    p = _sums(_part(_fold(txns, price={10: 12.0})))
    assert p == {"units_in": 400.0, "costed": 100.0, "free": 0.0, "unknown": 300.0,
                 "unknown_pct": 0.75}


def test_priced_trade_units_are_costed():
    p = _sums(_part(_fold([_txn(qty_signed=100, price=10.0)], price={10: 12.0})))
    assert (p["costed"], p["free"], p["unknown"]) == (100.0, 0.0, 0.0)


def test_units_leaving_are_not_entering_units():
    """`units_in` is GROSS units in — a sale removes units but never subtracts from it."""
    txns = [_txn(action="buy", qty_signed=100, price=10.0),
            _txn(action="sell", qty_signed=-40, price=15.0)]
    assert _sums(_part(_fold(txns, price={10: 12.0})))["units_in"] == 100.0


def test_zero_unit_stock_dividend_echoes_belong_to_no_bucket():
    """261 of these rows exist: qty 0, price 0, a positive gross_amount. They deliver no
    units, are cash dividends already counted from the `dividend` table, and must not
    appear anywhere in the partition."""
    txns = [_txn(action="buy", qty_signed=100, price=10.0),
            _txn(action="stock dividend", qty_signed=0, price=0.0, gross_amount=120.0)]
    p = _sums(_part(_fold(txns, price={10: 12.0})))
    assert p["units_in"] == 100.0 and p["unknown"] == 0.0


def test_mechanically_free_actions_need_no_annotation():
    """`gifted stock in` and `bonus issuance` are the broker's own word for a gift — the
    string is not ambiguous, so AMZN, BABA and D05's cpf bonus need no annotation."""
    for act in ("gifted stock in", "bonus issuance"):
        txns = [_txn(action="buy", qty_signed=100, price=10.0),
                _txn(action=act, qty_signed=5, price=None)]
        p = _sums(_part(_fold(txns, price={10: 12.0})))
        assert (p["costed"], p["free"], p["unknown"]) == (100.0, 5.0, 0.0), act


def test_unannotated_transfer_in_is_unknown_not_free():
    """C38U's 417: the same `open/transfer_in` string as AAPL's gift, but these were paid
    for as part of C31's 10,071. Refuse rather than invent a free lot."""
    txns = [_txn(canonical_ticker="C38U", action="buy", qty_signed=3200, price=2.0),
            _txn(canonical_ticker="C38U", account="Moomoo", action="open/transfer_in",
                 qty_signed=417, price=None)]
    p = _sums(_part(_fold(txns, price={10: 2.0})))
    assert (p["costed"], p["free"], p["unknown"]) == (3200.0, 0.0, 417.0)
    assert p["unknown_pct"] == round(417 / 3617, 4)


def test_annotated_transfer_in_is_free_and_carries_a_price_of_zero():
    """AAPL's welcome gift. `free` units carry a price, not only a count: without
    `cost_basis = 0.0` the component sum is `null + 0 + dividends` on a name whose basis is
    a MEASURED zero."""
    txns = [_txn(canonical_ticker="AAPL", account="Moomoo", action="open/transfer_in",
                 qty_signed=1, price=None, trade_date=D(2022, 12, 28))]
    r = _only(_fold(txns, price={10: 426.60}))
    p = _sums(r["cost_partition"])
    assert (p["costed"], p["free"], p["unknown"]) == (0.0, 1.0, 0.0)
    assert r["avg_cost"] == 0.0                     # not None — a measured zero
    assert r["cost_basis_native"] == 0.0
    assert r["unrealised_pl_sgd"] == 426.60         # mv - 0
    assert r["realised_pl_sgd"] == 0.0
    assert r["cost_known"] is True


def test_annotation_is_per_transaction_not_per_security():
    """The day one ticker holds both a gift lot and a real transfer-in, per-security breaks.
    Same ticker, same action, same account — only the annotated row is free."""
    txns = [_txn(canonical_ticker="AAPL", account="Moomoo", action="open/transfer_in",
                 qty_signed=1, price=None, trade_date=D(2022, 12, 28)),
            _txn(canonical_ticker="AAPL", account="Moomoo", action="open/transfer_in",
                 qty_signed=50, price=None, trade_date=D(2023, 6, 1))]
    p = _sums(_part(_fold(txns, price={10: 200.0})))
    assert (p["costed"], p["free"], p["unknown"]) == (0.0, 1.0, 50.0)


def test_annotation_scope_stops_at_the_two_actions_it_was_drawn_for():
    """A `buy` matching an annotation's other four fields takes no condition from it."""
    ann = {("Moomoo", "AAPL", D(2022, 12, 28), "buy", 1.0): "free"}
    txns = [_txn(canonical_ticker="AAPL", account="Moomoo", action="buy",
                 qty_signed=1, price=None, trade_date=D(2022, 12, 28))]
    p = _sums(_part(perf.fold_positions(txns, [], {}, [], {}, {}, {10: 200.0}, TODAY,
                                        annotations=ann)))
    assert p["unknown"] == 1.0 and p["free"] == 0.0


def test_transfer_in_matched_by_a_transfer_out_is_costed():
    """The CDP->FSM migration: both legs sit in the same (bucket, security) position, so the
    cost never left. The re-entering units are costed, not a second uncosted lot."""
    txns = [_txn(action="buy", qty_signed=2800, price=26.17),
            _txn(action="sell/transfer_out", qty_signed=-2800, price=None),
            _txn(account="FSM", action="transfer_in", qty_signed=2800, price=None)]
    p = _sums(_part(_fold(txns, price={10: 30.0})))
    assert p["units_in"] == 5600.0                  # gross: the units entered twice
    assert (p["costed"], p["unknown"]) == (5600.0, 0.0)


def test_transfer_in_beyond_the_transfer_out_is_unknown():
    txns = [_txn(action="buy", qty_signed=1000, price=10.0),
            _txn(action="sell/transfer_out", qty_signed=-1000, price=None),
            _txn(account="FSM", action="transfer_in", qty_signed=1500, price=None)]
    p = _sums(_part(_fold(txns, price={10: 12.0})))
    assert (p["costed"], p["unknown"]) == (2000.0, 500.0)


def test_a_carried_unit_is_costed():
    """9CI's 2,700 arrived as `open/transfer_in` with no price, but C31's cost carried onto
    them in the 2021 CapitaLand split. Its cost is known; it just came from a predecessor."""
    txns = [_txn(security_id=1, canonical_ticker="C31", action="buy", qty_signed=2700,
                 price=3.5, trade_date=D(2020, 1, 1)),
            _txn(security_id=1, canonical_ticker="C31", action="sell/transfer",
                 qty_signed=-2700, price=None, trade_date=D(2021, 9, 1)),
            _txn(security_id=2, canonical_ticker="9CI", account="Moomoo",
                 action="open/transfer_in", qty_signed=2700, price=None,
                 trade_date=D(2021, 9, 1))]
    rows = _fold(txns, corp=[("C31", "9CI", "split")], price={2: 4.0})
    p = _sums(_part(rows, "9CI"))
    assert (p["units_in"], p["costed"], p["unknown"]) == (2700.0, 2700.0, 0.0)


def test_switched_units_are_costed_by_the_carry_not_by_their_action():
    txns = [
        _txn(security_id=1, canonical_ticker="OLD", asset_type="fund", action="buy",
             qty_signed=100, price=10.0, trade_date=D(2020, 1, 1)),
        _txn(security_id=1, canonical_ticker="OLD", asset_type="fund", action="sell",
             qty_signed=-100, price=11.0, trade_date=D(2021, 1, 1)),
        _txn(security_id=2, canonical_ticker="NEW", asset_type="fund", action="switch_in",
             qty_signed=90, price=None, trade_date=D(2021, 1, 1)),
    ]
    rows = _fold(txns, corp=[("OLD", "NEW", "switch")], price={2: 13.0})
    p = _sums(_part(rows, "NEW"))
    assert (p["units_in"], p["costed"], p["unknown"]) == (90.0, 90.0, 0.0)


def test_qaf_return_after_cdp_transfer_out_is_costed():
    """Q01 left CDP on 2019-12-28 (`sell/transfer_out` 17,000) and the statement brought the
    same 17,000 back on 2021-03-28 as a `buy` with no price. That is the transfer's return
    leg — D05's CDP->FSM move, recorded on the CDP statement because FSM never wrote a
    `transfer in` — not a second purchase. The cost log holds only the original 17,000.
    The FSM 34,000 round trip is a real trade in the same position. The return is costed,
    so avg cost, cost basis and breakeven are known."""
    txns = [
        _txn(canonical_ticker="Q01", name="QAF", account="CDP", action="open",
             qty_signed=17000, price=None, trade_date=D(2017, 11, 28)),
        _txn(canonical_ticker="Q01", name="QAF", account="CDP", action="sell/transfer_out",
             qty_signed=-17000, price=None, trade_date=D(2019, 12, 28)),
        _txn(canonical_ticker="Q01", name="QAF", account="FSM", action="buy",
             qty_signed=34000, price=0.875, trade_date=D(2020, 2, 27)),
        _txn(canonical_ticker="Q01", name="QAF", account="FSM", action="sell",
             qty_signed=-34000, price=0.645, trade_date=D(2020, 3, 19)),
        _txn(canonical_ticker="Q01", name="QAF", account="CDP", action="buy",
             qty_signed=17000, price=None, trade_date=D(2021, 3, 28)),
    ]
    cdp = {"Q01": _cdp((D(2017, 10, 27), -10033.71, 8000.0),
                       (D(2017, 11, 13), -10384.88, 9000.0))}
    r = _only(_fold(txns, cdp=cdp, price={10: 0.97}))
    assert r["units"] == 17000.0
    assert r["cost_partition"]["units_in"] == 68000.0
    assert r["cost_partition"]["unknown"] == 0.0
    assert r["cost_partition"]["costed"] == 68000.0
    paid = 10033.71 + 10384.88 + 34000 * 0.875
    assert r["avg_cost"] == round(paid / 51000, 4)
    assert r["cost_basis_native"] == round(paid / 51000 * 17000, 2)
    assert r["cost_basis_sgd"] == r["cost_basis_native"]
    assert r["breakeven_price"] is not None


def test_a_later_transfer_out_does_not_cost_the_units_it_removed():
    """SET: 7,000 entered, the cost log prices 1,400, and 5,600 later leave. The exit is
    not a return. Those 5,600 stay unknown."""
    txns = [
        _txn(canonical_ticker="SET", account="CDP", action="open", qty_signed=7000,
             price=None, trade_date=D(2019, 8, 28)),
        _txn(canonical_ticker="SET", account="CDP", action="sell/transfer_out",
             qty_signed=-5600, price=None, trade_date=D(2024, 6, 28)),
    ]
    cdp = {"SET": _cdp((D(2019, 8, 19), -3290.0, 1400.0))}
    p = _sums(_part(_fold(txns, cdp=cdp, price={10: 2.0})))
    assert p["unknown"] == 5600.0
    assert p["costed"] == 1400.0


def test_a_full_exit_does_not_cost_the_lot_that_left():
    """ASTREA6B opens and later leaves. No return, no cost log. The open stays unknown."""
    txns = [
        _txn(canonical_ticker="ASTREA6B", account="CDP", action="open", qty_signed=15000,
             price=None, trade_date=D(2021, 3, 28)),
        _txn(canonical_ticker="ASTREA6B", account="CDP", action="sell/transfer_out",
             qty_signed=-15000, price=None, trade_date=D(2025, 10, 28)),
    ]
    r = _only(_fold(txns, price={10: 1.0}))
    assert r["cost_partition"]["unknown"] == 15000.0
    assert r["cost_known"] is False


def test_an_fsm_transfer_in_spends_the_out_a_later_cdp_buy_cannot():
    """D05's out is the FSM transfer in's pair. A later unpriced CDP buy is a new lot the
    cost log does not have, and the out cannot pay for it a second time."""
    txns = [
        _txn(account="CDP", action="open", qty_signed=2800, price=None,
             trade_date=D(2018, 2, 28)),
        _txn(account="FSM", action="transfer in", qty_signed=2800, price=None,
             trade_date=D(2020, 3, 19)),
        _txn(account="CDP", action="sell/transfer_out", qty_signed=-2800, price=None,
             trade_date=D(2020, 3, 28)),
        _txn(account="CDP", action="buy", qty_signed=100, price=None,
             trade_date=D(2021, 1, 1)),
    ]
    cdp = {"D05": _cdp((D(2018, 2, 12), -73289.20, 2800.0))}
    p = _sums(_part(_fold(txns, cdp=cdp, price={10: 30.0})))
    assert p["units_in"] == 5700.0
    assert (p["costed"], p["unknown"]) == (5600.0, 100.0)


def test_a_transfer_in_takes_its_own_out_not_the_one_an_earlier_return_needs():
    """A 2019 out comes back as a 2021 unpriced CDP buy; a 2023 out of 500 pairs with a 2023
    FSM transfer in of 500. The transfer in's cover is its own 2023 out. Drawn from the 2019
    out instead, it would leave the 2021 return 500 short, and the date limit stops the return
    from reaching the 2023 out."""
    txns = [
        _txn(account="CDP", action="open", qty_signed=1000, price=None,
             trade_date=D(2018, 2, 28)),
        _txn(account="CDP", action="sell/transfer_out", qty_signed=-1000, price=None,
             trade_date=D(2019, 12, 28)),
        _txn(account="CDP", action="buy", qty_signed=1000, price=None,
             trade_date=D(2021, 3, 28)),
        _txn(account="CDP", action="sell/transfer_out", qty_signed=-500, price=None,
             trade_date=D(2023, 6, 28)),
        _txn(account="FSM", action="transfer in", qty_signed=500, price=None,
             trade_date=D(2023, 6, 20)),
    ]
    cdp = {"D05": _cdp((D(2018, 2, 12), -1000.0, 1000.0))}
    r = _only(_fold(txns, cdp=cdp, price={10: 2.0}))
    assert r["cost_partition"]["units_in"] == 2500.0
    assert r["cost_partition"]["unknown"] == 0.0
    assert r["cost_partition"]["costed"] == 2500.0
    assert r["cost_known"] is True

    same_size = [t if t["qty_signed"] not in (-500, 500)
                 else {**t, "qty_signed": 1000 if t["qty_signed"] > 0 else -1000}
                 for t in txns]
    r = _only(_fold(same_size, cdp=cdp, price={10: 2.0}))
    assert r["cost_partition"]["units_in"] == 3000.0
    assert r["cost_partition"]["unknown"] == 0.0
    assert r["cost_partition"]["costed"] == 3000.0
    assert r["cost_known"] is True


def test_cdp_cost_is_matched_at_position_level_not_per_row():
    """A CDP txn row is a month-end statement diff and routinely aggregates several
    trade-dated cost lots. Two CDP rows of 17,000 against one 17,000-unit cost pool, and
    no transfer out between them: 17,000 costed and 17,000 unknown, not a shortfall on
    each row. The return that IS a transfer is `test_qaf_return_after_cdp_transfer_out_is_costed`."""
    txns = [_txn(canonical_ticker="Q01", account="CDP", action="open", qty_signed=17000,
                 price=None),
            _txn(canonical_ticker="Q01", account="CDP", action="buy", qty_signed=17000,
                 price=None),
            _txn(canonical_ticker="Q01", account="FSM", action="buy", qty_signed=34000,
                 price=0.7)]
    cdp = {"Q01": _cdp((D(2018, 1, 1), -20418.59, 17000.0))}
    p = _sums(_part(_fold(txns, cdp=cdp, price={10: 0.8})))
    assert p == {"units_in": 68000.0, "costed": 51000.0, "free": 0.0, "unknown": 17000.0,
                 "unknown_pct": 0.25}


def test_cost_known_is_false_only_when_every_entering_unit_is_unknown():
    """The tempting simpler rule `unknown == 0` would flip C38U to false and delete its Net
    from Holdings, Performance and Overview."""
    refused = _only(_fold([_txn(canonical_ticker="ASTREA6B", account="CDP", action="open",
                                qty_signed=15000, price=None)], price={10: 1.0}))
    assert refused["cost_known"] is False
    caveat = _fold([_txn(canonical_ticker="C38U", action="buy", qty_signed=3200, price=2.0),
                    _txn(canonical_ticker="C38U", account="Moomoo",
                         action="open/transfer_in", qty_signed=417, price=None)],
                   price={10: 2.0})
    assert _only(caveat)["cost_known"] is True


def test_invested_sgd_is_null_when_cost_is_unknown_not_zero():
    r = _only(_fold([_txn(account="CDP", action="open", qty_signed=15000, price=None)],
                    price={10: 1.0}))
    assert r["cost_known"] is False
    assert r["invested_sgd"] is None


def test_uncosted_units_has_left_the_wire():
    r = _only(_fold([_txn(qty_signed=100, price=None)], price={10: 12.0}))
    assert "uncosted_units" not in r
    assert r["cost_partition"]["unknown"] == 100.0


def test_xirr_is_suppressed_while_any_entering_unit_is_unknown():
    txns = [_txn(action="buy", qty_signed=100, price=10.0, trade_date=D(2020, 1, 1)),
            _txn(action="sell", qty_signed=-100, price=15.0, trade_date=D(2021, 1, 1)),
            _txn(action="open", account="CDP", qty_signed=50, price=None,
                 trade_date=D(2021, 1, 1))]
    assert _only(_fold(txns, price={10: 12.0}))["xirr"] is None


def test_a_priced_corp_action_cannot_be_annotated_free():
    """Scope is zero-priced `corp action`. UD1U's ESR-LOGOS rights at 0.49 are cash the holder
    paid; an annotation matching their other four fields must not turn them into a gift."""
    ann = {("FSM", "UD1U", D(2021, 5, 1), "corp action", 9500.0): "free"}
    txns = [_txn(canonical_ticker="UD1U", action="corp action", qty_signed=9500, price=0.49,
                 trade_date=D(2021, 5, 1))]
    p = _sums(_part(perf.fold_positions(txns, [], {}, [], {}, {}, {10: 0.6}, TODAY,
                                        annotations=ann)))
    assert (p["costed"], p["free"]) == (9500.0, 0.0)


def test_the_carry_costs_the_units_it_arrived_on_not_every_doubtful_one():
    """A carry is bounded by its event: a later transfer with the same shape stays unknown."""
    txns = [_txn(security_id=1, canonical_ticker="C31", action="buy", qty_signed=2700,
                 price=3.5, trade_date=D(2020, 1, 1)),
            _txn(security_id=1, canonical_ticker="C31", action="sell/transfer",
                 qty_signed=-2700, price=None, trade_date=D(2021, 9, 1)),
            _txn(security_id=2, canonical_ticker="9CI", account="Moomoo",
                 action="open/transfer_in", qty_signed=2700, price=None,
                 trade_date=D(2021, 9, 1)),
            _txn(security_id=2, canonical_ticker="9CI", account="Moomoo",
                 action="open/transfer_in",
                 qty_signed=500, price=None, trade_date=D(2023, 1, 1))]
    row = next(r for r in _fold(txns, corp=[("C31", "9CI", "split")], price={2: 4.0})
               if r["ticker"] == "9CI")
    p = _sums(row["cost_partition"])
    assert (p["units_in"], p["costed"], p["unknown"]) == (3200.0, 2700.0, 500.0)
    assert p["unknown_pct"] == round(500 / 3200, 4)
    assert row["cost_known"] is True
    assert row["pl_sgd"] == 3350.0


def test_a_carry_does_not_cost_only_later_unrelated_units():
    """With no successor arrival at the conversion, later opens have no cost coverage or P/L."""
    for action in ("open", "transfer_in"):
        txns = [_txn(security_id=1, canonical_ticker="OLD", action="buy", qty_signed=100,
                     price=10.0, trade_date=D(2020, 1, 1)),
                _txn(security_id=1, canonical_ticker="OLD", action="sell/transfer",
                     qty_signed=-100, price=None, trade_date=D(2021, 1, 1)),
                _txn(security_id=2, canonical_ticker="NEW", action=action, qty_signed=50,
                     price=None, trade_date=D(2023, 1, 1))]
        row = next(r for r in _fold(txns, corp=[("OLD", "NEW", "split")], price={2: 12.0})
                   if r["ticker"] == "NEW")
        assert row["cost_partition"] == {
            "units_in": 50.0, "costed": 0.0, "free": 0.0, "unknown": 50.0,
            "unknown_pct": 1.0,
        }
        assert row["cost_known"] is False
        assert row["unrealised_pl_sgd"] is None
        assert row["pl_sgd"] is None


# --------------------------------------------------------------------------------------
# The four cell states (#149). `null` means exactly one thing per field: on `options_pl_sgd`
# it means the stream never existed (the row is omitted), on the cost-basis family and the
# realised/unrealised pair it means *not known*. Which is why the rule is "has this stream
# ever existed", not "is the number zero" — a closed leg's Unrealised is a measured 0.0.
# --------------------------------------------------------------------------------------

def test_a_never_optioned_ticker_omits_the_options_stream():
    """51 of 63 names carry a permanent `Options 0` line today. `null` is the row's absence."""
    assert _only(_fold([_txn(qty_signed=100, price=10.0)], price={10: 12.0}))[
        "options_pl_sgd"] is None


def test_an_optioned_ticker_ships_a_number_even_when_it_is_zero():
    """The stream exists and measured zero — which is a different fact from never existing."""
    rows = _fold([_txn(qty_signed=100, price=10.0)], price={10: 12.0},
                 options={"D05": {"pl_sgd": 0.0}})
    assert _only(rows)["options_pl_sgd"] == 0.0


def test_a_closed_leg_ships_a_measured_zero_basis_not_null():
    """TSLA's shape: bought, sold out, holds nothing. Its cost basis is not *unknown* — it is
    zero, and every unit that entered was priced. Nulling it would say `not known` under §6 and
    stop the bucket column adding up."""
    r = _only(_fold([_txn(qty_signed=100, price=10.0, trade_date=D(2020, 1, 1)),
                     _txn(qty_signed=-100, price=15.0, trade_date=D(2021, 1, 1))]))
    assert r["units"] == 0.0
    assert (r["cost_basis_native"], r["cost_basis_sgd"]) == (0.0, 0.0)
    assert r["unrealised_pl_sgd"] == 0.0             # measured zero, not "not known"
    assert r["realised_pl_sgd"] == 500.0             # 1500 proceeds − 1000 cost
    assert r["avg_cost"] == 10.0


def test_an_f34_shaped_name_keeps_both_bucket_columns_adding_up():
    """F34's shape: one open leg, one closed, in different buckets. Each leg's components must
    sum to its own Net, which is what makes the second bucket column reconcile."""
    rows = _fold([_txn(funding_bucket="cash", qty_signed=100, price=10.0,
                       trade_date=D(2020, 1, 1)),
                  _txn(funding_bucket="cpf", account="CPF", qty_signed=40, price=10.0,
                       trade_date=D(2020, 1, 1)),
                  _txn(funding_bucket="cpf", account="CPF", qty_signed=-40, price=13.5,
                       trade_date=D(2021, 1, 1))], price={10: 12.0})
    closed = next(r for r in rows if r["bucket"] == "cpf")
    assert (closed["cost_basis_sgd"], closed["unrealised_pl_sgd"]) == (0.0, 0.0)
    assert closed["realised_pl_sgd"] == 140.0        # 540 − 400
    for r in rows:
        assert r["realised_pl_sgd"] + r["unrealised_pl_sgd"] == r["stock_pl_sgd"]


# C38U's shape, which three of the tests below need: 6,283 units bought at a price and 417 that
# arrived unpriced and unannotated. Its stock P/L is 6700*2.5 − 6283*2.0 = 16,750 − 12,566.
CAVEAT_TXNS = [_txn(canonical_ticker="C38U", qty_signed=6283, price=2.0),
               _txn(canonical_ticker="C38U", account="Moomoo", action="open/transfer_in",
                    qty_signed=417, price=None)]
CAVEAT_PRICE = {10: 2.5}
CAVEAT_STOCK_PL = 4184.0


def test_a_partition_holding_unknown_units_cannot_price_what_it_holds():
    """The average of a partly-priced lot is not a price, so avg cost, both cost-basis fields
    and BOTH members of the pair go null. `Net` is unaffected: `cost_known` stays true, because
    a name with some cost still answers the question the page asks."""
    r = _only(_fold(CAVEAT_TXNS, price=CAVEAT_PRICE))
    assert r["cost_partition"]["unknown"] == 417.0
    assert r["cost_known"] is True
    assert r["avg_cost"] is None
    assert r["cost_basis_native"] is None and r["cost_basis_sgd"] is None
    assert r["realised_pl_sgd"] is None and r["unrealised_pl_sgd"] is None
    assert r["pl_sgd"] is not None                   # the Net is still exact


def test_the_pair_sums_even_where_neither_member_is_known():
    """realised + unrealised is identically proceeds − buy_cost + mv, so the PAIR is sound
    while each member is not — which is what lets a caveat show an arithmetically exact Net."""
    r = _only(_fold(CAVEAT_TXNS, price=CAVEAT_PRICE))
    assert r["stock_pl_sgd"] == CAVEAT_STOCK_PL
    assert r["realised_pl_sgd"] is None and r["unrealised_pl_sgd"] is None


def test_stock_pl_joins_every_row_and_equals_the_pair_where_both_are_known():
    for txns, price in (([_txn(qty_signed=100, price=10.0)], {10: 12.0}),
                        ([_txn(qty_signed=100, price=10.0, trade_date=D(2020, 1, 1)),
                          _txn(qty_signed=-100, price=15.0, trade_date=D(2021, 1, 1))], {}),
                        ([_txn(action="open/transfer_in", qty_signed=100, price=None)],
                         {10: 12.0})):
        r = _only(_fold(txns, price=price))
        assert "stock_pl_sgd" in r
        if r["realised_pl_sgd"] is not None and r["unrealised_pl_sgd"] is not None:
            assert r["realised_pl_sgd"] + r["unrealised_pl_sgd"] == r["stock_pl_sgd"]


def test_a_name_with_no_cost_at_all_knows_none_of_it():
    """Every entering unit unknown: the pair, the basis and the sum are all `not known`."""
    r = _only(_fold([_txn(account="CDP", action="open", qty_signed=15000, price=None)],
                    price={10: 1.0}))
    assert r["cost_known"] is False
    assert (r["avg_cost"], r["cost_basis_native"], r["cost_basis_sgd"]) == (None, None, None)
    assert (r["realised_pl_sgd"], r["unrealised_pl_sgd"], r["stock_pl_sgd"]) == (None, None, None)


def test_free_units_ship_a_measured_zero_basis_not_null():
    """AAPL's welcome gift. `free → 0.0` and `unknown → null` are the two halves the partition
    was drawn to separate, and this is the half that must not read as `not known`."""
    txns = [_txn(canonical_ticker="AAPL", account="Moomoo", action="open/transfer_in",
                 qty_signed=1, price=None, trade_date=D(2022, 12, 28))]
    r = _only(_fold(txns, price={10: 426.60}))
    assert (r["avg_cost"], r["cost_basis_native"], r["cost_basis_sgd"]) == (0.0, 0.0, 0.0)
    assert r["unrealised_pl_sgd"] == 426.60
    assert r["realised_pl_sgd"] == 0.0
    assert r["stock_pl_sgd"] == 426.60


def test_the_rollup_keeps_a_caveat_legs_stock_pl_and_says_it_could_not_split_it():
    """The pair going null must not delete money from /api/performance: the group carries the
    sum the caveat leg still knows, and names the part of it neither member reached, so the
    columns a page prints beside Net can say they are short rather than read as whole."""
    g = perf.rollup(_fold(CAVEAT_TXNS, price=CAVEAT_PRICE), "bucket")["cash"]
    assert g["realised_pl_sgd"] == 0.0 and g["unrealised_pl_sgd"] == 0.0
    assert g["stock_pl_sgd"] == CAVEAT_STOCK_PL
    assert g["unsplit_pl_sgd"] == CAVEAT_STOCK_PL


def test_the_rollup_ties_realised_plus_unrealised_plus_unsplit_to_stock_pl():
    """The identity that makes `unsplit_pl_sgd` checkable rather than a second opinion."""
    rows = _fold([_txn(qty_signed=100, price=10.0, trade_date=D(2020, 1, 1)),
                  _txn(qty_signed=-40, price=15.0, trade_date=D(2021, 1, 1))],
                 price={10: 12.0}) + _fold(CAVEAT_TXNS, price=CAVEAT_PRICE)
    for g in perf.rollup(rows, "bucket").values():
        assert round(g["realised_pl_sgd"] + g["unrealised_pl_sgd"]
                     + g["unsplit_pl_sgd"], 2) == round(g["stock_pl_sgd"], 2)


def test_a_group_with_nothing_unsplit_says_so_with_a_zero():
    """`unsplit` is an amount, not a flag: a group whose every leg split its pair reaches its
    stock P/L exactly, and a page keys its marker off that zero."""
    g = perf.rollup(_fold([_txn(qty_signed=100, price=10.0)], price={10: 12.0}), "bucket")["cash"]
    assert g["unsplit_pl_sgd"] == 0.0


# ---------------------------------------------------------------------------
# The fold's silent fallbacks, each now said out loud. The ledger audit's "the fold emits no
# warning" invariant is what turns these into a red run on a real book.
# ---------------------------------------------------------------------------

def _warnings(caplog, fn):
    with caplog.at_level(logging.WARNING, logger="portfolio.performance"):
        out = fn()
    # the package's modules log as `portfolio.performance.<module>`; any of them counts
    return out, [r.getMessage() for r in caplog.records
                 if r.name.startswith("portfolio.performance")]


def test_a_held_security_with_no_price_row_warns(caplog):
    """No `price` row folds the holding at a market value of zero — the whole cost basis read
    as unrealised loss — so the fold says so rather than ship `mv_sgd: 0` quietly."""
    r, msgs = _warnings(caplog, lambda: _only(_fold([_txn(qty_signed=100, price=10.0)])))
    assert r["price"] is None and r["mv_sgd"] == 0.0
    assert r["unrealised_pl_sgd"] == -1000.0
    assert any("D05 has no price row" in m for m in msgs), msgs


def test_a_priced_or_closed_security_does_not_warn_about_price(caplog):
    txns = [_txn(qty_signed=100, price=10.0),
            _txn(canonical_ticker="O5RU", security_id=11, qty_signed=100, price=1.0),
            _txn(canonical_ticker="O5RU", security_id=11, action="sell", qty_signed=-100,
                 price=1.2, trade_date=D(2021, 1, 1))]
    _, msgs = _warnings(caplog, lambda: _fold(txns, price={10: 12.0}))
    assert not any("no price row" in m for m in msgs), msgs


def test_a_dividend_with_no_position_warns_and_is_left_out_of_income(caplog):
    """The Dividends tab counts every `dividend` row; Holdings income counts only the ones that
    land on a (bucket, security) position. One that lands nowhere is named, not lost."""
    divs = [{"account_id": 1, "security_id": 10, "pay_date": D(2021, 6, 1), "gross": 50},
            {"account_id": 1, "security_id": 99, "pay_date": D(2021, 6, 1), "gross": 7}]
    r, msgs = _warnings(caplog, lambda: _only(_fold([_txn(qty_signed=100, price=10.0)],
                                                   divs=divs, price={10: 10.0})))
    assert r["income_native"] == 50.0
    assert any("1 dividend row(s) on security_id(s) [99]" in m for m in msgs), msgs


def test_an_undated_row_warns_that_it_is_folded_as_today(caplog):
    """The fold dates an undated row `today`; /api/return drops it. Both engines keep their
    rule — the disagreement is what gets said."""
    txns = [_txn(qty_signed=100, price=10.0), _txn(qty_signed=10, price=11.0, trade_date=None)]
    r, msgs = _warnings(caplog, lambda: _only(_fold(txns, price={10: 12.0})))
    assert r["units"] == 110.0
    assert any("1 undated txn/dividend row(s) ['D05']" in m for m in msgs), msgs


def test_a_dated_book_does_not_warn_about_dates(caplog):
    _, msgs = _warnings(caplog, lambda: _fold([_txn(qty_signed=100, price=10.0)],
                                              price={10: 12.0}))
    assert not any("undated" in m for m in msgs), msgs


# --------------------------------------------------------------------------------------
# ticker_xirr — one XIRR per name, over every listed leg's flows pooled
# --------------------------------------------------------------------------------------

def _two_bucket_d05(cpf_price: float | None = 20.0):
    """D05's shape: one name held in the cash and the CPF bucket, bought at different times."""
    return [_txn(qty_signed=100, price=10.0, trade_date=D(2020, 1, 1)),
            _txn(account_id=2, account="CPF", funding_bucket="cpf", qty_signed=100,
                 price=cpf_price, trade_date=D(2022, 1, 1))]


def test_a_name_in_two_buckets_pools_its_flows_into_one_xirr():
    """Holdings' ticker row needs the IRR of the merged flows, which no mean of the two legs'
    rates is. Every leg carries the one pooled figure; each keeps its own `xirr` beside it."""
    rows = _fold(_two_bucket_d05(), price={10: 30.0})
    cash, cpf = (next(r for r in rows if r["bucket"] == b) for b in ("cash", "cpf"))
    pooled = xirr([(D(2020, 1, 1), -1000.0), (D(2022, 1, 1), -2000.0),
                   (TODAY, 3000.0), (TODAY, 3000.0)])
    assert pooled is not None
    assert cash["ticker_xirr"] == cpf["ticker_xirr"] == round(pooled, 4) == 0.2827
    assert cash["xirr"] > cash["ticker_xirr"] > cpf["xirr"]
    assert cash["ticker_xirr"] != round((cash["xirr"] + cpf["xirr"]) / 2, 4)


def test_a_leg_its_own_gate_refuses_nulls_the_pooled_xirr():
    """A leg whose units entered unpriced has no XIRR of its own, and pooling past it would be a
    rate on a book without its money: the name's figure is null, the other leg's own survives."""
    rows = _fold(_two_bucket_d05(cpf_price=None), price={10: 30.0})
    cash, cpf = (next(r for r in rows if r["bucket"] == b) for b in ("cash", "cpf"))
    assert cpf["xirr"] is None
    assert cash["xirr"] is not None
    assert cash["ticker_xirr"] is None and cpf["ticker_xirr"] is None


def test_a_days_old_lot_beside_a_long_held_one_still_pools():
    """The span gate is the pool's, not each leg's: a lot too new to annualise alone has no
    `xirr` of its own, but the name's flows span years and still solve."""
    rows = _fold([_txn(qty_signed=100, price=10.0, trade_date=D(2020, 1, 1)),
                  _txn(account_id=2, account="CPF", funding_bucket="cpf", qty_signed=100,
                       price=20.0, trade_date=TODAY - dt.timedelta(days=10))],
                 price={10: 30.0})
    cash, cpf = (next(r for r in rows if r["bucket"] == b) for b in ("cash", "cpf"))
    assert cpf["xirr"] is None
    pooled = xirr([(D(2020, 1, 1), -1000.0), (TODAY - dt.timedelta(days=10), -2000.0),
                   (TODAY, 3000.0), (TODAY, 3000.0)])
    assert pooled is not None
    assert cash["ticker_xirr"] == cpf["ticker_xirr"] == round(pooled, 4)


def test_a_name_in_one_bucket_pools_to_its_own_xirr():
    r = _only(_fold([_txn(qty_signed=100, price=10.0)], price={10: 12.0}))
    assert r["ticker_xirr"] == r["xirr"] is not None
