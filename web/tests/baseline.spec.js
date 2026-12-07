/**
 * The viewport suite: ten named viewports x thirteen views, asserting the geometric
 * gates a human currently checks by eye against `RESPONSIVE.md`.
 *
 * THE SEAM. One, and it already existed: the HTTP API boundary, intercepted in the
 * browser. Everything above it — real Chromium, real layout engine, real media-query
 * evaluation — is the application under test. Everything below it is committed fixtures
 * derived once from the live database. This is the same substitution shape the backend
 * suite uses at the persistence boundary, one layer down.
 *
 * WHAT THIS FILE ASSERTS. The gates that are true of *every* view at *every* viewport, and
 * nothing else: that the view rendered from fixtures at all, that nothing computes to
 * `position: fixed`, and the horizontal-overflow ratchet. It began as the baseline the
 * mobile-responsive work was measured against — green against the code as it stood, before
 * any layout change landed, so that "desktop is unchanged" was an assertion somebody could
 * check — and every pattern that landed since took its gates to its own spec rather than
 * here: the pin to `pinned.spec.js`, the cards to `cards.spec.js`, the drawer to
 * `shell.spec.js`, the tier to `tablet.spec.js`, the 44px tap floor and 16px form controls to
 * `tap.spec.js`.
 *
 * THE 44PX TAP FLOOR AND THE 16PX FORM CONTROLS ARE NOT ASSERTED HERE: `tap.spec.js` gates
 * both, as a sweep of everything the page renders. How they landed is recorded under "Not
 * built yet (landed)" in RESPONSIVE-HISTORY.md.
 *
 * WHAT THIS SUITE CANNOT CHECK, EVER. A green run is not "verified on a phone":
 *
 *   - iOS focus-zoom on form controls. This is Safari-on-iOS behaviour and the bundled
 *     WebKit build is not it. The entire 16px-input decision rests on an unverified
 *     assumption here — the least-verified claim in the whole effort.
 *   - Safe-area insets. Chromium reports `env(safe-area-inset-*)` as 0 at every
 *     viewport, in both orientations. The shell prototype had to fake them. Nothing
 *     here can tell you whether content clears a notch, or whether the background
 *     paints under the home indicator with no seam.
 *   - Touch-target comfort and nested-scroll feel. 44px is measurable; whether a target
 *     is comfortable, and whether two nested scroll regions feel confusing rather than
 *     merely being geometrically fine, are subjective by construction. There are two
 *     places for this rather than one since the tablet tier: the drawer at 390x844, where
 *     the floor applies and measures 44px, and the drawer at 844x390, where it
 *     deliberately does not and measures 39px.
 *   - Every open call. An open call changes a decision rather than failing a check —
 *     whether the recurring-spend monitor wants a redesign rather than a reflow, whether
 *     any phone list needs a row cap, whether SecurityDetail's transaction history reads
 *     as cramped. None of those are assertions.
 *
 * The manual checklist therefore shrinks rather than dies: it keeps those items and the
 * open calls — and nothing else; the observations sit beside it in RESPONSIVE-HISTORY.md.
 * The sweep reconciled it against this suite, so a gate written there is one a person
 * genuinely has to run.
 *
 * ONE GATE IS SCOPED. The horizontal-scroll gate applies below 1024px to every view, and at
 * 1024px and up to every view except the four in `HSCROLL_WIDE_EXEMPT` — `HSCROLL_GATE_APPLIES_BELOW`
 * says why. Where it applies the gate is `expect(overflow).toBeLessThanOrEqual(0)`. It used to be a table of measured defects
 * (`hscroll-baseline.js`) that the ratchet lowered over eight slices; since the ratchet reached zero every
 * number was zero, and the table is gone.
 *
 * NO SCREENSHOTS. Geometry and structure only, nowhere in this suite. `inventory.spec.js`
 * asserts that.
 */
