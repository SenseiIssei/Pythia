# Price gaps of the same perp between Hyperliquid and Kraken Futures

Pre-registered in `results/hl_kraken_gap_prereg.md` (committed first). Code: `lab.experiments.hl_kraken_gap`, tests
`tests/test_hl_kraken_gap.py`. The tables below the marker are generated.

## Reading (written after the run)

**Fail by the registered rule: only the count holds (40 round trips, just enough, in 22 coins), the idea ends.** The mean is
-94.7 bps of one leg after fees and funding, clustered t -4.01, 5 of 40 won. No other threshold, size, exit or subset follows.

- **The gap is gone before one can trade it.** The signals showed 91 bps on average. One slot later, at the entry, the mid gap was
  10 bps or less in 32 of 40 and had changed sign in 28. Those 32 lost 123 bps on average and none won.
- **Fees do not decide it.** Before any fee the prices alone lost 76 bps; the four fills cost 19.
- **Large gaps are rare and do not last.** The median gap is 6.6 bps, 60 bps were to be had in 0.18 % of the pairs, and a gap says little
  about the one five minutes later (correlation 0.14). The two largest, LDO at 2,747 bps and ETHFI at 1,529, were one slot on
  Kraken and gone in the next.
- **Probably much of it is no gap at all.** Kraken's book is taken 32 s before Hyperliquid's. When prices swing by a percent in that
  time the two books differ without the venues ever having differed. That fits the flipping sign, but these books cannot
  prove it.
- **Few independent events.** 13 of the 40 opened in one slot, 2026-12-04 22:50, in a falling market, 12 are STRK. The second half has 6
  round trips on 3 days; its t says nothing.
- **What looks good is not a result.** The 8 entries whose gap was still above 10 bps made +20 bps (t 0.93). That is seen after the verdict,
  8 trades, and no new rule.

**ACE: the name filter took out a real difference, and that flattered the numbers.** The filter for "another coin under the same name"
(median ratio above 1.5) removed ACE. Its ratio was no unit: it moved between 1.6 and 2.2 in the days before Kraken delisted it on 2026-11-27,
and Hyperliquid's price was near Binance's while Kraken's was at about half. Whether Kraken's ACE was the same coin cannot be settled
from the books. The rule would have sold it on Hyperliquid at a gap of 6,380 bps, seen it widen to 11,670, stood at -3,978 bps
and closed at -1,064 when the recording ended. With it the mean is -118.3. So "0 round trips widened by more than 500 bps" and "worst loss
-343 bps" hold for the judged coins only: **a gap that does last can cost 40 % of a leg while it is open**.

**INIT**, 49 % under Binance on Hyperliquid on 2026-12-22, is not in here: Kraken Futures does not list it.

**Capital.** A 1,000 USD account on each venue could have held 34.7 round trips in 30 days, at -89 bps each. Margin on two venues ties up
twice the capital, so on capital every number here is at most half. A transfer between them takes time, so the losing leg cannot be
refilled from the winning one while a gap widens.

**Limits.** One book every 5 minutes, the legs half a minute apart, 32 days, all in R6's lockbox because no older books exist. The result is
about this rule on these books. It does not say what someone sees who watches both venues every second.

**Deviation.** After the first run the ACE table, the split by the gap at the entry and the correlation were added to the report. The
40 trades, the verdict and the account are identical in both runs.

**Checked after the run.** `lab.experiments.hl_kraken_gap_check` goes through the raw books slot by slot without importing the study:
the same 40 round trips, largest difference 1e-11 bps, the same mean and clustered t. The leak check is green on real pairs.

<!-- generated below by lab.experiments.hl_kraken_gap; edit above this line only -->

Generated 2026-12-26T09:28:30+00:00. Books of 2026-11-24 to 2026-12-25, wholly in R6's lockbox. Bps of one leg of 100 USD; every t with the round trips that start on one UTC day as one cluster. Trials: hand:hl_kraken_gap:rule; pool 8,091.

## Verdict: fail (40 round trips in 22 coins)

| rule | holds |
|---|---|
| at least 40 round trips in at least 10 coins | yes |
| mean net above 20 bps | no |
| t with days clustered above 2 | no |
| mean under stress above 0 | no |
| both halves above 0 | no |
| no coin above 30 % of the net profit | no |

## Result

