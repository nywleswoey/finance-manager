# finance-manager

Personal investment-portfolio + net-worth + spending platform. [README.md](README.md) says what
it does and how to run it; [docs/](docs/) holds the domain glossary, runbooks, ADRs and archived
plans.

## Checks that enforce the rules

`make test` is the definition of done: `make lint` + `make test-py` + `make test-web`, which is
CI's lint and test steps. `make lint-py` runs `scripts/sync_requirements.py --check`, as CI does;
CI alone also runs the models-vs-migrations `alembic check`. A failing check names the fix; do not re-derive it here.

- **Lint** is correctness-only, with the rule sets pinned in `pyproject.toml` and
  `web/eslint.config.js`; the exceptions are the web ban on effect hooks (`useEffect` and its
  siblings) outside `web/src/lib/hooks.js` and the comment rules below. There is no formatter, on purpose: the Playwright inventory spec reads
  source text. `ruff check --fix .` sorts imports.
- **Comments**: ruff `ERA001` and `FIX`, ESLint `no-warning-comments` plus the local rules in
  `web/eslint-rules/comments.js`, and `tests/test_comment_rules.py` reject commented-out code,
  TODO markers and pull-request numbers. A comment says why the code is as it is, or a constraint
  it keeps; never a restatement of the code or its history (history goes in a `-HISTORY.md` page).
- **Import direction and the "one today"**: `lint-imports` (contracts in `pyproject.toml`),
  ruff `PLC0415` (no lazy project imports, except the Anthropic SDK import in
  `portfolio/classify.py`) and `TID251` (use `portfolio.clock.sg_today()`, never `date.today()`).
- **Module maps**: `tests/test_module_maps.py`. Each mapped package's `__init__.py` docstring
  lists every module; add yours there, and a new `portfolio` module also to an import-linter list.
- **Types and dead code**: `pyright` and `vulture` (ignore rules in `[tool.vulture]`; per-line `# noqa: V1xx` for a deliberate exception).
- **Python tests**: `make test-py`. Postgres-only tests are `tests/*_pg.py` through
  `tests/pgtest.py`, skip without a server, and each run creates and drops its own database, so
  checkouts can test side by side. Fixtures and scaffolding are in `tests/conftest.py` and
  `tests/sqlitetest.py`; do not re-copy them.
- **Browser suite**: `make test-web`; locally run your module's slice,
  `make test-web MODULE=<portfolio|networth|spending>` (that tag plus `@shell`). CI and
  `make test` run all of it, and a `@shell` change (navigation, stylesheet, `web/src` outside
  `modules/`) runs the whole suite. Every Playwright test carries exactly one of `@portfolio`,
  `@networth`, `@spending`, `@shell`, and every `<table>` in `web/src` has one entry in
  `web/tests/support/tableRegistry.js`; `inventory.spec.js` fails naming the file otherwise.
  Each checkout serves its build on its own preview port.
- **Rule pages**: [web/TESTING.md](web/TESTING.md) (what the suite runs and claims),
  [RESPONSIVE.md](RESPONSIVE.md) (what it cannot assert; read before changing layout),
  [docs/runbooks/BACKEND.md](docs/runbooks/BACKEND.md) (cost basis, Net, `GET /api/holding`).
  Each holds only what is true now. The `-HISTORY.md` beside it holds the pull-request numbers,
  dated measurements, the real-device log and past behaviour, and `tests/test_comment_rules.py`
  fails on a pull-request number written back onto a rules page. A new `<table>` also needs its
  `RESPONSIVE.md` per-view row.

## Constraints no check enforces

- **Python is not an installable package.** Everything runs with `PYTHONPATH=.` (Makefile,
  pytest, CI, scripts). Do not add packaging.
- **`server.main:app` is the one FastAPI app.** `api/index.py` is the Vercel entrypoint: it
  re-exports `server.main:app` and must never move or rename that symbol. `vercel.json`'s cron
  hits `/api/cron/refresh-prices` on the same app.
- **Alembic lives in `migrations/`**, driven by `alembic.ini`. `env.py` imports
  `portfolio.config` and `portfolio.models.Base`; do not move `migrations/` or
  `portfolio.models`. The models must describe exactly what the migrations create.
- **`make ingest-all`** delta-ingests every source and is idempotent; the README table lists the
  per-source commands.
- **Frontend and HTTP routes are split by product; the domain package is not.**
  `web/src/modules/{portfolio,networth,spending}/` and `server/routes/{portfolio,networth,
  spending}.py` match; `portfolio/` stays one package (kernel + all three products), with the
  boundaries held by import contracts: [ADR 0002](docs/adr/0002-portfolio-stays-one-package.md).
