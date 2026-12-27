# The stink bids against Hyperliquid's own daily lows and funding

**For the owner: on Hyperliquid the stink bids would have earned about a fifth less than our tests on Binance prices say, because about one bid in 25, nearly always a winner, was never reached there; funding costs next to nothing, and the accounts at 1x and 2x live through the venue's lows, at 2x only narrowly.**

Pre-registered in `results/stinkbid_hl_lows_prereg.md` (committed first). Code: `lab.experiments.stinkbid_hl_lows`, a second program
`lab.experiments.stinkbid_hl_lows_check`, tests `tests/test_stinkbid_hl_lows.py`. The tables below the marker are generated.

## Reading (written after the run)

**Worse at the venue, by the registered reading, and only just.** The change is -11.2 bps a fill at 9 bps (-10.8 at 20), the
limit was -10. The other two conditions for "worse" do not hold. A measurement on known fills, 0 trials: it says nothing new about
whether the edge is real.

- **Missed fills are the whole loss.** Of 3,764 covered fills Hyperliquid's low surely did not reach 151 (4.0 %). They made +271 bps
  each on spot, most of them the full take profit: a short dip only spot had, then the bounce. Without them the
  covered fills fall from +59.2 to about +48 bps at 9 bps, from +48.2 to about +37 at 20.
- **Funding is nothing here**: a hold of at most 6 hours pays 0.4 bps in the mean.
- **The accounts live.** At the venue's lows the 2x account's lowest margin ratio is 13.5 % instead of 18.3 % (2025-10-10 21:20 UTC) and
  its worst drop 91 % of the starting equity instead of 87 %. No liquidation at 1x or 2x in either version; the two versions
  give the same, since that night's lows fell in one hour.
- **Equity for 180 EUR a month at 20 bps, 2x**: 15,400 EUR from the mean instead of 12,400, and 58,600 instead of 31,000 at the lower
  end. `stinkbid_capital`'s "too small for the goal" holds all the more.
- **Hyperliquid had crashes of its own.** On an ordinary day the lows are the same (median difference 2 bps). But on 2024-02-28 PEPE fell 51 %
  below its open there and 3 % on spot, DOGE 46 against 4, and on 2024-01-03 SOL 43 against 20. On 54 coin days only Hyperliquid fell
  10 %, on 32 only spot. On 2025-10-10 13 of the 20 coins went deeper there, SOL by 14 points; ATOM's fall to almost 0 was
  Binance's alone.

**How firm is the label?** Not very, and it stays as registered. 77 of the 151 misses are from 2023, when the perps were new (-26.5
bps a fill); from 2024 on the change is -7.5, which alone would read "cannot be told". 27 misses were missed by under 10 bps, about
the size of the basis noise at 00:00. Two things pull the other way: a yes only says the day's low got there, and among the
tested fills, where a miss cannot hide, 10.0 % were missed instead of 4.0 %.

**Limits.** Fills only Hyperliquid would have given are not counted, so the change leans to the bad side; how much they would have
made is not known. Take profits and exits stay spot's. Candles are trade prices; the venue liquidates on its mark price, and
where it was shallower than spot (ATOM) that help is left out. The method's check fits but is thin: 21 touches on 6 days of
December 2026, 20 of them called reached and none of those denied by the real minutes, one called missed and confirmed. With
19 instead of 20 it would have decided nothing; the label does not depend on it.

**Checked**: all 4,607 fills and the four accounts came back exactly before a Hyperliquid price was read. The second program, which
shares no code with the study, gives the same 90 numbers (largest difference 2e-13). The last section of the tables was
added after the first run, whose numbers did not change. F1, F2 and C1, their jobs, caps and judging dates stay as they
are; F1 and F2 already run on Hyperliquid's own minutes and carry none of this error.

<!-- generated below by lab.experiments.stinkbid_hl_lows; edit above this line only -->

Generated 2026-12-27T06:20:29+00:00. 0 trials. Before any Hyperliquid price the 4,607 fills came back equal in every field and `stinkbid_capital`'s cascades and accounts at 1x and 2x within 0.

## Reading: worse at the venue

