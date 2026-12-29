# Against stocks or bonds in the last week of a month, after one has run ahead

Pre-registered in `results/month_end_rebalance_prereg.md` (committed first). Code: `lab.experiments.month_end_rebalance`, tests `tests/test_month_end_rebalance.py`. The tables
below the marker are generated.

## Reading (written after the run)

**Fail by the registered rule, on one condition of five: t over months is 1.92, more than 3 was needed. The idea ends**, no other day, fund or
threshold is tried, no paper book. The mean of +27.5 bps a month net (+48.3 before costs) and the other four conditions hold.

- **Not told apart from luck after costs.** A month swings by 243 bps, so 286 months would have needed about 43 bps net. The registration expected this.
  Half of all months win, the median is +0.3 bps.
- **Few months carry it.** October and November 2008 are 36 % of the whole sum, the three best 48 %. Without those three the mean is +14.4, t 1.18.
- **It gets weaker.** +40.3 in the first half, +14.8 in the second, +10.6 from 2016, -8.0 in the 30 months from 2024. None of the last three
  differs from 0.
- **Costs take 43 % of it.** At 10 bps a side +7.5 are left, at 2 bps +39.5 with t 2.75, under the bar too.
- **Before costs something is there, and part of it looks like the paper's story.** t 3.36, without the funds' own drift 3.6; the move turns back in the first five sessions of the
  new month (-39 bps, t -2.2); large gaps make +75, small ones -20; the middle of the month makes -14.5.
- **Part of it does not fit.** All of it comes from SPY, IEF's leg adds +4 bps before costs (t 0.9), although the funds should move bonds as well.
  Quarter ends, when many funds rebalance, make -5 against +44 in the other months.
- **The placebo's condition holds narrowly**, +42.0 with t 2.06, and a third of that difference is the placebo's own loss.

Large gaps, SPY alone and months outside the quarter's end look better in the tables. They were seen after the verdict, several at once, and are no new rule.

**Limits.** Closes, not fills: whoever trades at the close pays the auction, not a half spread measured during the day. Bps of one leg; on the
capital of both legs every number is half. The second program (`lab.experiments.month_end_rebalance_check`) gives the same 286 months and placebos,
largest difference 1e-13 bps. Nothing from 2026-07-01 on was read. The trial is in the run's registry copy.

<!-- generated below by lab.experiments.month_end_rebalance; edit above this line only -->

Generated 2026-12-29T10:07+00:00. Adjusted closes of SPY and IEF, 2002-07-30 to 2026-06-30, 286 months. Bps of one leg's notional, net at 5 bps a side and 0.5 % a year on the short leg where nothing else is said. Trial: hand:month_end_rebalance:rule. Leak check: no leak, 464 runs at 116 cuts.

## Verdict: FAIL

| rule | value | pass |
|---|---|---|
| mean net above 15 bps a month | +27.5 | yes |
| t over months above 3 | 1.92 | no |
| both halves and the months from 2016 above 0 | +40.3, +14.8, +10.6 | yes |
| above 0 without the three best months | +14.4 | yes |
| month-end less placebo above 0 with t above 2 | +42.0, t 2.06 | yes |

