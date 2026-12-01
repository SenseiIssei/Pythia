# Maker instead of taker execution for the perps books on the recorded C2 books

Pre-registered in `results/maker_c2_prereg.md` (committed first). Code: `lab.experiments.maker_c2`, tests
`tests/test_maker_c2.py` (a replay on a fixture of recorded snapshots). The tables below the marker are generated.
Paper only: no cost model, book, gate, bot or wallet changed; no executor built.

## Reading (2026-12-01)

- **Maker costs, on both venues, at every size and N.** At the rebalance snapshots, posting at the best bid or ask
  and crossing after N snapshots costs more than crossing at once: Hyperliquid at m4_hl_small's 11.5 USD -7.0, -8.2
  and -7.3 bps per side for N 1, 3, 6 (90 % intervals over the days all below 0); Kraken Futures at m4_perps' 600
  USD -3.6, -4.5, -8.4, at perps_neutral's 210 USD -3.7, -4.8, -9.0. By the rule: no number is proposed, the models
  (8.9, 8.8 and 10.0 bps per side) stand.
- **Why:** a filled order saves 6.5 to 7.4 bps (Hyperliquid) and 10 to 13 (Kraken), but only 37 to 44 % fill
  within 5 minutes and 66 to 76 % within 30, and the ones that do not fill are the ones the price ran from: the
  mean move against them is 12 to 18 bps after 5 minutes and about 50 after 30. Waiting longer fills more but the
  unfilled rest pays more. Both sides of every symbol are posted, so this is the rule's cost for orders whose side
  does not predict the next 30 minutes; the books' own orders were not tested for that.
- **The fill model's optimism.** The trade-through model (the reading) misses touches between 5-minute snapshots,
  so its fill rate is low by an unknown amount. The queue model counts every decrease of the level as trades ahead
  of us: on Kraken it turns N 3 and 6 positive (+1.9 to +5.9 bps), on Hyperliquid it stays negative (-2.5 to -7.0).
  The truth lies between; on Hyperliquid even the optimistic bound says maker costs, on Kraken only that bound
  saves. Settling it needs trade prints or a book at a finer step, not more snapshots.
- **Time of day:** no hour where maker saves under the reading; 14 UTC the dearest on both venues (-14 to -22 bps
  at N 3 and 6), 22 UTC the least bad on Kraken (-0.7 to -2.3).
- **Yearly** (turnover about 54x for m4_hl_small, 51x for perps_neutral, from their journals): m4_hl_small pays
  about 2.0 USD a year at 50 USD and 20 at 500 as taker on the recorded book, 3.9 to 4.3 and 39 to 42 with the
  passive rule; perps_neutral 2.5 and 25 as taker, 3.5 to 5.0 and 35 to 50 passive (queue bound 1.2 to 3.5 and 12
  to 35). The fee difference (3 bps a side) does not pay for the risk of not being filled.
- **Coverage:** 8 rebalances a venue (2026-11-24 to 12-01), 1,040 and 1,162 orders a size and N, none dropped;
  the time of day uses every snapshot of 7 full days (about 260,000 and 290,000 orders a size). The intervals are
  over days; the sign is the same on every N, size and venue, so more days would sharpen, not likely turn, it.
- **Trials:** 6 counted (`hand:maker_c2:<venue>:n<N>`), written to the run's copy of R5's registry (pool 7,483);
  declared in `lab.ops.trial_audit`.

<!-- generated below by lab.experiments.maker_c2; edit above this line only -->

Generated 2026-12-01T10:19:28+00:00. Rebalance days 2026-11-24 to 2026-12-01, time of day 2026-11-24 to 2026-11-30. Post at the best bid (buy) or ask (sale) at the snapshot, cross as taker N snapshots (5 minutes each) later unless filled. bps of the snapshot's mid per side, a positive saving is cheaper than crossing at the snapshot. Fees maker / taker: Hyperliquid 1.5 / 4.5, Kraken Futures 2.0 / 5.0 bps (base tier, read 2026-12-01). Fill: **trade-through** (a later opposite best at or through the order's price; misses touches between snapshots, fills a touch whole) is the reading; **queue** (every decrease of the level counted as a trade ahead) is the optimistic bound. Trials: hand:maker_c2:kraken_futures:n1, hand:maker_c2:kraken_futures:n3, hand:maker_c2:kraken_futures:n6, hand:maker_c2:hyperliquid:n1, hand:maker_c2:hyperliquid:n3, hand:maker_c2:hyperliquid:n6 (counted only); pool 7,483.

