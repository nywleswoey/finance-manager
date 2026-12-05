"""One router per product, matching web/src/modules/{portfolio,networth,spending}/.

  portfolio  /api/overview, positions, performance, holding, dividend*, transactions, return,
             options, accounts. Also `_cache` (memoised fold; main's refresh clears it) and
             `ticker_ledger`
  networth   /api/networth/*: items, snapshots CRUD, latest, composition
  spending   /api/spending/*: summary, trends, transactions, recurring, classify/*

Handlers call the domain package and shape JSON; no arithmetic lives here. A domain
module is called as an attribute (`recurring.add`), so a stub goes on that module. A name
bound in the routes module (`session_scope`, `perf_all`) is patched there, not on `server.main`.
"""
