import { expect } from "@playwright/test";
import { PHONE_TIER_BELOW } from "../viewports.js";
import { openView } from "./app.js";
import { readFixture } from "../fixtures/index.js";

/**
 * The one drill path the fixtures can walk, and it is not an arbitrary one: `Personal` is the
 * largest category of the default year and `Life/Health/Surgical Insurance` is the
 * 30-character subcategory name the fixtures exist to carry — the string that makes the
 * category table 413px and the top-line-items card 519px. Drilling anywhere else would test
 * the structure against the easiest row in the data rather than the hardest.
 *
 * `spending/transactions?…&group=Personal&subcategory=Life/Health/Surgical Insurance` is the
 * only drilled response the capture script recorded, so this is also the only path that
 * answers with rows rather than a 404 through the seam.
 */
export const CATEGORY = "Personal";
export const SUB = "Life/Health/Surgical Insurance";
export const drilled = () => readFixture("spending-transactions-drilled.json");

/** The subcategory row's own aggregate, as the summary states it — see `groupHeader` below. */
export const subTotal = () =>
  readFixture("spending-summary-2026.json").by_subcategory
    .find((r) => r.category === CATEGORY && r.subcategory === SUB).v;

const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/**
 * A level-one or level-two row, found by its own disclosure marker plus its name.
 *
 * Matched on the identity *cell* rather than on the row, because a row's text is its name
 * with three numbers run onto the end of it and nothing to anchor against. The marker is part
 * of the pattern here — `▸` shut, `▾` open, `·` for the rows that are not drillable — so
 * matching it also means this locator cannot accidentally find the "Personal Taxes"
 * subcategory when it is asked for the "Personal" category.
 */
export const rowFor = (page, name) =>
  page.locator(".main tbody tr").filter({
    has: page.locator("td.l").filter({ hasText: new RegExp(`^[▸▾] ${escapeRe(name)}$`) }),
  });

/** Open the view and drive all three levels: category, subcategory, transactions. */
export async function drill(page, baseURL) {
  await openView(page, baseURL, "Spending › By Category");
  await rowFor(page, CATEGORY).click();
  await expect(rowFor(page, SUB), "the category did not expand into its subcategories")
    .toHaveCount(1);
  await rowFor(page, SUB).click();
  // The third level is a fetch, so wait for whichever rendering this viewport gets rather
  // than for a timeout: the cards below the table on a phone, the nested rows above it.
  const landed = page.viewportSize().width < PHONE_TIER_BELOW
    ? page.locator(".main .cards .rowcard")
    : page.locator(".main table table tbody tr");
  await expect(landed.first(), "the drilled transactions never arrived").toBeVisible();
}