| condition | holds |
|---|---|
| worse: missed at least 10 % | no |
| worse: change at or below -10 bps | yes |
| worse: a liquidation at 2x, low hour | no |
| carries over: missed at most 5 % | yes |
| carries over: missed at most 10 % of the tested | yes |
| carries over: change above -5 bps | no |
| carries over: no liquidation in either version | yes |
| carries over: the minutes deny at most 10 % | yes |

## Coverage

3,764 of the 4,276 fills before 2026-07-01. Per coin and year covered / all:

| coin | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|
| BTC | 0 / 0 | 8 / 8 | 14 / 14 | 7 / 7 | 3 / 3 |
| ETH | 0 / 0 | 12 / 12 | 30 / 30 | 44 / 44 | 8 / 8 |
| SOL | 0 / 8 | 61 / 79 | 64 / 64 | 44 / 44 | 11 / 11 |
| AAVE | 0 / 1 | 24 / 57 | 78 / 78 | 58 / 58 | 20 / 20 |
| ADA | 0 / 2 | 13 / 37 | 76 / 76 | 61 / 61 | 13 / 13 |
| ATOM | 0 / 1 | 30 / 35 | 62 / 62 | 36 / 36 | 8 / 8 |
| AVAX | 0 / 2 | 55 / 74 | 86 / 86 | 47 / 47 | 12 / 12 |
| BCH | 0 / 2 | 27 / 55 | 64 / 64 | 27 / 27 | 20 / 20 |
| DOGE | 0 / 8 | 46 / 61 | 123 / 123 | 65 / 65 | 11 / 11 |
| DOT | 0 / 2 | 13 / 41 | 67 / 67 | 58 / 58 | 17 / 17 |
| FIL | 0 / 8 | 13 / 90 | 97 / 97 | 97 / 97 | 35 / 35 |
| LINK | 0 / 1 | 31 / 48 | 70 / 70 | 60 / 60 | 10 / 10 |
| LTC | 0 / 2 | 40 / 50 | 60 / 60 | 45 / 45 | 12 / 12 |
| NEAR | 0 / 3 | 24 / 72 | 100 / 100 | 59 / 59 | 24 / 24 |
| PEPE | 0 / 0 | 226 / 229 | 285 / 285 | 112 / 112 | 24 / 24 |
| SUI | 0 / 0 | 76 / 79 | 130 / 130 | 83 / 83 | 27 / 27 |
| TRX | 0 / 0 | 1 / 7 | 15 / 15 | 6 / 6 | 0 / 0 |
| UNI | 0 / 0 | 17 / 40 | 96 / 96 | 75 / 75 | 26 / 26 |
| XLM | 0 / 2 | 0 / 35 | 31 / 83 | 38 / 38 | 23 / 23 |
| XRP | 0 / 1 | 31 / 56 | 84 / 84 | 49 / 49 | 9 / 9 |
| all | 0 / 43 | 748 / 1165 | 1632 / 1684 | 1071 / 1071 | 313 / 313 |

Coin days with volume but no basis: 6: BCH 2023-06-30 (basis more than 5 % off, +8.1%), DOGE 2023-04-03 (basis more than 5 % off, +21.0%), NEAR 2023-11-01 (basis more than 5 % off, +10.0%), PEPE 2023-05-05 (no spot minute at 00:00), SUI 2023-05-03 (no spot minute at 00:00), XLM 2024-11-23 (basis more than 5 % off, +30.6%).

## Reached or missed

Tested: spot's low of the day lies in the fill's own hour, so a miss cannot hide behind another hour.

