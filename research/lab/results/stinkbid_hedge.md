# Stink bids with a BTC short beside every filled bid, result

Pre-registered in `results/stinkbid_hedge_prereg.md` (committed first). Code: `lab.experiments.stinkbid_hedge`, the second program
`lab.experiments.stinkbid_hedge_check`, tests `tests/test_stinkbid_hedge.py`. The tables below the marker are generated.

## Reading

**Fail on all five bars, the idea ends.** With the short a fill earns 14.3 bps instead of 47.3 (t by day 1.30 instead of 3.20), the worst drop at
2x falls only from 86.7 to 80.1 % of the starting equity, and at the lower end no equity gives 180 EUR a month; without it 2x needs
32,044 EUR.

- **What the edge is made of.** Of the 66.7 bps a hedged fill earns before costs, 45.4 are the coin's (t 4.2) and 21.3 BTC's (t 2.3): about a
  third of the rebound is the market's, on every level (26, 36 and 32 %). Most of the edge is the coin's overshoot, as thought, but the
  market's rebound is paid too, and the short gives it back.
- **The costs take the rest.** The short costs 13.0 bps in fees and gets 1.1 in funding. Without any fee the fills would still end
  below the bar of 30 bps.
- **The 4 % bids do not carry it**: +5.6 bps without, -13.0 with the short. The 7 and 10 % bids stay well above 0 (+73.0 and +142.1), less than without.
  They are a quarter of the fills and known to be the best ones; picking them now would be a new rule on known data.
- **The crash was not BTC's.** In the worst minute of 2025-10-10 (21:20 UTC) 45 of the 46 shorts of the open bids already stood, and still the depth at
  10 USD an order only goes from -263 to -233 USD. From the close of 21:12 to the low of 21:20 BTC fell 9.7 % and 15 of the other 19 coins 43 %
  or more (Binance spot, looked up after the run). A short of the same size cannot cover that. With the short marked at BTC's closes the
  drop is 77.7 %, so the strict mark does not decide it.
- **The deepest cascades end worse with it**: 18 of the 20 are shallower, 14 of those by less than a fifth, but 12 end with less money, together
  -70.08 USD instead of -50.70.
- The margin gets thinner, not thicker: the lowest ratio at 2x is 10.4 % instead of 18.1 %, because the short's notional counts as well,
  and 3x is liquidated with and without it.
- **Not fresh evidence** in either direction: fills and crashes were known before, and Binance spot stands in for Hyperliquid's perps, before tax.

**Checked after the run.** The second program walks the raw minutes on its own and gives all 4,276 fills, the 4,244 shorts with entry, exit and
funding, both means and t, and drop, net a year, lowest ratio and lower end of both 2x accounts again. No second ratio, coin or delay
was computed. F1, F2 and C1 unchanged.

<!-- generated below by lab.experiments.stinkbid_hedge; edit above this line only -->

Generated 2026-12-28T09:26:56+00:00. Binance spot 1 minute bars of 20 coins, minutes before 2026-07-01; fills 2022-12-01 to 2026-06-30, 20 bps a round trip on the bid, 6.5 bps a side on the short. One trial, `hand:stinkbid_hedge:rule`; R5's pool 8,099.

**Verdict: FAIL**

| bar | value | holds |
|---|---|---|
| (a) mean net a fill at least 30 bps | +14.3 | no |
| (b) t above 3, fills summed by day | 1.30 | no |
| (c) worst drop at 2x at most 45% of the starting equity | 80.1% | no |
| (d) net above 0 in all 4 equal parts | 3 of 4 | no |
| (e) EUR for 180 a month at the lower end at 2x below the unhedged account's | none is enough against 32,044 | no |

Before any hedged number: 346 of 346 stored fills (stinkbid_s1) and 4,261 of 4,261 stored fills (stinkbid_x17) came back equal in every field, and the 6 stored accounts of `stinkbid_capital` (largest relative difference 0e+00); this study's account without a short against that code on this window: 0e+00. `lab.leak`: clean, 56 runs at 14 cuts over 126 cover, 129 entry, 129 exit, 126 short.

