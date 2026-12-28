# Gate 7: the correlation two faultless replays reach

Pre-registered in `results/gate7_refit_ceiling_prereg.md` (cf34029a, committed first). Code:
`lab.paper.gate7_refit_ceiling` (committed before its run), second program `lab.paper.gate7_refit_ceiling_check`, tests
`tests/test_gate7_refit_ceiling.py`. Run 2026-12-28 on one frozen copy of the panel and the journals. The tables below the
marker are generated. **0 trials.** Gate 7, the ladder, the books, models and jobs are unchanged.

## Reading

**0.70 is reachable for all three M4 books: by the registered rule a fail is the book's, not the model's.** Two refits
that differ in 567 of 566,796 rows share 16 of 20 names, as `m4_bagged` found, and still move together:

| book | the gate today (fill at 01:00) | at the book's hour, copy 0 | two faultless replays, 5 % / median |
|---|---|---|---|
| m4_perps | 0.40, fail | 0.59 | 0.77 / 0.85 |
| m4_hl_small | 0.73, pass | 0.83 | 0.77 / 0.91 |
| perps_neutral | 0.63, fail | 0.76 | 0.95 / 0.97 |

- **The refit takes 0.03 to 0.15 off a perfect correlation in the median; m4_perps misses 0.41 at its own hour.** It
  hardly touches perps_neutral, where the M4 leg is 30 % of the book.
- **m4_perps: the older signal matters as much as the refit.** The books decide one day later than the replay. With both
  sources two faultless replays have 0.61 at the 5th percentile and 0.73 in the middle. Read with the registered
  sentences that would be "weak evidence". It does not replace the verdict, but it is what the book really does.
  The paper book (0.63 against the median copy) lies above only 9 % of these 90 pairs: low, not impossible.
- **m4_perps' own number depends on the draw.** Against the ten copies the same paper record gives 0.55 to 0.73, once in
  ten over 0.70.
- **perps_neutral: the day of delay, not the model.** One day older costs its replay more (0.83) than any refit. Against
  the replay one day older the paper has 0.88 instead of 0.76. Most of it is the low vol leg, which changes its coins
  once a week: a day late, it holds the old set on that day. Three of the five widest rows are such days (12-04, 12-11,
  12-18); without the five the correlation is 0.97.
- **funding_carry** (no model, no verdict): one day older leaves 0.96. The paper's 0.78 at its own hour is not explained by
  the delay alone: against the older replay it has 0.84.
- **Total returns say little over two months.** The copies of m4_perps made +11.6 % to +22.4 %, those of m4_hl_small
  -7.6 % to -0.4 %, while its copy 0, the same rule with every row, made +3.8 %, more than all ten.

## The archived fits