## Kraken Futures

138,855 snapshots of 69 symbols; 8 rebalances, 520 rebalance snapshots, both sides. Paper sizes per day (USD): m4_perps paper 11-24 575, 11-25 580, 11-26 583, 11-27 580, 11-28 595, 11-29 600, 11-30 598, 12-01 586; perps_neutral paper 11-24 206, 11-25 209, 11-26 209, 11-27 209, 11-28 212, 11-29 214, 11-30 214, 12-01 211.

| size | N | orders (dropped) | fill trade-through | fill queue | saving when filled | adverse unfilled (mean / median) | taker at snapshot | net saving trade-through [90 %] | net saving queue | reading |
|---|---|---|---|---|---|---|---|---|---|---|
| 11.5 USD | 1 (5 min) | 1040 (0) | 37 % | 37 % | 10.3 | 12.2 / 10.3 | 10.0 | **-4.0** [-5.0, -3.0] | -4.0 | maker costs |
| 11.5 USD | 3 (15 min) | 1040 (0) | 57 % | 76 % | 11.0 | 26.1 / 23.0 | 10.0 | **-5.3** [-8.5, -1.9] | 2.0 | maker costs |
| 11.5 USD | 6 (30 min) | 1040 (0) | 66 % | 89 % | 11.4 | 49.5 / 32.6 | 10.0 | **-9.6** [-18.0, -2.1] | 5.4 | maker costs |
| m4_perps paper | 1 (5 min) | 1040 (0) | 37 % | 37 % | 11.4 | 12.2 / 10.3 | 11.6 | **-3.6** [-4.8, -2.4] | -3.6 | maker costs |
| m4_perps paper | 3 (15 min) | 1040 (0) | 57 % | 74 % | 12.2 | 26.1 / 23.0 | 11.6 | **-4.5** [-7.5, -1.3] | 1.9 | maker costs |
| m4_perps paper | 6 (30 min) | 1040 (0) | 66 % | 87 % | 12.9 | 49.5 / 32.6 | 11.6 | **-8.4** [-16.8, -0.9] | 5.9 | maker costs |
| perps_neutral paper | 1 (5 min) | 1040 (0) | 37 % | 37 % | 10.9 | 12.2 / 10.3 | 10.8 | **-3.7** [-4.8, -2.5] | -3.7 | maker costs |
| perps_neutral paper | 3 (15 min) | 1040 (0) | 57 % | 75 % | 11.6 | 26.1 / 23.0 | 10.8 | **-4.8** [-7.7, -1.5] | 1.9 | maker costs |
| perps_neutral paper | 6 (30 min) | 1040 (0) | 66 % | 88 % | 12.0 | 49.5 / 32.6 | 10.8 | **-9.0** [-17.3, -1.5] | 5.4 | maker costs |

Time of day at m4_perps paper (UTC hour of the post, every snapshot of the full days): trade-through fill rate and mean net saving per N.

