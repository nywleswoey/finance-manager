/**
 * The one list of every `<table>` under `web/src`, by view. `pinned.spec.js`, `cards.spec.js`
 * and `inventory.spec.js` all read this; adding a table is one entry here plus its view's row
 * in `RESPONSIVE.md`'s per-view table.
 *
 * `inventory.spec.js` compares this against the source file by file, so a `<table>` that is in
 * `web/src` and not here fails there with the file's name, and an entry with no table behind
 * it fails the same way.
 *
 * `tables` are the pattern-assigned tables in DOM order. `pin` is the first header's text
 * (the assertion that the right column got pinned; Performance's is the lowercase `{by}`),
 * and `cols` is the header count (no table drops a column; `null` where one column per year
 * grows with time). `cards` marks a table that is a card list below 640 and so not in the
 * DOM there, and describes that list: `rows` reads the committed fixture rather than the
 * DOM, because one card per row is a claim about the data, and `fields` is the size of the
 * key/value block under the hero. Cards read their table as `.main table` nth(index in the
 * visit's `tables`), so a view with `cards` has no `others` ahead of it.
 *
 * `tickers` is for the one view that is a page per security: no captured security renders
 * all of SecurityDetail's tables, so the sweeps open it once per ticker named, and a table's
 * own `ticker` says which page it is gated on. A table with no `ticker` renders on every one.
 * `TABLE_VISITS` below is that expansion, and `rows` takes the visit's ticker.
 *
 * `unrendered` tables are in the source but behind a conditional no committed fixture
 * reaches; they are annotated on every run rather than closed by inventing a row.
 * `others` carry no pattern: they fit at every width or sit inside an editor.
 */
import { readFixture } from "../fixtures/index.js";
import { capturedHolding } from "./app.js";

const P = "modules/portfolio/";
const N = "modules/networth/";
const S = "modules/spending/";

