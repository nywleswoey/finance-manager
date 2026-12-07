/**
 * A response for a url the view has moved on from is never shown.
 *
 * THE RULE, ONE SENTENCE. For any order of a view's url changing and its responses arriving,
 * `useGet` reads as loading or as the current url's response, never an earlier url's. The
 * Performance roll-up carries it: its select changes the url (`?by=market` to `?by=bucket`), and
 * the two groupings have no row label in common, so a row from the wrong response is visible.
 *
 * WHY IT IS HELD, NOT ASSERTED AFTER A LOAD. Every other spec lets responses arrive at once, so
 * dropping `useGet`'s live guard or its `key === url` comparison fails nothing there. Here each
 * response is held by the test and released in an order it chooses.
 *
 * THE ORDERS. Three events: the select change C, the market response RA, the bucket response RB.
 * RB cannot come before C, because the bucket request is made by C. That leaves the three orders
 * below; the bound is two urls and two responses.
 */
import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { mockApi } from "./support/app.js";

const fixture = (name) =>
  JSON.parse(readFileSync(new URL(`./fixtures/api/performance-${name}.json`, import.meta.url), "utf8"));
const BODY = { market: fixture("market"), bucket: fixture("bucket") };

const ORDERS = [
  ["C", "RA", "RB"],
  ["C", "RB", "RA"],
  ["RA", "C", "RB"],
];

async function holdPerformance(page, baseURL) {
  await mockApi(page, baseURL);
  const held = {};
  for (const by of ["market", "bucket"]) {
    let release;
    const gate = new Promise((resolve) => { release = resolve; });
    const requested = new Promise((resolve) => {
      page.route(`**/api/performance?by=${by}`, async (route) => {
        resolve();
        await gate;
        await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(BODY[by]) });
      });
    });
    held[by] = { release, requested };
  }
  return held;
}

const rowLabels = (page) => page.locator(".main tbody td.l").allTextContents();
const afterDelivery = (page) =>
  page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));

for (const order of ORDERS) {
  test(`Performance never shows the old grouping's rows: ${order.join(" then ")}`,
    { tag: "@portfolio" }, async ({ page, baseURL }) => {
      const held = await holdPerformance(page, baseURL);
      await page.goto("/");
      await expect(page.locator(".app")).toBeVisible({ timeout: 20_000 });
      await page.locator(".navitem", { hasText: /^Portfolio$/ }).click();
      await page.locator(".tab", { hasText: /^Performance$/ }).click();
      await held.market.requested;

      let changed = false;
      for (const event of order) {
        if (event === "C") {
          await page.locator(".main select").selectOption("bucket");
          await held.bucket.requested;
          changed = true;
        } else {
          const by = event === "RA" ? "market" : "bucket";
          held[by].release();
          await afterDelivery(page);
        }
        if (changed) {
          expect(await rowLabels(page), `after ${event}, rows of the superseded market response showed`)
            .not.toContainEqual(expect.stringMatching(/^(SG|HK|US|MY)$/));
        }
      }
      held.market.release();
      held.bucket.release();
      await expect.poll(() => rowLabels(page)).toEqual(
        expect.arrayContaining(Object.keys(BODY.bucket)));
      expect(await rowLabels(page)).toHaveLength(Object.keys(BODY.bucket).length);
    });
}
