# R5: announced big orders, does the price follow large TWAPs on Hyperliquid?

Pre-registered in `results/hl_twap_flow_r5_prereg.md` (committed first). Code: `lab.experiments.hl_twap_flow_r5` on R4's
book, data `lab.collect.hl_twaps` and R4's files, tests `tests/test_hl_twap_flow_r5.py`. The tables below the marker are
generated.

Run 2026-12-10. The orders were fetched once from the owner's PC, not from the server (5,000 accounts in two and a half
hours, 20 MB of memory, no account missing): 610,034 rows of 2,342 accounts, kept packed outside the repo (6.5 MB,
sha256 of the unpacked file 75012156c9346c88). The study ran on the server in a scratch folder (`/root/r5-run`, one CPU,
no network, 384 MB, 3 s) with R4's candle file (sha256 98bbb108ce75383f) and a copy of the lake's funding. Nothing was
written to the lake, no running service or job was touched. The trial went into the run's copy of R5's registry (5,513
lines before, 5,514 after); the server's registry does not have it (`lab.ops.trial_audit --register`). Code and tests
were committed before the first number (41e0bb7). A first start ended before the study's code was loaded (a wrong
command in the container); no number and no registry line came of it. Signals, book and all 823 round trips were
recomputed from the raw files apart from the study's code, all equal. The 2,343 signals are all accounted for: 1,534
held, 809 skipped.

## Reading

**Not worth it: three of the six rules fail, t above 2, the bootstrap and both halves. The price does go on
moving with the announced orders, but the costs take two thirds of it, and what is left cannot be told from chance.
Nothing is proposed.**

- **Where the money goes**: the coin gains +59.7 bps in the flow's direction, BTC and funding take 3.3, costs 39.1. Net
  +17.3 bps a round trip, t +1.26; the median trip loses 10.5 bps and 48 % win. Before costs the mean is +56.4 bps with a
  t of about 4 (worked out afterwards, not a registered number), so the drift itself is hard to call chance.
- **The book**: +19.7 % a year against HLP's +18.9 %, drawdown -17.3 %. First half -0.2 %, second half +37.3 %; 2025 Q3
  and 2026 Q2 make more than the whole sum, three of the seven quarters lose.
- **It leans on few days**: the sum is +14,206 bps, +10,046 without the best coin (XPL), +3,781 without the five best of
  408 entry days. Both stay positive, as the rule asks.
- **The price moved first**: in the 24 hours before the entry the coin had already gone +136 bps against BTC in the
  flow's direction (t +3.95). Orders follow a move at least as much as they make one. It does not come back in the 24
  hours after the exit (+43.9 bps, t +1.79).
- **Thin against small changes**: 20 instead of 10 bps of half spread -2.8 bps a trip, one block late -5.3, a share of
  5 % -1.9. A share of 20 % gives +21.6 (t +1.26), fills at 5 bps +27.3 (t +2.00).
- **Buys carry it**: longs +41.1 bps (t +2.26), shorts -29.9. That was seen afterwards among eight views and is not a
  result; a longs-only rule would be a new trial on the same data.

## Limits

- The t of +1.26 says the gain is not shown, not that there is none. At the same mean and spread a t of 2 would need
  about two and a half times the history, more than four years. The months since the cut are far too few to decide it.
- The accounts were picked by their all-time volume on the day of the fetch, after the window. Accounts that did well
  stay active and trade more, so their orders may look better than those of all accounts at the time. This would
  flatter the result.
- 204 accounts are at the endpoint's limit of 2,000 rows, 191 of them lost orders inside the window. The early part has
  fewer signals for that reason too (62 round trips in 2024 Q4, 138 in 2026 Q2).
- 724 of the 823 entries rest on the orders of one account, so this mostly tests single large orders, not a crowd.
- The 10 bps of half spread and slippage are assumed, and the result turns on them.
- A live version would need all running TWAPs at every boundary from an allowed source, which is still open.

<!-- generated below by lab.experiments.hl_twap_flow_r5; edit above this line only -->

Generated 2026-12-10T00:24:14+00:00. Lake `/free`; nothing after 2026-07-01 00:00 UTC read. 220 perps, 2024-10-01 to 2026-06-30. Trial: hand:hl_twap_flow_r5:follow (counted); pool 7,766. Bps of a position's coin leg at entry; a year, halves and drawdown of the book's equity.

Orders: accounts 5,000, with orders 2,342, at the row limit 204, cut inside the window 191, started on a perp 218,309, of 4 hours or more 32,748, never at a boundary 202,994. Signals of at least 10 %: 2,343 pairs of coin and boundary.

## The rule

|  | round trips | net each (bps) | t | price (bps) | btc (bps) | funding (bps) | costs (bps) | a year | halves | max DD |
|---|---|---|---|---|---|---|---|---|---|---|
| with the announced flow, BTC against it | 823 | +17.3 | 1.26 | +59.7 | -1.7 | -1.6 | -39.1 | +19.7 % | -0.2 % / +37.3 % | -17.3 % |

408 entry days, 1534 blocks of 4 hours held, 48 % of the round trips won, median -10.5 bps. HLP over the same days +18.9 % a year. Bootstrap 5th percentile -2.3 bps a day. Sum of all round trips +14206.0 bps, without the best coin (XPL) +10045.7, without the five best days +3781.1. DSR all / hand: 0.001 / 0.000.

Worst price against an open position -27.4 %. Missing settlements while held: 0. Signals skipped: four positions held 31, under 1 million USD in 24 hours 778. A 150 USD account ends at 205.42 USD.

## The coin against BTC, in the flow's direction, no costs

|  | mean (bps) | t | n |
|---|---|---|---|
| 24 hours before the entry | +136.2 | 3.95 | 823 |
| 24 hours after the exit | +43.9 | 1.79 | 821 |

