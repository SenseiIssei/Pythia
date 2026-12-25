# Stink bids at levels that follow each coin's volatility

Pre-registered in `results/stinkbid_vol_prereg.md` (committed first), the multiples in `results/stinkbid_vol_k.json`
(committed before the run).
Code: `lab.experiments.stinkbid_vol`, tests `tests/test_stinkbid_vol.py`. The tables below the marker are generated.

## Reading

**Fail on all five conditions; the idea ends.** On the same coins and minutes the scaled bids lose 1.8 bps a fill
where the fixed ones make 58.3. The prereg expected a fail on the mean; the days with a fill, the reason for the study,
fail too.

- **Closer bids catch ordinary drops.** Sigma at the fills was 0.73 % an hour in the median against the 1.04 % of 2020 to
  2022 behind the multiples, so the 4, 7 and 10 % levels came to rest at a median 2.7, 4.4 and 6.1 %. The first one makes 73 % of the
  fills, loses 22.2 bps each and reaches the target 23 % of the time. The two others stay positive (+35.0 and
  +96.6 bps), below the fixed levels they replace (+155.0 and +248.3). That is an observation and picks nothing.
- **Hardly more days.** 623 days with a fill against 561 (1.11 times, 1.5 needed): 192 days are new, 130 of the fixed
  levels' days are lost, because after a wild week the scaled bids rest too deep. Of the scaled fills, 90 % fall on
  days on which the fixed levels fill too.
- **No shelter in a cascade.** On 2025-10-10 the scaled book was 309 USD under water at the lows, the fixed one 263, with
  10 USD an order; its deepest drawdown at hourly closes, 16.2 %, is that day.
- **T8 gets no faster.** The fixed levels on 20 coins need 527 days for a fixed sample; the scaled rule has no edge to
  find.
- **Not fresh evidence**: S1 and X17 were judged on these coins and years. It does not make the fixed levels
  better than they were known to be, and their mean falls too (+24.7 bps in the last part, t 1.50).

**Checked after the run.** A second program (scratch, no lab code) recomputed the multiples and all 6,116 fills from the
raw files: same coins, levels, minutes and prices. No second scale, window or floor was run. F1, F2 and C1 unchanged.

<!-- generated below by lab.experiments.stinkbid_vol; edit above this line only -->

Generated 2026-12-25T08:24:24+00:00. Binance spot 1 minute candles of 20 coins, minutes before 2026-07-01 only; judged fills 2022-12-01 to 2026-06-30, 10 USD an order, 9 bps a round trip. t counts every fill as its own, so it flatters both rules. One trial, `hand:stinkbid_vol:rule`; pool 8,087.

**Verdict: FAIL**

| condition | value | holds |
|---|---|---|
| mean net a fill above 40 bps | -1.8 | no |
| net above 0 in each full year and in the last part | 2 of 4 | no |
| book drawdown under 15% | 16.2% | no |
| at least 60% of the coins positive | 9 of 20 | no |
| at least 1.5 times the fixed levels' days with a fill | 623 against 561 (1.11x) | no |

Check: rebuilt judged fills equal to the stored ones in every field, 346 of 346 (stinkbid_s1) and 4,261 of 4,261 (stinkbid_x17).