Too early. The archive covers 4 rows of m4_perps and perps_neutral and 8 of m4_hl_small (m4_perps' fit of 12-22 traded
from 12-23, m4_hl_small's of 12-18 from 12-19). The fit alone closes -7 %, +9 % and +2 % of the summed distance. Together
with the day of delay it closes 63 % for m4_perps and 25 % for m4_hl_small, nothing for perps_neutral; for m4_perps the
delay alone does most of that (1.97 to 0.97 points). Four rows prove nothing.

## A lower line

**None is proposed.** The candidate, a book's own 5th percentile with both sources, against signals three days old:

- **m4_perps, 0.61**: catches the fault by the registered rule (median 0.52), but only against 6 of the 10 copies. The
  gate sees one replay, so it would miss the fault four times in ten. 0.70 misses it once in ten.
- **m4_hl_small, 0.69**: does not catch it, and **neither does 0.70**: the faulty replay correlates 0.82 with the
  copies. Its pass of 0.73 therefore does not show that its signals are fresh.
- **perps_neutral**: its line would be higher (0.76), so there is nothing to lower. 0.70 catches the fault every time.
- **With the same fit** the fault correlates 0.75 (m4_perps), 0.78 (m4_hl_small), 0.78 (funding_carry) and 0.56
  (perps_neutral). So even against a replay with the book's own fit, 0.70 misses it in three of four books.

## Proposal for the owner

Keep 0.70 and do not lower it for any book. Treat m4_perps' fail as real but weak: the refit does not excuse it, the day
of delay excuses part of it. From late January, with 30 rows since 2026-12-24, compare each M4 book with a replay that
uses its own archived fit and its own decision day. That comparison removes both sources, so its line can be set higher than
0.70, under its own registration and before its numbers are seen. Until then check the signals' age directly, as
`um_daily_rest` lists it, because 0.70 does not reliably see signals three days old.

## Checks and notes

- Copy 0, fitted by this study's code with nothing missing and run last in a batch that shares its inputs, equals the
  unchanged replay to the digit. The frozen check of the replay is within 5e-11.
- **Second program** (m4_perps, own account, prices and correlations, only the copies' scores taken over): 0.767 / 0.854 /
  0.906 against 0.766 / 0.854 / 0.906; the largest difference of one pair is 0.002. It charges 6 bps flat on every trade.
- One fit takes 10 to 12 s with its features, so 10 copies. All of it about 15 minutes under the heavy lock in seven
  turns, 2.9 GB at the peak.
- **An error of the first run, found and corrected (d392c3eb).** The low vol target computed on 2026-10-28, a day without
  perp rows, is empty. The replay skips it; the older replays carried it to the 29th and sold the leg for a week, where the
  paper book kept it. Corrected and run again: perps_neutral one day older 0.81 to 0.83, both sources 0.74 / 0.79 to
  0.76 / 0.80 (5 % / median). Every other number stayed the same to the digit; the verdict never read these replays.
- **Difference from the registration**: it names the panel build of 06:00 UTC. The file was written again at 06:15, and that
  one was frozen, before any number. Its last decision day is 2026-12-25.
- Added after the result and marked so in the code: how many single copies catch the fault, and how many of the 90 pairs lie
  under the paper's correlation. Neither changes a verdict. The correlations of the paper with the older replay are
  measure 5 on measure 2's replays.
- The limits of the registration hold: 45 pairs come from ten copies and two months. A real book also refits every 7 days,
  so its ceiling is rather lower than the table's.

<!-- generated below by lab.paper.gate7_refit_ceiling; edit above this line only -->

Generated 2026-12-28T06:35:39+00:00. Panel to 2026-12-27, last decision day 2026-12-25; decision days without perp rows: 2026-10-28, 2026-10-31. 10 copies, seed 20261228, 567 of 566,796 labelled rows missing in each. Slowest fit with its features 12 s. Copy 0 equals the unchanged replay to the digit.

## 1. Refit alone, at the book's hour

| book | rows | pairs | 5 % / median / 95 % | lowest | reading | shared names, median (mean) of held |
|---|---|---|---|---|---|---|
| m4_perps | 62 (2026-10-21 to 2026-12-27) | 45 | 0.77 / 0.85 / 0.91 | 0.76 | 0.70 is reachable, a fail is the book's | 16 (16.3) of 20 |
| m4_hl_small | 55 (2026-10-30 to 2026-12-27) | 45 | 0.77 / 0.91 / 0.97 | 0.74 | 0.70 is reachable, a fail is the book's | 16 (16.3) of 20 |
| perps_neutral | 63 (2026-10-21 to 2026-12-27) | 45 | 0.95 / 0.97 / 0.98 | 0.94 | 0.70 is reachable, a fail is the book's | 16 (16.3) of 20 |

| book | total return of the copies: lowest / median / highest | paper, same rows | paper against each copy: lowest / median / highest |
|---|---|---|---|
| m4_perps | +11.6 % / +16.0 % / +22.4 % | +24.9 % | 0.55 / 0.63 / 0.73 |
| m4_hl_small | -7.6 % / -3.5 % / -0.4 % | +4.0 % | 0.77 / 0.86 / 0.89 |
| perps_neutral | +13.0 % / +14.2 % / +15.9 % | +12.9 % | 0.74 / 0.77 / 0.80 |

## 2. One day older

| book | rows | copy 0 against itself one day older | the ten copies, each against itself one day older | refit and one day older, 90 pairs: 5 % / median / 95 % |
|---|---|---|---|---|
| m4_perps | 62 | 0.91 | 0.72 / 0.83 / 0.89 | 0.61 / 0.73 / 0.90 |
| m4_hl_small | 55 | 0.94 | 0.86 / 0.91 / 0.92 | 0.69 / 0.84 / 0.91 |
| perps_neutral | 63 | 0.83 | 0.78 / 0.82 / 0.85 | 0.76 / 0.80 / 0.84 |
| funding_carry | 62 | 0.96 | no model | no model |

## 3. The archived fits

| book | rows | paper less replay, sum of sizes: own fit | archived fit | closes | archived fit, one day older | closes | own fit, one day older | signed: own, archived, archived and older |
|---|---|---|---|---|---|---|---|---|
| m4_perps | 4 (2026-12-24 to 2026-12-27) | 1.97 | 2.11 | -7% | 0.73 | +63% | 0.97 | -1.84, -0.93, -0.18 |
| m4_hl_small | 8 (2026-12-20 to 2026-12-27) | 7.23 | 6.57 | +9% | 5.42 | +25% | 5.99 | +1.39, +1.76, +2.02 |
| perps_neutral | 4 (2026-12-24 to 2026-12-27) | 0.72 | 0.71 | +2% | 0.73 | -1% | 0.79 | -0.72, -0.50, +0.36 |

Points of equity. Too few rows for a correlation (11 needed).

## 4. The planted fault, signals 3 days old

| book | against the ten copies: 5 % / median / 95 % | against copy 0, same fit | candidate line | caught by it (copies that do) | caught at 0.70 (copies that do) |
|---|---|---|---|---|---|
| m4_perps | 0.43 / 0.52 / 0.69 | 0.75 | 0.61 | yes (6 of 10) | yes (9 of 10) |
| m4_hl_small | 0.72 / 0.82 / 0.86 | 0.78 | 0.69 | no (1 of 10) | no (1 of 10) |
| perps_neutral | 0.43 / 0.49 / 0.58 | 0.56 | 0.76 | yes (10 of 10) | yes (10 of 10) |
| funding_carry | no model | 0.78 | none | | no |

Rows left out for all replays: none.