## Both rules

| rule | fills | net bps a fill | t by day | net USD (10 USD orders) | worst fill bps |
|---|---|---|---|---|---|
| without | 4,276 | +47.3 | 3.20 | +202.45 | -4,640 |
| with the short | 4,276 | +14.3 | 1.30 | +61.28 | -3,927 |

4,244 fills carry a short, BTC's own do not. 424 shorts lie before the first stored funding and count 0 there. The most open at once: 54 (2025-02-03 02:09 UTC). Netting would save 0.10 bps a fill, not credited.

## What the edge is made of

Hedged fills only, bps of the bid's notional a fill before costs unless named; t by day in brackets. BTC's part: its return while the short is open. The coin's part: the rest of the bid's gross.

| level | fills | gross | BTC's part | the coin's part | BTC's share | BTC rose in | short's fees | its funding | net without | net with |
|---|---|---|---|---|---|---|---|---|---|---|
| 4% | 3,196 | +25.6 (1.4) | +6.8 (0.7) | +18.9 (1.5) | 26% | 61% | 13.0 | +1.14 | +5.6 | -13.0 |
| 7% | 726 | +163.2 (6.6) | +58.2 (3.1) | +105.0 (5.3) | 36% | 71% | 13.0 | +1.06 | +143.2 | +73.0 |
| 10% | 322 | +257.1 (6.1) | +82.5 (2.6) | +174.6 (6.0) | 32% | 77% | 13.1 | +0.55 | +237.1 | +142.1 |
| all | 4,244 | +66.7 (4.5) | +21.3 (2.3) | +45.4 (4.2) | 32% | 64% | 13.0 | +1.08 | +46.7 | +13.5 |

## By part, window, level and coin

Fills / net bps a fill / net USD, all fills with BTC's own.

|  | without | with the short |
|---|---|---|
| 2022-12-01 to 2023-10-23 | 880 / +38.6 / +34.01 | 880 / +15.1 / +13.29 |
| 2023-10-24 to 2024-09-14 | 1,447 / +69.3 / +100.33 | 1,447 / +32.2 / +46.66 |
| 2024-09-15 to 2025-08-07 | 1,233 / +55.9 / +68.96 | 1,233 / +10.2 / +12.60 |
| 2025-08-08 to 2026-06-30 | 716 / -1.2 / -0.85 | 716 / -15.7 / -11.27 |
| in sample, to 2023-12-31 | 1,208 / +62.3 / +75.26 | 1,208 / +28.7 / +34.64 |
| validation, 2024-01-01 to 2026-06-30 | 3,068 / +41.5 / +127.19 | 3,068 / +8.7 / +26.64 |
| level 4% | 3,223 / +6.4 / +20.72 | 3,223 / -12.1 / -38.89 |
| level 7% | 730 / +144.0 / +105.09 | 730 / +74.1 / +54.13 |
| level 10% | 323 / +237.3 / +76.64 | 323 / +142.6 / +46.05 |
| BTC | 32 / +127.3 / +4.07 | 32 / +127.3 / +4.07 |
| ETH | 94 / +38.4 / +3.61 | 94 / -9.4 / -0.89 |
| SOL | 206 / +85.3 / +17.56 | 206 / +56.0 / +11.54 |
| AAVE | 214 / +75.3 / +16.12 | 214 / +41.6 / +8.89 |
| ADA | 189 / +26.8 / +5.06 | 189 / -12.4 / -2.34 |
| ATOM | 142 / -30.1 / -4.27 | 142 / -65.6 / -9.32 |
| AVAX | 221 / +52.2 / +11.54 | 221 / +22.1 / +4.89 |
| BCH | 168 / +51.3 / +8.61 | 168 / +15.3 / +2.58 |
| DOGE | 268 / +45.9 / +12.31 | 268 / +18.1 / +4.85 |
| DOT | 185 / +37.3 / +6.90 | 185 / -2.5 / -0.46 |
| FIL | 327 / +25.0 / +8.18 | 327 / +2.4 / +0.77 |
| LINK | 189 / +46.6 / +8.82 | 189 / -6.5 / -1.23 |
| LTC | 169 / +4.5 / +0.76 | 169 / -16.2 / -2.73 |
| NEAR | 258 / +22.7 / +5.86 | 258 / -9.7 / -2.49 |
| PEPE | 650 / +72.7 / +47.23 | 650 / +46.7 / +30.36 |
| SUI | 319 / +59.1 / +18.87 | 319 / +21.0 / +6.70 |
| TRX | 28 / -13.3 / -0.37 | 28 / -47.3 / -1.32 |
| UNI | 237 / +21.9 / +5.20 | 237 / -15.3 / -3.62 |
| XLM | 181 / +47.8 / +8.65 | 181 / +9.4 / +1.71 |
| XRP | 199 / +89.2 / +17.75 | 199 / +46.9 / +9.33 |

