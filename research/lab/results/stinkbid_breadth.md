# S1's stink bids on the other coins Hyperliquid lists, 5 minute bars, result

Pre-registered in `results/stinkbid_breadth_prereg.md` (committed first). Code: `lab.experiments.stinkbid_breadth`, tests `tests/test_stinkbid_breadth.py`. Generated 2026-12-26T09:41:35+00:00. One trial, `hand:stinkbid_breadth:rule`; R5's pool 8,092. **Binance spot bars stand in for Hyperliquid's perps**; funding is not in it.

**Verdict: FAIL** (new coins, 2023-10-01 to 2026-06-30, 20 bps a round trip).

| condition | value | holds |
|---|---|---|
| at least 500 fills in at least 40 coins | 12,053 in 92 | yes |
| mean net above 40 bps a fill | 11.4 | no |
| t above 3, one UTC day one cluster | 0.75 | no |
| each of the three parts above 0 | 33.3, -1.5, -6.2 | no |
| at least 60% of the coins with 10 or more fills positive | 55 of 88 (62%) | yes |
| at 2x all coins together not liquidated and less equity than the 20 alone | 0 liquidations, none is enough against 18,721 EUR | no |

## In words

- The new coins keep 11.4 bps a fill at 20 bps, t 0.75. On the same bars the 20 known coins make 62.2 at 9 bps, which is 51.2 at 20. Cost is not the reason: at 9 bps the new coins make 22.4, still under 40.
- By part: 33.3, -1.5, -6.2 bps. The 4 % level holds 77% of the fills and makes -17.4; 7 and 10 % make 68.2 and 189.5. That was seen after the run, is no result of its own and picks no level.
- They fill in the same crash: up to 241 positions open at once (2024-12-09 21:05), and on 2025-10-10 159 new fills made -598 bps each, the known coins' 83 made -346.
- The wide account makes 9.4 a year per 100 against 25.1 for the 20 alone. Its margin ratio stays higher (50% against 14% at the lowest), with orders of 0.78% of the starting equity against 3.33%.
- The store's hindsight does not show in the numbers: 11.8 bps before a coin's first day in the top 33, 11.4 after. The missing coins (9 % of the coin days) stay untested.

## Calibration on the 20 known coins

9 bps, the same window. 5 minute less 1 minute: +1.2 bps a fill, at most +10 allowed: the study goes on.

|  | fills | net bps a fill | gross bps | take profit | worst bps |
|---|---|---|---|---|---|
| 1 minute bars | 3,417 | 61.0 | 70.0 | 55% | -4629 |
| 5 minute bars built from them | 3,410 | 62.2 | 71.2 | 55% | -4389 |

Of 5,783,040 built bars 5,783,040 are in the store's own 5 minute file and 5,778,996 are equal there in high, low and close.

## The new coins

97 symbols of 100 count on at least one day, 33,171 coin days, a median of 35 a day, the most 65 (2024-12-08), the least 6. Net at 20 bps:

|  | fills | net bps a fill | gross bps | take profit | worst bps |
|---|---|---|---|---|---|
| 2023-10 to 2024-08 | 4,736 | 33.3 | 53.3 | 58% | -7666 |
| 2024-09 to 2025-07 | 5,371 | -1.5 | 18.5 | 55% | -8125 |
| 2025-08 to 2026-06 | 1,946 | -6.2 | 13.8 | 59% | -7011 |
| all | 12,053 | 11.4 | 31.4 | 57% | -8125 |
| level 4% | 9,226 | -17.4 | 2.6 | 51% | -8095 |
| level 7% | 1,957 | 68.2 | 88.2 | 70% | -8125 |
| level 10% | 870 | 189.5 | 209.5 | 89% | -8056 |
| out at the target | 6,868 | 280.0 | 300.0 | 100% | 280 |
| out after 6 hours | 5,185 | -344.3 | -324.3 | 0% | -8125 |
| bars ended | 0 | n/a | n/a | n/a | n/a |
| after the coin's first day in the top 33 | 10,257 | 11.4 | 31.4 | 57% | -8125 |
| before it (chosen with hindsight) | 1,796 | 11.8 | 31.8 | 58% | -5075 |

t by day: all 0.75 on 810 days, after the first day in the top 33 0.72, before it 0.66. At 9 bps: 22.4 bps a fill, t 1.47, parts 44.3, 9.5, 4.8.

The 20 known coins on the same bars at 9 bps: 3,410 fills, 62.2 bps, t by day 3.59, parts 80.0, 68.1, 16.2.

## In the same crash

|  | fills on the ten busiest days | their share of the net | 2025-10-10: fills | net bps a fill | most open at once | at |
|---|---|---|---|---|---|---|
| new coins, 20 bps | 15% | -188% | 159 | -598.5 | 191 | 2024-12-09 21:05 |
| the 20 known, 9 bps | 20% | -12% | 83 | -346.4 | 55 | 2024-03-05 19:55 |
| all, 20 bps | 16% | -76% | 242 | -512.0 | 241 | 2024-12-09 21:05 |

