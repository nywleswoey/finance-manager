# Cost basis, Net, breakeven and the holding contract — history

Moved out of `BACKEND.md`: which pull request or spec section brought each rule in, a defect that
was fixed, and the figures read off past books. Nothing here is a rule; `BACKEND.md` holds what is
true now. Sections follow `BACKEND.md`'s headings. "The spec" is issue #143, and a § number is one
of its sections.

## Cost basis sources

The CDP-row precondition came in with #146. The case was H78, held only at FSM: its
`cdp_cost_lot` row, attached by ticker alone, counted the broker's own priced buy a second time.

## Cost truth is a partition of units

- On the 548-row book the partition summed to gross units in on all 73 of 73 positions. The
  totals are under the live-book readings below.
- `unknown == 0` would have deleted C38U's Net, which read 7,756.75 then. The live refusal set was
  ASTREA6B alone, and the caveat set S51 40.0%, SET 27.9% and C38U 7.5%.

## The four cell states

- #156 made the ticker detail page render all four states; #158 added the prose a refusal puts in
  the hero slot.
- The spec's §6 is the *has this stream ever existed* rule, and it names `income_sgd` on its first
  line.
- 61 of the live book's 73 legs shipped `options_pl_sgd` null then.
- The one cent `pl_sgd` sits off its components is the spec's §14 measurement.
- Four legs were doubted on the live book then, and keeping their stock P/L in the group total
  left every group net unchanged to the cent.

## `income_sgd` converts at the dividend's currency

It used to convert the summed gross once, at the security's rate. On an SGD-quoted name that
is 1:1, so a EUR payment was counted as SGD. Measured then, at that write-up's FX:

| ticker | currencies | `income_sgd` shipped | true SGD | short by |
|---|---|---:|---:|---:|
| UD1U | EUR + SGD | 12,735.80 | 17,870.29 | **5,134.49** |
| SET | SGD + EUR | 10,653.40 | 10,960.48 | **307.08** |

Those gaps moved `net_pl_sgd`, Holdings' Net, `/api/performance`'s groups, the Overview
headline, the detail hero, `breakeven_price` and `return_pct`.

Tiger's SET and CWBU rows were SGD already, so they were not part of the EUR-conversion gap.

## Peak capital-at-risk, and the one percentage

- Rule 1: reading `close_date` naively put one name at +348.9%.
- Rule 3: omitting CDP quantity from `buy_qty` inflated one peak 3.5×.
- Across the 58 non-optioned legs carrying an XIRR, lifetime and annualised return differed by a
  median 20 points and up to 367, and two names read a negative rate beside a five-figure
  positive Net.
- The settled peaks are under the live-book readings below.

## Two verdicts on two axes, and Net on the wire

- #130's rule read the legs with `every()`; summing the ticker's counts superseded it. No live
  name had the diverging shape then.
- The spec's §8 measured `cost_known` false on six positions — ASTREA6B, AAPL, HMN, AMZN and the
  emptied predecessors C31 and 0P00006FYT — and of those only ASTREA6B refuses. The six predate
  §7's redefinition of `cost_known` (false only when every entering unit is unknown).
- Rounding: §14 named UD1U, 00468, 01310, 01523 and 00101, reading `pl_sgd` against its own
  components; against Net — options included — the book then drifted on 00010, BABA, PLTR, RIVN
  and 00788.
- A caveat leg whose every unit is unknown, inside a group, was zero-instance on the live book as
  read then.
- Breakeven: UD1U read 0.3564 against an avg cost of 0.4166. The tolerance's worked figures were
  0.36 on F34's 7,200 units and 0.14 on 9CI's 2,700. #201 made `Breakeven` print `free of cost`,
  with no figure, for a value at or below zero.
- `return_pct` used to divide #152's inline `Σ pl_sgd + Σ options_pl_sgd`. Dividing the shipped
  Net instead moved no existing field on any row of the live book.

## `GET /api/holding?ticker=X` — the whole-ticker contract

- #153 built the endpoint to the spec's §2–§3 and §16–§17. It dropped the `bucket` parameter
  rather than making it optional, and deleted a hardcoded bucket→accounts literal that had left
  any account it did not list missing from the page.
- The spec says a summed field is "null only when every leg is null"; that was written when a
  closed leg shipped null. Since #149 a leg's null means only *not known*, which is why the rule
  is *any* leg.
- Several legs holding zero units between them was zero-instance on the live book as read then.
- #164 made 0P00006FYT's switch carry fire, emptying it.
- #155 added `is_leg`'s fourth clause. Before it, ASTREA6B's 15,000 units, entered and left at an
  unrecorded cost, failed every entry point at once. Measured on the live book then, the clause
  added exactly one row, and the spec's §13 ruling on husks was untouched by it. #155 also
  recaptured the holding fixture without `&bucket=`.

## The dated carry, `bounded`, and provenance

- #164 introduced the carry's leg.
- `bounded` is the spec's §12, and the emptied predecessor its §13.
- `tiles kept` on the ceiling direction was one of #158's open calls; the rule that nulls C38U's
  cost basis is #148's.
- A `lower` carry meeting unknown-cost units was #158's other open call before it was guarded. No
  live name was in that state (9CI has no unknown units).
- As read on the live book then: 9CI `bounded`/lower, C38U `bounded`/upper, 0P0001OOJG `hero`
  with `bound: null`; no numeric field on any row moved.
- Under #153 ASTREA6B failed `is_leg` like a husk; #155 made the rule ask about unknown entering
  units as well.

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