Multiples: median sigma 1.0448% an hour over 412,118 coin-hours of 18 coins before 2022-12-01, so k = 3.829, 6.700, 9.571. 64 fills of the fixed levels fell in hours without a sigma (a coin's first 7 days).

## Both rules by part (judged)

| rule, part | fills | net bps a fill | net USD | take profit | worst bps | t |
|---|---|---|---|---|---|---|
| fixed, Y1 2022-12 to 2023-11 | 1,054 | +63.0 | +66.42 | 44% | -2,441 | 6.39 |
| fixed, Y2 2023-12 to 2024-11 | 1,556 | +83.5 | +129.97 | 59% | -2,643 | 9.58 |
| fixed, Y3 2024-12 to 2025-11 | 1,294 | +33.9 | +43.90 | 54% | -4,629 | 2.66 |
| fixed, last part 2025-12 to 2026-06 | 372 | +24.7 | +9.19 | 43% | -1,561 | 1.50 |
| scaled, Y1 2022-12 to 2023-11 | 1,972 | +4.3 | +8.45 | 17% | -1,800 | 0.75 |
| scaled, Y2 2023-12 to 2024-11 | 1,784 | +13.5 | +24.16 | 34% | -1,964 | 1.77 |
| scaled, Y3 2024-12 to 2025-11 | 1,394 | -29.9 | -41.72 | 37% | -4,799 | -2.19 |
| scaled, last part 2025-12 to 2026-06 | 966 | -1.8 | -1.76 | 26% | -1,023 | -0.22 |
| fixed, pooled | 4,276 | +58.3 | +249.48 | 52% | -4,629 | 10.15 |
| scaled, pooled | 6,116 | -1.8 | -10.87 | 28% | -4,799 | -0.40 |

## The rest side by side (9 bps, and 20 bps unjudged)

| rule | net bps a fill | days with a fill | coins positive | book drawdown | end of 600 USD |
|---|---|---|---|---|---|
| fixed, 9 bps | +58.3 | 561 of 1,308 | 18 of 20 | 6.8% (2025-02-03) | 849.48 |
| fixed, 20 bps | +47.3 | 561 of 1,308 | 18 of 20 | 7.3% (2025-02-03) | 802.45 |
| scaled, 9 bps | -1.8 | 623 of 1,308 | 9 of 20 | 16.2% (2025-10-10) | 589.13 |
| scaled, 20 bps | -12.8 | 623 of 1,308 | 5 of 20 | 21.0% (2026-02-05) | 521.85 |

The conditions read at 20 bps: not all hold (mean net a fill above 40 bps: -12.8, no; net above 0 in each full year and in the last part: 1 of 4, no; book drawdown under 15%: 21.0%, no; at least 60% of the coins positive: 5 of 20, no; at least 1.5 times the fixed levels' days with a fill: 623 against 561 (1.11x), no).

## Levels (unjudged, 9 bps)

| rule, level | fills | net bps a fill | net USD | take profit | worst bps | t | median distance | on the floor |
|---|---|---|---|---|---|---|---|---|
| fixed, 4% | 3,223 | +17.4 | +56.18 | 44% | -4,629 | 2.48 | 4.00% | 0% |
| fixed, 7% | 730 | +155.0 | +113.12 | 72% | -1,443 | 14.53 | 7.00% | 0% |
| fixed, 10% | 323 | +248.3 | +80.19 | 92% | -975 | 26.41 | 10.00% | 0% |
| scaled, 4% | 4,462 | -22.2 | -98.91 | 23% | -4,799 | -4.15 | 2.70% | 7% |
| scaled, 7% | 1,164 | +35.0 | +40.72 | 37% | -3,598 | 3.61 | 4.40% | 1% |
| scaled, 10% | 490 | +96.6 | +47.32 | 52% | -1,654 | 7.38 | 6.10% | 0% |

## Coins (unjudged, 9 bps)

| coin | fixed fills | fixed net bps | scaled fills | scaled net bps | scaled net USD |
|---|---|---|---|---|---|
| BTC | 32 | +138.3 | 274 | -9.0 | -2.46 |
| ETH | 94 | +49.4 | 327 | -31.5 | -10.30 |
| SOL | 206 | +96.3 | 307 | +42.9 | +13.16 |
| AAVE | 214 | +86.3 | 277 | +8.5 | +2.37 |
| ADA | 189 | +37.8 | 300 | -20.0 | -5.99 |
| ATOM | 142 | -19.1 | 300 | -34.7 | -10.41 |
| AVAX | 221 | +63.2 | 319 | +12.9 | +4.11 |
| BCH | 168 | +62.3 | 306 | -3.3 | -1.00 |
| DOGE | 268 | +56.9 | 378 | +2.7 | +1.02 |
| DOT | 185 | +48.3 | 313 | -23.6 | -7.39 |
| FIL | 327 | +36.0 | 381 | +0.1 | +0.03 |
| LINK | 189 | +57.6 | 296 | -14.7 | -4.34 |
| LTC | 169 | +15.5 | 384 | -15.5 | -5.96 |
| NEAR | 258 | +33.7 | 260 | +7.9 | +2.05 |
| PEPE | 650 | +83.7 | 255 | +38.6 | +9.85 |
| SUI | 319 | +70.1 | 278 | +35.3 | +9.81 |
| TRX | 28 | -2.3 | 189 | -23.8 | -4.49 |
| UNI | 237 | +32.9 | 308 | -11.2 | -3.44 |
| XLM | 181 | +58.8 | 282 | -18.8 | -5.30 |
| XRP | 199 | +100.2 | 382 | +20.5 | +7.82 |

## T8's fixed sample (unjudged)

| rule | days needed | Sharpe of the day's sum | fills a day |
|---|---|---|---|
| fixed | 527 | 2.07 | 3.27 |
| scaled | never (net not above 0) | -0.05 | 4.68 |

## The deepest cascade of 2025-10-10 (unjudged, 10 USD an order, at the minute's lows)

| rule | start UTC | minutes | fills | coins | most open at once | depth USD | net USD at the end |
|---|---|---|---|---|---|---|---|
| fixed | 2025-10-10 15:30 | 714 | 89 | 20 | 49 | -262.74 | -30.16 |
| scaled | 2025-10-10 15:21 | 763 | 84 | 20 | 58 | -308.95 | -72.61 |

## What follows

Fail: the idea ends here. No second scale, window or floor, no level or coin picked; F1, F2 and C1 unchanged.
