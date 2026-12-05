# finance-manager

Personal investment-portfolio + net-worth + spending platform. See [README.md](README.md) for
what it does and how to run it; [docs/](docs/) for domain glossary, runbooks, and archived
plans.

## Constraints agents must not break

- **Python is not an installable package.** Everything runs with `PYTHONPATH=.` (Makefile,
  pytest, CI, scripts). Do not add packaging.
- **`server.main:app` is the one FastAPI app.** `api/index.py` is the Vercel entrypoint — it
  re-exports `server.main:app` and must never move or rename that symbol. `vercel.json`'s cron
  hits `/api/cron/refresh-prices` on the same app.
- **Alembic lives in `migrations/`**, driven by `alembic.ini` (`script_location =
  %(here)s/migrations`). `env.py` imports `portfolio.config` and `portfolio.models.Base`. Don't
  move `migrations/` or `portfolio.models`. The models must describe exactly what the migrations
  create: CI runs `alembic check` on a freshly migrated DB (pg tests build from the models).
- **`make ingest-all`** delta-ingests every source (brokers, spending, prices, net-worth
  snapshots); idempotent. See the README table for per-source commands.
- **Frontend and HTTP routes are split by product; the domain package is not.**
  `web/src/modules/{portfolio,networth,spending}/` and `server/routes/{portfolio,networth,
  spending}.py` match; `portfolio/` stays one package (kernel + all three products) — see
  [docs/runbooks/BACKEND.md](docs/runbooks/BACKEND.md) before proposing that split.
  `server/main.py` is the composition root only: app object, middleware, `auth_gate`,
  health, StaticFiles mount (last). The price refresh (UI POST + Vercel cron GET) is
  `server/refresh.py`; the PostHog proxy is `server/posthog_proxy.py`. `main` re-exports
  symbols tests and `scripts/audit_ledger.py` import from it (`_cache`, `ticker_ledger`,
  `NwValueIn`, `performance`); those live in `server/routes/`, not in `main.py`.
  `_is_spending` is defined in `server/main.py`. All three product routers carry their
  prefix (`/api`, `/api/networth`, `/api/spending`) and declare bare paths. A handler's monkeypatched dependency (e.g. `perf_all`, `session_scope`)
  must be patched on the `server.routes.*` module that defines it, not on `server.main`. Lazy
  in-handler imports
  (ruff E402, ignored repo-wide) break real import cycles, not accidental ones.
- **`make test` is the definition of done** (= `make lint` + `make test-py` + `make test-web`,
  CI's lint and test steps; CI alone also runs `scripts/sync_requirements.py --check` and the
  models-vs-migrations `alembic check`). Lint is correctness-only on both sides: ruff's pinned rule set plus isort
  (`ruff check --fix .` sorts imports), eslint in `web/eslint.config.js` (no formatter, on
  purpose: the Playwright inventory spec reads source text).