| set | trips | coins | days | mean | median | won | t |
|---|---|---|---|---|---|---|---|
| all | 40 | 22 | 12 | -94.7 | -101.5 | 12 % | -4.01 |
| first half (to 2026-12-09) | 34 | 22 | 9 | -107.3 | -123.3 | 9 % | -4.74 |
| second half (from 2026-12-10) | 6 | 3 | 3 | -23.4 | -21.8 | 33 % | -28.71 |
| closed by the gap | 40 | 22 | 12 | -94.7 | -101.5 | 12 % | -4.01 |
| closed after 72 hours | 0 | 0 | 0 | n/a | n/a | n/a | n/a |
| closed at the end of a recording | 0 | 0 | 0 | n/a | n/a | n/a | n/a |
| without those | 40 | 22 | 12 | -94.7 | -101.5 | 12 % | -4.01 |
| mid gap at the entry already 10 bps or less | 32 | 19 | 10 | -123.4 | -128.5 | 0 % | -6.93 |
| mid gap at the entry above 10 bps | 8 | 5 | 7 | +20.1 | +21.1 | 62 % | 0.93 |
| an account of 1,000 USD on each venue | 37 | 19 | 12 | -89.2 | -84.0 | 14 % | -4.07 |

Under stress (10 bps more a round trip): mean -104.7. The mean split: price -75.9, fees -19.0, funding +0.2. Largest coin: WLFI, no share, the sum is not above 0. 0 signals had no entry (the next slot was missing or did not hold the quantity). 0 funding hours took the last stored rate.

Closed by the gap after a median of 0.1 hours, 90th percentile 0.3, longest 0.7. Worst loss while open: STRK of 2026-12-03 17:35, -343 bps (closed at -343). The gap widened by more than 500 bps over the entry's in 0 round trips.

A 1,000 USD account on each venue (10 positions at a time) could have held 34.7 round trips in 30 days; 3 found it full.

## The books

69 coins are recorded on both venues, 537,188 slots with both books. Dropped: 145 more than 120 s apart, 0 with an empty or crossed book. 537,043 pairs are left. Hyperliquid's book is 31.7 s after Kraken's in the median (29.6 to 35.7 from the 1st to the 99th percentile, at most 120 s apart). Left out as another coin or unit: ACE. The gap's correlation with the next slot's: 0.14 in the median over the coins.

Leak check: green, 24 runs, cut at 2026-11-28 05:11, 2026-11-28 05:15, 2026-12-05 12:56, 2026-12-05 13:00, 2026-12-24 14:51, 2026-12-24 14:55.

## Gaps per coin

Mid gap, Hyperliquid over Kraken; its size without the sign. The last column: the share of pairs at which 100 USD a leg had 60 bps or more after walking both books, before fees.

