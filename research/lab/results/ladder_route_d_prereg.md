# Step 2 route (d) as a shadow column on the ladder. Pre-registration

Registered 2026-12-21 and committed alone, before any line of its code and before any verdict of the column was
computed. Context: `results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox
from 2026-07-01), the readiness ladder (`lab.ops.ladder`, `results/readiness_ladder_prereg.md`), T8
(`lab.paper.power`, `results/forward_power_t8_prereg.md`, `results/stinkbid_power_prereg.md`) and the route memo
`results/step2_route_memo.md` (Part 2 (d), Part 3). Code: `lab/ops/ladder.py` (field `route_d` per row, one column
in `reports/ladder/latest.md`), one line in the weekly page's section Leiter (`lab/ops/weekly.py`). Write-up:
`results/ladder_route_d.md`. Tests: `tests/test_ladder.py`, `tests/test_weekly.py`.

**This is a proposal. It arms nothing, changes no step, gate, promotion or live_ready.json, and counts for nothing
until the owner writes yes. Until then the column is labelled "Schatten, nicht entschieden".**

The ladder's step, next missing, open, evidence, A4's promotions and live_ready.json stay byte-identical; the test
compares every row without `route_d` on the current fixture before and after. Nothing a live bot, a wallet, a key, a
cap or the engine reads changes. No new dependency.

## The rule of route (d), as the memo defines it

The memo: "(c) bis Stufe 2, (b) als Stufe 3": a candidate without an edge has to pass a single pre-registered test on
data no trial saw and, on separate days after it, T8's e-value at 20. For one candidate, read only from
`reports/forward/power.json` and `reports/forward/latest.json` (and the ladder's own step 1 date):

- **R0, the record.** The candidate's row in `reports/forward/power.json`: a paper book or per-fill book by its name,
  a factory or F2 shadow by its key. No row: **fails** (route (d) is judged on a forward record only; fail closed as
  the ladder from step 2 on).
- **R1, unseen.** Only paper days after the candidate's pre-registration and after its last parameter change count:
  the record's first day (`since`) must be later than the day its pre-registration was committed (the ladder's step 1
  date: the first commit of the file, without git the date in its title; for a registration after the fact its day
  registered) and later than its last parameter change (`ROUTE_D_CHANGES` in `lab.ops.ladder`, book to day; empty on
  2026-12-21, the ladder holds no change log, an entry is added with a change). Else **fails**: the reported record
  holds days seen before the rule was fixed, only a new record could count.
- **R2, the sample size, fixed before the test.** T8's fixed sample (`fixed_days` in power.json: 5 % one-sided, 80 %
  power at the validated Sharpe to 2026-06-30): N days for a daily book; for a per-fill book N fills = fixed_days
  times the validated fills a day, rounded up. In any case at least 30 days (`SHADOW_DAYS`) and at least 30 fills,
  trades or rebalances (gate 7: `gate7.trades` in `reports/forward/latest.json`, `fills` for a per-fill book). No
  validated Sharpe above 0 (fixed_days missing, never or not above 0): **fails**, no sample size can be fixed.
- **R3, the single test** (in place of step 2's DSR, N = 1). Judged on the record when it first reaches R2: it
  passes when t = sharpe_fwd times sqrt(days / 365) is at least z(0.95) = 1.645 (`scipy.stats.norm.ppf(1 - ALPHA)`,
  ALPHA = `power.ALPHA` = 0.05; the DSR at 0.95 with one trial). Below: **fails**, final for that record. A record
  that reached R2's days but has no trade count in the forward report fails closed.
- **R4, T8's e-value** (as step 3). `e_edge` against no edge at `power.LEVEL` = 1 / ALPHA = 20, on the days after the
  single test's day only (an e-process started the day after, so the two tests use separate days). power.json does
  not carry it today; the column reads it from a row field `e_edge_after` once `lab.paper.power` writes it (a later
  task, only after a yes). Until then a passed single test shows "not yet".

The column's three values, each with its reason:

- **"would pass"**: R0 to R4 all pass.
- **"not yet (needs N days or fills at the current rate)"**: R0 to R2's preconditions hold and the record has not
  reached R2, or R3 passed and R4 has not reached 20. The days: for a daily book max(N minus days, 30 minus days,
  (30 minus trades) / rate); for a per-fill book max((max(N fills, 30) minus fills) / rate, 30 minus days); the rate
  is the record's fills or trades a day so far, "no rate" without any. The reason also names the date and T8's
  sequential days for R4 after it (`seq_days`, for a per-fill book `seq_days_at_rate`), as information.
- **"fails"**: anything else, with the condition that failed.

The column shows today's reports; it stores no state and freezes no verdict (freezing the single test's day belongs to
the armed rule, not to this proposal).

## False alarms, as computed in the memo

- **Per candidate: at most 0.25 %** (a candidate without an edge must pass both tests on separate days: 5 % for the
  single test times 5 % for T8's e-value at 20; `results/step2_route_memo.md`, Part 2 (d), "gerechnet").
- **Per year: 0.25 % times the number of confirmation tests in that year** (the memo, ebenda). The memo names the
  unsure parts: how often truly unseen data exist, and the skewed fills (F2's measured 6.0 % for the e-value is above
  5 %, `results/stinkbid_power.md`).

## Trials

**0 trials.** No configuration, parameter, level or threshold is chosen or searched: the threshold is the DSR's own
0.95 at N = 1, the e-value's 20 is T8's, the sample size is T8's fixed sample, the minimums are the ladder's and gate
7's. Every forward record judged is already a declared trial of T8 (`lab.paper.power`, counted when its report is
written) or of its own study; the single test is that record's statistic, no new one. R5's registry is not written.
Declared with 0 in `lab.ops.trial_audit`.

## The write-up

`results/ladder_route_d.md` lists which candidates would be closest today (expected from the power report:
m4_perps among the daily books, stinkbid F1 by its power line) and when, from the column's own numbers on the lab's
reports of the day it is written. It decides nothing.