- **`server/main.py` is the composition root only**: app object, middleware, `auth_gate`,
  health, StaticFiles mount (last). The price refresh is `server/refresh.py`, the PostHog proxy
  `server/posthog_proxy.py`. All three product routers carry their prefix (`/api`,
  `/api/networth`, `/api/spending`) and declare bare paths. `main` re-exports nothing:
  tests and `scripts/audit_ledger.py` import `_cache`, `performance` and `ticker_ledger` from
  `server.routes.portfolio`, and `NwValueIn` from `server.routes.networth`. `_is_spending` is defined in `server/main.py`. Monkeypatch a
  handler's dependency (`perf_all`, `session_scope`) on the `server.routes.*` module that
  defines it, not on `server.main`.
- **ADR [0001](docs/adr/0001-do-not-unify-twr-and-performance.md): do not unify
  `performance/` and `twr.py`.** They are deliberately separate engines; they share only
  `portfolio/xirr.py` and the flow classifier `portfolio/flows.py` (a gift is an external
  contribution to the return rates but zero cost to the profit).
- **Shared helpers have one home; do not re-spell them per module.** Nullable-field helpers are
  in `portfolio/nullable.py`, FX in `portfolio/money.py` (`rate_to_sgd`, `to_sgd`, `convert`),
  SQL to dicts is `db.fetch_dicts`, and today is `portfolio.clock.sg_today()` (SGT).
- **`portfolio/sgx.py`'s `CPF_SRS_SGX_NAMES`** is the one curated ticker to exact-SGX-legal-name
  table (`ingestion.dividend_announcements._candidate_names` and
  `build/fetch_cpf_srs_dividends.py`'s `SEC` read it). SGX's corporate-actions API matches only
  the exchange's own registered name, which a broker statement's `security.name` or
  `security_alias` often lacks the suffix of (SBS Transit is `SBS TRANSIT LTD`). When a held SG
  security's `dividend_announcement` rows never populate, add the ticker there, not an alias.
- **`web/src/modules/portfolio/dividendSplit.jsx`** is the one owner of the dividend split and
  component-identification UI; the Dividends tab and the Holdings ticker screen both import it.
  The ticker screen filters `/api/dividend-yields`' own arrays client-side, not a second endpoint.
- **A `position: sticky` identity column** can let go for the last few pixels of horizontal
  scroll when its content makes it wide; cap that cell's width and set `whiteSpace: "normal"`.
- **Committed Playwright fixtures (`web/tests/fixtures/api/`) are never hand-edited.**
  `scripts/capture_web_fixtures.py` derives them from the live docker DB. To add one endpoint's
  fixture, capture against a disposable Postgres restored from a `pg_dump` (never migrate the
  shared DB), keep only the new fixture file(s) and their `manifest.json` entries, and
  `git checkout --` everything else the recapture touched.
- **`docker-compose.yml`'s `container_name: portfolio_db` is global, not worktree-scoped.** The
  pinned compose project `name: portofolio` makes every checkout attach to the same container
  and volume. Before running `make db-up`/`reset`/`migrate`/`sync-from-prod` for real in a
  throwaway worktree, check `docker ps` for a `portfolio_db` that predates your session; test
  destructive DB targets against your own plain `docker run` containers (distinct name and port).
- **No per-worktree `.env.local` is needed.** The Makefile's `ENV_FILE` macro takes an explicit
  `ENV_FILE`, else `./.env.local`, else `~/personal/portofolio/.env.local`. Never read, print or
  commit that file; test resolution with a throwaway fake file in a temp dir.
- The `SECURITY-NN` codes cited in `server/` are defined in
  DEPLOY.md § Security register; add a line there before citing a new one.

## Engineering practices

_Distilled from pstack by Lauren Tan (MIT)._

- Make the smallest change that solves the problem. Delete dead code before adding new code.
- Settle the data shape and types before writing logic.
- Make illegal states unrepresentable. Give values that share a primitive type but mean different things their own types.
- Parse outside data once at the boundary into typed models, then trust those types inside. Outside data includes requests, JSON, environment, config and database rows.
- Keep domain rules in one structure, such as a table, enum or state machine, not in scattered conditionals.
- Inline wrappers that have one caller. Keep mutable state in the narrowest scope.
- When replacing an internal API, move every caller and delete the old one in the same change. Add no compatibility layer.
- Make scripts, jobs and migrations safe to run again after a partial run.
- Fix a bug where the system first went wrong. Add a guard only when the state it handles is legitimate.
- After two fixes built on one assumption fail, test that assumption directly before writing a third.
- For bulk or repeated edits, write a script or codemod instead of editing by hand.
- Before optimizing, record a baseline. Change one thing at a time and report the numbers before and after.
- Before trusting a measured number, repeat the run. Rule out that it measured something other than the change.
- When the same mistake recurs, prevent it with a type, lint, test or script, not another written rule.

## Maintaining this file

Keep this file for knowledge useful to almost every future agent session in this project.
Do not repeat what the codebase already shows; point to the authoritative file or command instead.
Prefer rewriting or pruning existing entries over appending new ones.
When updating this file, preserve this bar for all agents and keep entries concise.
