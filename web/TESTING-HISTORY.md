# Frontend verification — history

Moved out of `TESTING.md`: what the suite used to do and the measurements that led to the current gates. Nothing here is a rule; `TESTING.md` holds what the suite does now.

## What the suite is

`tests/security-detail-options.spec.js`:

The page used to fold that total
itself with a `close_date` truthy test, but `portfolio/options.py`'s `_is_open()` is the one
authority on open-vs-realised and an expired-worthless short leg is realised with
`close_date: null` — so the fold dropped every one of them, ~S$54,818 across 52 legs on the PLTR
fixture, flipping the figure from a S$52,989 gain to a S$1,828 loss (#144).

The dividends half of that spec was deleted, and it was right about something:
`income_sgd` used to add native amounts across payment currencies, 5,134.49 short on
UD1U and 307.08 on SET at that write-up's FX.

## Two things to know before you touch the suite

**The pane-overflow gate is `<= 0`.** It used to be `tests/hscroll-baseline.js`, a list of
defects the suite ratcheted down so it could run green on day one. Eight lowerings in,
`.grid2`'s track floor became `minmax(min(420px, 100%), 1fr)` under #44 and every number
was zero, so the table is gone.
