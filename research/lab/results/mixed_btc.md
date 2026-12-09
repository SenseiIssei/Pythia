# Mixed books with bands, with and without 5 % bitcoin (result)

Pre-registered in `results/mixed_btc_prereg.md`. Code: `python -m lab.experiments.mixed_btc`. ETFs at their adjusted close, bitcoin at the Binance close of the same UTC date, US trading days. Verdict: **FAIL**.

## The rules (validation, A5 band against A0 band, base costs)

| rule | value | pass |
|---|---|---|
| Sharpe of A5 band minus A0 band at least 0.10 | -0.04 | no |
| 5th percentile of the block bootstrap of that difference above 0 | -0.13 | no |
| A5 band drawdown at most 3 points deeper than A0 band | +2.5% | yes |

Bootstrap of the Sharpe difference: 5th -0.13, median +0.01, 95th +0.16.

## Validation 2021-12-01 to 2026-11-30, from the close of 2021-11-30

| book | cost | CAGR | vol | Sharpe | max DD | longest under water | rebalances a year | BTC trades a year | turnover a year | cost a year | legs under the minimum at 500 USD |
|---|---|---|---|---|---|---|---|---|---|---|---|
| SPY | - | +11.5% | 17.5% | 0.71 | 24.5% | 708 days | 0.0 | 0.0 | 0.00 | 0.00% | 0 of 0 |
| A0 band | base | +6.7% | 11.3% | 0.63 | 21.5% | 786 days | 0.4 | 0.0 | 0.08 | 0.00% | 0 of 4 |
| A0 monthly | base | +6.3% | 11.2% | 0.61 | 21.2% | 787 days | 12.0 | 0.0 | 0.21 | 0.01% | 14 of 120 |
| A5 band | base | +6.5% | 11.8% | 0.59 | 24.0% | 773 days | 3.2 | 3.2 | 0.14 | 0.02% | 6 of 48 |
| A5 monthly | base | +6.7% | 11.8% | 0.61 | 23.5% | 771 days | 12.0 | 12.0 | 0.28 | 0.03% | 66 of 180 |
| B0 band | base | +8.9% | 10.8% | 0.84 | 19.3% | 721 days | 1.0 | 0.0 | 0.13 | 0.01% | 1 of 15 |
| B0 monthly | base | +8.5% | 10.9% | 0.81 | 19.0% | 721 days | 12.0 | 0.0 | 0.29 | 0.01% | 33 of 180 |
| B5 band | base | +8.9% | 11.5% | 0.80 | 21.8% | 721 days | 4.0 | 4.0 | 0.25 | 0.03% | 9 of 80 |
| B5 monthly | base | +8.8% | 11.5% | 0.79 | 21.5% | 716 days | 12.0 | 12.0 | 0.36 | 0.04% | 82 of 240 |
| A0 band | stress | +6.7% | 11.3% | 0.63 | 21.5% | 786 days | 0.4 | 0.0 | 0.08 | 0.01% | 0 of 4 |
| A0 monthly | stress | +6.3% | 11.2% | 0.61 | 21.2% | 787 days | 12.0 | 0.0 | 0.21 | 0.02% | 14 of 120 |
| A5 band | stress | +6.5% | 11.8% | 0.59 | 24.0% | 773 days | 3.2 | 3.2 | 0.14 | 0.04% | 6 of 48 |
| A5 monthly | stress | +6.6% | 11.8% | 0.60 | 23.5% | 771 days | 12.0 | 12.0 | 0.28 | 0.07% | 66 of 180 |
| B0 band | stress | +8.9% | 10.8% | 0.84 | 19.3% | 721 days | 1.0 | 0.0 | 0.13 | 0.01% | 1 of 15 |
| B0 monthly | stress | +8.5% | 10.9% | 0.81 | 19.0% | 721 days | 12.0 | 0.0 | 0.29 | 0.03% | 33 of 180 |
| B5 band | stress | +8.9% | 11.5% | 0.80 | 21.8% | 721 days | 4.0 | 4.0 | 0.25 | 0.06% | 9 of 80 |
| B5 monthly | stress | +8.7% | 11.5% | 0.79 | 21.5% | 716 days | 12.0 | 12.0 | 0.36 | 0.08% | 83 of 240 |

## Before 2017-09-05 to 2021-11-30 (reported, not judged), from the close of 2017-09-01