- **Tests share scaffolding; don't re-copy it.** [tests/conftest.py](tests/conftest.py) restores
  `settings` after every test and provides `client` (gate bypassed), `owner_client` (real
  cookie gate), `auth_settings`, `no_db`; SQLite sessions and the alembic-only
  `current_position` view SQL are in `tests/sqlitetest.py`, Postgres-only SQL goes in
  `tests/*_pg.py` via `tests/pgtest.py`; build/ modules import as `build.<name>` (a real package).
  `tests/pgtest.py`'s throwaway `portfolio_test` database is schema'd from `Base.metadata.
  create_all`, not alembic - it only adds missing tables, never a column added to an
  existing one by a later model change, so a `*_pg.py` run against a `portfolio_test` left
  over from before such a change fails every test in the affected class with an "UndefinedColumn"
  error. Safe fix: drop that one database (same server, `_test`-suffixed, never the app's) and
  let the next run recreate it.
- **ADR [0001](docs/adr/0001-do-not-unify-twr-and-performance.md): do not unify
  `performance/` and `twr.py`.** They're deliberately separate engines; they share only
  `portfolio/xirr.py` and the flow classifier `portfolio/flows.py` (a gift is an external
  contribution to the return rates but zero cost to the profit).
- **One "today": `ingestion.prices.sg_today()` (SGT)** — price rows, the fold and the option
  parser use it. Nullable-field helpers (`num`, `rounded`, `cents`, `iso`, `nulls_last`) live
  in `portfolio/nullable.py`, FX is `portfolio/money.py` (`rate_to_sgd`, `to_sgd`, `convert`)
  and SQL→dicts is `db.fetch_dicts`; don't re-spell them per module. Each package's
  `__init__.py` docstring is its module map; keep it current when adding a module.
- **`portfolio/sgx.py`'s `CPF_SRS_SGX_NAMES`** is the one curated ticker→exact-SGX-legal-name
  table (`ingestion.dividend_announcements._candidate_names` and
  `build/fetch_cpf_srs_dividends.py`'s `SEC` both read it): SGX's corporate-actions API matches
  only the exchange's own registered name, which a broker statement's harvested
  `security.name`/`security_alias` routinely lacks the corporate suffix of (SBS Transit →
  `SBS TRANSIT LTD`) — add a ticker here, not a hand-added alias, when a held SG security's
  `dividend_announcement`/`dividend_announcement_component` rows never populate.
- **`web/src/modules/portfolio/dividendSplit.jsx`** is the one owner of the dividend split /
  component-identification UI (editor, Normal/Special picker, the four payment lists) — both
  the Dividends tab and the Holdings → ticker screen's "Dividend split / identification" card
  import it rather than keeping a second copy; the ticker screen's lists are
  `/api/dividend-yields`' own arrays filtered client-side by ticker, not a second endpoint.
- **`docs/archive/`** holds historical/superseded docs (old plans). **`archive/`** at repo root
  holds retired AIDLC process trees (`aidlc-docs/`, `.aidlc-rule-details/`, `.wayfinder/`) kept
  for history, not live process — do not treat them as the active workflow or documentation
  home. The `SECURITY-NN` codes cited in `server/` are defined in DEPLOY.md § Security
  register; add a line there before citing a new one.

- **Playwright reuses whatever already listens on its preview port** (`reuseExistingServer`
  outside CI; default 4173). With several worktrees open that can be another checkout's build,
  so tests run against stale code. Set `PREVIEW_PORT` to a port you have checked is free.
- **`web/src`'s `<table>` count is tracked by hand.** `inventory.spec.js` asserts the exact
  count; `pinned.spec.js`'s `PINNED` array and `cards.spec.js`'s `CARDED` array each enumerate
  every table's responsive pattern (pin column, column count, `cardsBelow`) per view, in DOM
  order. Adding or removing a `<table>` needs all three updated, plus `RESPONSIVE.md`'s
  per-view row — see that doc's "Per-view gates" table. A `position: sticky` identity column
  can visibly let go for the last few pixels of horizontal scroll if that column's own content
  makes it wide relative to the table (seen with a yield table's full security-name column);
  capping that cell's width and setting `whiteSpace: "normal"` (overriding the sheet's blanket
  `nowrap`) fixes it. Committed Playwright fixtures (`web/tests/fixtures/api/`) are derived
  from the live docker DB by `scripts/capture_web_fixtures.py` and are never hand-edited; to
  add one new endpoint's fixture without dragging the whole suite's data forward (and risking
  unrelated geometry drift), capture against a disposable Postgres container restored from a
  `pg_dump` of the shared DB (never migrate the shared DB itself), then keep only the new
  fixture file(s) and their `manifest.json` entries, `git checkout --` everything else the
  recapture touched.
- **`docker-compose.yml`'s `container_name: portfolio_db` is global, not worktree-scoped.**
  The file pins the compose project `name: portofolio` (why: comment there), so `docker compose
  up -d` from any checkout attaches to that same container and volume — there is no
  per-worktree isolation. Never run `make db-up`/`reset`/`migrate`/`sync-from-prod` for real in a
  throwaway worktree without first checking `docker ps` for a container named `portfolio_db`
  that predates your session; test destructive DB targets against your own plain `docker run`
  containers (distinct name, distinct port) instead.
- **No per-worktree `.env.local` is needed.** The Makefile's `ENV_FILE` macro resolves it once:
  an explicit `ENV_FILE` (make var or env) wins, else `./.env.local` in the current checkout,
  else the one real `~/personal/portofolio/.env.local`. `ENV_LOCAL`/`NEON_ENV` (used by `api`,
  `app`, `sync-from-prod`) read through it. Never read, print, or commit that file's contents;
  test resolution with a throwaway fake file in a temp dir instead.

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
