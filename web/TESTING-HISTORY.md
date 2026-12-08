# Frontend verification — history

Moved out of `TESTING.md`: which pull request or spec section brought each gate in, what the suite
used to do, and the measurements that led to the current gates. Nothing here is a rule; `TESTING.md`
holds what the suite does now. Sections follow `TESTING.md`'s headings. "The spec" is issue #143,
and a § number is one of its sections.

## Start here

A sweep reconciled `RESPONSIVE.md` against this suite. Every gate that moved into the suite was
deleted from `RESPONSIVE.md`, which kept only what the suite cannot assert. Its "Not built yet"
section has been empty since #44.

## What the suite is

- `baseline.spec.js`: the fifth real-device gate arrived with the tablet tier, which put the
  navigation shell on a height guard.
- `tests/support/app.js`: the navigation shell landed before the tables and the charts, because the
  phone half of the whole suite opens its views through it. The phone shell was "below 640" until
  the tablet tier added the height guard.
- `unconditional.spec.js`: each of its gates moved out of `RESPONSIVE.md` when it moved in here.
- `shell.spec.js`: its first group has run at 844×390 since the height guard landed.
- `tablet.spec.js`: the sticky-identity gate is what found the sixth table. `Dividends`' detail
  ledger had been inside an inline 520px scroll box since long before the responsive work, so it
  never appeared in the pane ratchet and read as done.
- `tablet.spec.js`'s `empty-tbody` annotation: until #111 the reader measured the `<table>` element
  as a stand-in for the missing cell, and a table's computed `position` is `static`, so the sweep
  failed CI intermittently on a pin nothing had touched.
- `tap.spec.js`: both of its rules were decided in ticket 015, built for the navigation shell alone,
  and went unnoticed for five tickets, because every gate then asserted a selector somebody named.
  That is why the spec is a sweep.
- `pinned.spec.js`: six of its fifteen tables arrived with the tablet tier.
- `charts.spec.js`:
  - The stacked bar chart used to be the one surface it could not reach — its fixture was a 500 —
    so its key was source-grepped in `inventory.spec.js` instead. #35 fixed the endpoint and the key
    moved into `charts.spec.js`; the grep stayed for the charts no fixture happens to mount.
  - The key and the fill used to index one array at the same `i`, so the key-versus-fill assertion
    passed by construction while the donut two cards up — indexing a differently sorted payload —
    coloured Personal a different colour in the same viewport. That is what the one-palette gate
    was added for.
  - The trajectory gates came in when the two trajectory charts landed.
  - When the spend trend's footnote gate was written, a typed "two of three sources" was right on
    the live ledger of the day and wrong on the payload that shipped with it.
- `inventory.spec.js`: the `vh` gate was widened from `100vh` to any fraction when the rule modal's
  `6vh`/`84vh` became `svh`.
- `editors.spec.js`: five `[title]` attributes existed in the editors when their absence gate was
  written; a gate on those five would not have stopped a sixth.
- `ticker.spec.js`:
  - It was written for a defect: folding the raw fields read `unrealised_pl_sgd` for a ticker open
    in one bucket and closed in another and silently dropped the closed leg's realised result.
  - #155 added the Net column's rules to it.
  - Holdings' grouped subtotals used to be a sum of the listed rows.
  - When it was written, the detail page's hero, reconciliation block, tiles and refusal layout were
    left to the tickets that would build them.
- `bucket-split.spec.js` came in with #157, and its breakeven is the spec's §5. The no-header rule
  is #157's. #201 made a price at or below zero read `free of cost` with no figure, and #208 added
  the ticker's currency symbol.
- `phone-layout.spec.js` gates the ticker detail page's phone tier, which #160 built.
- `hero.spec.js` came in with #156.
- `unknown-book.spec.js` came in with #158. The partition rule that nulls C38U's cost basis is
  #148's. A `lower` carry meeting unknown-cost units was an open call before it was guarded, and no
  live name was both then.

`tests/security-detail-options.spec.js`:

The page used to fold that total
itself with a `close_date` truthy test, but `portfolio/options.py`'s `_is_open()` is the one
authority on open-vs-realised and an expired-worthless short leg is realised with
`close_date: null` — so the fold dropped every one of them, ~S$54,818 across 52 legs on the PLTR
fixture, flipping the figure from a S$52,989 gain to a S$1,828 loss (#144).

The dividends half of that spec was deleted, and it was right about something:
`income_sgd` used to add native amounts across payment currencies, 5,134.49 short on
UD1U and 307.08 on SET at that write-up's FX.

- #156 moved the Options P/L from a tile to a reconciliation line. The dividends half was deleted
  because it asserted the dividend total summed the rows on screen, and the spec's §1 removed both
  of the page's client-side reductions.
- #159 added the three history tables' gates.

`tests/composition.spec.js`: the capture once held five snapshots against a crossover ceiling of
six, so it held the sparse side. #155 set the ceiling to five while the history was six, so the
capture now holds the dense side and the sparse one has no fixture — the flip the file always said
was coming.

`tests/catalogue.spec.js`: the New Snapshot form used to render a frontend constant listing item
codes, so a fifteenth seeded item was invisible in the entry form and silently absent from every
snapshot typed. The constant listed exactly the fixture's fourteen codes in exactly its band order;
three of the file's seven tests would have passed against it.

`tests/fixtures/`: plausible-looking data is what produced the 415px-vs-519px error that made
fixtures necessary in the first place.

## Where the reasoning lives

The argued detail — every measurement, every rejected alternative — is in issue #13 and
`git show 9f745cf:archive/.wayfinder/map-mobile-responsive.md` and its tickets.

## Two things to know before you touch the suite

**The pane-overflow gate is `<= 0`.** It used to be `tests/hscroll-baseline.js`, a list of
defects the suite ratcheted down so it could run green on day one. Eight lowerings in,
`.grid2`'s track floor became `minmax(min(420px, 100%), 1fr)` under #44 and every number
was zero, so the table is gone.