New coins' busiest days: 2024-12-09 (267), 2025-02-03 (234), 2024-04-13 (199), 2024-03-05 (193), 2024-04-12 (183), 2024-08-05 (175), 2025-10-10 (159), 2024-12-19 (149), 2024-06-18 (143), 2025-02-02 (131).

## The account at 2x

Net a year and its lower end per 100 EUR of starting equity; 5 % maintenance is a stand-in. Judged: 9 bps for the known coins, 20 for the new. Tax, funding and the order size limits are not in it.

| cost | account | slots | liquidations | lowest margin ratio | at | drawdown | net a year | lower end | EUR for 180 a month, mean | EUR, lower end |
|---|---|---|---|---|---|---|---|---|---|---|
| judged | the 20 alone | 60 | 0 | 13.7% | 2025-10-10 21:20 | 89.0% | 25.08 | 11.54 | 8,612 | 18,721 |
| judged | all coins | 255 | 0 | 49.8% | 2024-12-09 21:05 | 66.8% | 9.44 | -3.84 | 22,874 | none is enough |
| all at 9 bps | the 20 alone | 60 | 0 | 13.7% | 2025-10-10 21:20 | 89.0% | 25.08 | 11.54 | 8,612 | 18,721 |
| all at 9 bps | all coins | 255 | 0 | 49.9% | 2025-02-03 02:05 | 65.1% | 13.16 | -0.12 | 16,413 | none is enough |
| all at 20 bps | the 20 alone | 60 | 0 | 13.7% | 2025-10-10 21:20 | 89.0% | 20.51 | 7.07 | 10,530 | 30,565 |
| all at 20 bps | all coins | 255 | 0 | 49.8% | 2024-12-09 21:05 | 67.2% | 8.40 | -4.88 | 25,715 | none is enough |
| a slot for every coin that ever counts | all coins | 351 | 0 | 72.7% | 2024-12-09 21:05 | 49.2% | 6.98 | -2.72 | 30,931 | none is enough |

## Coins (20 bps)

