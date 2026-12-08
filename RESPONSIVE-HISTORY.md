# Responsive verification checklist — history

Moved out of `RESPONSIVE.md`: measurements recorded once, the real-device log, decisions already
closed, and the issues and pull requests behind each rule. Nothing here is a rule; `RESPONSIVE.md`
holds what is true now. After the first two sections, sections follow `RESPONSIVE.md`'s headings.

## Where the reasoning lives

The argued detail — every measurement, every rejected alternative — is in issue #13, in
`git show 9f745cf:archive/.wayfinder/map-mobile-responsive.md` and in that map's tickets.

## Observations

Record the value. These **cannot fail** — nothing here changes the work. Measured during this
reconciliation unless marked otherwise.

- **Rendered GSI button height at `size: "large"` — 40px.** Measured at 177.39 × 40px: the
  `role="button"` element GIS injects, with its inner pill at 38px. Chromium at 390×844 against the
  dev server on `localhost:5173`, which `DEPLOY.md` lists as an authorized JavaScript origin, with
  the network open and the session endpoint answered 401 — the suite's own seam aborts every
  cross-origin request, so it can never see this button. **40 is under 44, so the carve-out is
  load-bearing and stays written down.** Caveat kept honest: this is Chromium's render of Google's
  button, not iOS Safari's.
- **Seam under `viewport-fit=cover`, both orientations — NOT RECORDED.** Needs a real iPhone.
  Chromium reports every inset as 0 in both orientations, which the suite confirms rather than
  works around.
- **Whether iPadOS Safari focus-zooms form controls — NOT RECORDED.** Needs a real iPad. The spec
  assumes it does not, and keeps 16px inputs phone-only on that basis. This remains the
  least-verified claim in the whole map.
- **Holdings rows achieved — 10 portrait, 4 landscape. Re-measured after #47, and the portrait
  prediction is now MISSED by two.**
  Measured on the asset-class grouping, which was the default until #206 (Holdings now opens flat,
  by ticker, so its first screen has no group row).
  At **390×844**: **10** rows fully on screen (9 data + 1 group row), 11 counting the one cut by the
  fold — against a predicted 12–13. At **844×390**: **4** fully on screen (3 data + 1 group), 5
  counting the partial — against a predicted 4, unchanged. A data row is **60.5px** portrait and
  **52.5px** landscape; a group row **44px** and **36px**.
  **The two numbers differ because the tap floor is width-scoped**, which is the tier's own split
  showing up in a row count: 844 is not the phone tier, so a rotated phone gets the old 7px cell
  padding and the old row heights. Landscape did not change at all.
  Portrait did, and the prediction was wrong in both directions at once. 015 forecast a 44px pitch
  and 12 rows; the pitch it actually produces here is **60.5px**, because the pinned `Security` cell
  is two lines and 11px of padding is paid on both of them. The count was *met* before #47 for the
  same reason — the two-line cell made a row 52.5px without any pitch rule at all — so the earlier
  reading of "prediction met" was a coincidence of the wrong cause. **Two rows is the price of the
  floor on this screen**, and 015 stated the bill as 15 → 12 on a one-line cell.
  **10 was accepted rather than tuned away** — decided in #50, reasoned in the map's line for ticket
  015, which is where the two rejected alternatives are weighed. Recorded here because this entry is
  the measured value the map and tickets 013/015/020/022 now defer to; nothing in the build moved.
  At 844×390 the footnote disclosure is **open**, because `Holdings.jsx` reads its query by *width*,
  once, at mount — so the landscape count is with the footnote expanded, the harder case.
- **`SecurityDetail`'s `← Holdings` — 76.45 × 44px below the tier, 76.45 × 17px above it.** Recorded
  because the per-view table asserted it was "a ≥44px target" and **it was not**: a bare `<a>` with
  an `onClick` and no `href` is inline and had no box at all, so it measured 17px tall until #47 gave
  it `a.backlink` and the inline-flex. It is the one claim in this file the sweep found to be simply
  false rather than unbuilt. Above 640 it is still 17px, by the same decision that leaves a rotated
  phone with 39px drawer rows.
- **`Recurring`'s action column — 100.72px → 118.8px** below the tier, against 015's forecast of
  ~45px → ~88px. Right direction, wrong magnitude in both readings: the cell already carried more
  than the bare buttons, so the floor cost **18px** rather than the 43px predicted. Paid in scroll
  distance inside a pinned table, which is what the forecast said it would be.
