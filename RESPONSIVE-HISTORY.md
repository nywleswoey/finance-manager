# Responsive verification checklist — history

Moved out of `RESPONSIVE.md`: measurements recorded once, the real-device log, and decisions already closed. Nothing here is a rule; `RESPONSIVE.md` holds what is true now.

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

## Open calls (closed)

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
`archive/.wayfinder/tickets/015-touch-targets-type-scale.md`, absent from `styles.css` for five tickets —
**landed as #47** and are gated by `tap.spec.js`, which is a sweep of everything the page renders
rather than a list of selectors, because a named-selector gate is exactly what could not notice
them. What each view carried before it landed is in that issue; the numbers are not repeated here,
since a checklist that keeps its own history stops being a checklist.

`.grid2`'s `minmax(420px, 1fr)` track floor — the last horizontal overflow below 640, shared to the
pixel by five views — **landed as #44** as `minmax(min(420px, 100%), 1fr)`, and the
pane-overflow gate in `baseline.spec.js` is `<= 0` at every gated viewport and every view.
What the five identical rows turned out to be hiding is in `RESPONSIVE.md`'s Traps.
