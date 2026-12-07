# hl_small_capital: the perps paper books at 50, 100 and 200 USD on Hyperliquid

Pre-registered in `results/hl_small_capital_prereg.md`, re-registered on 2026-12-07 after lane 12064's first run (its
commits were lost in a merge conflict; its numbers are quoted there). Code: `lab.experiments.hl_small_capital`, tests
`tests/test_hl_small_capital.py`. Paper only: no book, size, executor or wallet changed. The part below the marker is
generated.

**Result (snapshot of 2026-12-07): no paper book fits 50 or 100 USD on Hyperliquid.** At 50 USD no position of any
book reaches the 10 USD minimum, even at 2x. funding_carry, perps_neutral, m4_perps and picks_ls_v2 never fit:
Hyperliquid does not list 12.7, 16.2, 16.5 and 4.9 % of their gross weight (CFG, MUBARAK, PORTAL, QNT). m4_hl_small
holds all 20 positions from 170 USD at 2x (340 at 1x; K1's formula 262) and fits 200 USD; scaled from its 36 paper
days that is 15.9 % a year in fees, spread and impact and 76.7 % a year in funding at 2x, a short record and not a
forecast. The first run (2026-12-01, lost) said 118 USD at 2x, about 12 % in costs and 79 % in funding; the smallest
weight of the day decides the need, so it moves with the book. Nothing is decided here; the owner decides.

<!-- generated below by lab.experiments.hl_small_capital; edit above this line only -->

Generated 2026-12-07T10:06:29+00:00. Hyperliquid lists 179 coins today (`free/perps_all/hyperliquid/listings.json`). Weights from each book's newest `paper/<book>/state.json`, costs, funding and return from its `journal.csv`, a year = sum over the rows x 365 / days (a short record, not a forecast). Trials: 20 hand, `hand:hl_small_capital:<book>:<50|100|200|need>`, counted once by id; pool 7,682.

## Verdict per book

| book | snapshot | positions | gross | unlisted on Hyperliquid | need 1x (USD) | need 2x (USD) | K1 minimum (USD) | verdict |
|---|---|---|---|---|---|---|---|---|
| funding_carry | 2026-12-07T05:45+00:00 | 24 | 1.02 | 12.7 % | never | never | 293 | never: unlisted |
| perps_neutral | 2026-12-07T06:15+00:00 | 42 | 0.87 | 16.2 % | never | never | 601 | never: unlisted |
| m4_perps | 2026-12-07T05:15+00:00 | 20 | 0.79 | 16.5 % | never | never | 315 | never: unlisted |
| m4_hl_small | 2026-12-07T06:00+00:00 | 20 | 0.95 | 0.0 % | 340 | 170 | 262 | fits 200 USD |
| picks_ls_v2 | 2026-12-07T05:30+00:00 | 20 | 0.84 | 4.9 % | never | never | never | never: unlisted |

funding_carry unlisted: CFG, MUBARAK, PORTAL.

perps_neutral unlisted: CFG, MUBARAK, PORTAL, QNT.

m4_perps unlisted: CFG, PORTAL, QNT.

picks_ls_v2 unlisted: QNT.

## Per capital and leverage

| book | USD | L | held | under 10 USD | kept share | gross USD | fees, spread, impact a year | funding paid a year | return a year |
|---|---|---|---|---|---|---|---|---|---|
| funding_carry | 50 | 1x | 0 of 24 | 21 | 0 % | 0.0 | 0.0 % | 0.0 % | 0.0 % |
| funding_carry | 50 | 2x | 0 of 24 | 21 | 0 % | 0.0 | 0.0 % | 0.0 % | 0.0 % |
| funding_carry | 100 | 1x | 0 of 24 | 21 | 0 % | 0.0 | 0.0 % | 0.0 % | 0.0 % |
| funding_carry | 100 | 2x | 7 of 24 | 14 | 36 % | 73.5 | 4.4 % | -13.9 % | 88.0 % |
| funding_carry | 200 | 1x | 7 of 24 | 14 | 36 % | 73.5 | 2.2 % | -6.9 % | 44.0 % |
| funding_carry | 200 | 2x | 18 of 24 | 3 | 82 % | 336.7 | 10.2 % | -31.8 % | 201.6 % |
| perps_neutral | 50 | 1x | 0 of 42 | 38 | 0 % | 0.0 | 0.0 % | n/a | 0.0 % |
| perps_neutral | 50 | 2x | 0 of 42 | 38 | 0 % | 0.0 | 0.0 % | n/a | 0.0 % |
| perps_neutral | 100 | 1x | 0 of 42 | 38 | 0 % | 0.0 | 0.0 % | n/a | 0.0 % |
| perps_neutral | 100 | 2x | 2 of 42 | 36 | 17 % | 29.5 | 1.4 % | n/a | 48.8 % |
| perps_neutral | 200 | 1x | 2 of 42 | 36 | 17 % | 29.5 | 0.7 % | n/a | 24.4 % |
| perps_neutral | 200 | 2x | 4 of 42 | 34 | 23 % | 79.8 | 1.9 % | n/a | 66.0 % |
| m4_perps | 50 | 1x | 0 of 20 | 17 | 0 % | 0.0 | 0.0 % | 0.0 % | 0.0 % |
| m4_perps | 50 | 2x | 0 of 20 | 17 | 0 % | 0.0 | 0.0 % | 0.0 % | 0.0 % |
| m4_perps | 100 | 1x | 0 of 20 | 17 | 0 % | 0.0 | 0.0 % | 0.0 % | 0.0 % |
| m4_perps | 100 | 2x | 3 of 20 | 14 | 22 % | 34.9 | 1.5 % | 2.3 % | 87.5 % |
| m4_perps | 200 | 1x | 3 of 20 | 14 | 22 % | 34.9 | 0.7 % | 1.1 % | 43.7 % |
| m4_perps | 200 | 2x | 11 of 20 | 6 | 66 % | 209.2 | 4.4 % | 6.8 % | 262.3 % |
| m4_hl_small | 50 | 1x | 0 of 20 | 20 | 0 % | 0.0 | 0.0 % | 0.0 % | 0.0 % |
| m4_hl_small | 50 | 2x | 0 of 20 | 20 | 0 % | 0.0 | 0.0 % | 0.0 % | 0.0 % |
| m4_hl_small | 100 | 1x | 0 of 20 | 20 | 0 % | 0.0 | 0.0 % | 0.0 % | 0.0 % |
| m4_hl_small | 100 | 2x | 12 of 20 | 8 | 69 % | 131.4 | 10.9 % | 52.9 % | 86.0 % |
| m4_hl_small | 200 | 1x | 12 of 20 | 8 | 69 % | 131.4 | 5.5 % | 26.4 % | 43.0 % |
| m4_hl_small | 200 | 2x | 20 of 20 | 0 | 100 % | 381.4 | 15.9 % | 76.7 % | 124.9 % |
| picks_ls_v2 | 50 | 1x | 0 of 20 | 19 | 0 % | 0.0 | 0.0 % | 0.0 % | 0.0 % |
| picks_ls_v2 | 50 | 2x | 0 of 20 | 19 | 0 % | 0.0 | 0.0 % | 0.0 % | 0.0 % |
| picks_ls_v2 | 100 | 1x | 0 of 20 | 19 | 0 % | 0.0 | 0.0 % | 0.0 % | 0.0 % |
| picks_ls_v2 | 100 | 2x | 1 of 20 | 18 | 6 % | 10.1 | 0.5 % | 0.0 % | 12.7 % |
| picks_ls_v2 | 200 | 1x | 1 of 20 | 18 | 6 % | 10.1 | 0.2 % | 0.0 % | 6.4 % |
| picks_ls_v2 | 200 | 2x | 19 of 20 | 0 | 95 % | 319.0 | 7.2 % | 0.0 % | 200.6 % |

## The paper record each line is scaled from

| book | rows | from | to | fees, spread, impact a year | funding paid a year | return a year | at the need (2x) |
|---|---|---|---|---|---|---|---|
| funding_carry | 43 | 2026-10-21 | 2026-12-07 | 6.2 % | -19.3 % | 122.6 % |  |
| perps_neutral | 44 | 2026-10-21 | 2026-12-07 | 4.1 % | n/a | 144.7 % |  |
| m4_perps | 45 | 2026-10-21 | 2026-12-07 | 3.3 % | 5.1 % | 198.9 % |  |
| m4_hl_small | 36 | 2026-10-30 | 2026-12-07 | 7.9 % | 38.4 % | 62.5 % | 170 USD: costs 15.9 %, funding 76.7 %, return 124.9 % |
| picks_ls_v2 | 62 | 2026-10-07 | 2026-12-07 | 3.8 % | 0.0 % | 105.5 % |  |

Funding: plus = paid, minus = earned; perps_neutral books its funding inside its return (n/a). Nothing is decided here; the owner decides.