| hour | orders | N 1 | N 3 | N 6 |
|---|---|---|---|---|
| 00 | 10917 | 34 %, -3.0 | 56 %, -4.7 | 68 %, -4.4 |
| 01 | 10920 | 36 %, -4.0 | 56 %, -6.8 | 66 %, -6.9 |
| 02 | 10920 | 35 %, -4.2 | 57 %, -6.9 | 68 %, -8.4 |
| 03 | 10920 | 35 %, -3.7 | 55 %, -5.6 | 67 %, -3.7 |
| 04 | 10920 | 34 %, -2.9 | 56 %, -5.2 | 67 %, -4.9 |
| 05 | 10920 | 35 %, -3.8 | 55 %, -5.2 | 66 %, -6.7 |
| 06 | 10920 | 35 %, -3.0 | 56 %, -3.8 | 67 %, -3.5 |
| 07 | 10920 | 34 %, -3.0 | 56 %, -3.5 | 66 %, -4.8 |
| 08 | 10762 | 33 %, -3.2 | 54 %, -4.7 | 66 %, -4.7 |
| 09 | 10912 | 33 %, -2.5 | 55 %, -3.6 | 66 %, -4.4 |
| 10 | 10896 | 35 %, -3.0 | 56 %, -3.5 | 67 %, -3.8 |
| 11 | 10896 | 34 %, -2.9 | 55 %, -4.6 | 67 %, -5.4 |
| 12 | 10896 | 35 %, -3.4 | 56 %, -4.6 | 68 %, -4.7 |
| 13 | 10896 | 35 %, -4.5 | 57 %, -6.2 | 67 %, -8.2 |
| 14 | 10896 | 38 %, -7.1 | 58 %, -14.1 | 69 %, -17.9 |
| 15 | 10894 | 38 %, -7.3 | 58 %, -7.8 | 69 %, -8.7 |
| 16 | 10896 | 38 %, -5.0 | 59 %, -6.5 | 71 %, -6.1 |
| 17 | 10896 | 37 %, -5.5 | 58 %, -7.9 | 68 %, -8.4 |
| 18 | 10896 | 37 %, -4.5 | 58 %, -4.7 | 68 %, -5.8 |
| 19 | 10896 | 35 %, -3.3 | 55 %, -4.4 | 66 %, -4.8 |
| 20 | 10896 | 34 %, -2.6 | 56 %, -4.5 | 68 %, -3.3 |
| 21 | 10896 | 33 %, -5.5 | 55 %, -6.3 | 65 %, -8.9 |
| 22 | 10896 | 33 %, -0.7 | 53 %, -2.3 | 66 %, -1.6 |
| 23 | 10860 | 35 %, -3.3 | 55 %, -6.1 | 65 %, -9.2 |

Time of day at perps_neutral paper (UTC hour of the post, every snapshot of the full days): trade-through fill rate and mean net saving per N.

| hour | orders | N 1 | N 3 | N 6 |
|---|---|---|---|---|
| 00 | 10920 | 34 %, -3.2 | 56 %, -5.1 | 68 %, -4.9 |
| 01 | 10920 | 36 %, -4.2 | 56 %, -7.1 | 66 %, -7.3 |
| 02 | 10920 | 35 %, -4.4 | 57 %, -7.2 | 68 %, -8.8 |
| 03 | 10920 | 35 %, -3.9 | 55 %, -5.9 | 67 %, -4.0 |
| 04 | 10920 | 34 %, -3.1 | 56 %, -5.5 | 67 %, -5.3 |
| 05 | 10920 | 35 %, -4.1 | 55 %, -5.5 | 66 %, -7.2 |
| 06 | 10920 | 35 %, -3.2 | 56 %, -4.2 | 67 %, -3.9 |
| 07 | 10920 | 34 %, -3.1 | 56 %, -3.8 | 66 %, -5.2 |
| 08 | 10762 | 33 %, -3.4 | 54 %, -5.0 | 66 %, -5.1 |
| 09 | 10912 | 33 %, -2.8 | 55 %, -4.0 | 66 %, -4.8 |
| 10 | 10896 | 35 %, -3.2 | 56 %, -3.9 | 67 %, -4.3 |
| 11 | 10896 | 34 %, -3.1 | 55 %, -4.9 | 67 %, -5.8 |
| 12 | 10896 | 35 %, -3.6 | 56 %, -5.0 | 68 %, -5.1 |
| 13 | 10896 | 35 %, -4.7 | 57 %, -6.5 | 67 %, -8.6 |
| 14 | 10896 | 38 %, -7.4 | 58 %, -14.5 | 69 %, -18.6 |
| 15 | 10896 | 38 %, -7.5 | 58 %, -8.2 | 69 %, -9.1 |
| 16 | 10896 | 38 %, -5.2 | 59 %, -6.9 | 71 %, -6.5 |
| 17 | 10896 | 37 %, -5.8 | 58 %, -8.3 | 68 %, -8.9 |
| 18 | 10896 | 37 %, -4.7 | 58 %, -5.1 | 68 %, -6.2 |
| 19 | 10896 | 35 %, -3.5 | 55 %, -4.8 | 66 %, -5.3 |
| 20 | 10896 | 34 %, -2.8 | 56 %, -4.9 | 68 %, -3.7 |
| 21 | 10896 | 33 %, -5.3 | 55 %, -6.4 | 65 %, -9.0 |
| 22 | 10896 | 33 %, -1.3 | 53 %, -3.0 | 66 %, -2.4 |
| 23 | 10860 | 35 %, -3.6 | 55 %, -6.4 | 65 %, -9.6 |

