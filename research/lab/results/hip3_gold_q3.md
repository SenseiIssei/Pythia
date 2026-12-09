# Q3: gold against gold on Hyperliquid, PAXG's perp against xyz:GOLD

Pre-registered in `results/hip3_gold_q3_prereg.md` (committed first). Code: `lab.experiments.hip3_gold_q3`, data
`lab.collect.hl_perps_1d` (PAXG) and `lab.collect.hip3_1d` (xyz:GOLD), tests `tests/test_hip3_gold_q3.py`. The tables
below the marker are generated.

Run 2026-12-09 on the server in a scratch folder (`/root/q3-run`, mounted as `/free`): `lab.collect.hl_perps_1d
--coins PAXG` (622 daily candles), `lab.collect.hip3_1d --coins GOLD --until 2026-07-01` (352 daily candles, 4,569
funding settlements) and a copy of PAXG's funding file from the lab's lake. Nothing was written to the lake. The two
trials went into the run's copy of R5's registry (5,496 lines before, 5,498 after); the server's registry gets them
from `lab.ops.trial_audit --register`. The study ran in 151 MB. One round trip checked by hand against the stored
closes and settlements (zspread 2026-02-28 to 03-04: price +34.3 bps, funding -14.0 bps on C, as in the table). The
two prices sit about 0.9 % apart (PAXG over xyz:GOLD 1.0092 on 2026-02-28). No account, key, order or book.

## Reading

**Not worth it, both rules. The two gold perps move together too closely for 37 bps a round trip: the gap does come
back, but by less than the costs. Nothing is proposed.**

- zspread: 8 round trips in 161 days (the bar is 10), -1.6 % a year against HLP's +16.1 %. The price part was
  positive in 7 of 8 trips, +1.19 % of C in all, about +30 bps of a leg a trip, but the costs were -1.48 % and the
  funding -0.43 %. Even at growth-mode fees on xyz:GOLD it stays below zero (-0.2 % a year).
- carry: 6 round trips, 72 days held, -1.8 % a year against HLP's +14.6 %. The funding gap paid +0.68 % of C, the
  price lost -0.49 % and the costs took -1.11 %. 90 % of the net (here a loss) came from pairs entered on a Saturday,
  Sunday or Monday: the funding gap opens around the weekend, when xyz:GOLD's underlying market is closed.
- The largest drawdown is about 1 % for either rule: a quiet pair, but one that does not earn.

## Limits

- History is short: xyz:GOLD starts 2025-12-22 and the lockbox begins 2026-07-01, so 191 common days.
- Daily closes at 00:00 UTC only; a gap that opens and closes inside a day, or over the weekend hours, is not seen.
  An intraday version would be a new rule; hourly candles reach back to 2026-05-15 only.
- Costs assume taker fills on both legs. Resting orders on one leg would cut them, but would need fill data and a new
  registration.

<!-- generated below by lab.experiments.hip3_gold_q3; edit above this line only -->

Generated 2026-12-09T09:34:17+00:00. Lake `/free`; nothing after 2026-07-01 00:00 UTC read. 191 days with both candles from 2025-12-22; funding hours PAXG 10,809, xyz:GOLD 4,569. Costs a fill: PAXG 4.5 + 2 bps, xyz:GOLD 9 + 3 bps (37 bps of a leg a round trip). Returns on C, both legs at 1x. Trials: hand:hip3_gold_q3:zspread, hand:hip3_gold_q3:carry (counted); pool 7,743.

## Rules

| rule | days | round trips | days held | a year | HLP | boot 5 % (a day) | halves | max DD | verdict |
|---|---|---|---|---|---|---|---|---|---|
| zspread | 2026-01-21 to 2026-06-30 | 8 | 30 | -1.6 % | +16.1 % | -1 | -0.2 % / -0.5 % | -0.8 % | not worth it |
| carry | 2025-12-29 to 2026-06-30 | 6 | 72 | -1.8 % | +14.6 % | -1 | -0.9 % / -0.0 % | -1.1 % | not worth it |

The sum over round trips on C (price, funding, costs), the trips won, the share of the net from pairs entered on a Saturday, Sunday or Monday, the costs beside (a year) and the DSR:

| rule | price | funding | costs | won | weekend entries | gold growth mode | spreads doubled | DSR all / hand |
|---|---|---|---|---|---|---|---|---|
| zspread | +1.19 % | -0.43 % | -1.48 % | 25 % | 28 % | -0.2 % | -2.5 % | 0.000 / 0.000 |
| carry | -0.49 % | +0.68 % | -1.11 % | 33 % | 90 % | -0.8 % | -2.4 % | 0.000 / 0.000 |

zspread's round trips (on C):

| entry | exit | days | side | why | price | funding | costs | net bps |
|---|---|---|---|---|---|---|---|---|
| 2026-01-29 | 2026-01-30 | 1 | short PAXG | signal | +20 | -6 | -18 | -5 |
| 2026-02-06 | 2026-02-08 | 2 | long PAXG | signal | +24 | -1 | -18 | +5 |
| 2026-02-28 | 2026-03-04 | 4 | short PAXG | signal | +34 | -14 | -18 | +2 |
| 2026-04-02 | 2026-04-12 | 10 | long PAXG | time | -2 | -17 | -18 | -38 |
| 2026-05-04 | 2026-05-05 | 1 | short PAXG | signal | +7 | +1 | -18 | -11 |
| 2026-05-14 | 2026-05-23 | 9 | short PAXG | signal | +12 | -4 | -18 | -10 |
| 2026-06-06 | 2026-06-08 | 2 | long PAXG | signal | +8 | -1 | -18 | -11 |
| 2026-06-10 | 2026-06-11 | 1 | short PAXG | signal | +15 | -1 | -18 | -4 |

carry's round trips (on C):

| entry | exit | days | side | why | price | funding | costs | net bps |
|---|---|---|---|---|---|---|---|---|
| 2025-12-29 | 2026-01-05 | 7 | long PAXG | signal | -15 | -1 | -18 | -35 |
| 2026-01-09 | 2026-01-19 | 10 | long PAXG | signal | +21 | +8 | -18 | +10 |
| 2026-01-24 | 2026-02-09 | 16 | long PAXG | signal | -10 | +26 | -18 | -3 |
| 2026-02-28 | 2026-03-08 | 8 | long PAXG | signal | -37 | +11 | -18 | -45 |
| 2026-03-24 | 2026-03-31 | 7 | long PAXG | signal | -7 | -4 | -18 | -29 |
| 2026-04-02 | 2026-04-26 | 24 | short PAXG | signal | -1 | +29 | -18 | +10 |

## Reading

- **zspread: not worth it**: fails at least 10 round trips; above 8 % a year and above HLP over the same days; 7-day block bootstrap 5th percentile above 0; both halves positive.
- **carry: not worth it**: fails above 8 % a year and above HLP over the same days; 7-day block bootstrap 5th percentile above 0; both halves positive.