import { expect, test } from "@playwright/test";
import { HSCROLL_GATE_APPLIES_BELOW, VIEWPORTS } from "./viewports.js";

import { tagOf } from "./support/tags.js";
import { VIEWS, fixedPositionedElements, loadApp, mainPaneOverflow } from "./support/app.js";

const viewportOf = (projectName) => VIEWPORTS.find((v) => v.name === projectName);

/**
 * The views the horizontal-scroll gate does not hold for at 1024px and up. Each one has a table
 * wider than the pane at a desktop width, and the pinned-column pattern is out of scope there
 * (`viewports.js` says why). Any other view that starts overflowing above 1024px fails this gate.
 */
const HSCROLL_WIDE_EXEMPT = new Set([
  "Portfolio › Holdings",
  "Portfolio › Transactions",
  "Portfolio › SecurityDetail",
  "Spending › Transactions",
]);

for (const view of VIEWS) {
  test(`${view.name} — universal gates`, { tag: tagOf(view.name) }, async ({ page, baseURL }, testInfo) => {
    const vp = viewportOf(testInfo.project.name);
    const seam = await loadApp(page, baseURL);

    try {
      await view.open(page);
    } catch (e) {
      // A view that will not settle is almost always a hole in the fixtures rather than
      // a layout problem: the call 404s, the component catches into an error state, and
      // the anchor never appears. Say so, because "locator was not visible" sends you
      // looking in the wrong place entirely.
      if (seam.unmatched.length) {
        throw new Error(
          `${view.name} never finished rendering, and these API paths had no committed ` +
          `fixture:\n  ${seam.unmatched.join("\n  ")}\n` +
          `Capture them with \`make capture-web-fixtures\`, or fix the route table.\n\n` +
          `Original failure: ${e.message}`, { cause: e }
        );
      }
      throw e;
    }

    // Soft assertions: one page load per view per viewport, and every gate reported
    // rather than only the first to break. Reloading the app once per gate would triple
    // the suite's wall clock to tell you less.

    await test.step("served entirely from committed fixtures", async () => {
      // A precondition for every measurement below it: an unmatched call means the view
      // rendered an error state, and an error state passes geometric gates for the wrong
      // reason. The external list being empty is also how "no Google identity script
      // loads" is checked — the mocked session endpoint satisfies the auth gate, so the
      // login screen, which is the only thing that loads Google's script, never renders.
      expect.soft(seam.unmatched, "API paths with no committed fixture").toEqual([]);
      expect.soft(seam.external, "cross-origin requests (Google Identity Services included)")
        .toEqual([]);
    });

    await test.step("nothing computes to position: fixed", async () => {
      // True today only because the app has no fixed chrome at all. It is asserted now
      // so the phone shell — a drawer and a scrim, both absolutely positioned inside a
      // `100svh` flex shell rather than fixed to the viewport — cannot quietly become
      // fixed positioning later and strand content under the browser toolbar.
      expect.soft(await fixedPositionedElements(page)).toEqual([]);
    });

    await test.step(`main pane horizontal overflow (gated below ${HSCROLL_GATE_APPLIES_BELOW}px, and above it outside the named wide views)`,
      async () => {
        // `.main`, not the page — see `mainPaneOverflow` for why the page version of
        // this criterion can never fail.
        const overflow = await mainPaneOverflow(page);
        expect.soft(overflow, "no .main element found").not.toBeNull();
        testInfo.annotations.push({
          type: "main-overflow",
          description: `${vp.name} · ${view.name} · ${overflow}px`,
        });
        if (vp.width >= HSCROLL_GATE_APPLIES_BELOW && HSCROLL_WIDE_EXEMPT.has(view.name)) return;

        expect.soft(
          overflow,
          `.main overflows by ${overflow}px at ${vp.name}. The gate is <= 0. ` +
          `If it went up, something got wider.`
        ).toBeLessThanOrEqual(0);
      });
  });
}