## Hyperliquid

155,615 snapshots of 76 symbols; 8 rebalances, 581 rebalance snapshots, both sides. Paper sizes per day (USD): m4_perps paper 11-24 575, 11-25 580, 11-26 583, 11-27 580, 11-28 595, 11-29 600, 11-30 598, 12-01 586; perps_neutral paper 11-24 206, 11-25 209, 11-26 209, 11-27 209, 11-28 212, 11-29 214, 11-30 214, 12-01 211.

| size | N | orders (dropped) | fill trade-through | fill queue | saving when filled | adverse unfilled (mean / median) | taker at snapshot | net saving trade-through [90 %] | net saving queue | reading |
|---|---|---|---|---|---|---|---|---|---|---|
| 11.5 USD | 1 (5 min) | 1162 (0) | 44 % | 44 % | 6.5 | 17.7 / 12.3 | 7.4 | **-7.0** [-8.9, -5.6] | -7.0 | maker costs |
| 11.5 USD | 3 (15 min) | 1162 (0) | 65 % | 71 % | 6.7 | 33.7 / 25.8 | 7.4 | **-8.2** [-11.7, -4.9] | -6.3 | maker costs |
| 11.5 USD | 6 (30 min) | 1162 (0) | 76 % | 84 % | 6.7 | 50.2 / 42.4 | 7.4 | **-7.3** [-11.4, -3.4] | -2.6 | maker costs |
| m4_perps paper | 1 (5 min) | 1162 (0) | 44 % | 44 % | 7.2 | 17.7 / 12.3 | 8.3 | **-6.9** [-8.7, -5.4] | -6.9 | maker costs |
| m4_perps paper | 3 (15 min) | 1162 (0) | 65 % | 70 % | 7.4 | 33.7 / 25.8 | 8.3 | **-7.9** [-11.7, -4.4] | -6.2 | maker costs |
| m4_perps paper | 6 (30 min) | 1162 (0) | 76 % | 82 % | 7.4 | 50.2 / 42.4 | 8.3 | **-6.7** [-10.8, -2.8] | -2.5 | maker costs |
| perps_neutral paper | 1 (5 min) | 1162 (0) | 44 % | 44 % | 6.8 | 17.7 / 12.3 | 7.7 | **-6.9** [-8.8, -5.5] | -6.9 | maker costs |
| perps_neutral paper | 3 (15 min) | 1162 (0) | 65 % | 71 % | 6.9 | 33.7 / 25.8 | 7.7 | **-8.1** [-11.6, -4.7] | -6.2 | maker costs |
| perps_neutral paper | 6 (30 min) | 1162 (0) | 76 % | 83 % | 7.0 | 50.2 / 42.4 | 7.7 | **-7.1** [-11.1, -3.1] | -2.5 | maker costs |

Time of day at 11.5 USD (UTC hour of the post, every snapshot of the full days): trade-through fill rate and mean net saving per N.