|  | covered fills | surely missed | share | tested | missed of them | share |
|---|---|---|---|---|---|---|
| all | 3,764 | 151 | 4.0% | 1,442 | 144 | 10.0% |
| 4% | 2,856 | 109 | 3.8% | 912 | 102 | 11.2% |
| 7% | 620 | 28 | 4.5% | 334 | 28 | 8.4% |
| 10% | 288 | 14 | 4.9% | 196 | 14 | 7.1% |
| 2023 | 748 | 77 | 10.3% | 400 | 72 | 18.0% |
| 2024 | 1,632 | 38 | 2.3% | 548 | 38 | 6.9% |
| 2025 | 1,071 | 25 | 2.3% | 331 | 24 | 7.3% |
| 2026 | 313 | 11 | 3.5% | 163 | 10 | 6.1% |
| BTC | 32 | 1 | 3.1% | 19 | 1 | 5.3% |
| ETH | 94 | 1 | 1.1% | 44 | 1 | 2.3% |
| SOL | 180 | 5 | 2.8% | 77 | 5 | 6.5% |
| AAVE | 180 | 7 | 3.9% | 70 | 7 | 10.0% |
| ADA | 163 | 3 | 1.8% | 53 | 3 | 5.7% |
| ATOM | 136 | 7 | 5.1% | 62 | 6 | 9.7% |
| AVAX | 200 | 5 | 2.5% | 81 | 4 | 4.9% |
| BCH | 138 | 7 | 5.1% | 66 | 7 | 10.6% |
| DOGE | 245 | 9 | 3.7% | 91 | 9 | 9.9% |
| DOT | 155 | 4 | 2.6% | 62 | 4 | 6.5% |
| FIL | 242 | 10 | 4.1% | 93 | 9 | 9.7% |
| LINK | 171 | 6 | 3.5% | 75 | 6 | 8.0% |
| LTC | 157 | 8 | 5.1% | 72 | 8 | 11.1% |
| NEAR | 207 | 4 | 1.9% | 75 | 4 | 5.3% |
| PEPE | 647 | 32 | 4.9% | 183 | 29 | 15.8% |
| SUI | 316 | 20 | 6.3% | 130 | 19 | 14.6% |
| TRX | 22 | 2 | 9.1% | 5 | 2 | 40.0% |
| UNI | 214 | 11 | 5.1% | 79 | 11 | 13.9% |
| XLM | 92 | 4 | 4.3% | 26 | 4 | 15.4% |
| XRP | 173 | 5 | 2.9% | 79 | 5 | 6.3% |

The missed fills made +270.6 bps net each on spot (9 bps).

## The change in net bps a covered fill

| cost bps | net as stored | funding | missed fills | change |
|---|---|---|---|---|
| 9 | +59.2 | -0.38 | -10.86 | -11.24 |
| 20 | +48.2 | -0.38 | -10.42 | -10.80 |

Funding a long paid over a hold: mean +0.38 bps, median +0.13, 10th to 90th percentile -1.39 to +2.53; 12,759 settlements, 8 missing hours filled, 113 fills before their coin's first settlement at the mean. Per coin: BTC +1.7, ETH +0.5, SOL +0.7, AAVE +0.4, ADA +0.3, ATOM -0.7, AVAX +0.2, BCH -0.2, DOGE +0.7, DOT +0.3, FIL +0.4, LINK +0.6, LTC +0.3, NEAR +0.6, PEPE +0.7, SUI +0.0, TRX +0.1, UNI +0.6, XLM -0.2, XRP -0.0.

## Depth of the day's low

In bps of each venue's own open; the difference is Hyperliquid's less spot's, below 0 it went deeper.

| coin days | number | spot | Hyperliquid | difference | 10th | median | 90th percentile | deeper there | by over 100 bps |
|---|---|---|---|---|---|---|---|---|---|
| all coin days | 21,840 | -337 | -336 | +2 | -8 | +2 | +18 | 35.8% | 1.0% |
| days with a covered fill | 2,420 | -915 | -924 | -9 | -41 | +4 | +46 | 37.8% | 5.9% |

Coin days that fell so far below their open:

| fall | on both | only on Hyperliquid | only on spot |
|---|---|---|---|
| 4% | 6435 | 95 | 169 |
| 7% | 2283 | 64 | 84 |
| 10% | 916 | 54 | 32 |

The deepest cascades of `stinkbid_capital` before 2026-07-01, the coin days of their own covered fills:

| start (UTC) | depth USD | fills | covered | missed | number | spot | Hyperliquid | difference | 10th | median | 90th percentile | deeper there | by over 100 bps |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2025-10-10 15:30 | -262.74 | 89 | 89 | 0 | 26 | -4508 | -4502 | +6 | -516 | -69 | +503 | 61.5% | 46.2% |
| 2025-02-03 00:19 | -93.66 | 69 | 69 | 0 | 20 | -2447 | -2447 | -0 | -42 | -2 | +45 | 55.0% | 0.0% |
| 2024-03-05 13:54 | -62.83 | 66 | 63 | 0 | 18 | -1959 | -2083 | -124 | -323 | -77 | +17 | 83.3% | 33.3% |
| 2023-06-10 00:54 | -60.86 | 51 | 24 | 0 | 8 | -2415 | -2519 | -104 | -266 | -66 | +22 | 87.5% | 25.0% |
| 2024-01-03 11:54 | -60.06 | 54 | 51 | 0 | 18 | -1880 | -2314 | -434 | -1061 | -207 | -30 | 100.0% | 72.2% |
| 2024-04-13 16:24 | -51.47 | 59 | 56 | 0 | 18 | -2277 | -2374 | -97 | -231 | -90 | +12 | 83.3% | 38.9% |
| 2024-04-12 17:25 | -48.99 | 60 | 57 | 0 | 18 | -2157 | -2244 | -87 | -238 | -48 | +73 | 66.7% | 44.4% |
| 2023-08-17 21:37 | -46.20 | 54 | 40 | 0 | 14 | -1693 | -1820 | -128 | -305 | -99 | -5 | 85.7% | 50.0% |
| 2024-12-09 15:37 | -41.26 | 75 | 75 | 0 | 24 | -2003 | -2174 | -170 | -344 | -175 | +13 | 83.3% | 66.7% |
| 2024-08-05 00:38 | -30.76 | 62 | 60 | 0 | 18 | -2117 | -2106 | +11 | -16 | +9 | +44 | 33.3% | 0.0% |
| 2023-12-11 02:10 | -28.46 | 50 | 47 | 2 | 19 | -1225 | -1132 | +92 | +12 | +33 | +194 | 5.3% | 0.0% |
| 2023-11-09 15:24 | -26.85 | 45 | 40 | 2 | 15 | -876 | -793 | +83 | -42 | +65 | +217 | 33.3% | 6.7% |
| 2024-02-28 17:25 | -23.05 | 48 | 46 | 0 | 18 | -630 | -1678 | -1048 | -3241 | -190 | +18 | 77.8% | 55.6% |
| 2024-06-18 00:47 | -19.20 | 41 | 39 | 0 | 16 | -1181 | -1194 | -13 | -59 | -0 | +26 | 50.0% | 6.2% |
| 2024-06-07 17:59 | -18.05 | 46 | 43 | 2 | 16 | -1235 | -1219 | +16 | -8 | +23 | +50 | 25.0% | 6.2% |
| 2026-01-18 23:30 | -17.87 | 33 | 33 | 0 | 27 | -746 | -796 | -50 | -135 | +4 | +38 | 37.0% | 11.1% |
| 2024-12-20 08:20 | -17.34 | 20 | 20 | 0 | 18 | -1321 | -1317 | +5 | -5 | +4 | +8 | 27.8% | 0.0% |
| 2023-06-30 13:36 | -17.15 | 46 | 24 | 1 | 11 | -393 | -388 | +4 | -41 | +6 | +68 | 45.5% | 9.1% |
| 2024-07-04 23:40 | -17.11 | 40 | 39 | 0 | 19 | -1229 | -1215 | +14 | -15 | +14 | +41 | 21.1% | 0.0% |

2025-10-10 (basis: Hyperliquid's open over spot's at 00:00, bps; g: the factor on the marks, only below 1 used):