|  | pairs | median | size p50 | p90 | p99 | largest | 60 bps to have |
|---|---|---|---|---|---|---|---|
| all | 536347 | -1.3 | 6.6 | 19.2 | 43.3 | 2747 | 0.183 % |
| STRK | 9200 | -3.1 | 10.6 | 36.3 | 98.1 | 379 | 2.152 % |
| WLFI | 9199 | -5.9 | 9.6 | 31.7 | 95.2 | 380 | 0.935 % |
| APE | 5745 | -6.6 | 12.4 | 33.2 | 68.7 | 214 | 0.104 % |
| ZEC | 9198 | +3.8 | 8.7 | 25.6 | 66.9 | 249 | 0.989 % |
| FET | 9198 | +7.5 | 9.9 | 27.9 | 54.3 | 141 | 0.239 % |
| XPL | 9198 | -3.2 | 7.9 | 22.4 | 53.0 | 680 | 0.283 % |
| TRUMP | 9199 | -3.8 | 8.1 | 22.9 | 52.7 | 207 | 0.283 % |
| ALGO | 6609 | -8.9 | 10.5 | 27.2 | 51.8 | 212 | 0.182 % |
| NOT | 1727 | -5.6 | 11.4 | 28.1 | 51.2 | 109 | 0.116 % |
| RUNE | 2875 | +15.3 | 15.8 | 35.9 | 51.0 | 136 | 0.104 % |
| NEAR | 9199 | +1.3 | 6.6 | 19.3 | 46.2 | 165 | 0.294 % |
| ENA | 9199 | +1.4 | 6.7 | 19.9 | 45.6 | 185 | 0.239 % |
| ZRO | 9198 | +2.1 | 7.7 | 21.5 | 44.6 | 266 | 0.098 % |
| PYTH | 5454 | -5.2 | 8.0 | 21.4 | 44.3 | 135 | 0.092 % |
| PUMP | 9199 | +4.1 | 6.9 | 19.9 | 43.7 | 147 | 0.185 % |
| WLD | 9198 | -1.6 | 6.2 | 17.6 | 43.6 | 205 | 0.239 % |
| STX | 3163 | -6.2 | 8.5 | 21.8 | 42.2 | 248 | 0.095 % |
| RENDER | 8621 | -12.5 | 13.0 | 26.6 | 42.1 | 132 | 0.093 % |
| PEPE | 9200 | +1.6 | 6.0 | 18.0 | 41.9 | 152 | 0.130 % |
| VIRTUAL | 8043 | -7.2 | 9.0 | 21.7 | 41.7 | 146 | 0.112 % |
| WIF | 9195 | -3.3 | 7.3 | 19.8 | 41.6 | 222 | 0.141 % |
| ONDO | 9199 | -6.7 | 8.1 | 20.0 | 41.5 | 129 | 0.174 % |
| ATOM | 9197 | -13.0 | 13.3 | 25.7 | 41.1 | 216 | 0.054 % |
| CRV | 9197 | -7.2 | 8.6 | 20.3 | 40.3 | 183 | 0.109 % |
| ETHFI | 9197 | +2.0 | 7.0 | 18.7 | 39.8 | 1529 | 0.130 % |
| ICP | 9197 | -7.4 | 8.3 | 19.2 | 39.6 | 269 | 0.043 % |
| TIA | 9197 | -1.5 | 5.8 | 16.5 | 39.2 | 293 | 0.228 % |
| RSR | 1438 | -10.6 | 11.1 | 24.1 | 39.2 | 60 | 0.000 % |
| ARB | 9199 | -3.4 | 6.4 | 17.9 | 39.0 | 128 | 0.163 % |
| OP | 9197 | -9.0 | 9.9 | 21.8 | 38.8 | 189 | 0.098 % |
| BTC | 9198 | +5.9 | 6.7 | 16.7 | 38.7 | 188 | 0.185 % |
| PENGU | 9198 | -6.3 | 7.7 | 18.7 | 38.5 | 720 | 0.098 % |
| FIL | 9198 | -3.5 | 6.6 | 17.7 | 38.5 | 141 | 0.163 % |
| INJ | 9198 | -1.6 | 6.9 | 18.7 | 38.5 | 153 | 0.098 % |
| W | 286 | -10.4 | 10.8 | 21.3 | 38.3 | 81 | 0.000 % |
| SAND | 3449 | -11.3 | 11.9 | 23.5 | 38.0 | 112 | 0.087 % |
| DASH | 9197 | -5.1 | 8.2 | 19.9 | 37.0 | 301 | 0.054 % |
| LDO | 8332 | -0.8 | 5.7 | 16.1 | 37.0 | 2747 | 0.132 % |
| ETH | 9197 | +5.4 | 6.4 | 16.5 | 36.7 | 148 | 0.152 % |
| SEI | 9196 | +0.0 | 5.8 | 16.7 | 36.3 | 139 | 0.120 % |
| UNI | 9199 | -1.0 | 5.3 | 15.2 | 35.9 | 106 | 0.163 % |
| APT | 9198 | -1.4 | 5.6 | 15.7 | 35.8 | 172 | 0.098 % |
| BONK | 9197 | -2.7 | 6.9 | 17.4 | 35.6 | 151 | 0.043 % |
| SOL | 9198 | +3.1 | 5.2 | 14.7 | 35.0 | 169 | 0.087 % |
| EIGEN | 1151 | -6.8 | 7.0 | 20.6 | 34.7 | 51 | 0.000 % |
| TAO | 9199 | -1.7 | 5.9 | 16.1 | 34.5 | 125 | 0.098 % |
| ETC | 9197 | -8.5 | 9.1 | 20.8 | 34.4 | 141 | 0.109 % |
| ASTER | 9199 | +0.3 | 4.6 | 13.5 | 33.9 | 138 | 0.120 % |
| AAVE | 9198 | -1.3 | 5.5 | 15.3 | 33.8 | 131 | 0.130 % |
| ZK | 286 | -8.4 | 9.3 | 20.7 | 33.7 | 109 | 0.350 % |
| HYPE | 6033 | -3.5 | 6.0 | 16.1 | 33.7 | 108 | 0.099 % |
| HBAR | 9198 | -2.7 | 5.3 | 14.8 | 33.2 | 171 | 0.098 % |
| DOGE | 9199 | +2.4 | 4.8 | 13.8 | 32.6 | 232 | 0.076 % |
| DOT | 9198 | -3.7 | 5.6 | 15.2 | 32.4 | 155 | 0.076 % |
| SUI | 9199 | +0.1 | 4.7 | 13.6 | 31.9 | 135 | 0.087 % |
| XRP | 9198 | +2.5 | 4.6 | 13.3 | 31.6 | 144 | 0.098 % |
| LINK | 9199 | +3.0 | 5.3 | 14.3 | 31.6 | 104 | 0.076 % |
| LTC | 9199 | -0.1 | 5.0 | 14.7 | 31.5 | 146 | 0.087 % |
| ADA | 9199 | -1.9 | 4.9 | 14.0 | 31.3 | 159 | 0.076 % |
| PENDLE | 2302 | -4.1 | 6.5 | 16.4 | 31.0 | 63 | 0.000 % |
| BCH | 9199 | -1.6 | 4.8 | 13.8 | 30.6 | 120 | 0.054 % |
| AVAX | 9198 | -0.2 | 4.5 | 12.9 | 30.1 | 120 | 0.087 % |
| BNB | 9199 | +3.3 | 4.8 | 12.9 | 29.9 | 181 | 0.065 % |
| SHIB | 9198 | -1.5 | 4.8 | 13.5 | 29.3 | 228 | 0.054 % |
| XLM | 9199 | -2.7 | 4.7 | 12.9 | 28.6 | 157 | 0.054 % |
| POL | 1726 | -0.7 | 3.6 | 10.7 | 22.3 | 46 | 0.000 % |
| PAXG | 9199 | +5.0 | 5.1 | 10.5 | 17.8 | 61 | 0.000 % |
| TRX | 9199 | +2.6 | 3.3 | 8.2 | 13.1 | 247 | 0.000 % |