## Beside, not judged

|  | round trips | net each (bps) | t | price (bps) | btc (bps) | funding (bps) | costs (bps) | a year | halves | max DD |
|---|---|---|---|---|---|---|---|---|---|---|
| without the BTC leg | 823 | +28.7 | 1.92 | +59.7 | +0.0 | -1.9 | -29.1 | +36.5 % | +13.5 % / +51.6 % | -19.1 % |
| longs only | 535 | +41.1 | 2.26 | +85.6 | -5.1 | -0.4 | -39.1 | +34.6 % | +8.6 % / +54.8 % | -10.6 % |
| shorts only | 300 | -29.9 | -1.44 | +5.8 | +6.9 | -3.7 | -39.0 | -12.8 % | -8.2 % / -14.3 % | -27.5 % |
| share at least 5 % | 1341 | -1.9 | -0.18 | +42.2 | -3.5 | -1.6 | -39.1 | -7.4 % | -14.7 % / +2.5 % | -42.0 % |
| share at least 20 % | 457 | +21.6 | 1.26 | +61.2 | +1.1 | -1.6 | -39.1 | +14.0 % | +2.5 % / +22.7 % | -12.7 % |
| half spread 5 bps | 823 | +27.3 | 2.00 | +59.7 | -1.7 | -1.6 | -29.1 | +34.7 % | +9.5 % / +53.8 % | -14.2 % |
| half spread 20 bps | 823 | -2.8 | -0.20 | +59.7 | -1.7 | -1.6 | -59.1 | -5.5 % | -17.2 % / +9.4 % | -27.5 % |
| signals one block late | 847 | -5.3 | -0.38 | +37.9 | -2.4 | -1.7 | -39.1 | -8.3 % | -11.1 % / -3.4 % | -37.0 % |

## By quarter of entry

| quarter | n | net (bps) | price (bps) | btc (bps) | funding (bps) | costs (bps) | sum (bps) |
|---|---|---|---|---|---|---|---|
| 2024 Q4 | 62 | +0.3 | +69.1 | -26.6 | -3.0 | -39.2 | +17.7 |
| 2025 Q1 | 71 | -38.8 | -15.4 | +17.0 | -1.4 | -39.0 | -2753.6 |
| 2025 Q2 | 151 | -1.0 | +41.6 | -4.4 | +0.8 | -39.0 | -156.1 |
| 2025 Q3 | 144 | +46.0 | +83.4 | +2.9 | -1.3 | -39.1 | +6617.2 |
| 2025 Q4 | 125 | -7.5 | +50.4 | -16.1 | -2.8 | -39.0 | -938.1 |
| 2026 Q1 | 132 | +12.0 | +46.5 | +6.5 | -1.9 | -39.1 | +1580.5 |
| 2026 Q2 | 138 | +71.3 | +110.2 | +3.1 | -2.8 | -39.2 | +9838.5 |

## By coin, the ten best and the ten worst

| coin | n | net (bps) | price (bps) | btc (bps) | funding (bps) | costs (bps) | sum (bps) |
|---|---|---|---|---|---|---|---|
| XPL | 7 | +594.3 | +657.0 | -22.3 | -1.0 | -39.4 | +4160.3 |
| VVV | 14 | +199.2 | +209.8 | +35.6 | -7.1 | -39.1 | +2789.1 |
| ZK | 8 | +328.7 | +418.9 | -50.4 | -0.2 | -39.6 | +2629.4 |
| MKR | 12 | +185.9 | +218.5 | +8.2 | -1.4 | -39.4 | +2231.0 |
| FTT | 5 | +413.6 | +420.2 | +29.7 | +3.2 | -39.4 | +2068.2 |
| TON | 8 | +257.0 | +243.7 | +53.5 | -0.7 | -39.5 | +2056.2 |
| DOOD | 2 | +902.4 | +992.8 | -32.8 | -20.0 | -37.5 | +1804.8 |
| HBAR | 5 | +360.5 | +399.7 | +1.5 | -1.0 | -39.7 | +1802.6 |
| NEAR | 9 | +195.6 | +234.3 | +1.5 | -0.9 | -39.3 | +1760.7 |
| MON | 10 | +160.7 | +193.3 | +6.9 | -0.2 | -39.3 | +1607.1 |
| PAXG | 37 | -29.8 | +20.8 | -11.3 | -0.3 | -39.0 | -1103.3 |
| GMX | 2 | -557.3 | -428.5 | -89.7 | +0.6 | -39.6 | -1114.6 |
| FXS | 1 | -1126.8 | -1556.2 | +471.3 | -0.5 | -41.5 | -1126.8 |
| VIRTUAL | 5 | -231.5 | -237.5 | +45.3 | -0.4 | -38.9 | -1157.6 |
| WLFI | 11 | -117.8 | -145.9 | +66.4 | +0.4 | -38.7 | -1296.2 |
| TRB | 2 | -792.8 | -743.1 | -8.6 | -3.1 | -37.9 | -1585.6 |
| LDO | 10 | -186.5 | -176.8 | +29.6 | +0.0 | -39.3 | -1864.9 |
| EIGEN | 16 | -127.2 | -86.1 | +1.4 | -3.4 | -39.1 | -2035.1 |
| PROVE | 1 | -2086.7 | -1991.4 | -5.0 | -48.4 | -41.9 | -2086.7 |
| UNI | 17 | -128.8 | -101.1 | +11.0 | +0.0 | -38.8 | -2190.4 |

## Verdict by the registered rules

- **follow: not worth it**: fails a round trip's mean net return above 0 with t above 2; 7-day block bootstrap 5th percentile above 0; both halves positive.