## The margin account

Per 100 USD of starting equity, before tax; 5 % maintenance is a stand-in. Drop: from the peak to a minute's worst mark, in % of the starting equity (at hourly closes in brackets). The margin ratio is the equity over the notional of bids and short together. Judged: 2x, the short at BTC's highs.

| leverage | rule | liquidations | lowest margin ratio | at (UTC) | worst drop | in the hour from | net a year | lower end | in sample, to 2023-12-31 | validation, 2024-01-01 to 2026-06-30 | EUR for 180 a month, mean | order USD | EUR, lower end | order USD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1x | without | 0 | 111.0% | 2025-02-03 02:07 | 43.9% (9.9%) | 2025-10-10 21:00 | 9.29 | 3.60 | 11.38 | 8.39 | 23,244 | 414 | 60,048 | 1,069 |
| 1x | with the short | 0 | 53.2% | 2025-02-03 02:08 | 40.6% (8.6%) | 2025-10-10 21:00 | 2.80 | -1.16 | 5.23 | 1.75 | 77,091 | 1,373 | none is enough | n/a |
| 1x | with, BTC at its closes | 0 | 53.7% | 2025-02-03 02:08 | 39.4% (8.6%) | 2025-10-10 21:00 | 2.80 | -1.16 | 5.23 | 1.75 | 77,091 | 1,373 | none is enough | n/a |
| 2x | without | 0 | 18.1% | 2025-10-10 21:20 | 86.7% (19.7%) | 2025-10-10 21:00 | 18.22 | 6.74 | 22.63 | 16.30 | 11,857 | 422 | 32,044 | 1,141 |
| 2x | with the short | 0 | 10.4% | 2025-10-10 21:20 | 80.1% (17.2%) | 2025-10-10 21:00 | 5.45 | -2.49 | 10.38 | 3.31 | 39,631 | 1,411 | none is enough | n/a |
| 2x | with, BTC at its closes | 0 | 11.7% | 2025-10-10 21:20 | 77.7% (17.2%) | 2025-10-10 21:00 | 5.45 | -2.49 | 10.38 | 3.31 | 39,631 | 1,411 | none is enough | n/a |
| 3x | without | 1 | -0.9% | 2025-10-10 21:19 | 106.6% (100.2%) | 2025-10-10 22:00 | 5.10 | -56.73 | 33.72 | -7.33 | 42,371 | 2,264 (above) | none is enough | n/a |
| 3x | with the short | 1 | 1.6% | 2025-10-10 21:19 | 109.5% (103.1%) | 2025-10-10 22:00 | -14.83 | -72.64 | 15.47 | -27.99 | none is enough | n/a | none is enough | n/a |
| 3x | with, BTC at its closes | 1 | 4.9% | 2025-10-10 21:19 | 109.0% (103.1%) | 2025-10-10 22:00 | -14.83 | -72.64 | 15.47 | -27.99 | none is enough | n/a | none is enough | n/a |

