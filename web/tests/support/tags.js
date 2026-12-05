/**
 * Which product a browser test belongs to, so `make test-web MODULE=<name>` can run one
 * product's slice. Every test carries exactly one of these tags; `inventory.spec.js` fails on
 * a test with none.
 *
 * `@shell` is everything that is not one product: the navigation, the stylesheet's own rules,
 * the source-reading gates, and sweeps across all views. A module run includes it, because
 * a change inside one product can still break the shell around it.
 */
export const MODULES = ["portfolio", "networth", "spending"];
export const TAGS = [...MODULES, "shell"].map((m) => `@${m}`);

/** The tag of the product a view name like `Spending › Overview` belongs to. */
export function tagOf(viewName) {
  if (viewName.startsWith("Portfolio")) return "@portfolio";
  if (viewName.startsWith("Net Worth")) return "@networth";
  if (viewName.startsWith("Spending")) return "@spending";
  return "@shell";
}