| coin | covered fills | missed | spot's low | Hyperliquid's low | difference in points | g | basis |
|---|---|---|---|---|---|---|---|
| BTC | 3 | 0 | -16.2% | -17.1% | -0.9 | 0.989 | -4 |
| ETH | 3 | 0 | -21.4% | -25.8% | -4.5 | 0.943 | +3 |
| SOL | 4 | 0 | -23.6% | -37.8% | -14.2 | 0.814 | +4 |
| AAVE | 5 | 0 | -70.9% | -68.5% | +2.5 | 1.085 | -4 |
| ADA | 4 | 0 | -66.4% | -66.9% | -0.5 | 0.986 | +3 |
| ATOM | 4 | 0 | -100.0% | -64.8% | +35.2 | 1428.477 | +3 |
| AVAX | 6 | 0 | -70.0% | -73.1% | -3.1 | 0.896 | +9 |
| BCH | 3 | 0 | -16.9% | -24.2% | -7.3 | 0.912 | +1 |
| DOGE | 5 | 0 | -61.8% | -65.8% | -4.0 | 0.895 | +8 |
| DOT | 6 | 0 | -84.5% | -76.9% | +7.6 | 1.489 | +0 |
| FIL | 6 | 0 | -86.1% | -77.9% | +8.1 | 1.585 | +18 |
| LINK | 6 | 0 | -64.1% | -65.4% | -1.3 | 0.963 | +5 |
| LTC | 4 | 0 | -58.1% | -61.3% | -3.1 | 0.925 | +11 |
| NEAR | 3 | 0 | -46.2% | -47.9% | -1.8 | 0.967 | +4 |
| PEPE | 5 | 0 | -69.9% | -69.6% | +0.3 | 1.009 | -2 |
| SUI | 4 | 0 | -83.6% | -82.9% | +0.6 | 1.040 | +0 |
| TRX | 2 | 0 | -11.0% | -15.4% | -4.4 | 0.951 | +8 |
| UNI | 4 | 0 | -74.5% | -73.0% | +1.6 | 1.061 | +7 |
| XLM | 3 | 0 | -57.8% | -63.7% | -5.9 | 0.861 | -4 |
| XRP | 3 | 0 | -55.2% | -58.1% | -2.8 | 0.937 | +3 |

Basis at 00:00 in bps, 10th / 50th / 90th percentile: BTC -6 / -1 / +9, ETH -6 / -2 / +9, SOL -8 / -2 / +10, AAVE -8 / +0 / +12, ADA -10 / -4 / +10, ATOM -14 / -5 / +9, AVAX -11 / -2 / +10, BCH -11 / -5 / +7, DOGE -8 / -2 / +12, DOT -13 / -4 / +11, FIL -15 / -2 / +14, LINK -9 / -1 / +11, LTC -8 / -2 / +10, NEAR -12 / -0 / +15, PEPE -29 / +0 / +26, SUI -10 / -3 / +11, TRX -10 / -3 / +7, UNI -10 / -1 / +12, XLM -13 / -6 / +4, XRP -8 / -3 / +9.

## The accounts at the venue's lows

Every stored fill kept, 5 % maintenance as a stand-in. Worst drop in % of the starting equity.

| marks | leverage | cost bps | lowest margin ratio | at | worst drop | liquidations |
|---|---|---|---|---|---|---|
| spot's lows, as stored | 1x | 9 | 111.1% | 2025-02-03 02:07 | 43.9% | 0 |
| spot's lows, as stored | 2x | 9 | 18.3% | 2025-10-10 21:20 | 86.6% | 0 |
| spot's lows, as stored | 1x | 20 | 111.0% | 2025-02-03 02:07 | 43.9% | 0 |
| spot's lows, as stored | 2x | 20 | 18.1% | 2025-10-10 21:20 | 86.7% | 0 |
| whole day | 1x | 9 | 111.1% | 2025-02-03 02:07 | 45.9% | 0 |
| whole day | 2x | 9 | 13.5% | 2025-10-10 21:20 | 90.7% | 0 |
| whole day | 1x | 20 | 111.0% | 2025-02-03 02:07 | 46.0% | 0 |
| whole day | 2x | 20 | 13.4% | 2025-10-10 21:20 | 90.8% | 0 |
| low hour | 1x | 9 | 111.1% | 2025-02-03 02:07 | 45.9% | 0 |
| low hour | 2x | 9 | 13.5% | 2025-10-10 21:20 | 90.7% | 0 |
| low hour | 1x | 20 | 111.0% | 2025-02-03 02:07 | 46.0% | 0 |
| low hour | 2x | 20 | 13.4% | 2025-10-10 21:20 | 90.8% | 0 |

