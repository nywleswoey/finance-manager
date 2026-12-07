# Cost basis, Net, breakeven and the holding contract — history

Moved out of `BACKEND.md`: a defect that was fixed and what it measured when it was found. `BACKEND.md` holds the rules.

## `income_sgd` converts at the dividend's currency

It used to convert the summed gross once, at the security's rate. On an SGD-quoted name that
is 1:1, so a EUR payment was counted as SGD. Measured then, at that write-up's FX:

| ticker | currencies | `income_sgd` shipped | true SGD | short by |
|---|---|---:|---:|---:|
| UD1U | EUR + SGD | 12,735.80 | 17,870.29 | **5,134.49** |
| SET | SGD + EUR | 10,653.40 | 10,960.48 | **307.08** |

Those gaps moved `net_pl_sgd`, Holdings' Net, `/api/performance`'s groups, the Overview
headline, the detail hero, `breakeven_price` and `return_pct`.

## Live-book readings, read off a 548-row ledger

These were asserted by eight tests in `tests/test_performance_live.py` (`test_the_book_totals`,
`test_the_caveat_set_and_the_refusal_set`, `test_the_two_free_lots_reproduce_their_component_sums`,
`test_how_many_legs_the_options_row_leaves`, `test_the_shapes_the_ticket_was_gated_on`,
`test_the_unsplit_amount_is_exactly_the_doubted_legs_stock_pl`,
`test_peak_capital_at_risk_reproduces_the_settled_figures` and
`test_no_capital_fires_on_the_windfalls_and_not_on_the_gift_that_wrote_puts`). Each gated on the
ledger having exactly 548 `txn` rows, and skipped otherwise. The ledger has 578 rows now, so those
tests ran nowhere and were removed. The readings are kept here, with the book they came from.

The book had 548 txn rows across 73 positions. The live invariant tests still run against whatever
book is loaded. The totals below are the 548-row reading adjusted for #199 moving Q01's 17,000
units from unknown to costed, not a fresh measurement.

- **Totals** (cost partition, units in): 1,574,652 in, 1,538,274 costed, 545 free, 35,833 unknown.
- **Caveat set** (costed, with unknown units, by unknown share): S51 40.00%, SET 27.86%, C38U 7.46%.
- **Refusal set** (`cost_known` false): ASTREA6B.
- **Free lots**: AAPL's and HMN's component sums are 427.82 and 144.57 SGD. Both have a cost basis
  of 0.0 and no options stream (`options_pl_sgd` null).
- **Cell shapes**: 61 of 73 legs have `options_pl_sgd` null. F34 has a cash and a CPF leg; its CPF
  leg reads basis 0.0, unrealised 0.0, realised 520.0. TSLA is closed with no units and a real,
  non-zero options stream.
- **Unsplit amount**: the sum of `unsplit_pl_sgd` equals the stock P/L of the costed legs that carry
  unknown units, to the cent.
- **Peak capital at risk**, read at FX USD 1.281 and HKD 0.1633 (the newest `fx_rate` rows then):

  | ticker | peak CAR (SGD) | on |
  |---|---:|---|
  | PLTR | 218,495.04 | 2024-01-02 |
  | D05 | 96,440.20 | 2020-03-16 |
  | TSLA | 94,473.75 | 2026-06-11 |
  | Q01 | 33,461.35 | 2020-02-27 |
  | O5RU | 55,137.42 | 2023-07-03 |
  | S51 | 1,767.92 | 2021-09-22 |
  | AAPL | 0.00 | none |

  O5RU is the one name whose settled amount (#143 §9) this build does not reproduce, and it is
  recorded rather than normalised. §9 rule 4 says the transfer-phantom correction takes it
  "79,972.84 -> 55,137.42" and that the peak "moves off the artifact onto a real plateau".
  55,137.42 is what a dated replay produces, on 2023-07-03, where the cash leg holds 37,800 units
  costing 49,335.42 beside an SRS leg of 5,802.00. The settled table's 39,986.42 is the series'
  value on 2019-12-28, exactly the CDP cost pool, before a 5,000-unit buy in 2020 and a 3,710-unit
  rights issue in 2023. It is also exactly half the withdrawn phantom, which is what halving the
  artifact gives rather than what recomputing the peak gives. The two statements in §9 disagree;
  this follows rule 4's own paragraph.
- **No-capital verdicts**: AAPL and HMN are `no_capital` among free-lot names. AMZN is `ok` with a
  positive return, because its put collateral was at risk.
