# Gate 7 for the perps paper books

Pre-registered in `results/gate7_perps_prereg.md` (committed first). Code: `lab.paper.review_perps`, called by
`lab.paper.review`; tests `tests/test_review_perps.py`. Run 2026-12-07 on the journals through 2026-12-07 and today's
xs_daily panel (last day 2026-12-06, so the replay covers the return days to 2026-12-05). The tables below the marker
are generated. Measurement only: no book, cost model, sizing, band, gate, live job or wallet changed; no trial.

## Verdict

| book | gate 7 | days | rebalances | correlation (rows) | costs booked / C2 | paper / replay, same rows |
|---|---|---|---|---|---|---|
| m4_perps | **not yet** (27 of 30 rebalances) | 43 | 27 | 0.36 (41), low | 0.74x / 1.82x | +23.4 % / +12.0 % |
| perps_neutral | **fail**: correlation 0.59 | 44 | 43 | 0.59 (42), low | 0.66x / 1.16x | +16.1 % / +15.2 % |
| funding_carry | **fail**: correlation 0.41 | 43 | 42 | 0.41 (41), low | 0.69x / 1.16x | +12.6 % / +12.7 % |
| m4_hl_small | **not yet** (21 of 30 rebalances) | 36 | 21 | 0.75 (34), fine | 1.45x / 0.70x | +5.2 % / +4.3 % |

- **funding_carry and perps_neutral fail on the returns, not on the costs.** Over the same rows the paper and its
  replay end almost level (carry +12.6 % against +12.7 %, neutral +16.1 % against +15.2 %), but day by day they move
  together only at 0.41 and 0.59, under review.py's 0.7. Costs are fine both ways (0.69x and 0.66x booked, 1.16x at
  C2's Kraken books). The forward report's "Ready for the gate 7 review" is answered: reviewed, failed.
- **m4_perps is not yet judged** (27 of 30 rebalances, about a week more), but the replay already disagrees: 0.36 day
  by day and half the return (+12.0 % against +23.4 %). At C2's cost its fills would be 1.82x the model, over 1.5:
  when it reaches 30 rebalances, gate 7 at C2 cost fails on costs as well, booked it passes (0.74x).
- **m4_hl_small is not yet judged** (21 of 30 rebalances); so far it is the one that tracks its replay (0.75) at
  1.45x the model booked, just inside 1.5, and 0.70x at C2's median.

## Why the days differ

- **Fill time against intraday crashes (the widest rows of m4_perps and funding_carry).** On 2026-11-28 PORTAL, after
  tripling on 11-27, fell from 0.0386 to 0.0163 between 01:00 and 04:00 UTC (Binance spot hourly bars) and WLFI lost
  54 % from 01:00 to 01:00. The replay fills at 01:00 and had both short (m4_perps' replay: PORTAL -5 %, WLFI -3.6 %, +5.0
  points; carry's new tranche shorted both, the highest funding): +5.2 % and +4.5 % on that day. The paper books run
  later (m4_perps at 05:00 then) and did not hold PORTAL (m4_perps) or added it only on 11-29 (funding_carry): +0.8 %
  and +0.2 %. On 12-05 STRK doubled during the day against a 5 % short in both (replay -5.1 %, paper -1.9 %).
  A handful of thin coins with 50 % to 200 % days decides the daily correlation of all three Kraken books.
- **Targets.** The replay scores with reg7n's 2026Q4 fold (trained once on rows before 2026-09-23, as the band's
  walk-forward does); the paper retrains from each day's panel. The two pick different thin coins on the days above;
  how much of m4_perps' 11-point gap that is, is not measured here.
- **perps_neutral**: the widest rows split by leg are Carry (11-28, -1.6 points at its start weight), LowVol (12-03,
  -2.1) and M4 (12-04 +1.3, 12-05 +0.9).
- **Missed runs**: rows of 2026-11-10 carry 2026-11-04 to 11-09 (funding_carry, +2.4 % against -0.2 %) and 11-07 to
  11-09 (m4_hl_small) in one step; counted as one row each, never as zero days.