| hour | orders | N 1 | N 3 | N 6 |
|---|---|---|---|---|
| 00 | 12240 | 43 %, -5.9 | 64 %, -7.9 | 74 %, -8.0 |
| 01 | 12240 | 43 %, -6.5 | 63 %, -9.8 | 73 %, -10.2 |
| 02 | 12240 | 43 %, -6.7 | 64 %, -9.9 | 73 %, -12.5 |
| 03 | 12240 | 43 %, -6.9 | 63 %, -9.3 | 75 %, -7.9 |
| 04 | 12240 | 43 %, -5.8 | 64 %, -9.0 | 74 %, -8.2 |
| 05 | 12240 | 43 %, -6.8 | 63 %, -9.2 | 73 %, -11.4 |
| 06 | 12240 | 43 %, -6.3 | 64 %, -7.9 | 74 %, -8.4 |
| 07 | 12240 | 42 %, -5.9 | 63 %, -6.8 | 73 %, -8.5 |
| 08 | 12102 | 42 %, -6.5 | 63 %, -8.5 | 73 %, -9.5 |
| 09 | 12240 | 43 %, -5.5 | 63 %, -7.5 | 73 %, -8.7 |
| 10 | 12240 | 43 %, -5.9 | 64 %, -7.6 | 74 %, -8.1 |
| 11 | 12240 | 43 %, -5.9 | 63 %, -8.3 | 73 %, -9.3 |
| 12 | 12240 | 43 %, -6.1 | 63 %, -7.9 | 74 %, -8.2 |
| 13 | 12240 | 42 %, -7.3 | 64 %, -9.4 | 73 %, -11.3 |
| 14 | 12240 | 44 %, -9.9 | 63 %, -17.6 | 72 %, -22.3 |
| 15 | 12240 | 44 %, -9.6 | 65 %, -11.4 | 74 %, -12.8 |
| 16 | 12240 | 44 %, -7.8 | 64 %, -10.6 | 75 %, -11.6 |
| 17 | 12240 | 44 %, -8.8 | 63 %, -11.9 | 73 %, -12.9 |
| 18 | 12240 | 43 %, -6.8 | 64 %, -7.9 | 73 %, -9.3 |
| 19 | 12240 | 43 %, -6.2 | 64 %, -7.4 | 73 %, -8.6 |
| 20 | 12240 | 42 %, -5.7 | 63 %, -8.4 | 74 %, -7.4 |
| 21 | 12240 | 43 %, -5.6 | 64 %, -7.5 | 72 %, -10.2 |
| 22 | 12240 | 42 %, -5.9 | 63 %, -8.9 | 74 %, -9.2 |
| 23 | 12156 | 43 %, -6.2 | 61 %, -9.6 | 71 %, -12.7 |

## The books' reading

| book | venue | size | N | net saving [90 %] | reading |
|---|---|---|---|---|---|
| m4_hl_small | Hyperliquid | 11.5 USD | 1 | -7.0 [-8.9, -5.6] | maker costs |
| m4_hl_small | Hyperliquid | 11.5 USD | 3 | -8.2 [-11.7, -4.9] | maker costs |
| m4_hl_small | Hyperliquid | 11.5 USD | 6 | -7.3 [-11.4, -3.4] | maker costs |
| m4_perps | Kraken Futures | m4_perps paper | 1 | -3.6 [-4.8, -2.4] | maker costs |
| m4_perps | Kraken Futures | m4_perps paper | 3 | -4.5 [-7.5, -1.3] | maker costs |
| m4_perps | Kraken Futures | m4_perps paper | 6 | -8.4 [-16.8, -0.9] | maker costs |
| perps_neutral | Kraken Futures | perps_neutral paper | 1 | -3.7 [-4.8, -2.5] | maker costs |
| perps_neutral | Kraken Futures | perps_neutral paper | 3 | -4.8 [-7.7, -1.5] | maker costs |
| perps_neutral | Kraken Futures | perps_neutral paper | 6 | -9.0 [-17.3, -1.5] | maker costs |

- m4_hl_small: no number proposed (model 8.9 bps per side stands).
- m4_perps: no number proposed (model 8.8 bps per side stands).
- perps_neutral: no number proposed (model 10.0 bps per side stands).

## Yearly cost at 50 and 500 USD of capital

| book | capital | turnover a year | model | taker | maker N 1 | maker N 3 | maker N 6 |
|---|---|---|---|---|---|---|---|
| m4_hl_small (Hyperliquid) | 50 USD | 54.3x | 2.42 | 2.01 | 3.93 (3.93) | 4.25 (3.73) | 4.00 (2.73) |
| m4_hl_small (Hyperliquid) | 500 USD | 54.3x | 24.17 | 20.14 | 39.26 (39.26) | 42.48 (37.29) | 40.03 (27.29) |
| perps_neutral (Kraken Futures) | 50 USD | 50.7x | 2.53 | 2.53 | 3.54 (3.54) | 3.87 (2.03) | 4.96 (1.16) |
| perps_neutral (Kraken Futures) | 500 USD | 50.7x | 25.35 | 25.27 | 35.41 (35.41) | 38.70 (20.32) | 49.63 (11.62) |

USD a year of trading cost (fees plus spread and impact), turnover from the journal's days after the first; maker: trade-through (queue in brackets). From the 11.5 USD row: at these capitals the orders are 0.5 to 25 USD; orders under a venue's minimum size are not modelled.