export const TABLE_VIEWS = [
  // Holdings arrives flat, grouped by ticker (#206); asset class is selected so the group
  // banner is on screen to be measured.
  { view: "Portfolio › Holdings", groupBy: "asset_type",
    tables: [{ file: `${P}Holdings.jsx`, pin: "Security", cols: 13 }] },
  { view: "Portfolio › Performance",
    tables: [{ file: `${P}Performance.jsx`, pin: "market", cols: 9 }] },
  {
    // The crosstab, then the Dividend Yield table (also pattern A, same "six
    // numbers-and-a-word per row" density as the breakdown beside it), then the `<year>
    // expected` per-holding breakdown, then the detail ledger — which the tablet tier
    // reached and which had been hiding behind an inline `{ maxHeight: 520, overflow: "auto"
    // }`: contained, so the pane ratchet read zero for this view, and unpinned, so scrolling
    // that box sideways at 640 lost the security name along with the date.
    view: "Portfolio › Dividends",
    tables: [
      { file: `${P}DividendsAnnual.jsx`, pin: "Bucket", cols: null },
      { file: `${P}DividendYield.jsx`, pin: "Security", cols: 6 },
      { file: `${P}DividendsProjected.jsx`, pin: "Security", cols: 6 },
      {
        file: `${P}DividendsDetail.jsx`, pin: "Date", cols: 8,
        // `rows.length`, not the fixture's `total`: the two are equal only because the flagged
        // filter is off, and the count the card title owes the missing header is the one on screen.
        cards: { what: "the payment ledger", rows: () => readFixture("dividend-details.json").rows.length, fields: 3 },
      },
    ],
  },
  { view: "Portfolio › Options",
    tables: [{ file: `${P}Options.jsx`, pin: "Underlying", cols: 8 }],
    others: [
      { file: `${P}Options.jsx`, what: "by-ticker — fits at every width (273px)" },
      { file: `${P}Options.jsx`, what: "by-type — fits at every width (261px)" },
    ] },
  {
    // Card-per-row on a phone, so at 390 there is one wrapper here and it is the options
    // ledger; from 640 up there are two and the options ledger is the *second*. That index
    // shift is why pinned.spec.js filters tables by viewport rather than counting per view.
    view: "Portfolio › Transactions",
    tables: [{
      file: `${P}Transactions.jsx`, pin: "Date", cols: 8,
      cards: { what: "the trade ledger", rows: () => readFixture("transactions.json").length, fields: 2 },
    }],
  },
  {
    // PLTR carries the longest options history in the fixtures and no dividends; UD1U carries
    // dividends and no options. Neither page mounts all three tables, so each is opened.
    view: "Portfolio › SecurityDetail",
    tickers: ["PLTR", "UD1U"],
    tables: [
      {
        file: `${P}securityHistory.jsx`, pin: "Date", cols: 9,
        cards: {
          what: "the transaction history",
          rows: (ticker) => capturedHolding(ticker).transactions.length, fields: 3,
        },
      },
      {
        file: `${P}securityHistory.jsx`, pin: "Date", cols: 7, ticker: "UD1U",
        cards: {
          what: "the dividend history",
          rows: (ticker) => capturedHolding(ticker).dividends.length, fields: 2,
        },
      },
      { file: `${P}securityHistory.jsx`, pin: "Contract", cols: 7, ticker: "PLTR" },
    ],
  },
  { view: "Net Worth", tables: [],
    others: [
      { file: `${N}NetWorth.jsx`, what: "the breakdown editor" },
      { file: `${N}NetWorth.jsx`, what: "history" },
    ] },
  {
    view: "Spending › Overview",
    tables: [{
      file: `${S}Overview.jsx`, pin: "Category", cols: 4,
      cards: {
        what: "top line items",
        rows: () => Math.min(14, readFixture("spending-summary.json").by_subcategory.length),
        fields: 0,
      },
    }],
  },
  // Levels one and two of the spending drill. Level three is not a table on a phone at all —
  // `drill.spec.js` owns that half, and the structure the two levels meet in.
  { view: "Spending › By Category",
    tables: [{ file: `${S}ByCategory.jsx`, pin: "Category", cols: 4 }],
    others: [{ file: `${S}ByCategory.jsx`, what: "level three's transaction list, above the card tier" }] },
  { view: "Spending › Classify", tables: [],
    others: [
      { file: `${S}Classify.jsx`, what: "the rules list" },
      { file: `${S}Classify.jsx`, what: "the uncategorised list" },
      { file: `${S}Classify.jsx`, what: "the rule modal's match table" },
    ] },
  {
    view: "Spending › Recurring",
    tables: [{ file: `${S}Recurring.jsx`, pin: "Merchant", cols: 7 }],
    unrendered: [{
      file: `${S}Recurring.jsx`,
      what: "Recurring.jsx's tracked monitor (11 cols, pin `Name`) — `/api/spending/recurring` " +
        "is `[]` in the committed fixtures, so the table is never mounted",
    }],
  },
  {
    view: "Spending › Transactions",
    tables: [{
      file: `${S}Transactions.jsx`, pin: "Date", cols: 6,
      cards: {
        what: "the spend ledger",
        rows: () => readFixture("spending-transactions.json").length,
        fields: 0,
      },
    }],
  },
].map((v) => ({ others: [], unrendered: [], ...v }));

/**
 * One page load per view, and one per ticker on a view with `tickers`: `title` names it, and
 * `tables` holds only the tables that page renders, so an index into them is an index into
 * that page's DOM.
 */
export const TABLE_VISITS = TABLE_VIEWS.flatMap((v) => (v.tickers ?? [undefined]).map((ticker) => ({
  ...v,
  ticker,
  title: ticker ? `${v.view} · ${ticker}` : v.view,
  tables: v.tables.filter((t) => !t.ticker || t.ticker === ticker),
})));

/** `<table>` count per source file (relative to `web/src`) the registry accounts for. */
export function registeredTablesByFile() {
  const counts = {};
  for (const v of TABLE_VIEWS) {
    for (const t of [...v.tables, ...v.unrendered, ...v.others]) {
      counts[t.file] = (counts[t.file] ?? 0) + 1;
    }
  }
  return counts;
}