- **Data holes**: the panel has no perp row on the decision days 2026-10-28, 10-31 and also **11-30** (new since
  `results/perps_forward_beta.md`); the replay held nothing on the return days after them (as the band's rule does).
  None of them is among the widest rows.
- **Funding and booked costs** explain none of the widest rows by the registered third-of-the-difference rule.

## At C2's cost and the weekly capital line

The paper returns restated at C2's recorded books (a second line per book in `reports/paper_review/latest.md`):
m4_perps +23.97 % to +23.23 %, perps_neutral +16.98 % to +16.55 %, funding_carry +14.04 % to +13.47 %, m4_hl_small
+5.89 % to +6.31 % (+5.60 % at the paper orders' dear 11.6 bps). W2's arithmetic on the journals' dates (not the
page's own points, which come from the dated forward reports): m4_perps' monthly lower end +4.79 % to +4.44 %
(3,758 to 4,054 EUR for 180 EUR a month), perps_neutral +2.79 % to +2.57 % (6,453 to 7,008 EUR), funding_carry +1.52 %
to +1.21 % (11,860 to 14,866 EUR), m4_hl_small "keins" either way (-9.7 % and -9.4 %). So C2's cost would raise the
capital each Kraken book asks for by 8 % to 25 %; it changes no book from a figure to "keins" or back. The capital rule
and the weekly page are unchanged; using C2's cost in W2 would need the owner's word.

## Checks and deviations

- The replay's calls on M4L's frozen panel equal the stored series: m4_perps and m4_hl_small 0 (910 days), FCS2's
  band 5.0e-11. The second run of the replay gave the same series to the last digit.
- The alignment (row d against the UTC days p to d-1) correlates best: a day earlier or later gives -0.06 / -0.19
  (m4_perps), 0.16 / -0.10 (perps_neutral), 0.19 / 0.37 (funding_carry), -0.37 / -0.02 (m4_hl_small). A code check,
  not a trial, not used for any verdict.
- Deviation: the pre-registration names the paper book's low-vol target of 2026-10-19 as the one taken on the first
  day; the rule's weekly calendar on the sweep panel (`fam_common.every`) falls on 2026-10-14, so the replay holds that
  one from 10-20 and rebalances on its own weekly days. The paper book's weekly days differ from the sweep panel's.
- Deviation: the start weights of perps_neutral reset on the first day of a month that has all three legs (the
  paper's "first run of the month"); on these days that is the 1st both times.
- Trials: none; `lab.ops.trial_audit` declares gate7_perps with 0.

## What the owner can do

Nothing is needed for the books to keep running. Two calls are the owner's: whether a gate 7 fail of funding_carry and
perps_neutral (returns that do not move with their replay, at level totals) stops them from moving up, and whether
W2 should count C2's cost. The replay is refreshed by hand (`flock <heavy lock> python -m lab.paper.review_perps
--replay`, about a minute); the daily review reads the stored one and compares the rows it covers.

<!-- generated below by lab.paper.review_perps; edit above this line only -->

Generated 2026-12-07T08:54:50+00:00. Journals through 2026-12-07; replay generated 2026-12-07T08:52:05+00:00, panel's last day 2026-12-06, decision days without perp rows: 2026-10-28, 2026-10-31, 2026-11-30.

## The check on M4L's frozen panel

| book | days | max diff | ok |
|---|---|---|---|
| m4_perps | 910 | 0.0 | True |
| m4_hl_small | 910 | 0.0 | True |
| funding_carry | 910 | 4.998918553406062e-11 | True |

## Gate 7

| book | since | days | rebalances | paper_return_pct | backtest_return_pct | daily_corr | cost_ratio | gate7 | rows_compared | cost_ratio_c2 | paper_return_c2_pct |
|---|---|---|---|---|---|---|---|---|---|---|---|
| m4_perps | 2026-10-21 | 43 | 27 | 23.975 | 11.956 | 0.365 | 0.737 | not yet: 43/30 days, 27/30 rebalances | 41 | 1.818 | 23.235 |
| perps_neutral | 2026-10-21 | 44 | 43 | 16.977 | 15.230 | 0.586 | 0.663 | fail: correlation 0.59 | 42 | 1.160 | 16.548 |
| funding_carry | 2026-10-21 | 43 | 42 | 14.035 | 12.665 | 0.410 | 0.691 | fail: correlation 0.41 | 41 | 1.160 | 13.472 |
| m4_hl_small | 2026-10-30 | 36 | 21 | 5.885 | 4.253 | 0.748 | 1.454 | not yet: 36/30 days, 21/30 rebalances | 34 | 0.705 | 6.313 |


### m4_perps

**m4_perps**, since 2026-10-21: paper +23.97 %, replay +11.96 % over the rows it covers (2026-10-21 to 2026-12-05, paper +23.41 % there). paper fills cost 0.74x what the backtest assumes (fine); daily returns correlate 0.36 with the replay over 41 rows (low: find out why before going further). Gate 7: not yet: 43/30 days, 27/30 rebalances.
  At C2's recorded books (11.0 bps plus the taker): paper +23.23 %, costs 1.82x the model, gate 7 not yet: 43/30 days, 27/30 rebalances; W2's line +4.79 % a month, 3,758 EUR for 180 EUR a month as booked, +4.44 % a month, 4,054 EUR for 180 EUR a month at C2.

Replay: M4L's m4_perps series replayed (reg7n 10/10 on Kraken Futures' coins, the ideal account, 5 bps taker plus DT1's proxy, Binance's funding). Costs: paper 0.408 %, model 0.554 %, C2 1.006 % (the book's own orders on Kraken's book, notional weighted).

| row | days | paper | replay | difference (points) | reasons |
|---|---|---|---|---|---|
| 2026-11-29 | 2026-11-28 to 2026-11-28 | +0.779 % | +5.210 % | -4.431 | none visible (marks, timing, targets) |
| 2026-12-05 | 2026-12-04 to 2026-12-04 | +3.888 % | -0.381 % | +4.269 | none visible (marks, timing, targets) |
| 2026-12-06 | 2026-12-05 to 2026-12-05 | -1.888 % | -5.097 % | +3.209 | none visible (marks, timing, targets) |
| 2026-12-01 | 2026-11-30 to 2026-11-30 | -1.917 % | +0.444 % | -2.361 | none visible (marks, timing, targets) |
| 2026-11-28 | 2026-11-27 to 2026-11-27 | +2.604 % | +0.320 % | +2.285 | none visible (marks, timing, targets) |

### perps_neutral

**perps_neutral**, since 2026-10-21: paper +16.98 %, replay +15.23 % over the rows it covers (2026-10-21 to 2026-12-05, paper +16.06 % there). paper fills cost 0.66x what the backtest assumes (fine); daily returns correlate 0.59 with the replay over 42 rows (low: find out why before going further). Gate 7: fail: correlation 0.59.
  At C2's recorded books (6.6 bps plus the taker): paper +16.55 %, costs 1.16x the model, gate 7 fail: correlation 0.59; W2's line +2.79 % a month, 6,453 EUR for 180 EUR a month as booked, +2.57 % a month, 7,008 EUR for 180 EUR a month at C2.

Replay: PNS2B's legs replayed (M4, carry F7, low vol on Kraken's coins, 10 bps, Binance's funding) at the start weights, reset each month. Costs: paper 0.490 %, model 0.739 %, C2 0.858 % (Kraken's mean at 500 USD (median 4.4)).

| row | days | paper | replay | difference (points) | reasons |
|---|---|---|---|---|---|
| 2026-11-29 | 2026-11-28 to 2026-11-28 | +0.703 % | +3.045 % | -2.342 | legs: Carry -1.61 points at its start weight |
| 2026-12-04 | 2026-12-03 to 2026-12-03 | -0.210 % | +1.981 % | -2.192 | legs: LowVol -2.09 points at its start weight |
| 2026-12-06 | 2026-12-05 to 2026-12-05 | +0.242 % | -1.269 % | +1.511 | legs: M4 +0.89 points at its start weight |
| 2026-12-05 | 2026-12-04 to 2026-12-04 | +3.985 % | +2.667 % | +1.318 | legs: M4 +1.29 points at its start weight |
| 2026-10-23 | 2026-10-22 to 2026-10-22 | +0.331 % | +1.414 % | -1.083 | legs: M4 -0.65 points at its start weight |

### funding_carry

**funding_carry**, since 2026-10-21: paper +14.04 %, replay +12.66 % over the rows it covers (2026-10-21 to 2026-12-05, paper +12.62 % there). paper fills cost 0.69x what the backtest assumes (fine); daily returns correlate 0.41 with the replay over 41 rows (low: find out why before going further). Gate 7: fail: correlation 0.41.
  At C2's recorded books (6.6 bps plus the taker): paper +13.47 %, costs 1.16x the model, gate 7 fail: correlation 0.41; W2's line +1.52 % a month, 11,860 EUR for 180 EUR a month as booked, +1.21 % a month, 14,866 EUR for 180 EUR a month at C2.

Replay: FCS2's band case replayed (carry F7 10/10 on Kraken's coins, 10 bps, Binance's funding). Costs: paper 0.728 %, model 1.054 %, C2 1.223 % (Kraken's mean at 500 USD (median 4.4)).

| row | days | paper | replay | difference (points) | reasons |
|---|---|---|---|---|---|
| 2026-11-29 | 2026-11-28 to 2026-11-28 | +0.180 % | +4.452 % | -4.272 | none visible (marks, timing, targets) |
| 2026-11-10 | 2026-11-04 to 2026-11-09 | +2.402 % | -0.230 % | +2.633 | gap: 6 days in one row |
| 2026-12-06 | 2026-12-05 to 2026-12-05 | +1.413 % | -0.233 % | +1.647 | none visible (marks, timing, targets) |
| 2026-11-24 | 2026-11-23 to 2026-11-23 | +0.625 % | -0.924 % | +1.548 | none visible (marks, timing, targets) |
| 2026-12-03 | 2026-12-02 to 2026-12-02 | +0.640 % | -0.716 % | +1.356 | none visible (marks, timing, targets) |

### m4_hl_small

**m4_hl_small**, since 2026-10-30: paper +5.89 %, replay +4.25 % over the rows it covers (2026-10-30 to 2026-12-05, paper +5.19 % there). paper fills cost 1.45x what the backtest assumes (fine); daily returns correlate 0.75 with the replay over 34 rows (fine). Gate 7: not yet: 36/30 days, 21/30 rebalances.
  At C2's recorded books (1.3 bps plus the taker): paper +6.31 % (+5.60 % at the dear 11.6 bps), costs 0.70x the model, gate 7 not yet: 36/30 days, 21/30 rebalances; W2's line -9.71 % a month: keins as booked, -9.43 % a month: keins at C2.

Replay: M4L's m4_hl_small series replayed (230 USD, k 10, 1x, taker, Hyperliquid's coins and funding). Costs: paper 0.782 %, model 0.538 %, C2 0.379 % (Hyperliquid's median at 11.5 USD (the paper orders' weighted 11.6 as the dear reading)).

| row | days | paper | replay | difference (points) | reasons |
|---|---|---|---|---|---|
| 2026-12-06 | 2026-12-05 to 2026-12-05 | -3.057 % | -6.719 % | +3.662 | none visible (marks, timing, targets) |
| 2026-11-28 | 2026-11-27 to 2026-11-27 | +4.495 % | +1.453 % | +3.042 | none visible (marks, timing, targets) |
| 2026-10-31 | 2026-10-30 to 2026-10-30 | +0.234 % | -2.134 % | +2.368 | none visible (marks, timing, targets) |
| 2026-11-10 | 2026-11-07 to 2026-11-09 | -3.491 % | -1.149 % | -2.342 | gap: 3 days in one row |
| 2026-11-26 | 2026-11-25 to 2026-11-25 | -1.801 % | +0.420 % | -2.221 | none visible (marks, timing, targets) |