DSR 0.000 over all 8,108 trials (0.000 over the hand family's 2,984); the book's Sharpe is 0.37 a year over 5,994 sessions.

## Judged

| set | months | mean | t | median | won |
|---|---|---|---|---|---|
| all | 286 | +27.5 | 1.92 | +0.3 | 50% |
| 2002-09 to 2014-07 | 143 | +40.3 | 1.75 | +1.7 | 51% |
| 2014-08 to 2026-06 | 143 | +14.8 | 0.86 | -1.1 | 50% |
| from 2016-01 | 126 | +10.6 | 0.59 | -5.7 | 48% |
| without the three best | 283 | +14.4 | 1.18 | -1.1 | 50% |
| placebo, mid-month | 286 | -14.5 | -0.98 | -29.5 | 42% |
| month-end less placebo | 286 | +42.0 | 2.06 | +55.0 | 59% |

## Beside, judging nothing

| set | months | mean | t | median | won |
|---|---|---|---|---|---|
| before costs | 286 | +48.3 | 3.36 | +21.2 | 56% |
| 2 bps a side | 286 | +39.5 | 2.75 | +12.3 | 54% |
| 10 bps a side | 286 | +7.5 | 0.52 | -19.7 | 44% |
| in sample, to 2023-12 | 256 | +31.7 | 2.01 | +3.0 | 52% |
| validation, from 2024-01 | 30 | -8.0 | -0.30 | -15.2 | 40% |
| short SPY, stocks were ahead | 182 | +6.0 | 0.46 | -15.3 | 43% |
| long SPY, bonds were ahead | 104 | +65.2 | 2.04 | +52.2 | 62% |
| quarter ends | 96 | -5.3 | -0.25 | -14.5 | 46% |
| other months | 190 | +44.1 | 2.36 | +4.3 | 53% |
| gap above its median size (283 bps) | 143 | +74.6 | 3.10 | +10.3 | 54% |
| gap below | 143 | -19.5 | -1.32 | -6.8 | 47% |
| SPY's leg, before costs | 286 | +44.0 | 3.37 | +18.3 | 55% |
| SPY's leg, net | 286 | +33.6 | 2.57 | +7.4 | 53% |
| IEF's leg, before costs | 286 | +4.3 | 0.94 | +6.2 | 53% |
| IEF's leg, net | 286 | -6.0 | -1.33 | -4.2 | 48% |
| same position, next five sessions, before costs | 285 | -39.2 | -2.22 | -39.9 | 43% |

The borrow costs 0.76 bps a month.

## Without the funds' own drift, before costs

A day earns +4.9 bps in SPY and +1.4 in IEF over all sessions; the held windows +37.5 and +23.3, whatever the side.

| set | months | mean | t | median | won |
|---|---|---|---|---|---|
| less the daily drift, SPY | 286 | +49.5 | 3.85 | +28.0 | 59% |
| less the daily drift, IEF | 286 | +2.7 | 0.60 | +6.1 | 53% |
| less the daily drift, both | 286 | +52.1 | 3.64 | +29.0 | 60% |
| less the windows' mean, SPY | 286 | +54.3 | 4.26 | +33.7 | 62% |
| less the windows' mean, IEF | 286 | -2.1 | -0.48 | -2.0 | 50% |
| less the windows' mean, both | 286 | +52.2 | 3.65 | +29.2 | 60% |

## Years

| year | months | mean |
|---|---|---|
| 2002 | 4 | -37.6 |
| 2003 | 12 | +28.0 |
| 2004 | 12 | +64.5 |
| 2005 | 12 | -30.9 |
| 2006 | 12 | +7.7 |
| 2007 | 12 | +60.5 |
| 2008 | 12 | +177.2 |
| 2009 | 12 | +53.1 |
| 2010 | 12 | -8.8 |
| 2011 | 12 | +140.7 |
| 2012 | 12 | +11.2 |
| 2013 | 12 | -8.2 |
| 2014 | 12 | +54.3 |
| 2015 | 12 | +8.0 |
| 2016 | 12 | +76.7 |
| 2017 | 12 | -15.3 |
| 2018 | 12 | +85.2 |
| 2019 | 12 | -47.8 |
| 2020 | 12 | +58.4 |
| 2021 | 12 | +11.5 |
| 2022 | 12 | +2.9 |
| 2023 | 12 | -39.8 |
| 2024 | 12 | +49.2 |
| 2025 | 12 | -50.2 |
| 2026 | 6 | -38.1 |

## The five best and the five worst months

| month | gap | side | SPY | IEF | net |
|---|---|---|---|---|---|
| 2008-10 | -2579 | long SPY | +1534 | -162 | +1676 |
| 2008-11 | -2914 | long SPY | +1329 | +158 | +1150 |
| 2020-02 | +333 | short SPY | -811 | +184 | +975 |
| 2011-11 | -668 | long SPY | +723 | -140 | +842 |
| 2015-08 | -1144 | long SPY | +555 | -82 | +617 |
| 2015-01 | -334 | long SPY | -292 | +143 | -456 |
| 2022-06 | -642 | long SPY | -329 | +114 | -463 |
| 2007-07 | -38 | long SPY | -388 | +115 | -524 |
| 2008-02 | -46 | long SPY | -256 | +275 | -551 |
| 2010-06 | -131 | long SPY | -391 | +145 | -557 |
