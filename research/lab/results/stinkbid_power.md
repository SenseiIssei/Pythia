# Stink bids: per-fill forward power and daily e-values for F1, F2 and C1. Result

Pre-registered in `results/stinkbid_power_prereg.md` (committed alone, before any number). Code: `lab.paper.power`
(`fill_rows`, `assess_fills`, `false_alarm`), tests `tests/test_stinkbid_power.py`. Run 2026-12-14 on the books'
`fills.csv` and journals of that morning (records to 2026-12-13, the last day ended) and the stored bands of SB2 and
X17 cut at 2026-06-30. From now on the three rows are rewritten daily in `reports/forward/power.{md,json}` and named
in the forward report's T8 section. Measurement only: no rule, book, job, fee schedule or judging changed; no trial.

Until today T8 had no row for the three books: their journals key by `day`, T8 read `date`.

## Today

| book | days | fills | net a fill | validated (to 2026-06-30) | days needed fixed | sequential | at the current fill rate | e_edge | e_below | false alarm (edge / below) | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|
| F1 `stinkbid` | 12 since 2026-12-02 | 15 on 3 days | +127.7 bps | +87.0 bps, 0.25 fills a day, Sharpe 2.18 | 474 days (1.3 years) | 801 days (2.2 years) | 2027-05-14 (judged 2027-12-01) | 1.73 | 0.62 | 4.8 % / 0.0 % | consistent with validation |
| F2 `stinkbid_f2` | 7 since 2026-12-07 | 1 on 1 day | +291.0 bps | +55.9 bps, 3.02 fills a day, Sharpe 1.95 | 595 days (1.6 years) | 1,036 days (2.8 years) | 21,867 days, about 60 years (judged 2027-12-07) | 1.02 | 0.99 | 6.0 % / 0.0 % | consistent with validation |
| C1 `stinkbid_cb` (intro) | 11 since 2026-12-03 | 13 on 3 days | -6.8 bps | -54.1 bps, 0.25 fills a day, Sharpe -1.28 | never | never | never (judged 2027-12-03) | 0.92 | 0.81 | 1.5 % / 0.0 % | consistent with validation |

Validated: F1 on S1's judged fills (SB2's band `stinkbid`, 9 bps), F2 on X17's (`stinkbid_f2_band.json`, 9 bps), C1
on SB2's band `stinkbid_cb:intro`; 1,308 days from 2022-12-01 each. Sharpe a year on calendar days, fills summed per
day. Sequential: 80 % of 1,000 simulated records in 7-day blocks have crossed 20 by then.

**The false-alarm check passes for all three** (bound 5 % plus 3 standard errors at 2,000 records: 6.5 %; no verdict
withheld). F2's 6.0 % on its no-edge records is above 5 % itself and inside the registered error: X17's fills are
skewed (many +291 bps take profits, rare cascades of deep losses), and a self-normalised e-value drifts up between
the losses. F2's "edge shown" would deserve a second look at the day it comes. The test below the validated mean
never came near its 5 % on any book.

## One sentence per book

- **F1**: at its fill rate so far (15 fills in 12 days, five times the validated 0.25 a day: early December's
  cascades) the record could show an edge by about 2027-05-14 if the validated +87 bps a fill is real, before its
  judging on 2027-12-01; at the validated fill rate it would take 801 days, to about 2029-02, after it.
- **F2**: at its fill rate so far (1 fill in 7 days against 3 a day validated) it would take about 60 years, far
  after its judging on 2027-12-07; even at X17's own fill rate it needs 1,036 days, to about 2029-10, after it too.
- **C1**: on its judged schedule `intro` the validated net a fill is -54 bps, so there is no edge to show at any
  date; its judging on 2027-12-03 (net above 0 a fill) can only pass by beating its own validation.

## What follows

Nothing changes in the books or their judging. The rows tell the owner what a year of these records can and cannot
prove: F1's edge test could decide before its judging only if the fills keep coming much faster than validated; F2
and C1 will be judged on their registered rules long before any e-value could.
