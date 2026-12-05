# Responsive verification checklist — history

Pull-request numbers, dated measurements and the real-device log behind `RESPONSIVE.md`, which holds the checklist itself. Agents do not need this page to change code; read it for why a rule exists or what a past change measured.

**That section held two entries and holds none** — the 44px tap floor and 16px form controls
landed as #47, which is what took universal gate 4 from one control to every control, and
`.grid2`'s track floor landed as #44, which took the pane-overflow gate to zero.

## Viewports

### The five things a real device has to answer

4. **Touch-target comfort at 44px**, wherever the floor landed — which since #47 is **every
   control in the eleven fully-responsive views**, not only the navigation.

## Universal gates

4. Whether 16px actually suppresses Safari's zoom is still the least-verified claim in the whole
   effort — but it is no longer also the narrowest. *(Until #47 the rule protected exactly one
   control, and this gate said so.)*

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

The five items above need a device this repo cannot drive. Record the run here rather than leaving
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

## Open calls

- ~~`SecurityDetail`'s transaction history~~ — **closed by #160: stays B, measured.** 19 rows
  (PLTR) is 2,569px of cards at 390 against a table capped at `60svh`, and the page is 3,987px
  against ~11,600 if the options table were cards too. Fixture measurements at 390; the live
  book's are within a few hundred px (F34 5,000 here vs 4,126 live). 3,987px is what the page
  measures now; #160 was written against 3,947px and the page has moved since.
- `cd web && npx playwright test` (what `make test-web` runs after the build) reported a passing
  suite in 8.5m on 2026-09-19 on a macOS (Darwin 25.6.0) developer laptop, including #160's new
  per-viewport `phone-layout.spec.js` and its narrowed `split-width.spec.js`. It is a single run,
  not an average, and it was taken while #160 was still in review, before its last rounds moved
  those two test files — so re-measure with `make test-web` before deciding the call on it.

## Not built yet

The 44px tap floor and 16px form controls — decided in
`archive/.wayfinder/tickets/015-touch-targets-type-scale.md`, absent from `styles.css` for five
tickets — **landed as #47** and are gated by `tap.spec.js`, which is a sweep of everything the
page renders rather than a list of selectors, because a named-selector gate is exactly what could
not notice them.

`.grid2`'s `minmax(420px, 1fr)` track floor — the last horizontal overflow below 640, shared to
the pixel by five views — **landed as #44** as `minmax(min(420px, 100%), 1fr)`, and the
pane-overflow gate in `baseline.spec.js` is `<= 0` at every gated viewport and every view.

## Traps

- **Narrower than it reads, and #47 is the proof**: only the *declared* property is out of reach.
- #44 has since collapsed that floor, so the arithmetic no longer forces the decision either; it
  stands anyway, because a drilldown that renders in place inside a category card is a card inside
  a card inside a grid track, and the layout was rejected on that as well as on width.
- **Rows that agree to the pixel are evidence of a shared cause and are not proof of a single
  one.** `Portfolio › Overview`, `Options`, `Net Worth` and both `Spending` views read 74 / 44 / 4
  / 0 / 8 / 0 / 0 across all seven gated viewports for four tickets, and #44 was filed on that
  agreement.
- `.grid2`'s 420px is **~100px optimistic against real data**, and **#44 did not change that** —
  `SpendOverview`'s Top Line Items card needs **519px** with the live DB's longest subcategory
  name. #44 was filed expecting this to be worth 40px at 640 on `Spending › Overview` and asked
  for it to be measured rather than assumed — measured, it is **zero**, and has been since the
  tablet tier; `baseline.spec.js`'s pane-overflow gate is where it went.
- `styles.css`'s `max-width: 1023.98px` — written **three times** there since the bucket split's
  track floor (#157) joined the pin's block and the editors' `.contained`, each in a block of its
  own, because they are three claims about one width and a ticket that takes the pin to desktop
  must move one without the others — and `tests/viewports.js`'s `PIN_TIER_BELOW` /
  `PIN_TIER_EDGE`.
- **The spend trend's third rung is unavoidable, and it lands at 844×390.** #100 asks for 4 → 2 →
  1 with no third rung; the 185px floor and 14px gap deliver that at nine of the ten viewports and
  draw **three panels and an orphan** at the rotated phone, where the card is **754px** inner —
  the phone navigation shell at a 844px width, which is exactly the viewport the ten-viewport list
  exists to catch, because a naive sweep never sees it. **It is not a wrong constant.** The card's
  inner width is 298 · 328 · 350 · 368 · 544 · 577 · 754 · 810 · 990 · 1150 across the ten, and a
  search of every floor from 100 to 320 against every gap from 8 to 24 finds **no pair** that
  avoids a three-track rung at all ten: the 204 pairs that do all draw **two ~118px panels at
  390px**, which is the one outcome #100 rules out by name (the chart stays at 390 as *one*
  column, at ~35px per point).
