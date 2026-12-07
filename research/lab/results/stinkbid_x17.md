# X17: S1's stink bids on 17 coins it never saw, result

Pre-registered in `stinkbid_x17_prereg.md` (committed before any price of these coins was read). S1's rule unchanged (`lab.experiments.stinkbid_s1`): bids at 4, 7 and 10 % below the last close before every full hour, filled 0.2 % through, out at +3 % (0.2 % through) or after 6 h, one position per coin and level, 10 USD orders, a 510 USD book; Binance spot 1 minute candles, minutes before 2026-12-01. One trial, `hand:stinkbid_x17:rule`.

**Verdict: PASS** (judged 2022-12-01 to 2026-11-30, 17 coins and 3 levels pooled, 9 bps a round trip).

| rule | value | pass |
|---|---|---|
| at least 150 fills | 4261 | yes |
| mean net per fill above 40 bps | 55.9 | yes |
| at least 3 of 4 years positive | 4 | yes |
| last block (2025-12 to 2026-11) mean net per fill above 0 bps | 40.0 | yes |
| at least 60% of coins with 10 or more fills positive | 16 of 17 (94%) | yes |
| book drawdown below 15% | 7.7% | yes |

Book drawdown 7.7% (deepest on 2025-02-03), equity at the end 748.01 USD of 510. Coins with 10 or more fills: 17, positive: AAVE, ADA, AVAX, BCH, DOGE, DOT, FIL, LINK, LTC, NEAR, PEPE, SUI, TRX, UNI, XLM, XRP.

S1 rerun on BTC, ETH, SOL with the same code and cut: result block identical to `stinkbid_s1.json`, fills before 2026-12-01 identical (1356 against 1356).

## Blocks (judged, 9 bps)

| | fills | net bps per fill | gross bps | P&L USD (10 USD orders) | take profit | worst bps | t |
|---|---|---|---|---|---|---|---|
| Y1 2022-12 to 2023-11 | 962 | 57.1 | 66.1 | 54.96 | 44% | -2441 | 5.41 |
| Y2 2023-12 to 2024-11 | 1445 | 83.0 | 92.0 | 119.99 | 59% | -2643 | 9.15 |
| Y3 2024-12 to 2025-11 | 1193 | 30.7 | 39.7 | 36.63 | 54% | -4629 | 2.27 |
| Y4 2025-12 to 2026-11 | 661 | 40.0 | 49.0 | 26.44 | 41% | -1561 | 3.44 |
| pooled | 4261 | 55.9 | 64.9 | 238.01 | 51% | -4629 | 9.74 |

## Coins and levels (reported, not judged, 9 bps)

| | fills | net bps per fill | gross bps | P&L USD (10 USD orders) | take profit | worst bps | t |
|---|---|---|---|---|---|---|---|
| AAVE | 227 | 87.8 | 96.8 | 19.93 | 55% | -1541 | 4.44 |
| ADA | 207 | 37.4 | 46.4 | 7.75 | 48% | -1323 | 1.55 |
| ATOM | 157 | -14.5 | -5.5 | -2.28 | 40% | -3588 | -0.40 |
| AVAX | 238 | 62.9 | 71.9 | 14.98 | 48% | -1136 | 3.21 |
| BCH | 191 | 69.6 | 78.6 | 13.29 | 45% | -1139 | 3.33 |
| DOGE | 281 | 56.8 | 65.8 | 15.97 | 51% | -3520 | 2.45 |
| DOT | 207 | 47.9 | 56.9 | 9.91 | 48% | -4629 | 1.56 |
| FIL | 359 | 33.6 | 42.6 | 12.05 | 47% | -1736 | 1.75 |
| LINK | 203 | 56.8 | 65.8 | 11.53 | 49% | -3896 | 1.95 |
| LTC | 177 | 16.5 | 25.5 | 2.92 | 41% | -3542 | 0.52 |
| NEAR | 293 | 42.1 | 51.1 | 12.35 | 52% | -1667 | 2.08 |
| PEPE | 682 | 83.0 | 92.0 | 56.60 | 64% | -4076 | 5.37 |
| SUI | 341 | 67.3 | 76.3 | 22.93 | 54% | -3857 | 3.27 |
| TRX | 29 | 7.8 | 16.8 | 0.23 | 45% | -934 | 0.12 |
| UNI | 264 | 35.7 | 44.7 | 9.42 | 47% | -4373 | 1.40 |
| XLM | 193 | 54.7 | 63.7 | 10.55 | 50% | -1652 | 2.23 |
| XRP | 212 | 93.8 | 102.8 | 19.89 | 53% | -1043 | 4.63 |
| 4% | 3222 | 16.5 | 25.5 | 53.11 | 43% | -4629 | 2.36 |
| 7% | 718 | 146.6 | 155.6 | 105.24 | 70% | -1443 | 13.53 |
| 10% | 321 | 248.1 | 257.1 | 79.66 | 92% | -975 | 26.24 |

## Before 2022-12 (reported, not judged, 9 bps)

From AAVE 2020-10-15, ADA 2020-01-01, ATOM 2020-01-01, AVAX 2020-09-22, BCH 2020-01-01, DOGE 2020-01-01, DOT 2020-08-18, FIL 2020-10-15, LINK 2020-01-01, LTC 2020-01-01, NEAR 2020-10-14, PEPE 2023-05-05, SUI 2023-05-03, TRX 2020-01-01, UNI 2020-09-17, XLM 2020-01-01, XRP 2020-01-01 to 2022-11-30.

