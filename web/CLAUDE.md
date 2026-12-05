# Frontend

**The definition of done for anything you change under `web/src` is the suite: `make test-web` and `make lint-web`**,
from the repo root. Locally, run your module's slice: `make test-web MODULE=portfolio` (or `networth`,
`spending`) runs that product's tests plus the `@shell` ones; CI runs all of them, and so does `make test`.
Change something outside `web/src/modules/` (navigation, stylesheet, shared components) and run the whole
suite. Every test carries exactly one of those four tags — see `tests/support/tags.js`; a new table is one
entry in `tests/support/tableRegistry.js` plus its `RESPONSIVE.md` row. [`TESTING.md`](TESTING.md) beside this file says what it runs, what each spec
claims, and what none of them can.

**[`../RESPONSIVE.md`](../RESPONSIVE.md) covers what the suite cannot assert** — real notch
behavior, Safari's focus-zoom, whether a tap target is comfortable. Read it before changing
layout, not after; it's a human checklist, not a second test suite.

Nothing else about the suite is repeated here on purpose — this file points, it does not restate.
