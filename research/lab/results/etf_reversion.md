# ETF reversion: buying short dips in SPY and QQQ (result)

Pre-registered in `results/etf_reversion_prereg.md`. Code: `python -m lab.experiments.etf_reversion`. Yahoo's daily open, high, low and close for SPY and QQQ (1999-03-10 to 2026-12-08, the days both have), adjusted by AdjClose / Close. Signals at the close, orders at the next open, half the book per symbol, cash at 0 %, 5 bps a side. Exit: the first close above the 5-day average or the fifth close.

Pick (highest Sharpe 2000 to 2015): **R2** (RSI2 < 10). Verdict: **FAIL**.

## The rules (out of sample from 2016, the pick)

| rule | value | pass |
|---|---|---|
| mean trade after 5 bps a side above 0 with t at least 2.0 | +0.177%, t +1.21 over 253 trades | no |
| Sharpe at least that of SPY and QQQ half and half | 0.22 against 0.86 | no |
| return after costs above 0 in 2016 to 2020 and from 2021 | -11.9% and +37.9% | no |

## Selection window 2000 to 2015 (picks the rule)

| rule | trades | mean trade | median | hit | t | closes held | CAGR | vol | Sharpe | max DD | invested | hold Sharpe |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| R1 RSI2 < 10, above 200d | 238 | +0.328% | +0.493% | 65% | +2.54 | 3.2 | +2.38% | 6.1% | 0.41 | 13.2% | 9% | 0.26 |
| R2 RSI2 < 10 (pick) | 418 | +0.528% | +0.538% | 64% | +3.76 | 3.3 | +6.77% | 12.3% | 0.59 | 15.1% | 17% | 0.26 |
| R3 IBS < 0.2, above 200d | 656 | +0.094% | +0.310% | 64% | +1.29 | 2.5 | +2.20% | 8.7% | 0.29 | 17.6% | 21% | 0.26 |
| R4 IBS < 0.2 | 1052 | +0.231% | +0.387% | 64% | +2.91 | 2.7 | +7.51% | 16.5% | 0.52 | 32.9% | 35% | 0.26 |

## Out of sample from 2016

| rule | trades | mean trade | median | hit | t | closes held | CAGR | vol | Sharpe | max DD | invested | hold Sharpe |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| R1 RSI2 < 10, above 200d | 186 | +0.152% | +0.622% | 65% | +1.20 | 3.2 | +1.22% | 6.4% | 0.22 | 13.5% | 11% | 0.86 |
| R2 RSI2 < 10 (pick) | 253 | +0.177% | +0.619% | 64% | +1.21 | 3.2 | +1.80% | 10.7% | 0.22 | 26.1% | 15% | 0.86 |
| R3 IBS < 0.2, above 200d | 525 | +0.295% | +0.401% | 66% | +4.64 | 2.3 | +6.66% | 8.3% | 0.82 | 12.7% | 23% | 0.86 |
| R4 IBS < 0.2 | 663 | +0.342% | +0.489% | 67% | +4.28 | 2.4 | +9.81% | 13.3% | 0.77 | 18.1% | 29% | 0.86 |

## The pick, reruns

| rule | trades | mean trade | median | hit | t | closes held | CAGR | vol | Sharpe | max DD | invested | hold Sharpe |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2016 to 2020 | 95 | -0.224% | +0.510% | 63% | -0.72 | 3.4 | -2.50% | 11.3% | -0.17 | 26.1% | 13% | 0.99 |
| from 2021 | 158 | +0.417% | +0.665% | 64% | +3.04 | 3.1 | +5.58% | 10.2% | 0.58 | 10.2% | 16% | 0.75 |
| from 2016, 10 bps a side | 253 | +0.077% | +0.519% | 62% | +0.52 | 3.2 | +0.62% | 10.7% | 0.11 | 27.8% | 15% | 0.86 |
| 2000 to 2015, filled at the close (best case) | 418 | +0.476% | +0.782% | 67% | +3.31 | 3.3 | +6.03% | 12.3% | 0.54 | 17.2% | 17% | 0.26 |
| from 2016, filled at the close (best case) | 253 | +0.334% | +0.852% | 71% | +2.15 | 3.2 | +3.66% | 10.7% | 0.39 | 24.5% | 15% | 0.86 |
| SPY alone from 2016 | 130 | +0.249% | +0.635% | 66% | +1.26 | 3.0 | +2.70% | 10.2% | 0.31 | 26.1% | 14% | 0.83 |
| QQQ alone from 2016 | 123 | +0.100% | +0.459% | 61% | +0.46 | 3.3 | +0.80% | 12.1% | 0.13 | 28.0% | 15% | 0.86 |

Return per day held from 2016 against the mean day of holding: SPY +0.075% against +0.059%; QQQ +0.023% against +0.077%.

## Out of sample years (the pick)

| year | trades | book | SPY and QQQ half and half |
|---|---|---|---|
| 2016 | 18 | +1.3% | +9.6% |
| 2017 | 18 | +3.4% | +27.1% |
| 2018 | 26 | -9.3% | -2.3% |
| 2019 | 15 | +1.1% | +35.1% |
| 2020 | 18 | -8.2% | +32.8% |
| 2021 | 20 | +5.2% | +28.2% |
| 2022 | 34 | +3.8% | -25.6% |
| 2023 | 23 | +2.8% | +39.9% |
| 2024 | 25 | +12.5% | +25.3% |
| 2025 | 26 | +11.3% | +19.3% |
| 2026 | 30 | -1.9% | +6.7% |

For a German retail investor SPY and QQQ are not buyable (PRIIPs); a version would need UCITS twins or single shares.

Four trials (`hand:etf_reversion:*`) registered before the numbers.
