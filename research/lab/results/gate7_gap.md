# Gate 7 gap of the perps books

Pre-registered in `results/gate7_gap_prereg.md` (committed first). Code: `lab.paper.gate7_gap` on
`lab.paper.review_perps`' replay; tests `tests/test_gate7_gap.py`. Run 2026-12-14 on the journals through 2026-12-14
and today's xs_daily panel (last day 2026-12-13, so the replay covers the rows to 2026-12-13). The tables below the
marker are generated. Measurement only: no book, rule, cost model, gate, live job or wallet changed; no trial.

## Reading

- **m4_perps: its lead is targets, plus a data hole; not timing.** Paper +28.2 % against today's replay +19.9 %
  over 48 rows, +6.5 points summed row by row. The paper's own weights (b2) carry +4.3 points (0.66 of the gap) and
  lift the daily correlation from 0.43 to 0.97: the paper holds other coins than the replay. Likely causes, not
  split here: it trades a signal one decision day older than the replay's fill (46 of its 50 dated signals of a run
  on day d carry as_of d-2, the replay's fill on d decides on d-1; the paper falls back a day when Binance's perps
  archive of yesterday is late), and it retrains on each day's panel. The three panel holes (10-28, 10-31, 11-30: the replay holds nothing the next day, the paper its
  book) add +2.6 points (0.40, under the rule's half). The fill time is -0.5 points: aligned, the replay makes
  +19.6 % and the paper's lead survives. The widest rows of 12-07 (-4.5), 12-05 (+3.3) and 11-28 (+3.0) are targets;
  PORTAL and WLFI's 11-28 crash (row 11-29, -2.3) is fill time, as `results/gate7_perps.md` guessed, but it is one
  row.
- **funding_carry: its shortfall is timing and funding.** Paper +18.4 % against +21.6 %, -2.8 points. Holding the
  replay's own weights from the paper's 05:45 run instead of 01:00 lifts the correlation from 0.54 to 0.83, over
  gate 7's 0.7 (-0.7 points); the paper books 1.6 points less funding than the replay over the rows (0.58 of the
  gap), the panel holes -1.2. Its gate 7 fail on the correlation is the fill time.
- **perps_neutral: its shortfall is timing and targets.** Paper +13.8 % against +17.2 %, -2.9 points: the fill time
  -1.6 points (0.54; correlation 0.65 to 0.79) and the paper's own weights -1.9 (0.66; to 0.98); funding -0.8, the
  holes +0.8.
- **What is left is small.** The marks (the paper's gross against its own weights on the stored bars) are under 0.2
  points for every book and the journal's own arithmetic under 0.01: the stored Binance spot bars reproduce the paper
  books' marks, every coin held had a bar (none priced on the panel), every run time came from the dated signal.
- **Costs.** Booked costs are under the replay's model for all three (+0.4, +0.4, +0.6 points for the paper); at C2's
  recorded books the swap turns to -0.2 (m4_perps), -0.1 and +0.2.
- **The m4_perps replay itself moved.** Today's replay differs from the stored one (12-07, panel to 12-06) by up to
  2.2 points a day (11-28: +3.0 % against +5.2 %; over the rows to 12-05 +10.9 % against +12.0 %); funding_carry's
  is the same to the digit. reg7n's 2026Q4 fold is refitted on each run's panel; on one panel the refit is the same to
  6e-17 (checked), so the panel's history under the fold changed between the two runs (549,476 training rows today;
  the 12-07 count was not kept). The weekly job will move m4_perps' replay a little each week.

## Notes on the registration

- The rule's "removes at least half of the cumulative difference" is applied as: what is left after the part,
  (1 - share) of the difference, is at most half of it in size (share 0.5 to 1.5); a part that overshoots by more
  removes nothing. With the near-level totals of funding_carry and perps_neutral a share above 1.5 would otherwise
  count as explaining; none of today's explaining parts is affected (0.54 to 0.66).
- The gate 7 figures of the question (0.36, 0.41, 0.59; +28.1 % against +12.0 %) are the stored replay's over the
  rows to 12-05. Over the rows to 12-13 on today's replay they are 0.34, 0.54 and 0.65.
- Minute bars exist for the 20 lab coins only; every other coin is priced at the nearest hour's close, so a paper run
  at 05:15 is priced at 05:00, 05:45 at 06:00 and 06:15 at 06:00.
- (d) after (b) holds the funding of the paper's own weights against the replay's on its weights; how much of the
  1.6 points of funding_carry is coin choice and how much the funding rows themselves is not split here.

## What the owner can do

Nothing is needed for the books to keep running. Gate 7's replay is now refreshed weekly (job `gate7-replay`,
Sunday 22:30 UTC, heavy lock); `python -m lab.paper.gate7_gap` (heavy, about a minute) repeats this decomposition on
it by hand.

