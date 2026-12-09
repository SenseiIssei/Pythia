# S1: stink bids on BTC, ETH, SOL, result

Pre-registered in `stinkbid_s1_prereg.md` (rules fixed before the code and any fill). Binance spot 1 minute candles as the stand-in for Hyperliquid's perps; bids at 4, 7 and 10 % below the last close before every full hour, filled 0.2 % through, out at +3 % (0.2 % through) or after 6 h, 9 bps a round trip, one position per coin and level, a 90 USD book of 10 USD orders. One trial, `hand:stinkbid_s1:grid`.

**Verdict: PASS** (validation 2022-12-01 to 2026-11-30, all coins and levels pooled).

| rule | value | pass |
|---|---|---|
| at least 50 fills | 346 | yes |
| mean net per fill above 40 bps | 84.7 | yes |
| at least 3 of 4 years positive | 4 | yes |
| book drawdown below 15% | 3.2% | yes |

Book drawdown 3.2% (deepest on 2024-08-05), equity at the end 119.32 USD of 90.

## Years (judged)

| | fills | net bps per fill | gross bps | P&L USD (10 USD orders) | take profit | worst bps | t |
|---|---|---|---|---|---|---|---|
| Y1 2022-12 to 2023-11 | 92 | 124.7 | 133.7 | 11.47 | 51% | -904 | 5.33 |
| Y2 2023-12 to 2024-11 | 111 | 89.9 | 98.9 | 9.98 | 54% | -1356 | 2.87 |
| Y3 2024-12 to 2025-11 | 101 | 72.0 | 81.0 | 7.28 | 49% | -1348 | 2.13 |
| Y4 2025-12 to 2026-11 | 42 | 14.2 | 23.2 | 0.60 | 31% | -779 | 0.33 |
| pooled | 346 | 84.7 | 93.7 | 29.32 | 49% | -1356 | 5.20 |

## Coins, levels and cells (reported, not judged)

| | fills | net bps per fill | gross bps | P&L USD (10 USD orders) | take profit | worst bps | t |
|---|---|---|---|---|---|---|---|
| BTC | 32 | 138.3 | 147.3 | 4.43 | 56% | -812 | 3.04 |
| ETH | 101 | 43.1 | 52.1 | 4.35 | 41% | -1356 | 1.36 |
| SOL | 213 | 96.4 | 105.4 | 20.54 | 52% | -1348 | 4.67 |
| 4% | 279 | 50.4 | 59.4 | 14.06 | 39% | -1356 | 2.72 |
| 7% | 47 | 201.8 | 210.8 | 9.49 | 85% | -1039 | 5.27 |
| 10% | 20 | 288.6 | 297.6 | 5.77 | 95% | 243 | 119.78 |
| BTC 4% | 27 | 110.0 | 119.0 | 2.97 | 48% | -812 | 2.11 |
| BTC 7% | 4 | 291.0 | 300.0 | 1.16 | 100% | 291 | n/a |
| BTC 10% | 1 | 291.0 | 300.0 | 0.29 | 100% | 291 | n/a |
| ETH 4% | 85 | 17.1 | 26.1 | 1.46 | 33% | -1356 | 0.51 |
| ETH 7% | 12 | 148.6 | 157.6 | 1.78 | 83% | -1039 | 1.32 |
| ETH 10% | 4 | 279.0 | 288.0 | 1.12 | 75% | 243 | 23.16 |
| SOL 4% | 167 | 57.7 | 66.7 | 9.63 | 41% | -1348 | 2.36 |
| SOL 7% | 31 | 211.0 | 220.0 | 6.54 | 84% | -675 | 5.38 |
| SOL 10% | 15 | 291.0 | 300.0 | 4.37 | 100% | 291 | n/a |

## Before the validation (reported, not judged)

From BTC 2020-01-01, ETH 2020-01-01, SOL 2020-08-11 to 2022-11-30.

| | fills | net bps per fill | gross bps | P&L USD (10 USD orders) | take profit | worst bps | t |
|---|---|---|---|---|---|---|---|
| before | 1010 | 75.4 | 84.4 | 76.17 | 66% | -2784 | 6.06 |

## What follows

Pass: a pre-registration for a forward paper record of the same rule on Hyperliquid's own 1 minute candles; still no money.
