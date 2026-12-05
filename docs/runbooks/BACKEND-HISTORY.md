# Cost basis, Net, breakeven and the holding contract — history

Pull-request numbers, dated measurements and the real-device log behind `BACKEND.md`, which holds the rules. Agents do not need this page to change code; read it for why a rule exists or what a past change measured.

## Cost basis sources

The CDP-row precondition is what #146 added: a ticker held only at a broker (H78, at FSM) can
still carry a `cdp_cost_lot` row, and attaching it by ticker alone counted the broker's own priced
buy a second time.

## The four cell states

The ticker detail page renders all four since #156 — `not known` in words, never a glyph and never
a tooltip; #158 lands the prose the hero slot itself needs.

`income_sgd` is named on the first line by #143 §6 and is **not** done: it still ships `0.0` on a
name that never paid a dividend.

## Two verdicts on two axes, and Net on the wire

- **Summed, not per-leg.** #130's `every()` rule is superseded: leg A costed-only beside leg B
  unknown-only is `refuse` by `every()` and `caveat` by summed counts, and one bucket with real
  cost is a Net that should stand.
- Of the six positions #143 §8 measured it false on — ASTREA6B, AAPL, HMN, AMZN and the emptied
  predecessors C31 and 0P00006FYT — only ASTREA6B refuses.

- `Breakeven` prints `free of cost` for a value `<= 0` and no figure (#201) — unless the Net is
  `bounded` `upper`, where `<= 0` reads `not known` instead.

**`return_pct` divides the Net that ships** — `Σ net_pl_sgd` over the ticker — and #152's inline
`Σ pl_sgd + Σ options_pl_sgd` is gone: one numerator, one definition.

## `GET /api/holding?ticker=X` — the whole-ticker contract

The detail page's one read, covering the ticker across **every** funding bucket (#153, spec #143
§2–§3, §16–§17).

- `realised` / `unrealised` / `stock_pl` / `cost_basis_*` / `invested_sgd` are null if **any**
  leg's is — the spec's "null only when every leg is null" was written when a closed leg shipped
  null; since #149 a leg's null means only *not known*, and a partial sum would ship a Realised +
  Unrealised short of the Stock P/L beside it.
- `/api/positions?closed=true` drops by the same `is_leg`, so a 404 is never a ticker Holdings
  lists. 0P00006FYT, emptied since its switch carry fires (#164), 404s the same way. **The fourth
  clause is the refusal (#155).** `invested_native: 0.0` means two different things — no money
  went in, or the amount is not recorded — and the first three clauses read the second as the
  first.

Frontend: the only caller and the fixture key lose `&bucket=`; the fixture itself is recaptured by
#155.

## The dated carry, `bounded`, and provenance

**The carry's leg (#164).** A carry costs the successor's pending arrivals in by the predecessor's
close — or, where none landed in time, the first `switch_in` after it, however many settlement
days later (0P00006FYT redeemed 2023-04-24; 0P0001OOJG's switch-in landed 2023-04-27).

**`bounded` — a split carry (#143 §12).** A predecessor with more than one `corporate_action` row
(`split_predecessors`, the `HAVING count(*) > 1` query over data — exactly one live:

- **Unevidenced (#158): `tiles kept` on the CEILING direction.** The criterion is proven on the
  floor — 9CI keeps `avg_cost: 3.73` and its cost basis — and cannot be shown on the ceiling: the
  only `upper`-bounded name is C38U, whose partition still doubts 500 units, so #148's rule nulls
  the cost basis rather than letting pooled averaging invent one. Recorded beside #158's other
  open calls in `web/TESTING.md`.
- **Guarded (was #158's open call): a `lower` carry meeting unknown-cost units.** What ships, and
  which way that Net runs:

**The emptied predecessor (#143 §13).** A husk fails `is_leg` — `/api/positions`' listing rule —
so Holdings never lists one, and `/api/holding` answers **404** by the same rule (`fold_ticker`
keeps no leg) rather than a summary that would read `hero` with a Net of zero. ASTREA6B used to
fail it too (#153) and no longer does (#155): it is a refusal, not a husk, and the rule now asks
about unknown entering units as well — so it lists with `net_pl_sgd: null` and its page is served.