<!-- generated below by lab.paper.gate7_gap; edit above this line only -->

Generated 2026-12-14T06:27:31+00:00. Replay generated 2026-12-14T06:26:55+00:00, panel's last day 2026-12-13, decision days without perp rows: 2026-10-28, 2026-10-31, 2026-11-30.

## Checks

| check | largest difference | days |
|---|---|---|
| frozen panel: m4_perps | 0.0 | 910 |
| frozen panel: m4_hl_small | 0.0 | 910 |
| frozen panel: funding_carry | 4.998918553406062e-11 | 910 |
| kept weights: m4_perps | 0.0e+00 | |
| kept weights: carry | 0.0e+00 | |
| kept weights: perps_neutral M4 | 0.0e+00 | |
| kept weights: perps_neutral LowVol | 0.0e+00 | |
| kept weights: perps_neutral book | 0.0e+00 | |
| stored replay: m4_perps | 2.2e-02 | 46 |
| stored replay: funding_carry | 0.0e+00 | 46 |
| stored replay: perps_neutral | 6.6e-03 | 46 |

## m4_perps

**m4_perps**: paper +28.2 % against the replay's +19.9 % over 48 rows (2026-10-22 to 2026-12-13), +6.5 points summed row by row. Its lead is targets (targets, +0.66 of the difference, correlation +0.43 to +0.97); the rest, +2.2 points (0.34), no part explains: unexplained (its largest part panel hole, +2.6 points). With the fill time aligned the replay makes +19.6 %: the paper's lead survives (a).

| part | points | share of the difference | share of the tracking variance | correlation after |
|---|---|---|---|---|
| replay | +19.95 % compounded | | | +0.34 |
| (a) fill time | -0.468 | -0.07 | +0.34 | +0.38 |
| (b1) panel hole | +2.622 | +0.40 | +0.04 | +0.43 |
| (b2) targets | +4.308 | +0.66 | +0.59 | +0.97 |
| (c) marks | +0.042 | +0.01 | +0.03 | +1.00 |
| (d) funding | -0.368 | -0.06 | +0.00 | +1.00 |
| (e) costs | +0.417 | +0.06 | +0.00 | +1.00 |
| (u) unexplained | -0.004 | -0.00 | -0.00 | 1.00 (paper) |
| paper minus replay | +6.549 | 1.00 | 1.00 | |

Costs at C2's recorded books instead of booked: (e) -0.201 points against +0.417 booked. Weight priced on the panel for want of a bar: replay 0.0 %, paper 0.0 %. Run times: 48 from the signal. Rows touching a panel hole: 2026-10-30, 2026-11-02, 2026-12-02.

| row | days | paper | replay | difference | (a) | (b1) | (b2) | (c) | (d) | (e) | (u) | reason | missing coins |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-07 | 2026-12-06 to 2026-12-06 | +0.52 | +5.02 | -4.50 | -1.81 | +0.00 | -2.60 | +0.00 | -0.11 | +0.02 | -0.00 | targets | none |
| 2026-12-05 | 2026-12-04 to 2026-12-04 | +3.89 | +0.54 | +3.34 | -0.96 | +0.00 | +4.66 | -0.28 | -0.06 | -0.01 | -0.00 | targets | none |
| 2026-11-28 | 2026-11-27 to 2026-11-27 | +2.60 | -0.36 | +2.96 | -0.40 | +0.00 | +3.12 | +0.24 | +0.01 | +0.00 | -0.00 | targets | none |
| 2026-12-04 | 2026-12-03 to 2026-12-03 | +1.62 | -0.74 | +2.35 | +0.39 | +0.00 | +2.12 | -0.15 | +0.01 | -0.02 | -0.00 | targets | none |
| 2026-12-01 | 2026-11-30 to 2026-11-30 | -1.92 | +0.44 | -2.35 | -0.66 | +0.00 | -1.70 | +0.01 | +0.00 | -0.00 | +0.00 | targets | none |
| 2026-11-29 | 2026-11-28 to 2026-11-28 | +0.78 | +3.04 | -2.26 | -2.24 | +0.00 | +0.11 | -0.15 | -0.00 | +0.02 | +0.00 | fill time | none |
| 2026-12-09 | 2026-12-08 to 2026-12-08 | +1.87 | -0.27 | +2.14 | +1.34 | +0.00 | +0.70 | +0.16 | -0.05 | -0.02 | -0.00 | fill time | none |
| 2026-10-31 | 2026-10-30 to 2026-10-30 | -0.46 | -2.57 | +2.11 | +2.04 | +0.00 | -0.36 | +0.37 | -0.00 | +0.06 | +0.00 | fill time | none |
| 2026-10-30 | 2026-10-29 to 2026-10-29 | +1.87 | -0.06 | +1.92 | +0.00 | +1.70 | +0.00 | +0.16 | +0.01 | +0.06 | +0.00 | panel hole | ADA +0.042, BAT -0.037, BNB +0.048, BTC +0.046, DASH -0.050, ENA -0.052, ETH +0.044, ETHFI -0.044, MUBARAK -0.044, PAXG +0.047, PUMP -0.042, QNT -0.047, SOL +0.044, STRK -0.036, TIA -0.041, TRX +0.048, WLD -0.035, XAUT +0.047, XLM +0.044, XRP +0.045 |
| 2026-11-20 | 2026-11-19 to 2026-11-19 | +2.15 | +0.31 | +1.84 | +0.65 | +0.00 | +1.26 | -0.11 | +0.03 | +0.00 | -0.00 | targets | none |