## Gaps per UTC hour

|  | pairs | median | size p50 | p90 | p99 | largest | 60 bps to have |
|---|---|---|---|---|---|---|---|
| 00 | 22392 | -1.2 | 6.3 | 17.8 | 40.0 | 279 | 0.161 % |
| 01 | 22333 | -0.7 | 6.6 | 18.8 | 41.7 | 330 | 0.116 % |
| 02 | 22392 | -1.2 | 6.9 | 20.1 | 44.3 | 263 | 0.179 % |
| 03 | 22392 | -0.3 | 6.5 | 18.6 | 40.1 | 123 | 0.085 % |
| 04 | 22160 | -0.7 | 5.9 | 16.9 | 35.4 | 286 | 0.063 % |
| 05 | 22006 | -0.8 | 6.2 | 17.9 | 38.8 | 351 | 0.127 % |
| 06 | 22392 | -1.1 | 6.2 | 17.8 | 37.8 | 358 | 0.116 % |
| 07 | 22337 | -1.0 | 6.2 | 17.6 | 35.4 | 379 | 0.076 % |
| 08 | 22066 | -1.3 | 6.3 | 18.1 | 40.3 | 248 | 0.118 % |
| 09 | 22389 | -1.0 | 6.2 | 18.0 | 41.6 | 258 | 0.161 % |
| 10 | 22392 | -1.2 | 6.3 | 18.3 | 42.4 | 224 | 0.156 % |
| 11 | 22392 | -1.6 | 6.2 | 18.2 | 36.4 | 118 | 0.058 % |
| 12 | 22392 | -1.4 | 6.6 | 19.0 | 42.6 | 174 | 0.121 % |
| 13 | 22392 | -1.7 | 6.9 | 20.8 | 52.8 | 182 | 0.313 % |
| 14 | 22392 | -1.4 | 7.8 | 23.5 | 50.7 | 205 | 0.259 % |
| 15 | 22392 | -1.9 | 8.1 | 24.1 | 47.6 | 176 | 0.201 % |
| 16 | 22392 | -2.0 | 7.5 | 21.3 | 45.2 | 212 | 0.308 % |
| 17 | 22392 | -1.7 | 6.9 | 20.2 | 44.3 | 341 | 0.179 % |
| 18 | 22392 | -1.8 | 6.7 | 19.7 | 42.5 | 235 | 0.121 % |
| 19 | 22392 | -1.6 | 6.2 | 18.1 | 40.4 | 148 | 0.183 % |
| 20 | 22392 | -1.6 | 6.5 | 19.5 | 43.8 | 380 | 0.366 % |
| 21 | 22392 | -1.3 | 6.3 | 18.6 | 42.4 | 214 | 0.205 % |
| 22 | 22392 | -1.7 | 6.7 | 20.6 | 74.2 | 2747 | 0.464 % |
| 23 | 22392 | -1.3 | 6.3 | 18.4 | 45.3 | 680 | 0.250 % |

