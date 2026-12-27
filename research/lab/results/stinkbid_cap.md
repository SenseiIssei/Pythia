# Stink bids with a cap of 20 open positions, result

Pre-registered in `results/stinkbid_cap_prereg.md` (committed first). Code: `lab.experiments.stinkbid_cap`, the second program
`lab.experiments.stinkbid_cap_check`, tests `tests/test_stinkbid_cap.py`. The tables below the marker are generated.

## Reading

**Fail on two of five bars, the idea ends.** The cap does what it was built for and costs more than it saves: at 2x and 20 bps
the worst drop halves (86.7 to 44.1 % of the starting equity, just inside the bar) and 3x is no longer liquidated, but a fill
earns 30.7 bps instead of 47.3 and the summed net falls by 42 %. At the lower end no equity gives 180 EUR a month any more; without
the cap 2x needed 32,044 EUR.

- **The reason for the rule was wrong.** Fills after the 20th do not buy the same risk again, they are the best paid ones: the 469
  skipped fills made +188.9 bps each at 20 bps, 79 % reached the target, 434 of them were 7 and 10 % bids. The cap keeps
  nearly all 4 % bids, which earn little (+5.3).
- **The worst days get smaller and end worse.** Of the 20 deepest cascades 16 are shallower with the cap, but 15 end with less
  money; together -122.79 USD instead of -50.70, with 10 USD an order. The bids filled at the bottom pay for the ones filled on the
  way down.
- **The count overshoots.** It passed 20 in the same minute 35 of 54 times and stood at 30 or more 10 times; the most is 42, after 37
  fills in one minute (2024-02-28 17:31). A pull from the next minute on is no hard limit.
- **2025-10-10 was avoided partly by the clock.** The count reached 22 at 20:59, so the hour from 21:00, with the crash at
  21:19, began without bids. An hour later the bids were back and 22 filled in one minute (22:05, 40 open).
- 3x with the cap needs 14,510 EUR from the mean at 20 bps, 2x without it 11,857. In the last of the four parts both rules lose a little.
- **Not fresh evidence** in either direction: the fills and cascades were known before, and Binance spot stands in for
  Hyperliquid's perps, without funding and tax.

**Checked after the run.** The second program walks the raw minutes on its own and gives all 4,276 fills without and 3,819 with
the cap again, the 54 pulls with their counts and both means. The accounts are `stinkbid_capital`'s code, which gave its six stored
accounts again first. No second cap was computed. F1, F2 and C1 unchanged.

<!-- generated below by lab.experiments.stinkbid_cap; edit above this line only -->

Generated 2026-12-27T06:55:39+00:00. Binance spot 1 minute bars of 20 coins, minutes before 2026-07-01; fills 2022-12-01 to 2026-06-30. One trial, `hand:stinkbid_cap:20`; R5's pool 8,093.

**Verdict: FAIL** (all bars at 20 bps a round trip).

| bar | value | holds |
|---|---|---|
| (a) no liquidation at 2x and 3x | 2x 0, 3x 0 | yes |
| (b) worst drop at 2x under 45% of the starting equity | 44.1% | yes |
| (c) net a fill at most 5 bps below the uncapped rule | -16.6 | no |
| (d) equity for 180 EUR a month at the lower end under 10,000 EUR at 2x or 3x | 2x none is enough, 3x none is enough | no |
| (e) net above 0 in at least 3 of 4 equal parts | 3 of 4 | yes |

Before any number: with the cap off the simulation gives 346 of 346 stored fills (stinkbid_s1) and 4,261 of 4,261 stored fills (stinkbid_x17), equal in every field, and the 6 stored accounts of `stinkbid_capital` (largest relative difference 0e+00). `lab.leak` on the capped rule: clean, 40 runs at 10 cuts over 210 decisions, among them pulls: 3, hours without bids: 1.

## Both rules

| rule | fills | net bps a fill, 9 bps | at 20 bps | net USD at 20 (10 USD orders) | take profit | worst fill bps | most open at once |
|---|---|---|---|---|---|---|---|
| no cap | 4,276 | +58.3 | +47.3 | +202.45 | 52% | -4,640 | 55 (2024-03-05 19:57) |
| cap of 20 | 3,819 | +41.7 | +30.7 | +117.23 | 49% | -4,640 | 42 (2024-02-28 17:31) |

The cap skipped 469 fills (+188.9 bps net each at 20 bps, +88.58 USD) and 12 fills exist only with it (+280.0 bps, +3.36 USD). Without bids: 114 of 31,392 full hours, and 1,346 minutes at the end of the hours of the pulls.

By equal part of 327 days and by level, 20 bps, fills / net bps a fill / net USD:

|  | no cap | cap of 20 |
|---|---|---|
| 2022-12-01 to 2023-10-23 | 880 / +38.6 / +34.01 | 787 / +24.2 / +19.01 |
| 2023-10-24 to 2024-09-14 | 1,447 / +69.3 / +100.33 | 1,238 / +45.0 / +55.68 |
| 2024-09-15 to 2025-08-07 | 1,233 / +55.9 / +68.96 | 1,128 / +39.7 / +44.82 |
| 2025-08-08 to 2026-06-30 | 716 / -1.2 / -0.85 | 666 / -3.4 / -2.28 |
| level 4% | 3,223 / +6.4 / +20.72 | 3,188 / +5.3 / +16.79 |
| level 7% | 730 / +144.0 / +105.09 | 513 / +140.6 / +72.11 |
| level 10% | 323 / +237.3 / +76.64 | 118 / +240.1 / +28.33 |

## How far the count overshoots 20

The count reached 20 54 times. Open after that minute: median 22, the most 42 (2024-02-28 17:31 UTC).

| open after the minute | 20 | 21 | 22 | 23 | 24 | 26 | 27 | 28 | 30 | 32 | 34 | 36 | 37 | 39 | 40 | 42 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| times | 19 | 6 | 9 | 2 | 3 | 2 | 2 | 1 | 1 | 1 | 2 | 1 | 1 | 1 | 2 | 1 |

| fills in that minute | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 15 | 16 | 17 | 18 | 20 | 21 | 22 | 23 | 26 | 29 | 33 | 37 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| times | 13 | 1 | 6 | 1 | 2 | 1 | 2 | 1 | 4 | 1 | 2 | 2 | 2 | 1 | 1 | 2 | 1 | 2 | 1 | 3 | 1 | 1 | 1 | 1 | 1 |

## The margin account

Per 100 USD of starting equity, before tax and funding; 5 % maintenance is a stand-in. Drop: from the peak to a minute's low, in % of the starting equity (at hourly closes in brackets).

| leverage | cost bps | rule | liquidations | lowest margin ratio | at (UTC) | worst drop | net a year | lower end | in sample, to 2023-12-31 | validation, 2024-01-01 to 2026-06-30 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1x | 9 | no cap | 0 | 111.1% | 2025-02-03 02:07 | 43.9% (9.4%) | 11.49 | 5.83 | 13.43 | 10.64 |
| 1x | 9 | cap of 20 | 0 | 147.4% | 2024-02-28 17:31 | 21.6% (7.2%) | 7.26 | 1.57 | 10.26 | 5.96 |
| 2x | 9 | no cap | 0 | 18.3% | 2025-10-10 21:20 | 86.6% (18.8%) | 22.61 | 11.16 | 26.72 | 20.83 |
| 2x | 9 | cap of 20 | 0 | 72.6% | 2024-02-28 17:32 | 43.1% (14.4%) | 14.19 | 2.73 | 20.42 | 11.48 |
| 3x | 9 | no cap | 1 | -0.7% | 2025-10-10 21:19 | 106.4% (100.2%) | 11.63 | -50.25 | 39.88 | -0.63 |
| 3x | 9 | cap of 20 | 0 | 44.4% | 2024-01-03 12:10 | 64.4% (21.5%) | 20.75 | 3.39 | 30.49 | 16.53 |
| 1x | 20 | no cap | 0 | 111.0% | 2025-02-03 02:07 | 43.9% (9.9%) | 9.29 | 3.60 | 11.38 | 8.39 |
| 1x | 20 | cap of 20 | 0 | 147.2% | 2024-02-28 17:31 | 22.0% (7.6%) | 5.31 | -0.42 | 8.40 | 3.96 |
| 2x | 20 | no cap | 0 | 18.1% | 2025-10-10 21:20 | 86.7% (19.7%) | 18.22 | 6.74 | 22.63 | 16.30 |
| 2x | 20 | cap of 20 | 0 | 72.3% | 2024-02-28 17:32 | 44.1% (15.3%) | 10.27 | -1.19 | 16.70 | 7.49 |
| 3x | 20 | no cap | 1 | -0.9% | 2025-10-10 21:19 | 106.6% (100.2%) | 5.10 | -56.73 | 33.72 | -7.33 |
| 3x | 20 | cap of 20 | 0 | 44.3% | 2024-01-03 12:10 | 66.3% (23.2%) | 14.89 | -2.37 | 24.89 | 10.54 |

Liquidations:

| rule | leverage | cost bps | minute | positions | ratio at the lows | at the same minute's closes |
|---|---|---|---|---|---|---|
| no cap | 3x | 9 | 2025-10-10 21:19 | 47 | -0.7% | 1.2% |
| no cap | 3x | 20 | 2025-10-10 21:19 | 47 | -0.9% | 1.0% |

## Equity for 180 EUR net a month

In brackets whether the order is above the size limit of 1,943 USD (`stinkbid_exit_depth`) / of the old 103 USD. EUR/USD 1.0685, as stored in `stinkbid_capital`.