## funding_carry

**funding_carry**: paper +18.4 % against the replay's +21.6 % over 48 rows (2026-10-22 to 2026-12-13), -2.8 points summed row by row. Its shortfall is timing (fill time, +0.24 of the difference, correlation +0.54 to +0.83) and funding (funding, +0.58 of the difference, correlation +1.00 to +1.00); the rest, -0.5 points (0.18), no part explains: unexplained (its largest part panel hole, -1.2 points). With the fill time aligned the replay makes +20.7 %: no lead to survive, the paper stays below it.

| part | points | share of the difference | share of the tracking variance | correlation after |
|---|---|---|---|---|
| replay | +21.56 % compounded | | | +0.54 |
| (a) fill time | -0.671 | +0.24 | +0.55 | +0.83 |
| (b1) panel hole | -1.213 | +0.44 | +0.01 | +0.83 |
| (b2) targets | +0.201 | -0.07 | +0.41 | +0.99 |
| (c) marks | +0.144 | -0.05 | +0.02 | +1.00 |
| (d) funding | -1.594 | +0.58 | -0.00 | +1.00 |
| (e) costs | +0.385 | -0.14 | +0.01 | +1.00 |
| (u) unexplained | -0.004 | +0.00 | -0.00 | 1.00 (paper) |
| paper minus replay | -2.751 | 1.00 | 1.00 | |

Costs at C2's recorded books instead of booked: (e) -0.115 points against +0.385 booked. Weight priced on the panel for want of a bar: replay 0.0 %, paper 0.0 %. Run times: 48 from the signal. Rows touching a panel hole: 2026-10-30, 2026-11-02, 2026-12-02.

| row | days | paper | replay | difference | (a) | (b1) | (b2) | (c) | (d) | (e) | (u) | reason | missing coins |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-11-29 | 2026-11-28 to 2026-11-28 | +0.18 | +4.45 | -4.27 | -3.03 | +0.00 | -1.06 | -0.08 | -0.11 | +0.01 | -0.00 | fill time | none |
| 2026-12-11 | 2026-12-10 to 2026-12-10 | +3.58 | +0.78 | +2.81 | +1.81 | +0.00 | +0.60 | +0.39 | -0.01 | +0.01 | -0.00 | fill time | none |
| 2026-11-10 | 2026-11-04 to 2026-11-09 | +2.40 | -0.23 | +2.63 | +0.25 | +0.00 | +2.20 | +0.03 | +0.02 | +0.13 | -0.00 | targets | ALICE -0.015, C98 -0.017, CTSI -0.016, LPT +0.049, MANA +0.015, OPN -0.014 |
| 2026-12-09 | 2026-12-08 to 2026-12-08 | +2.91 | +5.18 | -2.27 | -0.23 | +0.00 | -2.22 | +0.23 | -0.04 | -0.01 | -0.00 | targets | RSR -0.033 |
| 2026-12-12 | 2026-12-11 to 2026-12-11 | -1.75 | -0.05 | -1.71 | -1.15 | +0.00 | -0.18 | -0.37 | -0.01 | +0.00 | +0.00 | fill time | none |
| 2026-12-06 | 2026-12-05 to 2026-12-05 | +1.41 | -0.23 | +1.65 | +0.96 | +0.00 | +0.78 | -0.04 | -0.05 | -0.00 | -0.00 | fill time | none |
| 2026-11-24 | 2026-11-23 to 2026-11-23 | +0.62 | -0.92 | +1.55 | +1.43 | +0.00 | +0.24 | +0.06 | -0.18 | -0.00 | -0.00 | fill time | none |
| 2026-12-10 | 2026-12-09 to 2026-12-09 | -0.84 | +0.61 | -1.44 | -0.91 | +0.00 | -0.54 | +0.03 | -0.03 | +0.00 | +0.00 | fill time | RSR -0.016 |
| 2026-12-03 | 2026-12-02 to 2026-12-02 | +0.64 | -0.72 | +1.36 | +1.17 | +0.00 | +0.44 | -0.14 | -0.11 | +0.00 | -0.00 | fill time | none |
| 2026-11-30 | 2026-11-29 to 2026-11-29 | +0.34 | -0.95 | +1.29 | +0.20 | +0.00 | +1.43 | -0.12 | -0.24 | +0.01 | -0.00 | targets | none |

