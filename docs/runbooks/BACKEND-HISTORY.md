# Cost basis, Net, breakeven and the holding contract — history

Moved out of `BACKEND.md`: a defect that was fixed and what it measured when it was found. `BACKEND.md` holds the rules.

## `income_sgd` converts at the dividend's currency

It used to convert the summed gross once, at the security's rate. On an SGD-quoted name that
is 1:1, so a EUR payment was counted as SGD. Measured then, at that write-up's FX:

| ticker | currencies | `income_sgd` shipped | true SGD | short by |
|---|---|---:|---:|---:|
| UD1U | EUR + SGD | 12,735.80 | 17,870.29 | **5,134.49** |
| SET | SGD + EUR | 10,653.40 | 10,960.48 | **307.08** |

Those gaps moved `net_pl_sgd`, Holdings' Net, `/api/performance`'s groups, the Overview
headline, the detail hero, `breakeven_price` and `return_pct`.
