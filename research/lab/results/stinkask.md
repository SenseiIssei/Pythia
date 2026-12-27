# Stink asks: S1's rule mirrored to the sell side, result

Pre-registered in `results/stinkask_prereg.md` (committed first). Code: `lab.experiments.stinkask`, the second program
`lab.experiments.stinkask_check`, tests `tests/test_stinkask.py`. The tables below the marker are generated.

## Reading

**Fail on six of seven bars, the idea ends.** 3,647 sells filled and lost 104.9 bps each at 20 bps a round trip (t by day -4.44). None of
the four parts, none of the 20 coins and none of the three levels is above 0, so there is nothing to rescue. Costs are not the
reason: before them a fill already loses 86.4 bps, and funding adds only 1.6.

- **An upward jump is not the mirror of a crash.** The target comes in 42 % of the fills (X17's bids: 51 %) and pays about 281 bps net;
  the other 2,113 fills run to the 6 hours and lose 385 on average. The middle fill makes +84 bps and 55 % win, the losses are just much
  larger: exactly the shape the registration feared.
- **The big losses are single coins on single days.** The ten worst fills are five coins on four days: XRP and XLM on 2023-07-13, UNI on 2024-02-23, ADA on
  2025-03-02, FIL on 2025-11-07. The coin stood 61 to 95 % above the ask at the top and was covered 43 to 59 % higher.
  They look like news and not like forced buying; that is a reading of the dates, no news was matched here.
- **Not only those days.** Without the three worst days a fill still loses 77 bps, without the ten worst 53. The deepest sells,
  S1's best paid side, lose 88.9.
- **The book bleeds.** The 600 USD end at 218, a drawdown of 65.4 %. The largest fall under the peak, at the highs, is therefore the
  end of a long slide (2026-05-30, one position open). The sharpest moment was 2025-03-02: 41 of 60 open, equity 60 % of the open notional at
  21:24 UTC, far from a liquidation at 1x.
- **No hedge either.** The weekly correlation with S1 and X17 is about 0 (+0.12 and -0.01): the asks lose on their own, not when the bids
  win.
- **Limits.** Binance spot stands in for Hyperliquid's perps; 13 % of the fills have no stored funding and count 0. Funding is far too
  small to turn -105 into +40; the venues' difference was about 11 bps a fill on the bid side and is not measured on this one. That buying such jumps would have earned the gross loss does not follow: a buyer pays the spread and
  the jump's price as a taker, and that is another rule, not computed here and not proposed.

**Checked after the run.** The second program walks the raw minutes on its own and gives all 3,647 fills with their funding and both means
again. The median, the share of winners, the two exits' means and the means without the worst days are read from the stored fills after the run
and decide nothing. `lab.experiments.stinkbid_s1` was not changed. No other level, exit or coin was computed; F1, F2 and C1 unchanged.

<!-- generated below by lab.experiments.stinkask; edit above this line only -->

Generated 2026-12-27T07:09:38+00:00. Binance spot 1 minute bars of 20 coins, files before 2026-07 only; fills 2022-12-01 to 2026-06-30. One trial, `hand:stinkask:rule`; R5's pool 8,094.

**Verdict: FAIL** (20 bps a round trip, with funding where it is stored).

| bar | value | holds | without funding | holds |
|---|---|---|---|---|
| (a) at least 300 fills | 3,647 | yes | 3,647 | yes |
| (b) mean net above 40 bps a fill | -104.9 | no | -106.4 | no |
| (c) t above 3, fills summed by day | -4.44 | no | -4.50 | no |
| (d) net above 0 in at least 3 of 4 equal parts, the last among them | 0 of 4, the last not above 0 | no | 0 of 4, the last not above 0 | no |
| (e) at least 60% of the coins with 10 or more fills positive | 0 of 20 (0%) | no | 0 of 20 (0%) | no |
| (f) drawdown of the 600 USD book under 15% | 65.4% | no | 66.3% | no |
| (g) mean net above 0 without the best 3 days | -113.6 | no | -115.2 | no |

The columns without funding decide nothing. Best days by summed net: 2025-10-10 (+8.94 USD), 2025-03-10 (+6.15 USD), 2024-03-05 (+6.02 USD); 773 days with a fill.

Before any number: S1's code on these minutes gives 332 (stinkbid_s1) and 3,944 (stinkbid_x17) stored fills that were out before 2026-07-01 again, equal in every field. `lab.leak`: clean, 64 runs at 16 cuts over 381 entries and 380 exits.

## Costs and funding

| round trip | fills | net bps a fill | gross bps | net USD (10 USD orders) | take profit | worst bps | t by day | book drawdown | end of 600 USD |
|---|---|---|---|---|---|---|---|---|---|
| 9 bps | 3,647 | -93.9 | -86.4 | -342.28 | 42% | -5,939 | -4.02 | 58.9% (2026-05-30) | 257.72 |
| 20 bps | 3,647 | -104.9 | -86.4 | -382.39 | 42% | -5,950 | -4.44 | 65.4% (2026-05-30) | 217.61 |

Funding: 488 of 3,647 fills (13%) lie in a time without stored funding and count 0; 2 single hours were filled with the hold's mean. The short receives +1.80 bps a fill where it is stored (+1.56 over all) and pays in 511 of these fills.

## Parts, windows and levels (not judged but for the parts' sign, 20 bps)

|  | fills | net bps a fill | gross bps | net USD (10 USD orders) | take profit | worst bps |
|---|---|---|---|---|---|---|
| 2022-12-01 to 2023-10-23 | 706 | -100.0 | -79.7 | -70.62 | 45% | -5,912 |
| 2023-10-24 to 2024-09-14 | 1,146 | -81.3 | -64.8 | -93.22 | 44% | -4,711 |
| 2024-09-15 to 2025-08-07 | 1,235 | -141.2 | -122.7 | -174.34 | 40% | -5,950 |
| 2025-08-08 to 2026-06-30 | 560 | -79.0 | -59.0 | -44.22 | 37% | -5,620 |
| pooled | 3,647 | -104.9 | -86.4 | -382.39 | 42% | -5,950 |
| in sample, to 2023-12-31 | 946 | -84.3 | -65.3 | -79.79 | 46% | -5,912 |
| validation, 2024-01-01 to 2026-06-30 | 2,701 | -112.0 | -93.8 | -302.60 | 41% | -5,950 |
| level 4%, 9 bps | 2,876 | -90.4 | -83.0 | -260.12 | 38% | -5,939 |
| level 4%, 20 bps | 2,876 | -101.4 | -83.0 | -291.76 | 38% | -5,950 |
| level 7%, 9 bps | 579 | -116.0 | -108.9 | -67.19 | 54% | -5,477 |
| level 7%, 20 bps | 579 | -127.0 | -108.9 | -73.56 | 54% | -5,488 |
| level 10%, 9 bps | 192 | -77.9 | -70.4 | -14.96 | 71% | -5,056 |
| level 10%, 20 bps | 192 | -88.9 | -70.4 | -17.07 | 71% | -5,067 |

## Coins (not judged one by one, 20 bps)

| coin | fills | net bps a fill | gross bps | net USD (10 USD orders) | take profit | worst bps |
|---|---|---|---|---|---|---|
| BTC | 15 | -65.7 | -47.8 | -0.99 | 27% | -480 |
| ETH | 53 | -113.4 | -94.3 | -6.01 | 26% | -1,145 |
| SOL | 178 | -134.4 | -116.1 | -23.92 | 35% | -2,271 |
| AAVE | 225 | -55.1 | -36.2 | -12.40 | 44% | -2,285 |
| ADA | 129 | -217.9 | -198.6 | -28.11 | 36% | -5,950 |
| ATOM | 74 | -13.9 | +6.4 | -1.03 | 39% | -1,112 |
| AVAX | 178 | -80.3 | -61.9 | -14.30 | 37% | -2,586 |
| BCH | 213 | -86.5 | -67.0 | -18.42 | 32% | -2,337 |
| DOGE | 219 | -35.6 | -19.2 | -7.81 | 47% | -2,118 |
| DOT | 114 | -45.8 | -26.4 | -5.23 | 39% | -1,401 |
| FIL | 230 | -89.7 | -70.3 | -20.63 | 46% | -5,620 |
| LINK | 121 | -119.2 | -100.8 | -14.42 | 40% | -1,500 |
| LTC | 112 | -68.0 | -50.1 | -7.61 | 28% | -952 |
| NEAR | 237 | -80.0 | -61.9 | -18.97 | 38% | -2,134 |
| PEPE | 633 | -97.4 | -80.6 | -61.66 | 52% | -3,407 |
| SUI | 297 | -110.3 | -90.7 | -32.76 | 39% | -2,254 |
| TRX | 50 | -162.1 | -142.6 | -8.11 | 54% | -2,609 |
| UNI | 215 | -138.9 | -120.4 | -29.87 | 41% | -4,711 |
| XLM | 204 | -154.2 | -134.2 | -31.46 | 51% | -4,404 |
| XRP | 150 | -258.0 | -239.5 | -38.70 | 40% | -5,912 |

## The 10 worst fills

| coin | level | filled (UTC) | covered (UTC) | entry | cover | by | highest in the hold | net bps |
|---|---|---|---|---|---|---|---|---|
| ADA | 4% | 2025-03-02 15:24 | 2025-03-02 21:24 | 0.673504 | 1.0728 | time | +70.6% | -5,950 |
| XRP | 4% | 2023-07-13 15:25 | 2023-07-13 21:25 | 0.49244 | 0.7836 | time | +90.5% | -5,912 |
| FIL | 4% | 2025-11-07 13:20 | 2025-11-07 19:20 | 2.1684 | 3.381 | time | +83.2% | -5,620 |
| XRP | 7% | 2023-07-13 15:27 | 2023-07-13 21:27 | 0.506645 | 0.7847 | time | +85.1% | -5,488 |
| ADA | 7% | 2025-03-02 15:25 | 2025-03-02 21:25 | 0.692932 | 1.0686 | time | +65.8% | -5,443 |
| XRP | 10% | 2023-07-13 15:27 | 2023-07-13 21:27 | 0.52085 | 0.7847 | time | +80.1% | -5,067 |
| ADA | 10% | 2025-03-02 15:25 | 2025-03-02 21:25 | 0.71236 | 1.0686 | time | +61.3% | -5,022 |
| UNI | 4% | 2024-02-23 14:22 | 2024-02-23 20:22 | 7.4776 | 10.986 | time | +68.9% | -4,711 |
| XLM | 4% | 2023-07-13 15:29 | 2023-07-13 21:29 | 0.101296 | 0.1457 | time | +95.2% | -4,404 |
| UNI | 7% | 2024-02-23 14:24 | 2024-02-23 20:24 | 7.6933 | 10.99 | time | +64.2% | -4,304 |

## Open at once, and the uncapped 1x account at the highs

Most open at once: 41 of 60 (2025-03-02 16:45 UTC).

600 USD, 10 USD an order, 20 bps, marked at every minute's high. Worst minute 2026-05-30 03:49 UTC: 65.4% (395.55 USD) under the peak with 1 open, most lost in XLM -1.95 USD. Lowest equity over open notional 60.2% (2025-03-02 21:24, 41 open); 0 minutes under the 5% stand-in for a liquidation. Lowest equity 208.87 USD.

## Weekly correlation with the stink bids

Net summed by 7 days from 2022-12-01, 20 bps; the bids as stored, without funding.

| stored fills of | fills | weeks | correlation | weeks below 0: asks | bids | both |
|---|---|---|---|---|---|---|
| stinkbid_s1 | 332 | 187 | +0.12 | 97 | 26 | 16 |
| stinkbid_x17 | 3,944 | 187 | -0.01 | 97 | 43 | 27 |
| both | 4,276 | 187 | +0.01 | 97 | 40 | 25 |

## Before 2022-12 (reported only, no funding stored)

From BTC 2020-01-01, ETH 2020-01-01, SOL 2020-08-11, AAVE 2020-10-15, ADA 2020-01-01, ATOM 2020-01-01, AVAX 2020-09-22, BCH 2020-01-01, DOGE 2020-01-01, DOT 2020-08-18, FIL 2020-10-15, LINK 2020-01-01, LTC 2020-01-01, NEAR 2020-10-14, TRX 2020-01-01, UNI 2020-09-17, XLM 2020-01-01, XRP 2020-01-01 to 2022-11-30.

| round trip | fills | net bps a fill | gross bps | net USD (10 USD orders) | take profit | worst bps |
|---|---|---|---|---|---|---|
| 9 bps | 7,884 | -19.1 | -10.1 | -150.65 | 57% | -17,789 |
| 20 bps | 7,884 | -30.1 | -10.1 | -237.38 | 57% | -17,800 |

## What follows

A bar fails: the idea ends here. No single level or coin is rescued, no other level or exit is tried. F1, F2 and C1 stay as they are.
