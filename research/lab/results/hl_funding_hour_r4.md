# R4: the funding hour, does taking the side that is paid extreme funding on Hyperliquid pay?

Pre-registered in `results/hl_funding_hour_r4_prereg.md` (committed first). Code: `lab.experiments.hl_funding_hour_r4`,
data its own `--fetch` (4-hour candles) and the lake's funding, tests `tests/test_hl_funding_hour_r4.py`. The tables
below the marker are generated.

Run 2026-12-09 on the server in a scratch folder (`/root/r4-run`, one CPU, 768 MB for the fetch and 1 GB for the study
at most): 235 perps asked once, 673,640 candles of 220 perps, no gap and no error (the other 15 have no candle in the
window), and a copy of the lake's funding. The candle file is kept packed outside the repo (13 MB, sha256
98bbb108ce75383f). Nothing was written to the lake, no running service or job was touched. The trial went into the run's
copy of R5's registry (5,508 lines before, 5,509 after); the server's registry does not have it
(`lab.ops.trial_audit --register`). The study ran in 336 MB and 3 s. Code and tests were committed before the first
number. 87 round trips were recomputed from the raw files apart from the study's code, all equal. The 661 signals are all
accounted for: 557 held, 103 skipped, one (LAUNCHCOIN, 2025-10-25) on the boundary at which the coin's candles end.

## Reading

**Not worth it, and all five rules fail. The funding is real, but the price takes back more than it brings. Nothing is
proposed.**

- **Where the money goes**: a round trip collects +179.0 bps of funding and loses -194.6 bps in the coin's price, before
  -38.7 bps of costs. The price takes 109 % of the funding. Net -56.9 bps, t -0.75; the median trip loses 151 bps and
  38 % win.
- **The book**: -31.1 % a year against HLP's +18.9 %, drawdown -55.6 %. First half +9.1 %, second half -52.2 %, and the
  second half has most of the signals.
- **A few squeezes hold it up**: without HYPER the sum falls from -19,129 to -30,487 bps, without the five best days to
  -62,096. Three trips (HYPER, TNSR, MAVIA) made 86 to 129 % each, the worst lost 25 to 29 %.
- **The rate fades fast**: 37.8 bps an hour at the signal, 20.1 on average while held.
- **No view beside rescues it**: cheaper fills (5 bps) -47.0 bps a trip, a higher threshold (30 bps) -18.7, without the
  hedge -44.8, a block late -64.0. All are negative, so costs are not the reason.
- **The other side does not pay either**: by the same parts, standing against the crowd's payment would gain the 195 bps
  of price and pay the 179 of funding and the costs, about -20 bps a trip. Extreme funding looks fairly priced here.

This agrees with `funding_carry`, whose long leg lost its funding in price too, now on Hyperliquid's own prices and by
the hour.

## Limits

- The t of -0.75 says there is no evidence of a gain, not that a loss is proven: single trips move by tens of per cent.
- Four hours is the finest grid the history allows. Being in only for the minute around a settlement is not tested; it
  would have to beat the same 39 bps of costs with one settlement, 20 to 38 bps on average here.
- 333 of the round trips are longs, 3 shorts: nothing can be said about the short side.
- The 10 bps of half spread and slippage are assumed. At 0 the result would still be negative.

<!-- generated below by lab.experiments.hl_funding_hour_r4; edit above this line only -->

Generated 2026-12-09T21:15:56+00:00. Lake `/free`; nothing after 2026-07-01 00:00 UTC read. 220 perps, 2024-10-01 to 2026-06-30. Trial: hand:hl_funding_hour_r4:paid_side (counted); pool 7,761. Bps of a position's coin leg at entry; a year, halves and drawdown of the book's equity.

## The rule

|  | round trips | net each (bps) | t | price (bps) | btc (bps) | funding (bps) | costs (bps) | a year | halves | max DD |
|---|---|---|---|---|---|---|---|---|---|---|
| the paid side, BTC against it | 336 | -56.9 | -0.75 | -194.6 | -2.6 | +179.0 | -38.7 | -31.1 % | +9.1 % / -52.2 % | -55.6 % |

207 entry days, 557 blocks of 4 hours held, 38 % of the round trips won. HLP over the same days +18.9 % a year. Bootstrap 5th percentile -21.1 bps a day. Sum of all round trips -19128.6 bps, without the best coin (HYPER) -30486.7, without the five best days -62096.3. DSR all / hand: 0.000 / 0.000.

Rate at the signal +37.8 bps an hour in size, received while held +20.1. Worst price against an open position -39.4 %. Missing settlements while held: 2. Signals skipped: a candle of the last 24 hours missing 14, four positions held 6, under 1 million USD in 24 hours 83. A 150 USD account ends at 78.18 USD.

## Beside, not judged

