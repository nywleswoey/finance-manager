# Frontend verification — history

Pull-request numbers, dated measurements and the real-device log behind `TESTING.md`, which holds what the suite runs and claims. Agents do not need this page to change code; read it for why a rule exists or what a past change measured.

Its "Not built yet" section — rules decided and never built — is **empty** since #44, and an entry
belongs there the moment that stops being true.

## What the suite is

It is annotated rather than asserted because the alternative was worse: until #111 the reader
measured the `<table>` element as a stand-in for the missing cell, and a table's computed
`position` is `static`, so the sweep failed CI intermittently on a pin nothing had touched.

#35 fixed the endpoint, and the key is asserted here now, against the fixture's own `groups`
rather than a literal: those strings are `<Bar dataKey>`s, so a group that renders under a
different name is a group whose bar drew nothing.

Since #155 it also carries the Net column's own rules, because they are the same kind of claim.

`tests/bucket-split.spec.js` — **the bucket split under the hero, and the breakeven price** (#157,
#143 §5).

A single-bucket page has no column head, so the figure renders there as a right-aligned subheading
over the rows — a claim about the column below it and never a row in it — which is why that page's
gate asserts the line **is** present and sits in no `.ledger-row`, while #157's no-header rule
stays with the plain-ledger test above it over the same ticker list rather than being restated
beside it. The rest: every open column quotes one and a closed column quotes none (the drop is one
condition, the units, so the Total column and the single-bucket page decide it the same way); a
column that cannot price its units reads the ledger's `not known`; a price at or below zero reads
`free of cost` with no figure (#201); and a **bounded** Net marks the price with the glyph
`src/modules/portfolio/bound.js` takes from `net_verdict` (`portfolio/performance/verdict.py`).

The avg cost and the breakeven both carry the **ticker's currency symbol** (#208), in every
column.

One viewport; phone layout is #160's.

What it owns is the grid, so it stops at 640: below that the split is #160's stacked blocks and
`phone-layout.spec.js` measures the same ticker at every phone viewport.

`tests/phone-layout.spec.js` — **the ticker detail page's phone tier** (#160), at the phone
viewports, over every captured holding (each ticker x 360 / 390 / 430 / 639 — the "24 layout x
state combinations" plus the tier's last pixel).

`tests/hero.spec.js` — the **ticker detail page's hero Net, the reconciliation ledger that proves
it, and the five position tiles** (#156).

`tests/unknown-book.spec.js` — **what the ticker detail page says when the book does not know**
(#158): the refusal (prose in the hero slot, no bottom line, five tiles, no subtotal under any
label), the caveat (tiles `not known`, one `Stock P/L` row, the bottom line kept, the Net's
sentence then the percentage's, adjacent), no capital (percentage, span and peak absent together,
no reason in the copy) and the bound in both directions plus the exact carry that still discloses.
The bound's "tiles kept" on the CEILING direction: proven on the floor (9CI keeps its `avg_cost`
and cost basis) and not provable on the ceiling, because the only `upper`-bounded name (C38U)
still carries doubted units and #148's partition rule correctly nulls a cost basis pooled
averaging would have invented; trigger is the first ceiling-bounded name whose units are all
costed.

The page used to fold that total itself with a `close_date` truthy test, but
`portfolio/options.py`'s `_is_open()` is the one authority on open-vs-realised and an
expired-worthless short leg is realised with `close_date: null` — so the fold dropped every one of
them, ~S$54,818 across 52 legs on the PLTR fixture, flipping the figure from a S$52,989 gain to a
S$1,828 loss (#144). Since #156 the figure is a reconciliation line rather than a tile and these
gates follow it there; the dividends half of the file is **gone**, because it asserted the
dividend total summed the rows on screen and §1 of the spec kills both of this page's client-side
reductions — `hero.spec.js` gates the replacement for both streams at once.

**Since #159 it also carries the three history tables' own gates**, here rather than in the two
pattern files because each is a claim about *which field a cell reads*, not about width.

**Both sides of the crossover are served here now.** It was five snapshots against a ceiling of
six, so the capture held the sparse side; the ceiling is five since #155 and the history is six,
so the capture holds the dense side and the sparse one has no fixture — the flip this file always
said was coming.

## Two things to know before you touch the suite

Eight lowerings in, `.grid2`'s track floor became `minmax(min(420px, 100%), 1fr)` under #44 and
every number was zero, so the table is gone and `baseline.spec.js` asserts `<= 0` directly.
