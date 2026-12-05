# `portfolio/` stays one package; import contracts hold the product boundaries

## Status

accepted

## Context

The frontend (`web/src/modules/{portfolio,networth,spending}/`) and the HTTP routes
(`server/routes/{portfolio,networth,spending}.py`) are split by product. The domain package
`portfolio/` is not: it holds the shared kernel (`config`, `db`, `models`, `money`, `nullable`,
`clock`, `card_sources`, `xirr`, `flows`) and the code of all three products. The package name
`portfolio` is also the first product's name, which makes it look like the odd one out and
invites a split into `portfolio/`, `networth/` and `spending/` packages.

`AGENTS.md` used to send agents to `BACKEND.md` for the reason it is not split. That page
documents cost basis and the holding contract; no revision of it ever stated the reason.

## Decision

Keep `portfolio/` as one package. Enforce the product boundaries as import contracts instead,
in `[tool.importlinter]` in `pyproject.toml`, run by `lint-imports` as part of `make lint-py`:

- imports point downward through `api | scripts`, `server`, `ingestion`, `build`, `portfolio`;
- `build` reads only the kernel, never a product module;
- spending modules and return-engine modules do not import each other;
- the kernel imports no product;
- `performance` and `twr` stay independent (ADR 0001).

`tests/test_module_maps.py` fails when a `portfolio` module is missing from every contract
list, so a new module cannot slip past them. Each package's `__init__.py` docstring is its
module map.

## Why not split

- The kernel is shared by all three products and is the only thing the others may import.
  Splitting would either duplicate it or add a fourth package they all import, which is the
  layout the contracts already describe, minus the churn of moving the package's modules and every
  import of them.
- `portfolio.models` and `portfolio.config` are named by `migrations/env.py` and `alembic.ini`;
  they cannot move without touching the migration setup.
- A package boundary only says "do not import across" when a tool checks it. The contracts check
  the same rule where it is needed, per module, with a failure message that names the import.

## Consequences

- A new product module is added to a contract list in the same change as the module
  (`tests/test_module_maps.py` fails otherwise).
- Cross-product code moves into the kernel, not into a product module another product imports.
- Revisit this if a product needs its own deploy or its own database; neither is true today.