- **The spend trend draws three panels and an orphan at 844×390, and only there.** The card is
  **754px** inner at that viewport against **809px** at the gated 1100 — narrower on a *wider*
  screen, which is the rotated phone's own contradiction showing up in a column count: 844×390
  takes the phone shell on the `(max-height: 500px)` guard so the 200px rail leaves the flow,
  but `.main`'s gutter follows **width**, so a 844px-wide pane keeps the 28px desktop padding
  it would have had with the rail. 754 holds three 185px tracks; 809 holds four.
  **Accepted rather than tuned away, and the arithmetic is why**: a floor big enough to make
  754 draw two makes 809 draw three, and 809 is the width the whole 185-over-220 decision turns
  on. The only other lever is a breakpoint, and the rule is specced not to add one. Recorded
  here because the ticket's "4 → 2 → 1 with no third rung" is true at nine viewports and not at
  the tenth; `charts.spec.js` asserts the orphan happens at **exactly** that named viewport, so
  a second one — or its disappearance — is a failure rather than a surprise.
- **The drawer's row height at 844×390 — 39px** (the dim `Settings` placeholder, since removed, was 37.5px), against **44px**
  for the same rows at 390×844. Predicted ~38px. This is the residual the tablet tier's height guard
  creates and the one place two of that tier's decisions pull against each other: the shell travels
  to a rotated phone on `(max-height: 500px)`, and the 44px floor stays behind `max-width` because
  44px targets are on the tier's "explicitly not done" list. Above WCAG 2.5.8's 24px floor, below
  the comfort target the same effort set for the same control in portrait. The comfort half is
  iPhone item 5. **Re-measured after #47 and still 39px**, which was the point of measuring it: that
  ticket gave a rotated phone every new rule for its *content* and none for its navigation.

## Real-device log

The five real-device items in `RESPONSIVE.md`'s "The five things a real device has to answer" need a device this repo cannot drive. Record the run here rather than leaving
it implied — an unrecorded device check is indistinguishable from one that never happened.

| # | item | device / OS | date | result |
|---|---|---|---|---|
| 1 | iOS focus-zoom on the tab picker at 390×844 | — | — | **not yet run** |
| 2 | notch and home-bar seam under `viewport-fit=cover`, both orientations | — | — | **not yet run** |
| 3 | Recurring's two nested scroll regions — does it confuse | — | — | **not yet run** |
| 4 | 44px comfort where the floor landed — since #47, every control in the eleven fully-responsive views | — | — | **not yet run** |
| 5 | 39px drawer rows at 844×390 — comfortable, or does the floor need the height arm | — | — | **not yet run** |
| 6 | *(observation)* does iPadOS Safari focus-zoom form controls — an iPad, not an iPhone | — | — | **not yet run** |

All five are an iPhone. **A sixth run wants an iPad**, and it is an
[observation](#observations) rather than a gate: whether iPadOS Safari focus-zooms form controls,
which is what the spec assumed when it kept 16px inputs phone-only.

## Viewports

- The list was nine viewports when it was written; 10, `desktop-wide`, was added later.
- 768 and 1000 were measured by hand at the tablet tier's landing, on the production build against
  the committed fixtures, and every view read **0** at both.

## Universal gates

- The list was eight items; the four in `RESPONSIVE.md`'s table moved to the suite.
- Before #47 the 44px floor covered only the navigation: the drawer in portrait, the app bar, the
  tab picker and the footnote disclosure. #47 took it to every control in the eleven
  fully-responsive views.
- Until #47 the 16px rule protected exactly one control, and gate 4 said so. #47 took gate 4 from
  one control to every control.
- Five `[title]` attributes existed in the editors when their absence gate was written; a gate on
  those five would not have stopped a sixth.

## Per-view gates

- `Portfolio › SecurityDetail`'s bucket split came in with #157 and was drawn for the phone by
  #160. Its breakeven is §5 of the spec, issue #143. `← Holdings` was 17px until #47 (Observations
  above).
- `Spending › Overview`'s stacked bar chart was unreachable while `/api/spending/trends` was
  captured as a **500**; **#35** fixed the endpoint, and the fixture now holds a real chart. The
  view's hscroll residual did not move — both charts are full-width cards holding percentage-width
  containers, and that number was always the `.grid2` track floor.

## Open calls

- **The suite's wall clock**, the cost side of whether 768 and 1000 deserve to be viewports: a
  suite ten deep at 8.5 minutes per full run. `cd web && npx playwright test` (what
  `make test-web` runs after the build) reported a passing suite in 8.5m on 2026-09-19 on a macOS
  (Darwin 25.6.0) developer laptop, including #160's new per-viewport `phone-layout.spec.js` and its
  narrowed `split-width.spec.js`. It is a single run, not an average, and it was taken while #160
  was still in review, before its last rounds moved those two test files.
- **The By Category drill's worst case**: "Dining Out" alone was 285 transactions in one year in
  the live DB, against the 16 the committed fixture drills into.

## Open calls (closed)

