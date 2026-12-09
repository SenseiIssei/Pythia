# R2: HYPE and Hyperliquid's fees, does a day of unusually high volume lead HYPE's next day?

Pre-registered in `results/hype_fees_r2_prereg.md` (committed first). Code: `lab.experiments.hype_fees_r2`, data
`lab.collect.hl_perps_1d` and the lake's funding, tests `tests/test_hype_fees_r2.py`. The tables below the marker are
generated.

Run 2026-12-09 on the server in a scratch folder (`/root/r2-run`, mounted as `/free`, one CPU and 768 MB at most):
`lab.collect.hl_perps_1d` once (235 perps, 56 delisted, 209,202 daily candles, no error, 280 s) and copies of HYPE's and
BTC's funding from the lake. Nothing was written to the lake, no running service or job was touched. The trial went
into the run's copy of R5's registry (5,502 lines before, 5,503 after); the server's registry does not have it yet
(`lab.ops.trial_audit --register`). The study ran in 166 MB and 2 s. One round trip was recomputed apart from the
study's code (2025-04-06 to 04-10: z 1.12, 2.66, 1.01, 2.22, then 0.82; price +3,492.5 and funding -9.0 bps, as in the
table).

## Reading

**Not worth it. The rule made +25.3 % a year, more than HLP's +17.5 %, but the volume signal behind it cannot be told
from chance, and the gain is all in the first half. Nothing is proposed.**

- **The signal**: HYPE beat BTC by 99.9 bps on the day after a signal and by 27.3 bps on other days. The difference
  of 72.7 bps has a Welch t of 1.23 (the bar is 2). The correlation of the volume surprise with HYPE's next day is
  +0.024, so a different threshold would not help either.
- **The halves**: +88.4 % to 2025-10-02, -25.8 % after. The bootstrap's 5th percentile is -8.9
  bps a day.
- **Few trips carry it**: 23 of 50 trips won; the best two (2025-04-06 and 2025-05-19, +3,473 and
  +2,820 bps) made more than the 4,875 bps of all 50 together. The last trip lost 2,500 bps.
- **HYPE's own rise**: always long HYPE made +59.4 % a year over the same days, with a drawdown of -65.8 %. A long that
  is in the market on 88 of 542 days of such a coin can be expected to gain without any signal.
- The views beside do not rescue it: z at 0.5 +14.1 %, at 1.5 -0.5 %, against BTC +25.8 %, each with a losing second
  half and a bootstrap 5th percentile below 0. One day later it does as well (+27.9 %), which does not
  fit a lead of one day.
- The 150 USD account would have ended at 209.73 USD, all in one volatile coin at 1x.

## Limits

- One coin, 542 days, 88 of them held: a true effect of this size can hardly be shown here. The result says there is no
  evidence, not that there is no effect.
- Volume stands in for the fees. Fee tiers, HIP-3 and spot fees, and the Assistance Fund's actual purchases are not in
  it, and the premise (most fees buy HYPE) was not checked. The fund's own fills would be a better input and a new
  registration.
- Volume has a weekly rhythm (quiet weekends) that a plain 30-day window does not take out.
- The signal uses the day's close and is filled at the same close, seconds apart in practice.

<!-- generated below by lab.experiments.hype_fees_r2; edit above this line only -->

Generated 2026-12-09T20:14:42+00:00. Lake `/free`; nothing after 2026-07-01 00:00 UTC read. HYPE's candles from 2024-12-05; judged days 2025-01-05 to 2026-06-30 (542); 157 to 174 perps in V; days without a funding row: 0. Costs a fill: 4.5 + 1 bps. Returns on C at 1x. Trial: hand:hype_fees_r2:long (counted); pool 7,755.

## The rule

|  | round trips | days held | a year | boot 5 % (bps a day) | halves | max DD | HLP | verdict |
|---|---|---|---|---|---|---|---|---|
| long HYPE after z at least 1 | 50 | 88 | +25.3 % | -8.9 | +88.4 % / -25.8 % | -28.1 % | +17.5 % | not worth it |

Sums on C over the days held: price +60.7 %, funding -6.5 %, costs -5.5 %. DSR all / hand: 0.000 / 0.000. A 150 USD account fully in the rule ends at 209.73 USD.

## The signal itself

| next day | after a signal (bps) | other days (bps) | difference | Welch t | days |
|---|---|---|---|---|---|
| HYPE minus BTC (judged) | +99.9 | +27.3 | +72.7 | 1.23 | 88 / 454 |
| HYPE | +69.0 | +25.1 | +43.9 | 0.64 | 88 / 454 |

Correlation of z with HYPE's return: same day -0.012, next day +0.024.

## Beside, not judged

|  | round trips | days held | a year | boot 5 % (bps a day) | halves | max DD |
|---|---|---|---|---|---|---|
| half spread 3 bps | 50 | 88 | +23.7 % | -9.3 | +86.0 % / -26.3 % | -28.6 % |
| z at least 0.5 | 86 | 181 | +14.1 % | -13.0 | +114.2 % / -43.2 % | -49.1 % |
| z at least 1.5 | 19 | 30 | -0.5 % | -9.9 | +37.8 % / -28.0 % | -28.0 % |
| a day later | 50 | 88 | +27.9 % | -5.6 | +57.1 % / -8.3 % | -34.8 % |
| against BTC (legs of C / 2) | 50 | 88 | +25.8 % | -1.1 | +45.2 % / -3.2 % | -10.4 % |
| always long HYPE | 1 | 542 | +59.4 % | -7.7 | +68.0 % / +18.9 % | -65.8 % |

