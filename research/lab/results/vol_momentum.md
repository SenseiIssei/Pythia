# Vol-managed momentum: the 50 strongest S&P 500 stocks with risk control (result)

Pre-registered in `results/vol_momentum_prereg.md`. Code: `python -m lab.experiments.vol_momentum`. M9's point-in-time S&P 500 panel (1998-06-01 to 2026-12-08, 1250 names). Monthly, the 50 members with the highest 12-1 momentum, filled at the next close, 5 bps a side; vol scaled: min(1, 15 % / the book's 126-day vol), the rest in cash at 0 %.

Pick (highest Sharpe 2000 to 2015): **iv_vs** (inverse vol, vol scaled). Verdict: **FAIL**.

## The rules (out of sample from 2016, the pick)

| rule | value | pass |
|---|---|---|
| Sharpe at least SPY's | 0.55 against 0.84 | no |
| maximum drawdown at most SPY's | 31.5% against 33.7% | yes |
| Sharpe at least SPY's in 2016 to 2020 and from 2021 | 0.39 against 0.86; 0.70 against 0.82 | no |

## Selection window 2000 to 2015 (picks the book)

| book | CAGR | vol | Sharpe | max DD | SPY CAGR | SPY Sharpe | SPY max DD | IR | TE | exposure | turnover a year |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ew_raw equal, fully invested | +5.66% | 24.8% | 0.35 | 58.9% | +4.05% | 0.30 | 55.2% | +0.19 | 13.8% | 100% | 778% |
| ew_vs equal, vol scaled | +5.69% | 16.1% | 0.42 | 35.6% | +4.05% | 0.30 | 55.2% | +0.07 | 12.3% | 75% | 602% |
| iv_raw inverse vol, fully invested | +6.88% | 21.9% | 0.41 | 53.5% | +4.05% | 0.30 | 55.2% | +0.24 | 12.5% | 100% | 881% |
| iv_vs inverse vol, vol scaled (pick) | +6.43% | 15.5% | 0.48 | 35.4% | +4.05% | 0.30 | 55.2% | +0.12 | 12.3% | 80% | 709% |

## Out of sample from 2016

| book | CAGR | vol | Sharpe | max DD | SPY CAGR | SPY Sharpe | SPY max DD | IR | TE | exposure | turnover a year |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ew_raw equal, fully invested | +12.86% | 23.4% | 0.64 | 35.9% | +14.25% | 0.84 | 33.7% | -0.01 | 12.9% | 100% | 772% |
| ew_vs equal, vol scaled | +7.77% | 17.6% | 0.51 | 35.4% | +14.25% | 0.84 | 33.7% | -0.60 | 9.8% | 77% | 633% |
| iv_raw inverse vol, fully invested | +12.14% | 20.5% | 0.66 | 32.8% | +14.25% | 0.84 | 33.7% | -0.12 | 11.2% | 100% | 883% |
| iv_vs inverse vol, vol scaled (pick) | +8.17% | 16.8% | 0.55 | 31.5% | +14.25% | 0.84 | 33.7% | -0.58 | 9.7% | 84% | 755% |

## The pick, reruns

| book | CAGR | vol | Sharpe | max DD | SPY CAGR | SPY Sharpe | SPY max DD | IR | TE | exposure | turnover a year |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2016 to 2020 | +5.31% | 17.2% | 0.39 | 31.5% | +15.46% | 0.86 | 33.7% | -1.03 | 9.3% | n/a | n/a |
| from 2021 | +10.63% | 16.4% | 0.70 | 18.0% | +13.24% | 0.82 | 24.5% | -0.24 | 10.1% | n/a | n/a |
| from 2016, 10 bps a side | +7.76% | 16.8% | 0.53 | 31.5% | +14.25% | 0.84 | 33.7% | -0.62 | 9.7% | n/a | n/a |
| from 2016, a day late | +8.61% | 16.8% | 0.58 | 32.0% | +14.24% | 0.84 | 33.7% | -0.54 | 9.7% | n/a | n/a |

Bootstrap from 2016 (20-day blocks, 2000 draws): the pick's Sharpe above SPY's in 2% of draws, the difference's median -0.32 and 5th percentile -0.59. Lowest exposure at a rebalance from 2016: 37%.

## Out of sample years (the pick)

| year | book | SPY | difference |
|---|---|---|---|
| 2016 | +3.0% | +13.6% | -10.6% |
| 2017 | +19.4% | +21.7% | -2.3% |
| 2018 | -7.6% | -4.6% | -3.1% |
| 2019 | +19.6% | +31.2% | -11.6% |
| 2020 | -4.7% | +18.4% | -23.1% |
| 2021 | +11.6% | +28.7% | -17.1% |
| 2022 | -1.0% | -18.2% | +17.1% |
| 2023 | +8.7% | +26.2% | -17.5% |
| 2024 | +24.2% | +24.9% | -0.7% |
| 2025 | +8.5% | +17.7% | -9.2% |
| 2026 | +12.6% | +7.1% | +5.6% |

Worst months against SPY: 2020-04 -10.2%; 2020-11 -6.2%; 2022-07 -5.6%; 2020-08 -5.3%; 2026-07 -5.1%.

For a German retail investor single US shares are buyable, but without the partial exemption funds get, and every monthly sale realises gains.

Four trials (`hand:vol_momentum:*`) registered before the numbers.
