# Q1: the weekend move of HIP-3 equity perps, faded or followed over the Monday

Pre-registered in `results/hip3_weekend_q1_prereg.md` (committed first). Code: `lab.experiments.hip3_weekend_q1`,
data `lab.collect.hip3_1d`, tests `tests/test_hip3_weekend_q1.py`. The tables below the marker are generated.

Run 2026-12-09 on the server in a scratch folder (`/root/q1-run`, mounted as `/free`): the collector's first run
(xyz's 154 markets, 26 delisted; 26,412 daily candles; 159,556 funding settlements of the universe's markets before
2026-07-01; no error; 523 s, one request every 0.5 s). Nothing was written to the lab's lake. The two trials went into
the run's copy of R5's registry (5,495 lines before, 5,497 after); the server's registry gets them from
`lab.ops.trial_audit --register`. The study ran in 166 MB. Two positions were checked by hand against the stored
closes (MSTR 2025-12-13, SNDK 2026-01-31: w and Monday's return equal). No account, key, order or book.

## Reading

**Not worth it, both rules. Monday does take back part of the weekend move, but judged per weekend, as registered,
nothing is left after costs, and the sign changes with the months. Nothing is proposed.**

- fade: 25 weekends with 250 positions, mean -10.7 bps a weekend, t -0.20, bootstrap 5th percentile -94 bps,
  halves +0.8 and -21.2. follow: -37.3 bps, t -0.69.
- **The reversal is there**: over all 626 market-weekends Monday's move is -0.37 times the weekend move (t -3.8;
  market-weekends of one weekend move together, so this t overstates). Per position the fade earns +67.7 bps on price,
  +4.4 funding, -24.0 costs: +48 bps net.
- **But it comes in clumps**: the weekends with many positions decide it. 2026-03-07, 03-21, 04-11 and 04-18 (17 to
  23 positions each) made +218 to +598 bps; 2026-05-30 to 06-27 (17 to 31 each) lost -135 to -301 bps. The weekends
  with one to eight positions are mostly negative. Per weekend the series is noise around zero.
- The beside views (not judged): k 2 % +95 bps a weekend (t 0.93), k 0 % +7; at growth-mode fees +5.5; the two index
  perps only 6 positions. The 150 USD account at 5 positions of 10 USD a weekend ended at 158.16 USD (+9.3 % a year,
  drawdown -4.5 %, DSR 0.030).

## Limits

- History is short: xyz's single stocks start in November 2025 and the lockbox begins 2026-07-01, so 27 weekends in
  range, 25 with a position; the bar of 25 is just met.
- Daily candles end at 00:00 UTC: Friday's close holds three hours after the US close, Monday's close three hours
  after it. An hourly version (Friday 21:00 to Monday 13:30) would be a new rule; hourly candles reach back to
  2026-05-15 only.
- The universe is a fixed list of names identified for sure; unclear names (BIRD, BOT, DRAM, KSTR, LYTE, MUU, NCLD,
  PURRDAT, QNT, SHAZ, SNXX) are left out with the commodities, currencies, rates, volatility, non-US and pre-listing
  markets.
- Costs assume the base taker rate outside growth mode (9 bps); many xyz markets ran in growth mode, where the judged
  rule still loses (+5.5 bps a weekend before the bar of 20).

<!-- generated below by lab.experiments.hip3_weekend_q1; edit above this line only -->

Generated 2026-12-09T09:25:18+00:00. Lake `/free`; nothing after 2026-07-01 00:00 UTC read. Judged costs: two taker fills at 9 bps plus 3 bps half spread each (24 bps a round trip). k = 1%. Trials: hand:hip3_weekend_q1:fade, hand:hip3_weekend_q1:follow (counted); pool 7,741.

## Universe and weekends

90 markets in the universe; 27 weekends in range, 626 market-weekends with candles Friday to Monday and 1M USD on the Friday. Left out of xyz's list: ADVANTEST, ALUMINIUM, AMEC, ANT, BIRD, BOT, BRENTOIL, CAMBRICON, CATL, CBRS, CL, COPPER, CORN, CXMT, DRAM, DXY, EUR, GBP, GIGADEV, GOLD, H100, HO, HYUNDAI, IBIDEN, IBOV, INNOLIGHT, JIO, JP225, JPY, KIOXIA, KR200, KRW, KSTR, LYTE, MINIMAX, MUU, NATGAS, NCLD, NIFTY, OURA, PALLADIUM, PLATINUM, PURRDAT, QNT, RELIANCE, SHAZ, SHEIN, SILVER, SKHX, SKHY, SMSN, SNXX, SOFTBANK, SPCX, TENCENT, TLT, TTF, UNITREE, URANIUM, VIX, VOL, WHEAT, YMTC, ZHIPU.

Monday's move on the weekend move over all market-weekends: slope -0.372 (t -3.81, correlation -0.151, n 626).

## Rules

Per weekend in bps (the mean of its positions, net of judged costs and funding):

| rule | weekends | positions | mean | median | won | t | boot 5 % | half 1 / half 2 | verdict |
|---|---|---|---|---|---|---|---|---|---|
| fade | 25 | 250 | -10.7 | -135.2 | 40% | -0.20 | -94.0 | +0.8 / -21.2 | not worth it |
| follow | 25 | 250 | -37.3 | +87.2 | 56% | -0.69 | -124.2 | -48.8 / -26.8 | not worth it |

Per position (bps of notional) and beside the judged case (mean per weekend in bps / t):

| rule | price | funding | costs | no funding rows | k 0% | k 2% | growth 0.9 + 3 | wide 9 + 14 | index perps | single names and ETFs |
|---|---|---|---|---|---|---|---|---|---|---|
| fade | +67.7 | +4.4 | -24.0 | 0 | +7.4 / 0.20 | +95.1 / 0.93 | +5.5 / 0.10 | -32.7 / -0.60 | +133.5 (6) | +46.0 (244) |
| follow | -67.7 | -4.4 | -24.0 | 0 | -55.4 / -1.51 | -143.1 / -1.40 | -21.1 / -0.39 | -59.3 / -1.09 | -181.5 (6) | -94.0 (244) |

The 150 USD account (each weekend the 5 largest moves at 10 USD):

| rule | weekends | end USD | a year | max DD | DSR all / hand |
|---|---|---|---|---|---|
| fade | 25 | 158.16 | +9.3 % | -4.5 % | 0.030 / 0.005 |
| follow | 25 | 137.09 | -14.0 % | -13.6 % | 0.000 / 0.000 |

Markets with the most positions (fade, bps a position):

| market | positions | net |
|---|---|---|
| MSTR | 15 | +95.5 |
| COIN | 14 | +79.5 |
| CRCL | 14 | +26.9 |
| PLTR | 13 | +104.2 |
| HOOD | 12 | +101.4 |
| ORCL | 11 | +119.3 |
| MU | 11 | -97.4 |
| SNDK | 11 | +461.9 |
| AMD | 10 | +96.8 |
| NVDA | 9 | +38.2 |
| USAR | 9 | +117.2 |
| CRWV | 9 | +109.9 |
| INTC | 8 | +160.1 |
| TSLA | 7 | -32.0 |
| RIVN | 7 | +241.4 |

## Reading

- **fade: not worth it**: fails mean weekend net above 20 bps; t above 2 and weekend bootstrap 5th percentile above 0; both halves positive.
- **follow: not worth it**: fails mean weekend net above 20 bps; t above 2 and weekend bootstrap 5th percentile above 0; both halves positive.