## perps_neutral

**perps_neutral**: paper +13.8 % against the replay's +17.2 % over 49 rows (2026-10-22 to 2026-12-13), -2.9 points summed row by row. Its shortfall is timing (fill time, +0.54 of the difference, correlation +0.65 to +0.79) and targets (targets, +0.66 of the difference, correlation +0.80 to +0.98); the rest, +0.6 points (-0.20), no part explains: unexplained (its largest part funding, -0.8 points). With the fill time aligned the replay makes +15.4 %: no lead to survive, the paper stays below it.

| part | points | share of the difference | share of the tracking variance | correlation after |
|---|---|---|---|---|
| replay | +17.19 % compounded | | | +0.65 |
| (a) fill time | -1.574 | +0.54 | +0.34 | +0.79 |
| (b1) panel hole | +0.769 | -0.27 | +0.03 | +0.80 |
| (b2) targets | -1.918 | +0.66 | +0.52 | +0.98 |
| (c) marks | +0.049 | -0.02 | +0.08 | +1.00 |
| (d) funding | -0.795 | +0.27 | +0.01 | +1.00 |
| (e) costs | +0.569 | -0.20 | +0.01 | +1.00 |
| (u) unexplained | -0.001 | +0.00 | -0.00 | 1.00 (paper) |
| paper minus replay | -2.899 | 1.00 | 1.00 | |

Costs at C2's recorded books instead of booked: (e) +0.202 points against +0.569 booked. Weight priced on the panel for want of a bar: replay 0.0 %, paper 0.0 %. Run times: 49 from the signal. Rows touching a panel hole: 2026-10-30, 2026-11-02, 2026-12-02.

| row | days | paper | replay | difference | (a) | (b1) | (b2) | (c) | (d) | (e) | (u) | reason | missing coins |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-04 | 2026-12-03 to 2026-12-03 | -0.21 | +1.85 | -2.06 | +0.06 | +0.00 | -1.87 | -0.29 | +0.04 | -0.00 | +0.00 | targets | SAND +0.012 |
| 2026-12-09 | 2026-12-08 to 2026-12-08 | -2.68 | -0.81 | -1.87 | -0.37 | +0.00 | -1.12 | -0.35 | -0.03 | -0.01 | +0.00 | targets | RSR -0.012 |
| 2026-11-29 | 2026-11-28 to 2026-11-28 | +0.70 | +2.38 | -1.68 | -1.41 | +0.00 | -0.40 | +0.25 | -0.12 | +0.01 | -0.00 | fill time | none |
| 2026-12-07 | 2026-12-06 to 2026-12-06 | +0.84 | +2.27 | -1.43 | -0.70 | +0.00 | -0.43 | -0.18 | -0.11 | -0.00 | -0.00 | fill time | none |
| 2026-10-23 | 2026-10-22 to 2026-10-22 | +0.33 | +1.45 | -1.12 | -0.91 | +0.00 | -0.17 | -0.06 | +0.00 | +0.01 | -0.00 | fill time | none |
| 2026-12-06 | 2026-12-05 to 2026-12-05 | +0.24 | -0.85 | +1.09 | +0.62 | +0.00 | +0.20 | +0.33 | -0.06 | +0.00 | -0.00 | fill time | none |
| 2026-10-22 | 2026-10-21 to 2026-10-21 | +0.73 | -0.33 | +1.06 | +1.02 | +0.00 | -0.17 | +0.04 | +0.00 | +0.17 | -0.00 | fill time | none |
| 2026-12-01 | 2026-11-30 to 2026-11-30 | -1.69 | -0.63 | -1.06 | -0.44 | +0.00 | -0.35 | -0.21 | -0.06 | +0.00 | +0.00 | fill time | none |
| 2026-12-05 | 2026-12-04 to 2026-12-04 | +3.98 | +2.95 | +1.04 | -0.63 | +0.00 | +1.81 | -0.09 | -0.05 | +0.00 | -0.00 | targets | SAND +0.006 |
| 2026-11-04 | 2026-11-03 to 2026-11-03 | -0.91 | +0.01 | -0.92 | -0.27 | +0.00 | -0.61 | -0.04 | +0.00 | +0.00 | +0.00 | targets | ALICE -0.006, C98 -0.006, MANA +0.006 |