| leverage | cost bps | rule | liquidations | EUR, mean | order USD | EUR, lower end | order USD |
|---|---|---|---|---|---|---|---|
| 1x | 9 | no cap | 0 | 18,803 | 335 (no / yes) | 37,067 | 660 (no / yes) |
| 1x | 9 | cap of 20 | 0 | 29,745 | 530 (no / yes) | 137,801 | 2,454 (yes / yes) |
| 2x | 9 | no cap | 0 | 9,552 | 340 (no / yes) | 19,352 | 689 (no / yes) |
| 2x | 9 | cap of 20 | 0 | 15,225 | 542 (no / yes) | 79,171 | 2,820 (yes / yes) |
| 3x | 9 | no cap | 1 | 18,565 | 992 (no / yes) | none is enough | n/a |
| 3x | 9 | cap of 20 | 0 | 10,408 | 556 (no / yes) | 63,784 | 3,408 (yes / yes) |
| 1x | 20 | no cap | 0 | 23,244 | 414 (no / yes) | 60,048 | 1,069 (no / yes) |
| 1x | 20 | cap of 20 | 0 | 40,715 | 725 (no / yes) | none is enough | n/a |
| 2x | 20 | no cap | 0 | 11,857 | 422 (no / yes) | 32,044 | 1,141 (no / yes) |
| 2x | 20 | cap of 20 | 0 | 21,024 | 749 (no / yes) | none is enough | n/a |
| 3x | 20 | no cap | 1 | 42,371 | 2,264 (yes / yes) | none is enough | n/a |
| 3x | 20 | cap of 20 | 0 | 14,510 | 775 (no / yes) | none is enough | n/a |

## The 20 deepest cascades, without and with the cap

Of the uncapped rule on this window, 10 USD an order, marked at the lows, 20 bps. The capped rule's fills from the cascade's start to the start of the next one.

| start (UTC) | hours | fills | most open | depth USD | net at the end USD |
|---|---|---|---|---|---|
| 2025-10-10 15:30 | 11.9 | 89 / 63 | 49 / 40 | -263.34 / -129.24 | -31.14 / -26.75 |
| 2025-02-03 00:19 | 7.6 | 69 / 26 | 55 / 26 | -94.42 / -44.89 | -2.93 / -11.90 |
| 2024-03-05 13:54 | 12.0 | 66 / 30 | 55 / 20 | -63.56 / -31.48 | -0.28 / -9.16 |
| 2023-06-10 00:54 | 11.0 | 51 / 28 | 50 / 28 | -61.40 / -43.90 | -17.59 / -16.12 |
| 2024-01-03 11:54 | 6.3 | 54 / 41 | 52 / 39 | -60.65 / -51.18 | -3.43 / -6.54 |
| 2024-04-13 16:24 | 9.6 | 59 / 27 | 45 / 22 | -52.11 / -34.25 | -1.86 / -6.61 |
| 2024-04-12 17:25 | 7.2 | 60 / 24 | 49 / 24 | -49.63 / -32.36 | -5.40 / -11.63 |
| 2023-08-17 21:37 | 6.1 | 54 / 24 | 53 / 24 | -46.78 / -30.31 | -3.13 / -9.11 |
| 2024-12-09 15:37 | 15.8 | 75 / 36 | 49 / 23 | -41.81 / -32.16 | 6.18 / -4.74 |
| 2024-08-05 00:38 | 6.8 | 62 / 22 | 43 / 20 | -31.44 / -31.45 | -15.82 / -23.92 |
| 2023-12-11 02:10 | 6.1 | 50 / 40 | 50 / 40 | -29.01 / -26.62 | 1.28 / -1.39 |
| 2023-11-09 15:24 | 6.8 | 45 / 38 | 44 / 37 | -27.34 / -25.06 | 2.78 / 0.96 |
| 2024-02-28 17:25 | 6.1 | 48 / 42 | 46 / 42 | -23.56 / -22.74 | 10.08 / 8.40 |
| 2024-06-18 00:47 | 7.0 | 41 / 22 | 40 / 22 | -19.64 / -14.77 | 3.41 / -1.47 |
| 2024-06-07 17:59 | 6.1 | 46 / 37 | 40 / 36 | -18.55 / -18.63 | 7.26 / 4.74 |
| 2026-01-18 23:30 | 6.5 | 33 / 22 | 33 / 22 | -18.22 / -16.58 | -0.13 / -3.21 |
| 2023-06-30 13:36 | 8.5 | 46 / 29 | 41 / 26 | -17.62 / -15.08 | 11.98 / 7.22 |
| 2024-12-20 08:20 | 6.6 | 20 / 20 | 20 / 20 | -17.56 / -17.56 | -0.22 / -0.22 |
| 2024-07-04 23:40 | 10.1 | 40 / 40 | 34 / 34 | -17.54 / -17.54 | -6.25 / -6.25 |
| 2024-12-19 15:30 | 11.5 | 27 / 21 | 26 / 20 | -16.78 / -14.50 | -5.49 / -5.09 |

All 20: 1,035 fills without the cap and 632 with it, net -50.70 and -122.79 USD.

## What follows

A bar fails: the idea ends here. No second cap, no other minute or hour for the pull or the return. F1, F2 and C1 stay as they are.
