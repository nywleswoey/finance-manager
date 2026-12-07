/**
 * The two rotation gates, the card list and the spending drill, in one spec of their own.
 *
 * Each sets its own viewports — 390x844 and then 844x390 — so it runs once, in the `rotation`
 * project, rather than once in every viewport project with the others skipped. The project's
 * 390x844 is the starting point the rotation begins from, which is why it is the design width.
 */
import { expect, test } from "@playwright/test";
import { openView } from "./support/app.js";
import { drill, drilled } from "./support/drill.js";

test("a rotated phone gets its table back without a reload", { tag: "@shell" },
  async ({ page, baseURL }) => {
    // The gate that separates a live `matchMedia` from a read at mount, which is what
    // `Holdings.jsx` does with the same query for its footnote — and the difference is
    // deliberate there: that one seeds state the user then owns. This one *is* the layout,
    // and 844x390 is a real phone that has left the tier by turning sideways.

    await openView(page, baseURL, "Spending › Transactions");
    await expect(page.locator(".main .cards")).toHaveCount(1);
    await expect(page.locator(".main table")).toHaveCount(0);

    await page.setViewportSize({ width: 844, height: 390 });
    await expect(page.locator(".main .cards")).toHaveCount(0);
    await expect(page.locator(".main table")).toHaveCount(1);

    await page.setViewportSize({ width: 390, height: 844 });
    await expect(page.locator(".main .cards")).toHaveCount(1);
    await expect(page.locator(".main table")).toHaveCount(0);
  });

test("the whole drill survives a rotation, in both directions", { tag: "@spending" }, async ({ page, baseURL }) => {
  // 390x844 and 844x390 are the two orientations the ticket names, and they are on opposite
  // sides of the tier: a rotated phone is 844px wide, so it has left the phone block and must
  // get the nested table back — with the drill still open, without a reload, and without
  // re-fetching. This is the same gate `cards.spec.js` holds for its own hook, driven through
  // a structure that has state in it.

  await drill(page, baseURL);
  await expect(page.locator(".main .cards > .rowcard")).toHaveCount(drilled().length);
  await expect(page.locator(".main table")).toHaveCount(1);

  await page.setViewportSize({ width: 844, height: 390 });
  await expect(page.locator(".main .cards")).toHaveCount(0);
  await expect(page.locator(".main table")).toHaveCount(2);
  await expect(page.locator(".main table table tbody tr")).toHaveCount(drilled().length);

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator(".main .cards > .rowcard")).toHaveCount(drilled().length);
  await expect(page.locator(".main table")).toHaveCount(1);
});
