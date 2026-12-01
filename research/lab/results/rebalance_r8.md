# R8: rebalancing premium with bands, BTC, ETH and gold (result)

Pre-registered in `results/rebalance_r8_prereg.md`. Gold is GLD carried over days without a session. Verdict: **FAIL**.

## The rules (validation, band 10, 10 bps)

| rule | value | pass |
|---|---|---|
| band 10 CAGR minus hold CAGR at least 2% a year | +1.5% | no |
| 5th percentile of the block bootstrap difference above 0 | -15.1% | no |
| band 10 drawdown at most 5% deeper than hold | +5.3% | no |

Bootstrap of the CAGR difference: 5th -15.1%, median -0.1%, 95th +6.0%.

## Validation 2021-11-01 to 2026-10-31

| book | cost | CAGR | vol | Sharpe | max DD | rebalances a year | turnover a year | legs under 10 USD at 54 USD |
|---|---|---|---|---|---|---|---|---|
| hold | - | +5.5% | 31% | 0.33 | 54.7% | 0.0 | 0.00 | 0 of 0 |
| band05 | 10 bps | +7.6% | 40% | 0.38 | 60.1% | 6.2 | 0.79 | 93 of 93 |
| band10 | 10 bps | +7.1% | 39% | 0.37 | 60.1% | 1.6 | 0.40 | 24 of 24 |
| band15 | 10 bps | +5.8% | 38% | 0.34 | 59.2% | 0.6 | 0.22 | 8 of 9 |
| monthly | 10 bps | +8.0% | 39% | 0.39 | 59.3% | 12.0 | 0.95 | 180 of 180 |
| band05 | 80 bps | +7.1% | 40% | 0.37 | 60.4% | 6.2 | 0.77 | 93 of 93 |
| band10 | 80 bps | +6.8% | 39% | 0.36 | 60.2% | 1.6 | 0.40 | 24 of 24 |
| band15 | 80 bps | +5.6% | 38% | 0.33 | 59.3% | 0.6 | 0.22 | 8 of 9 |
| monthly | 80 bps | +7.3% | 39% | 0.38 | 59.7% | 12.0 | 0.94 | 180 of 180 |

## Before 2017-09-02 to 2021-10-31 (reported, not judged)

| book | cost | CAGR | vol | Sharpe | max DD | rebalances a year | turnover a year | legs under 10 USD at 54 USD |
|---|---|---|---|---|---|---|---|---|
| hold | - | +66.4% | 64% | 1.12 | 75.9% | 0.0 | 0.00 | 0 of 0 |
| band05 | 10 bps | +75.1% | 59% | 1.26 | 73.3% | 16.3 | 5.20 | 174 of 204 |
| band10 | 10 bps | +80.1% | 59% | 1.30 | 73.5% | 5.8 | 3.60 | 49 of 72 |
| band15 | 10 bps | +87.1% | 59% | 1.36 | 72.0% | 2.9 | 3.30 | 17 of 36 |
| monthly | 10 bps | +74.5% | 59% | 1.25 | 72.5% | 11.8 | 3.88 | 124 of 147 |
| band05 | 80 bps | +72.8% | 59% | 1.23 | 73.7% | 16.3 | 5.00 | 175 of 204 |
| band10 | 80 bps | +78.5% | 59% | 1.28 | 73.7% | 5.8 | 3.51 | 49 of 72 |
| band15 | 80 bps | +85.9% | 59% | 1.35 | 72.2% | 2.9 | 3.24 | 17 of 36 |
| monthly | 80 bps | +72.7% | 59% | 1.23 | 72.8% | 11.8 | 3.77 | 124 of 147 |

## Validation years (band 10 at 10 bps against hold)

| year | hold | band 10 | difference |
|---|---|---|---|
| 2021-11 to 2022-10 | -46.2% | -48.1% | -1.8% |
| 2022-11 to 2023-10 | +29.8% | +32.3% | +2.6% |
| 2023-11 to 2024-10 | +55.5% | +63.3% | +7.8% |
| 2024-11 to 2025-10 | +50.4% | +63.0% | +12.6% |
| 2025-11 to 2026-10 | -19.8% | -23.1% | -3.3% |

Four trials (`hand:rebalance_r8:*`) registered before the numbers in the run's registry copy.