## Round trips (bps of C)

| entry | exit | days | price | funding | net |
|---|---|---|---|---|---|
| 2025-01-07 | 2025-01-08 | 1 | -425.9 | -33.0 | -469.9 |
| 2025-01-09 | 2025-01-10 | 1 | +177.8 | -6.6 | +160.2 |
| 2025-01-13 | 2025-01-14 | 1 | +613.1 | -3.8 | +598.3 |
| 2025-01-18 | 2025-01-22 | 4 | +1110.5 | -111.0 | +988.5 |
| 2025-01-23 | 2025-01-24 | 1 | +516.4 | -7.1 | +498.3 |
| 2025-01-27 | 2025-01-28 | 1 | -474.7 | -5.4 | -491.1 |
| 2025-02-03 | 2025-02-04 | 1 | -17.5 | -2.6 | -31.1 |
| 2025-02-21 | 2025-02-22 | 1 | -126.5 | -3.3 | -140.9 |
| 2025-02-24 | 2025-02-26 | 2 | -157.7 | -22.1 | -190.8 |
| 2025-02-28 | 2025-03-01 | 1 | -170.5 | -4.2 | -185.7 |
| 2025-03-02 | 2025-03-05 | 3 | -1677.6 | -32.3 | -1720.9 |
| 2025-03-07 | 2025-03-08 | 1 | -4.0 | -4.0 | -19.0 |
| 2025-04-02 | 2025-04-03 | 1 | -55.2 | -8.2 | -74.4 |
| 2025-04-04 | 2025-04-05 | 1 | +134.6 | -4.1 | +119.5 |
| 2025-04-06 | 2025-04-10 | 4 | +3492.5 | -9.0 | +3472.5 |
| 2025-04-22 | 2025-04-24 | 2 | -216.3 | -4.2 | -231.5 |
| 2025-05-08 | 2025-05-10 | 2 | +1219.1 | -34.7 | +1173.4 |
| 2025-05-12 | 2025-05-14 | 2 | +147.9 | -15.5 | +121.4 |
| 2025-05-19 | 2025-05-24 | 5 | +2903.4 | -72.0 | +2820.4 |
| 2025-05-27 | 2025-05-28 | 1 | -412.0 | -11.5 | -434.5 |
| 2025-06-13 | 2025-06-14 | 1 | -515.4 | -4.2 | -530.6 |
| 2025-06-22 | 2025-06-24 | 2 | +508.3 | -1.1 | +496.2 |
| 2025-07-10 | 2025-07-12 | 2 | +739.3 | -27.0 | +701.3 |
| 2025-07-14 | 2025-07-19 | 5 | -674.2 | -57.7 | -742.9 |
| 2025-07-21 | 2025-07-23 | 2 | -104.5 | -9.8 | -125.3 |
| 2025-07-25 | 2025-07-26 | 1 | -186.1 | -12.2 | -209.3 |
| 2025-08-01 | 2025-08-02 | 1 | -191.5 | -1.6 | -204.1 |
| 2025-08-11 | 2025-08-15 | 4 | +1065.5 | -11.9 | +1042.6 |
| 2025-08-22 | 2025-08-23 | 1 | -94.9 | -3.3 | -109.2 |
| 2025-08-24 | 2025-08-26 | 2 | +681.2 | -10.1 | +660.0 |
| 2025-09-22 | 2025-09-23 | 1 | -546.9 | -10.9 | -568.8 |
| 2025-09-25 | 2025-09-26 | 1 | +1100.0 | -8.0 | +1081.0 |
| 2025-10-07 | 2025-10-08 | 1 | +338.2 | -5.8 | +321.4 |
| 2025-10-10 | 2025-10-11 | 1 | -144.8 | +5.2 | -150.6 |
| 2025-10-14 | 2025-10-15 | 1 | -508.0 | -0.5 | -519.5 |
| 2025-11-04 | 2025-11-05 | 1 | +603.2 | -2.9 | +589.3 |
| 2025-11-13 | 2025-11-15 | 2 | +16.6 | -10.1 | -4.5 |
| 2025-11-21 | 2025-11-22 | 1 | -1147.3 | -4.7 | -1162.9 |
| 2026-01-05 | 2026-01-07 | 2 | +170.5 | -7.0 | +152.5 |
| 2026-01-13 | 2026-01-15 | 2 | -401.2 | -5.3 | -417.5 |
| 2026-01-20 | 2026-01-22 | 2 | +220.8 | -6.7 | +203.1 |
| 2026-01-29 | 2026-02-01 | 3 | -62.7 | -8.6 | -82.4 |
| 2026-02-05 | 2026-02-07 | 2 | -513.7 | -5.4 | -530.1 |
| 2026-03-16 | 2026-03-17 | 1 | +88.7 | -3.0 | +74.7 |
| 2026-04-07 | 2026-04-08 | 1 | +39.6 | -0.0 | +28.6 |
| 2026-05-04 | 2026-05-05 | 1 | +453.2 | -2.6 | +439.6 |
| 2026-05-06 | 2026-05-07 | 1 | -140.5 | -3.5 | -155.0 |
| 2026-05-23 | 2026-05-24 | 1 | +688.4 | -0.5 | +676.9 |
| 2026-05-28 | 2026-05-29 | 1 | +469.4 | -1.6 | +456.8 |
| 2026-06-01 | 2026-06-06 | 5 | -2458.8 | -29.9 | -2499.7 |

## Verdict by the registered rules

- **long: not worth it**: fails 7-day block bootstrap 5th percentile above 0; both halves positive; HYPE minus BTC better after a signal, Welch's t above 2.