| book | cost | CAGR | vol | Sharpe | max DD | longest under water | rebalances a year | BTC trades a year | turnover a year | cost a year | legs under the minimum at 500 USD |
|---|---|---|---|---|---|---|---|---|---|---|---|
| SPY | - | +17.5% | 20.1% | 0.90 | 33.7% | 203 days | 0.0 | 0.0 | 0.00 | 0.00% | 0 of 0 |
| A0 band | base | +12.1% | 11.6% | 1.04 | 20.1% | 192 days | 0.2 | 0.0 | 0.06 | 0.00% | 0 of 2 |
| A0 monthly | base | +12.3% | 11.0% | 1.11 | 18.7% | 194 days | 11.8 | 0.0 | 0.33 | 0.02% | 8 of 100 |
| A5 band | base | +16.9% | 12.2% | 1.35 | 19.1% | 215 days | 11.1 | 11.1 | 0.48 | 0.08% | 7 of 141 |
| A5 monthly | base | +16.8% | 12.0% | 1.36 | 19.6% | 215 days | 11.8 | 11.8 | 0.52 | 0.07% | 15 of 150 |
| B0 band | base | +11.3% | 10.5% | 1.08 | 17.9% | 385 days | 0.2 | 0.0 | 0.05 | 0.00% | 0 of 3 |
| B0 monthly | base | +11.6% | 10.0% | 1.15 | 16.7% | 384 days | 11.8 | 0.0 | 0.36 | 0.02% | 15 of 150 |
| B5 band | base | +16.3% | 11.2% | 1.41 | 17.0% | 434 days | 11.8 | 11.8 | 0.51 | 0.08% | 20 of 200 |
| B5 monthly | base | +16.1% | 11.1% | 1.41 | 17.7% | 433 days | 11.8 | 11.8 | 0.55 | 0.07% | 27 of 200 |
| A0 band | stress | +12.1% | 11.6% | 1.04 | 20.1% | 192 days | 0.2 | 0.0 | 0.06 | 0.01% | 0 of 2 |
| A0 monthly | stress | +12.2% | 11.0% | 1.10 | 18.7% | 194 days | 11.8 | 0.0 | 0.33 | 0.03% | 8 of 100 |
| A5 band | stress | +16.9% | 12.2% | 1.35 | 19.1% | 215 days | 11.1 | 11.1 | 0.48 | 0.15% | 7 of 141 |
| A5 monthly | stress | +16.7% | 12.0% | 1.36 | 19.6% | 215 days | 11.8 | 11.8 | 0.52 | 0.14% | 15 of 150 |
| B0 band | stress | +11.3% | 10.5% | 1.08 | 17.9% | 385 days | 0.2 | 0.0 | 0.05 | 0.01% | 0 of 3 |
| B0 monthly | stress | +11.6% | 10.0% | 1.15 | 16.7% | 384 days | 11.8 | 0.0 | 0.36 | 0.04% | 15 of 150 |
| B5 band | stress | +16.2% | 11.2% | 1.40 | 17.0% | 434 days | 11.8 | 11.8 | 0.51 | 0.16% | 20 of 200 |
| B5 monthly | stress | +16.1% | 11.1% | 1.41 | 17.7% | 433 days | 11.8 | 11.8 | 0.55 | 0.14% | 27 of 200 |

## Validation years, base costs

| year | A5 band | A0 band | A5 minus A0 | B5 band | B0 band | B5 minus B0 | SPY |
|---|---|---|---|---|---|---|---|
| 2021-12 to 2022-11 | -15.3% | -11.2% | -4.1% | -13.1% | -9.0% | -4.1% | -9.2% |
| 2022-12 to 2023-11 | +12.0% | +7.8% | +4.2% | +13.7% | +9.9% | +3.8% | +13.7% |
| 2023-12 to 2024-11 | +27.3% | +23.0% | +4.3% | +29.9% | +24.8% | +5.1% | +33.8% |
| 2024-12 to 2025-11 | +10.8% | +11.6% | -0.8% | +19.6% | +20.7% | -1.1% | +14.8% |
| 2025-12 to 2026-11 | +2.3% | +5.3% | -3.0% | -0.1% | +1.6% | -1.6% | +8.4% |

## Bitcoin's close of the day before (rerun, validation, base costs)

| book | CAGR | Sharpe | max DD |
|---|---|---|---|
| A0 band | +6.7% | 0.63 | 21.5% |
| A5 band | +6.5% | 0.63 | 23.9% |
| B0 band | +8.9% | 0.84 | 19.3% |
| B5 band | +9.0% | 0.85 | 21.8% |

Sharpe of A5 band minus A0 band with the lag: -0.01.

Minimums at a 500 USD start: 1 USD a share order (Alpaca's fractional page); for bitcoin 0.0001 BTC at the day's close (Alpaca's asset object for BTC/USD, `min_order_size`), or 1 USD when that is more.

Eight trials (`hand:mixed_btc:*`) registered before the numbers.
