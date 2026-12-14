# Stink bids: per-fill forward power and daily e-values for F1, F2 and C1. Pre-registration

Registered 2026-12-14 and committed alone, before any number of this study was computed. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30,
lockbox from 2026-07-01), the readiness ladder (`lab.ops.ladder`), T8 (`results/forward_power_t8_prereg.md`, the
method copied here). Code: `lab.paper.power` (extended), called daily by `lab.paper.forward_report`. Write-up:
`results/stinkbid_power.md`; daily `reports/forward/power.{md,json}` and the forward report's T8 section. Nothing
below may change once the first number is in the write-up; a change is a new registration with a new name.
Measurement only: F1's, F2's and C1's rules, books, jobs, fee schedules and their judging (F1 on 2027-12-01, F2
twelve months after its start, C1 on 2027-12-03) stay exactly as registered. No live bot, wallet or engine file is
touched.

**What was seen before writing.** The published numbers of S1, X17 and SB2 (`results/stinkbid_s1.md`,
`stinkbid_x17.md`, `stinkbid_step2.md`), the layout of their stored bands (per UTC day of the judged years: fills and
the sum of their net), the layout of the three books' `fills.csv`, `journal.csv` and `start.json`, and F1's journal
line of today (15 closed fills, +127.7 bps net a fill, already in the forward report). T8's `power.json` of today:
the three books have no row (their journals key by `day`, T8 reads `date`). Synthetic records only (no lab data)
were used to check that the test below holds its level on strongly skewed fills. No power, e-value or simulated
number on the books' data.

## Question

For F1, F2 and C1: how many forward days would each need to tell its validated net a fill from 0, what does its
record prove today under daily looks, is it still consistent with validation, and by which date could the record show
an edge at its current fill rate, before or after its pre-registered judging?

## The validated inputs (R6: cut at 2026-06-30, nothing from the lockbox)

- **F1** (`stinkbid`): S1's judged fills, on time at 9 bps a round trip, stored per UTC day as SB2's band `stinkbid`
  in `results/stinkbid_step2.json` (equal to `results/stinkbid_s1.json`'s fills, SB2's check).
- **F2** (`stinkbid_f2`): X17's judged fills, on time at 9 bps, stored per UTC day in
  `results/stinkbid_f2_band.json` (its check against `results/stinkbid_x17.json`).
- **C1** (`stinkbid_cb`): SB2's C1 band under the fee schedule the book's `latest.json` names default (falling back
  to `stinkbid_cb.DEFAULT_SCHEDULE`), today `intro`: `stinkbid_cb:intro` in `results/stinkbid_step2.json`.

Each from 2022-12-01 to 2026-06-30 (1,308 calendar days), per day d: n_d the fills and x_d the sum of their net (as
a fraction), by the UTC day of the fill minute. The validated mean a fill mu = sum x_d / sum n_d.

## The unit

Net return a closed fill, summed per UTC day of the fill: a cascade of fills counts as one day. A day without fills
has x_d = 0 and adds nothing to the test's sums. The forward record: the book's `fills.csv` (F1 the rows of venue
`hyperliquid`, C1 the rows of venue `coinbase` with `net_<default schedule>`, F2 all rows), calendar days from the
book's start (F1 2026-12-02, C1 2026-12-03, F2 its `start.json`) to the last day that has ended by the journal's
last hour (`last_hour_us`) and before the first day holding an open fill (a day counts once all its fills closed).

## Nulls

1. **No edge**: mean net a fill 0 after costs. Increments y_d = x_d.
2. **The validated mean**: mean net a fill mu. Increments y_d = mu n_d - x_d (positive when the record runs below).

## Days needed (from the validated days only)

- Daily Sharpe s = mean / sd of x_d over the validated calendar days (zeros included). Fixed sample, one-sided at
  5 %, 80 % power: n = ((z 0.95 + z 0.80) / s)^2 calendar days. A validated mean of 0 or less: never.
- Sequential: the 80 % quantile of the first day the test below reaches 20 over 1,000 simulated records (seed fixed,
  at most 30 years), each record drawn in blocks of 7 consecutive validated days (a day's fills and cascade and the
  week's clustering kept).
- **At the current fill rate**: the sequential days times (validated fills a day / the record's closed fills a day
  so far), counted from the book's start; only once the record has a closed fill. Compared with the judging date
  (F1 2027-12-01, F2 its start plus 365 days, C1 2027-12-03). A projection, not a verdict, and it changes no judging.

## The test (valid when looked at every day; T8's construction on the day's sum of fills)

- S = sum y_d, V = sum y_d^2 over the record's days; E = 2 sqrt(rho / (rho + V)) exp(S^2 / (2 (rho + V)))
  Phi(S / sqrt(rho + V)) (de la Pena; Robbins' mixture over a half-normal lambda). Ville's inequality: a true null
  reaches 20 on any day with at most 5 % probability for conditionally symmetric days; skewed fills are checked by
  the simulation below.
- rho = sigma^2 n / (2 ln 20 + ln(1 + 2 ln 20)), n the fixed-sample days (at a validated mean of 0 or less: the
  fixed days of T8's reference Sharpe 1.0 a year); sigma^2 the validated mean square of x_d for e_edge, of
  mu n_d - x_d for e_below.
- **e_edge**: E on null 1. **e_below**: E on null 2. Verdicts in T8's words: **edge shown** (e_edge has reached 20 on
  some day), **below its band** (e_below has reached 20; it wins over edge shown), else **consistent with
  validation**. The first day each held is kept.
- Not pooled into T8's families: the three books are not combined with each other or with any book.

## The false-alarm check (fixed now)

For each book, 2,000 simulated records of 3 years (1,095 days), drawn in 7-day blocks of its validated days:
- **null 1**: each day's x_d - mu n_d (every fill's net less mu: the fill and cascade pattern kept, no edge), the
  e_edge process with the book's rho; the share of records that ever reach 20 must be at most 5 % (plus the
  simulation's error, 3 standard errors at 2,000 records: 6.5 %);
- **null 2**: the validated days as they are, the e_below process on mu n_d - x_d with the book's rho; the same
  bound.
Shown in `power.md` and the write-up. A book that fails a check keeps its e-value on show, but that test's verdict is
withheld (the row says so) until a new registration fixes it. In the tests, on synthetic fills (no lab data): the
same bound on a skewed, clustered fill pattern, and a true edge found by about 80 % of fresh records (70 to 90 %) by
the predicted sequential days.

## Reported

Three rows in `reports/forward/power.md` and `power.json`: days and fills so far, fill days, net a fill, the
validated net a fill and Sharpe, days needed fixed and sequential, the date at the current fill rate, e_edge and
e_below, the false-alarm shares, the verdict. The forward report's T8 section gives each book a line naming its
e-values. `results/stinkbid_power.md`: today's numbers and one plain sentence per book on whether the record could
show an edge before its judging date if the validated mean is real.

## Trials

**No trial**: no rule, parameter, level, coin or schedule is chosen; the three books are already declared trials
(`hand:stinkbid_f1:forward`, `hand:stinkbid_f2:forward`, `hand:stinkbid_c1:forward`), judged once as registered.
This measures them and selects nothing; R5's registry does not change (declared 0 in `lab.ops.trial_audit`).

No number.