|  | fills | net bps a fill | gross bps | take profit | worst bps |
|---|---|---|---|---|---|
| ACE | 53 | -31.6 | -11.6 | 57% | -1851 |
| ALGO | 29 | 10.9 | 30.9 | 55% | -905 |
| ALT | 99 | 78.7 | 98.7 | 62% | -923 |
| APE | 114 | -3.5 | 16.5 | 54% | -1700 |
| APT | 182 | 43.1 | 63.1 | 52% | -1164 |
| AR | 118 | -15.3 | 4.7 | 53% | -1652 |
| ARB | 203 | 8.4 | 28.4 | 53% | -4356 |
| ASTER | 51 | 117.3 | 137.3 | 61% | -907 |
| AVNT | 24 | -53.2 | -33.2 | 58% | -1345 |
| AXS | 1 | 289.5 | 309.5 | 0% | 290 |
| BABY | 7 | -82.0 | -62.0 | 57% | -743 |
| BERA | 33 | -126.3 | -106.3 | 30% | -909 |
| BIO | 94 | -53.3 | -33.3 | 53% | -4444 |
| BLUR | 74 | 107.0 | 127.0 | 62% | -986 |
| BNB | 50 | 69.9 | 89.9 | 44% | -1157 |
| BOME | 173 | -17.5 | 2.5 | 54% | -1828 |
| BONK | 363 | 37.9 | 57.9 | 64% | -5127 |
| CAKE | 119 | 13.5 | 33.5 | 53% | -1308 |
| CELO | 20 | 51.0 | 71.0 | 60% | -686 |
| CFX | 126 | 5.9 | 25.9 | 54% | -1482 |
| CRV | 209 | 16.8 | 36.8 | 56% | -1812 |
| DASH | 20 | 59.3 | 79.3 | 50% | -513 |
| DOGS | 57 | -9.7 | 10.3 | 58% | -1914 |
| DYDX | 165 | 22.8 | 42.8 | 55% | -1547 |
| EIGEN | 154 | -15.2 | 4.8 | 57% | -5127 |
| ENA | 256 | 40.7 | 60.7 | 57% | -3137 |
| ENS | 119 | -3.9 | 16.1 | 55% | -1552 |
| ETC | 77 | 5.7 | 25.7 | 55% | -4204 |
| ETHFI | 204 | -40.1 | -20.1 | 50% | -4371 |
| FET | 293 | 75.6 | 95.6 | 64% | -4971 |
| FLOKI | 186 | 0.6 | 20.6 | 55% | -4607 |
| FTT | 189 | 82.6 | 102.6 | 65% | -1224 |
| GALA | 187 | 4.0 | 24.0 | 54% | -1419 |
| GMT | 115 | -7.5 | 12.5 | 56% | -1425 |
| HBAR | 125 | 48.0 | 68.0 | 58% | -1268 |
| HYPER | 1 | 28.3 | 48.3 | 0% | 28 |
| ICP | 24 | 20.7 | 40.7 | 54% | -808 |
| INJ | 218 | 23.3 | 43.3 | 54% | -1468 |
| IO | 117 | -16.9 | 3.1 | 54% | -1484 |
| JTO | 166 | 50.2 | 70.2 | 63% | -1464 |
| KAITO | 19 | -105.6 | -85.6 | 42% | -819 |
| LAYER | 59 | -228.7 | -208.7 | 54% | -3405 |
| LDO | 226 | 20.7 | 40.7 | 61% | -4623 |
| LUNC | 104 | 14.5 | 34.5 | 55% | -1468 |
| MEME | 222 | -17.2 | 2.8 | 55% | -1766 |
| MKR | 75 | 55.4 | 75.4 | 57% | -1227 |
| NEIRO | 197 | -30.2 | -10.2 | 56% | -1706 |
| NOT | 154 | 11.1 | 31.1 | 56% | -1578 |
| OM | 79 | -322.4 | -302.4 | 49% | -8125 |
| ONDO | 39 | -42.2 | -22.2 | 56% | -4111 |
| OP | 204 | 45.3 | 65.3 | 57% | -4567 |
| ORDI | 296 | -4.5 | 15.5 | 54% | -2069 |
| PENDLE | 199 | 60.8 | 80.8 | 62% | -1746 |
| PENGU | 198 | 25.2 | 45.2 | 57% | -4194 |
| PEOPLE | 218 | -82.4 | -62.4 | 53% | -2181 |
| PIXEL | 83 | -36.6 | -16.6 | 52% | -1575 |
| PNUT | 197 | -41.4 | -21.4 | 56% | -1871 |
| POL | 120 | 12.1 | 32.1 | 52% | -3610 |
| POLYX | 55 | 0.3 | 20.3 | 58% | -1374 |
| PUMP | 71 | 39.2 | 59.2 | 55% | -1136 |
| PYTH | 81 | 58.6 | 78.6 | 53% | -846 |
| RENDER | 191 | 104.9 | 124.9 | 63% | -858 |
| RUNE | 196 | -16.1 | 3.9 | 53% | -2677 |
| S | 242 | 32.9 | 52.9 | 57% | -4497 |
| SAGA | 136 | 23.0 | 43.0 | 58% | -1684 |
| SAND | 22 | -96.0 | -76.0 | 41% | -968 |
| SEI | 245 | 57.0 | 77.0 | 60% | -4138 |
| SHIB | 186 | 78.1 | 98.1 | 61% | -2900 |
| SNX | 73 | 49.4 | 69.4 | 63% | -1228 |
| STRK | 121 | -8.9 | 11.1 | 54% | -1218 |
| STX | 143 | 66.4 | 86.4 | 58% | -1192 |
| SUSHI | 68 | 30.7 | 50.7 | 59% | -1202 |
| TAO | 195 | 21.2 | 41.2 | 61% | -3840 |
| TIA | 244 | -0.6 | 19.4 | 55% | -5905 |
| TNSR | 43 | 90.2 | 110.2 | 56% | -689 |
| TON | 72 | 61.3 | 81.3 | 57% | -1538 |
| TRB | 271 | -28.0 | -8.0 | 58% | -7666 |
| TRUMP | 97 | 42.8 | 62.8 | 58% | -1508 |
| TURBO | 99 | -18.7 | 1.3 | 49% | -1487 |
| UMA | 7 | 81.8 | 101.8 | 57% | -399 |
| USUAL | 53 | -179.8 | -159.8 | 53% | -2095 |
| VIRTUAL | 109 | 18.7 | 38.7 | 60% | -4851 |
| WCT | 47 | -344.9 | -324.9 | 49% | -5075 |
| WIF | 342 | -1.2 | 18.8 | 58% | -7011 |
| WLD | 421 | 23.5 | 43.5 | 59% | -4887 |
| WLFI | 60 | 20.8 | 40.8 | 63% | -3211 |
| XPL | 77 | 17.1 | 37.1 | 55% | -982 |
| YGG | 90 | -9.6 | 10.4 | 61% | -1461 |
| ZEC | 134 | 5.9 | 25.9 | 65% | -1665 |
| ZEN | 183 | 6.3 | 26.3 | 64% | -2180 |
| ZK | 70 | 57.9 | 77.9 | 59% | -1618 |
| ZRO | 105 | 54.8 | 74.8 | 57% | -1102 |

## What follows

Fail: the idea ends here. No other coin list, volume limit, level or leverage is tried. F1, F2 and C1 stay as they are.