- `Options`' contract ledger — resolved to **A**, on the measurement that a 9-field card is 4 rows
  per screen against A's 12 — the same reasoning that rejected B for Holdings at 3. A's 12 was a
  forecast at 44px; the one A row measured is Holdings' at 60.5px, so read it as nearer 8. Four is
  on the rejected side either way, so the resolution stands — see [Observations](#observations).

- ~~`SecurityDetail`'s transaction history~~ — **closed by #160: stays B, measured.** 19 rows (PLTR)
  is 2,569px of cards at 390 against a table capped at `60svh`, and the page is 3,987px against
  ~11,600 if the options table were cards too. It stays on the reading job (a trade, not a
  column) and on the bound: 19 rows is the security's own history, where 73 option legs are not.
  Fixture measurements at 390; the live book's are within a few hundred px (F34 5,000 here vs
  4,126 live). 3,987px is what the page measures now; #160 was written against 3,947px and the
  page has moved since.

## Not built yet (landed)

**This section held two entries and holds none.** Both landed by measuring rather than by reading,
which is the only thing an unbuilt-rule list is really for.

The 44px tap floor and 16px form controls — decided in
issue #47, absent from `styles.css` for five tickets —
**landed as #47** and are gated by `tap.spec.js`, which is a sweep of everything the page renders
rather than a list of selectors, because a named-selector gate is exactly what could not notice
them. What each view carried before it landed is in that issue; the numbers are not repeated here,
since a checklist that keeps its own history stops being a checklist.

`.grid2`'s `minmax(420px, 1fr)` track floor — the last horizontal overflow below 640, shared to the
pixel by five views — **landed as #44** as `minmax(min(420px, 100%), 1fr)`, and the
pane-overflow gate in `baseline.spec.js` is `<= 0` at every gated viewport and every view.
#47 is what took universal gate 4 from one control to every control, and #44 is what took the
pane-overflow gate to zero. A rule like those two stayed unbuilt for five tickets because a
checklist listed it as a thing to eyeball. What the five identical rows turned out to be hiding is
under [Traps](#traps) below.

## Traps

- **The "show excluded" label's inline `fontSize: 13`**: #47 proved the trap narrower than it reads,
  when that label took `.taplabel`'s `min-height` and `display` from the stylesheet.
- **A pinned column is only useful if its column is an identity**: `SecurityDetail`'s options table
  used to lead with `Type` (`Put`/`Put`/`Call`), and was not pinnable until the merged `Contract`
  cell replaced it.
- **A nested `<table>` inherits its parent's width**: cards placed in the categories card were
  still ~386px in a 362px pane when `.grid2`'s track floor was a hard 420px and reached them there.
  **The tilde is deliberate and is its own small lesson**: this was written as 386 in
  `RESPONSIVE.md` and 388 in `ByCategory.jsx`, and by the time anyone noticed, the layout the number
  described had been rejected and could not be re-measured. #44 has since collapsed that floor, so
  the arithmetic no longer forces the decision either; it stands anyway, on the card-in-a-card
  reason `RESPONSIVE.md` gives.
- **Rows that agree to the pixel**: `Portfolio › Overview`, `Options`, `Net Worth` and both
  `Spending` views read 74 / 44 / 4 / 0 / 8 / 0 / 0 across all seven gated viewports for four
  tickets, and #44 was filed on that agreement. Four of them went to zero together when the track
  floor collapsed; `Net Worth` went to **38 / 8** and stopped, because it carried a second cause the
  shared number had been sitting on top of — `.nw-formhead`'s Date and Note are 176 and 177 wide
  against the 298px card a collapsed track hands them, so that row's own min-content is 367 and the
  pane took the difference. `flex-wrap: wrap` fixed it. The baseline then was a ratchet of
  per-view numbers, and the lesson was to fix before rewriting it.
- **`.grid2`'s 420px is ~100px optimistic**: #44 did not change that. #44 was filed expecting it to
  be worth 40px at 640 on `Spending › Overview` and asked for it to be measured rather than assumed
  — measured, it was **zero**, and had been since the tablet tier.
- **A comment mentioning `<table`**: a CSS comment explaining what the cards replace once pushed
  the count to 23 and failed `inventory.spec.js`.
- **`1024` written three times in `styles.css`**: the bucket split's track floor (#157) was the
  third, joining the pin's block and the editors' `.contained`.
- **`border-collapse: separate`**: `Dividends`' 2px total rule was declared on a `<tr>`, and moved
  to `.totalrow` on the cells.
- **An inline `max-height`**: `Options`' trades wrapper shipped its cap inline before it was
  `.selfscroll`.
- **`overflow-x: auto`**: `60svh` was first written in the phone block.
- **A table can be contained and still not pinned**: `Dividends`' detail ledger sat in an inline
  `{ maxHeight: 520, overflow: "auto" }` box, so it never overflowed `.main` and read as done
  through five tickets — while at 640 you scrolled it sideways and lost the identity column exactly
  as the untouched tables did.
- **The spend trend's third rung**: the 4 → 2 → 1 rule is #100's.
- **`<Legend>`**: `NetWorth` once shipped with no key at all, which "no legend" alone allowed.
