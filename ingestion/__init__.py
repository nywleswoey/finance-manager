"""DB loaders and market data. build/ turns statements into flat CSVs; this package puts them,
and live prices, into Postgres. Every loader is idempotent (dedup hash / duplicate-date skip)
and runs as `PYTHONPATH=. python -m ingestion.<module>`; `make ingest-all` runs them all.

  load                    build/ledger.csv + dividends.csv -> txn / dividend; its main() also
                          runs load_options and load_cdp_cost
  load_helpers            the loader primitives (`occ_hash`, `pdate`, `num` — None for blank,
                          unlike build's 0.0 — plus `maps`, `batch`, `upsert`)
  load_cash               build/cash_ledger.csv -> cash_txn, then classify.apply_rules
  load_cdp_cost           data/cdp-stocks/transactions.csv -> cdp_cost_lot
  load_options            reconciles the option legs build.parse_options reads (Tiger flex)
                          -> option_trade
  prices                  Yahoo prices + FX and the Endowus NAV. The one "today" is
                          `portfolio.clock.sg_today()`, not a name this module owns
  dividend_announcements  SGX-declared dividends -> dividend_announcement(_component)
"""
