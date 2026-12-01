# H1: HLP as the small account's parking place, result (2026-12-01)

Pre-registration: `results/hlp_history_prereg.md`. Code: `lab/experiments/hlp_h1.py`; raw series and numbers in `results/hlp_history.json`. One trial, `hand:hlp_h1:history`.

## Short answer

**Pass.** Over the last 24 months (2024-12-11 to 2026-12-01, 54 steps) HLP returned +15.2 % a year (band +5.9 % to +26.1 %), worst 30 days -0.7 %, BTC correlation -0.38; the last 12 months +10.1 % a year.

| rule | value | pass |
|---|---|---|
| annualised above 8 % (24 months) | +15.2 % | yes |
| 90 % band lower end above 0 | +5.9 % | yes |
| worst 30 days better than -10 % | -0.7 % | yes |
| BTC correlation below 0.3 | -0.38 | yes |
| last 12 months annualised above 8 % | +10.1 % | yes |

## Not judged

| window | from | to | steps | total | a year | worst 30 days | BTC corr |
|---|---|---|---|---|---|---|---|
| all | 2023-05-10 | 2026-12-01 | 102 | +369.0 % | +54.3 % | -2.5 % | -0.08 |
| 2023 | 2023-05-10 | 2023-12-27 | 21 | +100.6 % | +200.2 % | -2.5 % | -0.27 |
| 2024 | 2024-01-10 | 2024-12-18 | 27 | +52.0 % | +56.1 % | +0.4 % | -0.04 |
| 2025 | 2025-01-01 | 2025-12-24 | 27 | +18.7 % | +19.1 % | -0.7 % | -0.18 |
| 2026 | 2026-01-07 | 2026-12-01 | 24 | +9.8 % | +10.9 % | -0.5 % | -0.62 |
| JELLY, 2025-03-20 to 04-15 | 2025-03-26 | 2025-04-09 | 1 | +0.1 % | +1.5 % | n/a | nan |

Euro area inflation for comparison: 4 % a year. Steps dropped (value at or below 0 before): 1. Points are about 12 days apart, so a loss inside a step is not seen; the worst 30 days is a lower bound on the real dip.

## What follows

A proposal only: the capital allocator could park unallocated budget in HLP. That needs a deposit executor and the owner's yes; HLP locks a deposit for 4 days, and the tax treatment of vault income is unclear (a question for a tax adviser).
