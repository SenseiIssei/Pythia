# Stink bids: capital, margin and order size behind 180 EUR a month, result

Pre-registered in `results/stinkbid_capital_prereg.md` (committed first). Code: `lab.experiments.stinkbid_capital`, tests `tests/test_stinkbid_capital.py`. Generated 2026-12-24T06:09:17+00:00. The rule is S1's and X17's, unchanged; nothing is chosen. Trials: 6, `hand:stinkbid_capital:L<leverage>_<bps>`, counted only; R5's pool 8,062.

**Reading: too small for the goal, a side income at most**. No pass or fail for an edge, no proposal of real money.

Rebuilt fills: S1 346 and X17 4,261, equal to the stored ones in every field.

## In words

- The least equity without a liquidation is 2x: 9,942 EUR from the mean, 19,245 EUR at the lower end, against the 10,000 EUR registered. Even without a size limit it would miss the bar.
- On that account the worst minutes (2025-10-10 21:20 UTC) cost 87% of the starting equity, with a margin ratio of 18.3%; at hourly closes the same account shows 19%.
- 3x is liquidated at 2025-10-10 21:19 UTC with 47 positions open. At that minute's closes the ratio is 1.2%, under the 5 % too, so not the lows alone.
- What binds the size is mostly the way out, not the fill: in the fill minutes the thinnest cell (XLM 4%) still takes 574 USD at its 10th percentile, while six hours later a single minute is often thin. An exit spread over several minutes was not tested; it would be another rule.
- Not in these numbers: funding, tax, the venue's own margin rates and outages, and whether the edge is real (the ladder's step 2 failed on deflation).

## Equity for 180 EUR net a month

| leverage | cost bps | liquidations | EUR, mean | order USD | limit binds | EUR, lower end | order USD | limit binds | counted |
|---|---|---|---|---|---|---|---|---|---|
| 1x | 9 | 0 | 19,587 | 349 | yes (20%) | 37,135 | 661 | yes (26%) | yes |
| 2x | 9 | 0 | 9,942 | 354 | yes (20%) | 19,245 | 685 | yes (26%) | yes |
| 3x | 9 | 1 | 17,083 | 913 | yes (29%) | none is enough | n/a | n/a | out |
| 1x | 20 | 0 | 24,249 | 432 | yes (22%) | 58,162 | 1,036 | yes (31%) | yes, beside |
| 2x | 20 | 0 | 12,365 | 440 | yes (22%) | 31,018 | 1,105 | yes (31%) | yes, beside |
| 3x | 20 | 1 | 34,095 | 1,821 | yes (37%) | none is enough | n/a | n/a | out, beside |

Lower end: 2.5th percentile of 10,000 draws of whole weeks. Limit binds: the order is above the size limit of 103 USD, in brackets the share of fills too thin for it; with every coin's volume ratio at its low day the limit is 71 USD, at its high day 144. EUR/USD 1.0685 (Kraken EUR/USD mid of 2026-12-24T04:25:30+00:00). Before tax and without funding.

Beside it, F1's and F2's forward records on Hyperliquid's own minutes, not in any number above:

| book | days | closed fills | net bps a fill | drawdown | equity USD |
|---|---|---|---|---|---|
| F1 | 2026-12-02 to 2026-12-24 | 15 | 127.7 | 2.2% | 91.92 |
| F2 | 2026-12-07 to 2026-12-24 | 3 | 173.8 | 0.0% | 510.52 |

## The margin account

Per 100 USD of starting equity; 5 % maintenance is a stand-in, no venue table is stored. Drawdown in % of the starting equity, from the peak to a minute's low (at hourly closes in brackets).