| | fills | net bps per fill | gross bps | P&L USD (10 USD orders) | take profit | worst bps | t |
|---|---|---|---|---|---|---|---|
| before | 6939 | 62.3 | 71.3 | 432.51 | 64% | -4164 | 12.41 |

## At 20 bps a round trip (reported, not judged)

The same rules read as a description: all hold; book drawdown 8.4%, end 701.14 USD of 510.

| rule | value | pass |
|---|---|---|
| at least 150 fills | 4261 | yes |
| mean net per fill above 40 bps | 44.9 | yes |
| at least 3 of 4 years positive | 4 | yes |
| last block (2025-12 to 2026-11) mean net per fill above 0 bps | 29.0 | yes |
| at least 60% of coins with 10 or more fills positive | 15 of 17 (88%) | yes |
| book drawdown below 15% | 8.4% | yes |


| | fills | net bps per fill | gross bps | P&L USD (10 USD orders) | take profit | worst bps | t |
|---|---|---|---|---|---|---|---|
| Y1 2022-12 to 2023-11 | 962 | 46.1 | 66.1 | 44.37 | 44% | -2452 | 4.37 |
| Y2 2023-12 to 2024-11 | 1445 | 72.0 | 92.0 | 104.09 | 59% | -2654 | 7.94 |
| Y3 2024-12 to 2025-11 | 1193 | 19.7 | 39.7 | 23.51 | 54% | -4640 | 1.45 |
| Y4 2025-12 to 2026-11 | 661 | 29.0 | 49.0 | 19.17 | 41% | -1572 | 2.50 |
| pooled | 4261 | 44.9 | 64.9 | 191.14 | 51% | -4640 | 7.82 |

## Volatility at the fill (reported, not judged, 9 bps)

The coin's 30 day realized volatility at the fill (hourly closes, 720 hours before the fill's hour, annualised; gaps carried flat); terciles over the judged fills of all 20 coins, cuts at 83% and 118%; 94 fills without 30 days of history left out. A cell: fills / net bps per fill.

| group | tercile | fills | net bps | Y1 | Y2 | Y3 | Y4 |
|---|---|---|---|---|---|---|---|
| all | low | 1505 | 27.3 | 511 / 36 | 413 / 68 | 216 / -94 | 365 / 41 |
| all | mid | 1504 | 60.8 | 239 / 79 | 516 / 65 | 472 / 68 | 277 / 26 |
| all | high | 1504 | 86.3 | 210 / 115 | 627 / 109 | 606 / 53 | 61 / 83 |
| 17 new | low | 1312 | 20.7 | 467 / 30 | 359 / 65 | 159 / -157 | 327 / 44 |
| 17 new | mid | 1403 | 59.4 | 214 / 73 | 477 / 64 | 439 / 70 | 273 / 25 |
| 17 new | high | 1452 | 84.4 | 187 / 108 | 609 / 109 | 595 / 52 | 61 / 83 |
| S1's 3 | low | 193 | 71.9 | 44 / 95 | 54 / 85 | 57 / 84 | 38 / 9 |
| S1's 3 | mid | 101 | 80.6 | 25 / 129 | 39 / 83 | 33 / 43 | 4 / 59 |
| S1's 3 | high | 52 | 140.3 | 23 / 176 | 18 / 120 | 11 / 98 | 0 / n/a |

## Capital (reported, not judged)

The resting orders tie up 510 USD (17 coins x 3 levels x 10 USD) for the bids to be funded at once. Net USD a year per 100 USD tied over the 4.00 judged years: 11.67 at 9 bps, 9.37 at 20 bps; S1's 90 USD book: 8.14.

Hyperliquid perps on 2026-12-07 (`free/hyperliquid/ctx.parquet`, the collector's universe, no new fetch): 17 of 17 listed.

| coin | Hyperliquid name | listed | day volume USD | open interest USD |
|---|---|---|---|---|
| AAVE | AAVE | yes | 6,898,254 | 24,306,141 |
| ADA | ADA | yes | 7,370,860 | 20,262,866 |
| ATOM | ATOM | yes | 380,166 | 2,806,794 |
| AVAX | AVAX | yes | 2,206,040 | 8,356,014 |
| BCH | BCH | yes | 3,841,234 | 3,484,193 |
| DOGE | DOGE | yes | 17,012,897 | 21,174,538 |
| DOT | DOT | yes | 750,984 | 3,958,912 |
| FIL | FIL | yes | 389,973 | 1,883,231 |
| LINK | LINK | yes | 3,360,978 | 21,852,665 |
| LTC | LTC | yes | 2,270,685 | 9,929,541 |
| NEAR | NEAR | yes | 36,893,624 | 80,824,437 |
| PEPE | kPEPE | yes | 19,669,644 | 13,730,719 |
| SUI | SUI | yes | 10,209,468 | 13,408,880 |
| TRX | TRX | yes | 1,860,801 | 7,587,861 |
| UNI | UNI | yes | 6,660,737 | 13,310,694 |
| XLM | XLM | yes | 1,499,020 | 4,547,192 |
| XRP | XRP | yes | 45,478,402 | 49,503,898 |

## What follows

Pass: S1's edge is not three coins' luck; at most a pre-registration to extend F1's forward paper record, still no money.
No coin, level or variant is picked from these numbers.