|  | round trips | net each (bps) | t | price (bps) | btc (bps) | funding (bps) | costs (bps) | a year | halves | max DD |
|---|---|---|---|---|---|---|---|---|---|---|
| without the BTC leg | 336 | -44.8 | -0.59 | -194.6 | +0.0 | +178.5 | -28.7 | -27.0 % | +14.5 % / -49.6 % | -51.9 % |
| longs only | 333 | -62.6 | -0.82 | -198.9 | -2.9 | +178.0 | -38.7 | -32.8 % | +7.6 % / -53.5 % | -56.3 % |
| shorts only | 4 | +461.9 | 1.04 | +267.8 | +12.4 | +220.4 | -38.6 | +2.6 % | +1.4 % / +3.2 % | -1.3 % |
| rate at least 10 bps | 648 | -59.8 | -1.09 | -181.7 | -0.2 | +160.9 | -38.7 | -53.0 % | -28.1 % / -62.8 % | -77.2 % |
| rate at least 30 bps | 193 | -18.7 | -0.20 | -182.0 | -1.7 | +203.8 | -38.7 | -10.0 % | +3.2 % / -19.5 % | -27.8 % |
| half spread 5 bps | 336 | -47.0 | -0.62 | -194.6 | -2.6 | +179.0 | -28.8 | -27.8 % | +11.3 % / -49.1 % | -53.6 % |
| half spread 20 bps | 336 | -76.7 | -1.01 | -194.6 | -2.6 | +179.0 | -58.5 | -37.4 % | +4.8 % / -57.9 % | -60.0 % |
| signals one block late | 350 | -64.0 | -1.20 | -143.3 | -3.1 | +121.2 | -38.8 | -31.5 % | +0.5 % / -48.6 % | -59.9 % |

## By quarter of entry

| quarter | n | net (bps) | price (bps) | btc (bps) | funding (bps) | costs (bps) | sum (bps) |
|---|---|---|---|---|---|---|---|
| 2024 Q4 | 5 | +100.7 | +60.5 | +3.6 | +75.7 | -39.1 | +503.5 |
| 2025 Q1 | 39 | +12.1 | -111.6 | -9.8 | +172.3 | -38.8 | +471.8 |
| 2025 Q2 | 27 | -305.8 | -409.0 | -12.0 | +153.7 | -38.4 | -8256.2 |
| 2025 Q3 | 25 | +368.2 | +129.5 | -26.2 | +304.0 | -39.2 | +9204.1 |
| 2025 Q4 | 121 | -41.0 | -207.0 | +10.4 | +194.3 | -38.7 | -4958.7 |
| 2026 Q1 | 85 | -93.3 | -213.2 | -0.9 | +159.4 | -38.7 | -7932.9 |
| 2026 Q2 | 34 | -240.0 | -304.7 | -21.3 | +124.6 | -38.6 | -8160.1 |

## By coin, the ten best and the ten worst

| coin | n | net (bps) | price (bps) | btc (bps) | funding (bps) | costs (bps) | sum (bps) |
|---|---|---|---|---|---|---|---|
| HYPER | 4 | +2839.5 | +1982.3 | -169.0 | +1068.2 | -42.0 | +11358.1 |
| MAVIA | 5 | +2011.5 | +1701.9 | -37.7 | +388.7 | -41.5 | +10057.4 |
| TNSR | 15 | +518.6 | +410.8 | -20.1 | +167.5 | -39.6 | +7779.2 |
| AZTEC | 3 | +1199.7 | +658.6 | -52.9 | +634.0 | -40.0 | +3599.1 |
| MAV | 3 | +860.0 | +866.0 | -16.1 | +50.3 | -40.3 | +2579.9 |
| BLUR | 5 | +339.4 | +87.9 | +15.3 | +275.5 | -39.1 | +1697.2 |
| LAUNCHCOIN | 1 | +1627.8 | +775.9 | +80.6 | +809.2 | -37.9 | +1627.8 |
| AVNT | 5 | +311.0 | +264.9 | -2.9 | +88.4 | -39.4 | +1554.9 |
| GMT | 5 | +274.9 | +208.7 | +41.9 | +63.5 | -39.3 | +1374.5 |
| GAS | 9 | +102.3 | -85.0 | -40.7 | +266.9 | -38.9 | +920.7 |
| TST | 1 | -2480.1 | -2540.2 | -17.6 | +113.1 | -35.3 | -2480.1 |
| POLYX | 10 | -248.1 | -403.0 | +0.7 | +192.7 | -38.4 | -2480.7 |
| SOPH | 5 | -546.6 | -591.5 | -60.5 | +143.6 | -38.2 | -2733.1 |
| WCT | 7 | -420.8 | -585.7 | +11.3 | +191.8 | -38.1 | -2945.4 |
| DYM | 5 | -589.7 | -699.4 | +71.4 | +76.2 | -38.0 | -2948.6 |
| SUPER | 10 | -307.3 | -436.7 | -2.5 | +170.3 | -38.4 | -3072.7 |
| ME | 10 | -317.4 | -575.7 | +50.7 | +245.7 | -38.1 | -3174.5 |
| ZORA | 6 | -724.1 | -782.2 | +6.7 | +89.3 | -37.9 | -4344.6 |
| MERL | 4 | -1171.9 | -1362.8 | -48.7 | +276.6 | -37.0 | -4687.7 |
| LAYER | 14 | -345.1 | -480.0 | +7.7 | +165.6 | -38.3 | -4831.5 |

## Verdict by the registered rules

- **paid side: not worth it**: fails a round trip's mean net return above 0 with t above 2; above 8 % a year and above HLP over the same days; 7-day block bootstrap 5th percentile above 0; both halves positive; positive without the best coin and without the five best days.