| leverage | cost bps | liquidations | lowest margin ratio | at | drawdown | net a year | Sharpe | smaller orders | mean factor |
|---|---|---|---|---|---|---|---|---|---|
| 1x | 9 | 0 | 111.1% | 2025-02-03 02:07 | 43.9% (9.4%) | 11.03 | 1.99 | 36% | 0.995 |
| 2x | 9 | 0 | 18.3% | 2025-10-10 21:20 | 86.6% (18.8%) | 21.73 | 1.96 | 38% | 0.988 |
| 3x | 9 | 1 | -0.7% | 2025-10-10 21:19 | 106.4% (100.2%) | 12.64 | 0.25 | 31% | 0.992 |
| 1x | 20 | 0 | 111.0% | 2025-02-03 02:07 | 43.9% (9.9%) | 8.91 | 1.61 | 46% | 0.993 |
| 2x | 20 | 0 | 18.1% | 2025-10-10 21:20 | 86.7% (19.7%) | 17.47 | 1.58 | 48% | 0.984 |
| 3x | 20 | 1 | -0.9% | 2025-10-10 21:19 | 106.6% (100.2%) | 6.34 | 0.13 | 37% | 0.989 |

Without a margin account (every order full, nothing taken out) 1x would give 11.14 at 9 bps and 9.03 at 20. Smaller orders: share of fills whose order shrank because the free margin did not cover every bid.

Net a year per 100 USD by R6's windows (read before by S1 and X17, a description):

| leverage | cost bps | in sample, to 2023-12-31 | validation, 2024-01-01 to 2026-06-30 | lockbox, 2026-07-01 to 2026-11-30 |
|---|---|---|---|---|
| 1x | 9 | 13.43 | 10.64 | 7.10 |
| 2x | 9 | 26.72 | 20.83 | 14.15 |
| 3x | 9 | 39.88 | -0.63 | 21.27 |
| 1x | 20 | 11.38 | 8.39 | 5.61 |
| 2x | 20 | 22.63 | 16.30 | 11.07 |
| 3x | 20 | 33.72 | -7.33 | 16.91 |

### Liquidations

| leverage | cost bps | minute | positions | margin ratio at the lows | at the same minute's closes | largest losses, USD per 100 |
|---|---|---|---|---|---|---|
| 3x | 9 | 2025-10-10 21:19 | 47 | -0.7% | 1.2% | SUI -9.7, PEPE -9.4, FIL -8.9, DOT -8.4, ADA -7.5 |
| 3x | 20 | 2025-10-10 21:19 | 47 | -0.9% | 1.0% | SUI -9.7, PEPE -9.4, FIL -8.9, DOT -8.4, ADA -7.5 |

## How many at once

10 USD an order, 60 slots. Share of minutes by open positions:

| 0 | 1 to 5 | 6 to 10 | 11 to 20 | 21 to 40 | 41 to 60 |
|---|---|---|---|---|---|
| 87.88% | 9.79% | 0.88% | 1.09% | 0.33% | 0.04% |

With at least one open: median 1, 90th percentile 12, 99th 29; the most is 55 of 60 (550 USD of 600) on 2024-03-05 19:57. 915 cascades. The 10 busiest days hold 15% of all fills and -17% of the net: 2025-02-03 (84), 2025-10-10 (83), 2024-03-05 (75), 2024-08-05 (70), 2024-12-09 (70), 2024-02-28 (62), 2024-04-13 (61), 2024-04-12 (60), 2023-08-17 (55), 2023-06-10 (54).

The 20 deepest cascades, marked at the lows, 9 bps:

| start (UTC) | hours | fills | coins | most open | depth USD | net at the end USD |
|---|---|---|---|---|---|---|
| 2025-10-10 15:30 | 11.9 | 89 | 20 | 49 | -262.74 | -30.16 |
| 2025-02-03 00:19 | 7.6 | 69 | 20 | 55 | -93.66 | -2.17 |
| 2024-03-05 13:54 | 12.0 | 66 | 19 | 55 | -62.83 | 0.44 |
| 2023-06-10 00:54 | 11.0 | 51 | 18 | 50 | -60.86 | -17.03 |
| 2024-01-03 11:54 | 6.3 | 54 | 19 | 52 | -60.06 | -2.84 |
| 2024-04-13 16:24 | 9.6 | 59 | 19 | 45 | -51.47 | -1.21 |
| 2024-04-12 17:25 | 7.2 | 60 | 19 | 49 | -48.99 | -4.74 |
| 2023-08-17 21:37 | 6.1 | 54 | 19 | 53 | -46.20 | -2.54 |
| 2024-12-09 15:37 | 15.8 | 75 | 19 | 49 | -41.26 | 7.01 |
| 2026-08-22 05:08 | 6.0 | 51 | 18 | 51 | -40.60 | -5.15 |
| 2024-08-05 00:38 | 6.8 | 62 | 19 | 43 | -30.76 | -15.14 |
| 2023-12-11 02:10 | 6.1 | 50 | 20 | 50 | -28.46 | 1.83 |
| 2023-11-09 15:24 | 6.8 | 45 | 17 | 44 | -26.85 | 3.27 |
| 2024-02-28 17:25 | 6.1 | 48 | 19 | 46 | -23.05 | 10.60 |
| 2024-06-18 00:47 | 7.0 | 41 | 17 | 40 | -19.20 | 3.87 |
| 2024-06-07 17:59 | 6.1 | 46 | 17 | 40 | -18.05 | 7.77 |
| 2026-01-18 23:30 | 6.5 | 33 | 17 | 33 | -17.87 | 0.24 |
| 2024-12-20 08:20 | 6.6 | 20 | 18 | 20 | -17.34 | -0.00 |
| 2023-06-30 13:36 | 8.5 | 46 | 19 | 41 | -17.15 | 12.49 |
| 2024-07-04 23:40 | 10.1 | 40 | 18 | 34 | -17.11 | -5.81 |

## Order size

Hyperliquid's traded USD over Binance spot's, on the minutes both stores hold before 2026-12-24, and its spread by UTC day:

| coin | minutes | ratio | days | 10th | 50th | 90th percentile |
|---|---|---|---|---|---|---|
| BTC | 36,816 | 2.355 | 25 | 1.942 | 2.443 | 3.245 |
| ETH | 36,816 | 1.440 | 25 | 1.132 | 1.517 | 2.052 |
| SOL | 36,816 | 0.884 | 25 | 0.663 | 0.815 | 1.122 |
| AAVE | 25,390 | 1.067 | 17 | 0.745 | 0.997 | 1.725 |
| ADA | 25,390 | 0.427 | 17 | 0.287 | 0.436 | 0.695 |
| ATOM | 25,390 | 0.402 | 17 | 0.333 | 0.420 | 0.631 |
| AVAX | 25,390 | 0.352 | 17 | 0.218 | 0.363 | 0.531 |
| BCH | 25,390 | 0.261 | 17 | 0.132 | 0.254 | 0.376 |
| DOGE | 25,390 | 0.390 | 17 | 0.195 | 0.303 | 0.707 |
| DOT | 25,390 | 0.365 | 17 | 0.238 | 0.327 | 0.592 |
| FIL | 25,390 | 0.144 | 17 | 0.109 | 0.144 | 0.244 |
| LINK | 25,390 | 0.345 | 17 | 0.254 | 0.351 | 0.411 |
| LTC | 25,390 | 0.318 | 17 | 0.158 | 0.298 | 0.535 |
| NEAR | 25,390 | 0.868 | 17 | 0.575 | 0.911 | 1.102 |
| PEPE | 25,390 | 0.270 | 17 | 0.202 | 0.286 | 0.390 |
| SUI | 25,390 | 0.295 | 17 | 0.214 | 0.286 | 0.344 |
| TRX | 25,390 | 0.066 | 17 | 0.055 | 0.069 | 0.086 |
| UNI | 25,390 | 0.305 | 17 | 0.236 | 0.290 | 0.392 |
| XLM | 25,390 | 0.166 | 17 | 0.122 | 0.177 | 0.229 |
| XRP | 25,390 | 0.458 | 17 | 0.331 | 0.414 | 0.615 |

Largest order in USD under 5 % of the minute's volume on Hyperliquid's scale, median / 10th percentile (number):