Liquidations: none.

## Equity for 180 EUR a month at 20 bps

| leverage | case | net a year per 100 | EUR, mean | EUR, lower end |
|---|---|---|---|---|
| 1x | as stored | 8.91 | 24,249 | 58,162 |
| 1x | with funding | 8.84 | 24,447 | 58,859 |
| 1x | with funding, without the missed fills | 7.20 | 30,004 | 105,108 |
| 2x | as stored | 17.47 | 12,365 | 31,018 |
| 2x | with funding | 17.33 | 12,467 | 31,395 |
| 2x | with funding, without the missed fills | 14.05 | 15,372 | 58,640 |

## The method's check on Hyperliquid's real minutes

BTC, ETH and SOL 2026-11-29 to 12-26, the others from 12-07. A touch: an hour and level whose bid spot's low reached. Scaled bid: by the 00:00 basis; own bid: under Hyperliquid's own last close, as F1 sets it.

| set | touches | UTC days | daily low says yes | minutes deny it | own bid denies it | daily low says no | minutes say yes | own bid says yes |
|---|---|---|---|---|---|---|---|---|
| all touches | 21 | 6 | 20 | 0 | 0 | 1 | 0 | 0 |
| S1's fills | 16 | 6 | 16 | 0 | 0 | 0 | 0 | 0 |
| tested | 7 | 2 | 6 | 0 | 0 | 1 | 0 | 0 |

Minutes and daily candle give the same open and low on 424 of 424 coin days (largest difference 0.00%). The check decides (20 touches or more).

| coin days | number | spot | Hyperliquid | difference | 10th | median | 90th percentile | deeper there | by over 100 bps |
|---|---|---|---|---|---|---|---|---|---|
| from the minutes | 424 | -267 | -264 | +4 | -4 | +2 | +13 | 36.6% | 0.0% |
| from the candles | 424 | -267 | -264 | +4 | -4 | +2 | +13 | 36.6% | 0.0% |

| fall | on both | only on Hyperliquid | only on spot |
|---|---|---|---|
| 4%, minutes | 96 | 0 | 2 |
| 7%, minutes | 17 | 0 | 1 |
| 10%, minutes | 8 | 0 | 1 |
| 4%, candles | 96 | 0 | 2 |
| 7%, candles | 17 | 0 | 1 |
| 10%, candles | 8 | 0 | 1 |

## Added after the run, decides nothing

The change by year at 9 bps:

| year | net as stored | funding | missed fills | change |
|---|---|---|---|---|
| 2023 | +90.1 | +0.06 | -26.57 | -26.51 |
| 2024 | +75.7 | -1.10 | -6.65 | -7.75 |
| 2025 | +14.4 | +0.18 | -6.65 | -6.48 |
| 2026 | +52.2 | +0.34 | -9.61 | -9.27 |

The day's low stood a median 33 bps above the level of the 151 missed fills; under 10 bps in 27, under 25 in 61, over 100 in 32.

The coin days on which Hyperliquid fell furthest below spot's own fall:

| coin | day | covered fills | spot's low | Hyperliquid's low |
|---|---|---|---|---|
| PEPE | 2024-02-28 | 15 | -3.4% | -51.2% |
| DOGE | 2024-02-28 | 4 | -3.5% | -45.9% |
| XRP | 2024-02-28 | 3 | -9.6% | -37.7% |
| LTC | 2024-02-28 | 2 | -5.0% | -31.4% |
| AVAX | 2023-04-14 | 0 | -2.0% | -26.5% |
| SOL | 2024-01-03 | 3 | -20.4% | -42.9% |
| SOL | 2024-02-28 | 2 | -1.4% | -17.1% |
| AVAX | 2024-01-05 | 1 | -9.6% | -23.9% |
| SOL | 2025-10-10 | 4 | -23.6% | -37.8% |
| PEPE | 2023-12-04 | 4 | -2.5% | -14.5% |
| LINK | 2024-02-28 | 3 | -5.3% | -17.3% |
| LINK | 2024-01-03 | 3 | -19.6% | -30.8% |
