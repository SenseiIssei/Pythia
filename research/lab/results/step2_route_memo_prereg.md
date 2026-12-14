# Step 2 routes: a decision memo for the owner. Pre-registration

Registered 2026-12-14 and committed alone, before any number of this memo was computed. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30,
lockbox from 2026-07-01), the readiness ladder (`lab.ops.ladder`, `results/readiness_ladder_prereg.md`), T8
(`lab.paper.power`, `results/forward_power_t8_prereg.md`). Write-up: `results/step2_route_memo.md` (German), test
`tests/test_step2_route_memo.py`. A memo, not a rule: `lab/ops/ladder.py`, the ladder's pre-registration, every book,
job, cost model and gate stay exactly as they are; nothing a live bot, a wallet or the engine reads changes. Nothing
below may change once the first number is in the write-up; a change is a new registration with a new name.

**No trial.** No configuration's performance is computed that was not computed before: the stored validated series
of studies already registered are deflated again against today's pool (what the ladder does every day, its rules:
"the same candidate deflated again, not a new trial"), and the routes' false-alarm rates are arithmetic on rates the
lab already measured or on the DSR's own null. R5's registry is not written. Declared with 0 in `lab.ops.trial_audit`.

**What was seen before writing.** The published numbers of `results/perps_neutral_step2b.md`, `m4_step2.json`'s,
`funding_carry_step2.json`'s, `picks_ls_v2_step2.json`'s and `stinkbid_step2.json`'s pools and published DSRs,
`results/stinkbid_power.md`, `results/stinkbid_x17.md`, `results/dsr_bar_r7b.md`, `results/search_pause.md`,
`results/forward_power_t8.md`, the ladder's `reports/ladder/latest.{md,json}`, `reports/forward/power.md` and
`reports/weekly/latest.md` of 2026-12-14. No Sharpe needed, no rate and no false-alarm number of this memo.

## Inputs (each cited in the memo with its file)

- **Today's bar.** The ladder's noise bar of R5's daily trials, `registry.sr0_annual` in
  `reports/ladder/latest.json` of 2026-12-14 (pool of all, `r5_trials` trials). The per-day trial variance is backed
  out of it: var = (SR0 / sqrt(365) / `metrics.expected_max_sharpe(1, N)`)^2, so that SR0 is the ladder's exactly.
  Only the pool of all: the family's bar is higher for hand (the published ones of PNS2B and PLS2) and lower for
  small, so against all it is a lower bound for hand candidates and the binding one for small candidates.
- **The candidates with a stored validated series** (R6: to 2026-06-30, the series the ladder recomputes):
  `m4_step2.json` (m4_perps, m4_hl_small), `funding_carry_step2.json` (funding_carry), `perps_neutral_step2b.json`
  (perps_neutral), `picks_ls_v2_step2.json` (picks_ls_v2), each `books.<book>.oos_returns`; `stinkbid_step2.json`
  (stinkbid, per fill: `books.stinkbid.oos_fills` and `span_days`). EQ1's books and R10's small books have no stored
  series (the ladder refuses their DSR as stale or takes R10's row as published): for them the memo quotes their
  published DSR and the bar, and computes nothing.
- **The trial rate.** R5's pool of all at two dates: `m4_step2.json` `pool.all.n_trials` (generated 2026-11-23, the
  day the search pause took effect) and the ladder's `r5_trials` of 2026-12-14; trials a year = difference / days
  between the two dates * 365.

## What is computed (in the test, with lab.metrics, from the committed files and the quoted inputs)

1. **Sharpe needed today, per candidate.** For a daily series: `perps_neutral_step2b.dsr_bar` (per-day Sharpe, skew,
   kurtosis, `scipy.stats` as `metrics.dsr`) against the pool above: the Sharpe a year that would reach DSR 0.95 over
   its own days, its own Sharpe a year, the gap (needed less own). For stinkbid: `stinkbid_step2.fill_dsr` against the
   same pool (the ladder's per-fill DSR on effective fills clustered by day); the needed Sharpe per fill solves
   (v - SR0_fill) sqrt(n_eff - 1) / sqrt(1 - skew v + (kurt - 1) / 4 v^2) = z 0.95, and both are put on a year by
   sqrt(365 n_eff / span_days). Check: the DSRs the same function gives must equal the ladder's of today to its three
   decimals.
2. **Route (a), the ladder as it is.** A candidate with no edge and normal days over 910 days (the validated window
   of the daily books): the Sharpe it needs (as in 1, skew 0, kurtosis 3) and the chance a no-edge record's Sharpe
   reaches it, P(Z > needed per day * sqrt(909)); false alarms a year at most that times the trial rate (every new
   trial taken as a judged candidate, an upper bound).
3. **Route (b), a forward record as one test (T8's e-value at 20).** Ville's bound 1/20 per record over its whole
   life, and T8's and stinkbid_power's measured rates quoted. Records a year: the records in `reports/forward/power.md`
   that began within the last 365 days (the days column at most 365); false alarms a year at most 0.05 times that.
4. **Route (c), a confirmatory test on unseen data as N = 1.** 0.05 a test (DSR 0.95 at N = 1 is a one-sided 5 %
   test); with the condition held, 0.05 times the confirmatory tests a year (one so far, X17); without it, any of
   the year's trials could be called one: at most 0.05 times the trial rate.
5. **Route (d), (c) to step 2 and (b) to step 3.** A false candidate must pass both on disjoint days: at most
   0.05 * 0.05 a candidate.
6. **Capital.** The 50 EUR cap of step 5 (`readiness_ladder_prereg.md`) times the lower bounds a month that
   `reports/weekly/latest.md`'s capital rule prints, and that line's capital for 180 EUR a month divided by 50.

Rounding: Sharpe two decimals, rates as printed (percent one decimal, counts two decimals, a rate below 0.0001 a year
as its order of magnitude). The earliest dates are quoted, not computed: `reports/forward/power.md` (T8) and
`results/stinkbid_power.md` (F1, F2, C1); step 3 additionally needs the ladder's 30 shadow days and T8's "before"
report.

## The memo

German, plain, no em dash. Part 1 the problem (the table of 1), Part 2 the routes (a) to (d) each with its false
alarms a year, the earliest date a current candidate could reach step 3, and what it means for the 180 EUR goal in
capital terms, Part 3 a recommendation marked as a proposal with its confidence; the choice and any ladder change are
the owner's. Every number names its file. The test checks that every file the memo names exists (`<data>` files when
the data folder is there), that every number in the memo is either found in its source (the data folder's reports
only while they are still the 2026-12-14 snapshot) or recomputed by the test, and that the memo has no em dash.