## Every round trip

Worst: the lowest result of closing at a pair on the way, all fees and the funding so far included.

| coin | entry | dear | hours | how | signal | gap in | largest | gap out | price | funding | net | worst |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| WLFI | 2026-11-28 05:15 | Hyperliquid | 0.2 | gap | 123 | 104 | 104 | -156 | +139.6 | -0.0 | +121.3 | -112 |
| TRUMP | 2026-12-01 18:10 | Hyperliquid | 0.1 | gap | 102 | 6 | 6 | -26 | +14.0 | -0.0 | -5.0 | -33 |
| NEAR | 2026-12-03 14:15 | Hyperliquid | 0.2 | gap | 74 | 51 | 51 | -15 | +50.7 | -0.0 | +31.5 | -34 |
| STRK | 2026-12-03 17:35 | Hyperliquid | 0.1 | gap | 324 | -257 | -1 | -1 | -324.5 | -0.0 | -343.3 | -343 |
| AAVE | 2026-12-04 22:50 | Kraken | 0.1 | gap | 115 | -39 | 25 | 25 | -121.5 | -0.0 | -140.6 | -141 |
| APT | 2026-12-04 22:50 | Kraken | 0.1 | gap | 66 | -77 | 47 | 47 | -158.8 | -0.0 | -177.8 | -178 |
| ARB | 2026-12-04 22:50 | Kraken | 0.1 | gap | 65 | -89 | 33 | 33 | -149.3 | -0.0 | -168.2 | -168 |
| AVAX | 2026-12-04 22:50 | Kraken | 0.1 | gap | 97 | -93 | 12 | 12 | -129.6 | -0.0 | -148.6 | -149 |
| BCH | 2026-12-04 22:50 | Kraken | 0.1 | gap | 63 | -76 | 17 | 17 | -137.3 | -0.0 | -156.3 | -156 |
| FIL | 2026-12-04 22:50 | Kraken | 0.1 | gap | 95 | -58 | 7 | 7 | -121.0 | -0.0 | -140.1 | -140 |
| LTC | 2026-12-04 22:50 | Kraken | 0.1 | gap | 82 | -63 | 15 | 15 | -111.8 | -0.0 | -130.8 | -131 |
| ONDO | 2026-12-04 22:50 | Kraken | 0.1 | gap | 66 | -96 | 22 | 22 | -172.2 | -0.0 | -191.2 | -191 |
| PUMP | 2026-12-04 22:50 | Kraken | 0.1 | gap | 60 | -60 | 32 | 32 | -143.1 | -0.0 | -162.1 | -162 |
| TAO | 2026-12-04 22:50 | Kraken | 0.1 | gap | 117 | -50 | 8 | 8 | -101.3 | -0.0 | -120.4 | -120 |
| TIA | 2026-12-04 22:50 | Kraken | 0.1 | gap | 109 | -118 | 22 | 22 | -190.7 | -0.0 | -209.7 | -210 |
| TRUMP | 2026-12-04 22:50 | Kraken | 0.1 | gap | 79 | -62 | -10 | -10 | -92.8 | -0.0 | -111.8 | -112 |
| WLD | 2026-12-04 22:50 | Kraken | 0.1 | gap | 85 | -73 | 19 | 19 | -121.1 | -0.0 | -140.1 | -140 |
| ZEC | 2026-12-04 23:00 | Hyperliquid | 0.1 | gap | 66 | -64 | -20 | -20 | -65.0 | -0.0 | -84.0 | -84 |
| XPL | 2026-12-05 01:40 | Hyperliquid | 0.1 | gap | 76 | -3 | 49 | 49 | -107.2 | -0.0 | -126.1 | -126 |
| FET | 2026-12-05 13:00 | Kraken | 0.2 | gap | 63 | 14 | 70 | -44 | +18.7 | -0.0 | -0.3 | -117 |
| PENGU | 2026-12-05 13:00 | Kraken | 0.1 | gap | 63 | 2 | 59 | 59 | -72.3 | -0.0 | -91.3 | -91 |
| STRK | 2026-12-05 15:25 | Hyperliquid | 0.1 | gap | 83 | 4 | 4 | -18 | -8.6 | -0.0 | -27.6 | -49 |
| ZEC | 2026-12-05 16:50 | Hyperliquid | 0.1 | gap | 87 | 2 | 2 | -14 | +3.5 | -0.0 | -15.5 | -31 |
| STRK | 2026-12-05 23:05 | Hyperliquid | 0.1 | gap | 98 | -90 | -20 | -20 | -112.1 | -0.0 | -131.2 | -131 |
| STRK | 2026-12-06 07:10 | Kraken | 0.1 | gap | 133 | -28 | 2 | 2 | -62.1 | -0.0 | -81.2 | -81 |
| STRK | 2026-12-06 15:05 | Kraken | 0.1 | gap | 73 | -80 | 92 | 92 | -211.5 | -0.0 | -230.7 | -231 |
| STRK | 2026-12-06 15:40 | Hyperliquid | 0.1 | gap | 63 | -41 | 99 | 99 | -162.9 | -0.0 | -181.9 | -182 |
| STRK | 2026-12-07 07:55 | Kraken | 0.3 | gap | 63 | 41 | 75 | 75 | -61.8 | +1.7 | -78.8 | -79 |
| STRK | 2026-12-07 17:45 | Kraken | 0.1 | gap | 96 | -20 | -1 | -1 | -33.1 | -0.0 | -52.2 | -52 |
| STRK | 2026-12-08 03:25 | Kraken | 0.1 | gap | 62 | -17 | -11 | -11 | -27.7 | -0.0 | -46.7 | -47 |
| STRK | 2026-12-08 05:45 | Hyperliquid | 0.1 | gap | 87 | -225 | -53 | -53 | -193.1 | -0.0 | -212.3 | -212 |
| STRK | 2026-12-08 08:20 | Kraken | 0.2 | gap | 80 | 20 | 20 | -28 | +29.5 | -0.0 | +10.6 | -34 |
| SOL | 2026-12-09 19:15 | Kraken | 0.1 | gap | 88 | -14 | 13 | 13 | -29.9 | -0.0 | -48.9 | -49 |
| UNI | 2026-12-09 19:15 | Kraken | 0.1 | gap | 65 | -8 | 23 | 23 | -37.1 | -0.0 | -56.1 | -56 |
| TRUMP | 2026-12-14 10:55 | Hyperliquid | 0.1 | gap | 113 | -0 | -0 | -23 | -4.2 | +1.4 | -21.9 | -44 |
| ZEC | 2026-12-22 20:30 | Hyperliquid | 0.1 | gap | 125 | -32 | 58 | 58 | -101.5 | -0.0 | -120.7 | -121 |
| STRK | 2026-12-22 20:35 | Kraken | 0.1 | gap | 146 | -22 | 11 | 11 | -55.8 | -0.0 | -74.8 | -75 |
| ZEC | 2026-12-22 21:20 | Hyperliquid | 0.7 | gap | 64 | 88 | 94 | -16 | +77.2 | +4.1 | +61.7 | -45 |
| ZEC | 2026-12-22 22:40 | Hyperliquid | 0.3 | gap | 71 | 83 | 83 | 13 | +54.7 | +1.0 | +36.7 | -33 |
| ZEC | 2026-12-24 14:55 | Hyperliquid | 0.4 | gap | 66 | 25 | 56 | 19 | -3.0 | +0.3 | -21.7 | -59 |

## The rule on the coins left out by name, not judged (added after the first run)

Median ratio Hyperliquid over Kraken: ACE 1.91. With these round trips the mean of all 41 would be -118.3.

| coin | entry | dear | hours | how | signal | gap in | largest | gap out | price | funding | net | worst |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ACE | 2026-11-25 00:10 | Hyperliquid | 57.9 | end | 6006 | 6380 | 11670 | 8114 | -2018.8 | +975.3 | -1063.7 | -3978 |