Order sizes against the 1,943 USD of `stinkbid_exit_depth`; EUR/USD 1.0685, as stored in `stinkbid_capital`. Liquidations: 3x without at 2025-10-10 21:19 (47 bids open); 3x with the short at 2025-10-10 21:19 (47 bids open); 3x with, BTC at its closes at 2025-10-10 21:19 (47 bids open).

## The 20 deepest cascades, without and with the short

10 USD an order, bids at the lows, the short at BTC's highs.

| start (UTC) | hours | fills | with a short | most open | depth USD | net at the end USD |
|---|---|---|---|---|---|---|
| 2025-10-10 15:30 | 11.9 | 89 | 86 | 49 | -263.34 / -233.06 | -31.14 / -22.69 |
| 2025-02-03 00:19 | 7.6 | 69 | 68 | 55 | -94.42 / -89.18 | -2.93 / -6.10 |
| 2024-03-05 13:54 | 12.0 | 66 | 64 | 55 | -63.56 / -58.30 | -0.28 / -11.61 |
| 2023-06-10 00:54 | 11.0 | 51 | 51 | 50 | -61.40 / -59.52 | -17.59 / -11.60 |
| 2024-01-03 11:54 | 6.3 | 54 | 53 | 52 | -60.65 / -61.31 | -3.43 / -15.81 |
| 2024-04-13 16:24 | 9.6 | 59 | 58 | 45 | -52.11 / -35.10 | -1.86 / 2.57 |
| 2024-04-12 17:25 | 7.2 | 60 | 59 | 49 | -49.63 / -47.11 | -5.40 / -5.84 |
| 2023-08-17 21:37 | 6.1 | 54 | 52 | 53 | -46.78 / -38.42 | -3.13 / -7.66 |
| 2024-12-09 15:37 | 15.8 | 75 | 75 | 49 | -41.81 / -39.26 | 6.18 / -0.15 |
| 2024-08-05 00:38 | 6.8 | 62 | 61 | 43 | -31.44 / -23.49 | -15.82 / -4.06 |
| 2023-12-11 02:10 | 6.1 | 50 | 49 | 50 | -29.01 / -29.94 | 1.28 / -6.18 |
| 2023-11-09 15:24 | 6.8 | 45 | 45 | 44 | -27.34 / -26.98 | 2.78 / 1.16 |
| 2024-02-28 17:25 | 6.1 | 48 | 47 | 46 | -23.56 / -23.24 | 10.08 / 1.35 |
| 2024-06-18 00:47 | 7.0 | 41 | 41 | 40 | -19.64 / -18.65 | 3.41 / -0.34 |
| 2024-06-07 17:59 | 6.1 | 46 | 46 | 40 | -18.55 / -17.51 | 7.26 / 7.07 |
| 2026-01-18 23:30 | 6.5 | 33 | 33 | 33 | -18.22 / -17.15 | -0.13 / 0.10 |
| 2023-06-30 13:36 | 8.5 | 46 | 45 | 41 | -17.62 / -14.95 | 11.98 / 8.67 |
| 2024-12-20 08:20 | 6.6 | 20 | 20 | 20 | -17.56 / -11.62 | -0.22 / 0.78 |
| 2024-07-04 23:40 | 10.1 | 40 | 40 | 34 | -17.54 / -14.80 | -6.25 / 3.95 |
| 2024-12-19 15:30 | 11.5 | 27 | 27 | 26 | -16.78 / -10.36 | -5.49 / -3.69 |

All 20: net -50.70 USD without and -70.08 with the short.

## What follows

A bar fails: the idea ends here. No second ratio, coin or delay. F1, F2 and C1 stay as they are.