| coin | fill, 4% | time exit, 4% | fill, 7% | time exit, 7% | fill, 10% | time exit, 10% |
|---|---|---|---|---|---|---|
| BTC | 4,435,940 / 2,783,416 (27) | 190,246 / 75,883 (14) | 8,721,327 / 6,086,313 (4) | none | 11,280,058 / 11,280,058 (1) | none |
| ETH | 1,749,758 / 620,881 (85) | 56,557 / 18,431 (57) | 2,388,522 / 1,674,636 (12) | 378,956 / 338,004 (2) | 3,468,285 / 2,395,393 (4) | 352,959 / 352,959 (1) |
| SOL | 236,034 / 80,030 (167) | 9,803 / 1,049 (98) | 434,431 / 96,052 (31) | 2,401 / 868 (5) | 378,097 / 112,689 (15) | none |
| AAVE | 17,476 / 5,070 (177) | 504 / 33 (98) | 21,374 / 11,625 (34) | 232 / 43 (4) | 27,011 / 11,786 (16) | none |
| ADA | 30,037 / 6,816 (153) | 1,397 / 185 (95) | 60,149 / 23,718 (38) | 2,232 / 358 (11) | 56,446 / 19,785 (16) | 4,556 / 4,556 (1) |
| ATOM | 6,246 / 930 (118) | 195 / 17 (79) | 8,893 / 3,993 (26) | 308 / 205 (14) | 9,691 / 4,792 (13) | 468 / 468 (1) |
| AVAX | 15,823 / 4,263 (183) | 495 / 91 (112) | 30,823 / 13,747 (37) | 756 / 150 (10) | 34,068 / 11,446 (18) | 540 / 540 (1) |
| BCH | 8,479 / 1,433 (153) | 150 / 13 (94) | 12,824 / 7,331 (27) | 103 / 16 (10) | 12,263 / 7,515 (11) | 1,757 / 1,757 (1) |
| DOGE | 60,055 / 18,750 (209) | 1,828 / 351 (122) | 102,431 / 37,130 (54) | 4,386 / 1,166 (15) | 104,633 / 38,894 (18) | 7,145 / 3,055 (2) |
| DOT | 9,606 / 2,021 (154) | 269 / 20 (94) | 17,908 / 6,185 (34) | 402 / 16 (13) | 19,696 / 11,320 (19) | none |
| FIL | 4,299 / 880 (271) | 95 / 10 (163) | 7,950 / 2,837 (62) | 140 / 36 (23) | 8,927 / 3,280 (26) | 210 / 36 (5) |
| LINK | 14,963 / 3,656 (153) | 461 / 61 (92) | 29,332 / 14,254 (33) | 877 / 143 (11) | 29,809 / 14,098 (17) | 650 / 650 (1) |
| LTC | 21,061 / 4,572 (135) | 581 / 91 (89) | 30,096 / 19,132 (30) | 1,314 / 204 (12) | 39,217 / 23,566 (12) | 2,623 / 1,072 (3) |
| NEAR | 22,787 / 6,181 (229) | 951 / 114 (122) | 44,642 / 14,842 (44) | 986 / 119 (17) | 49,802 / 14,628 (20) | 2,220 / 2,220 (1) |
| PEPE | 12,470 / 3,040 (503) | 860 / 17 (221) | 22,814 / 6,017 (127) | 766 / 19 (21) | 28,407 / 8,380 (52) | 134 / 91 (3) |
| SUI | 12,622 / 3,416 (266) | 581 / 84 (137) | 16,122 / 6,168 (46) | 570 / 124 (16) | 16,085 / 6,288 (29) | 619 / 463 (3) |
| TRX | 7,430 / 2,988 (22) | 87 / 32 (12) | 7,826 / 3,549 (5) | 117 / 74 (3) | 6,024 / 5,343 (2) | 50 / 50 (1) |
| UNI | 6,519 / 1,928 (204) | 208 / 24 (122) | 11,090 / 4,514 (43) | 251 / 67 (16) | 13,452 / 4,798 (17) | 2,836 / 598 (2) |
| XLM | 2,996 / 574 (140) | 104 / 7 (85) | 3,263 / 2,121 (35) | 87 / 27 (11) | 3,220 / 1,684 (18) | none |
| XRP | 134,033 / 43,790 (152) | 5,048 / 1,336 (87) | 165,681 / 76,203 (43) | 5,891 / 1,772 (11) | 171,031 / 89,073 (17) | 3,629 / 3,629 (1) |

Over all fills (the smaller of entry and time exit): median 5,246 USD, 10th percentile 103 USD, the study's size limit. At the lower end's order, the coin and level cells whose own median is too small: 1x 6 of 60, 2x 6 of 60 (9 bps).
