# Cross-sectional positioning on perpetuals: addendum to the pre-registration

Registered 2026-12-23 and committed alone, before the study has run once. It adds to
`results/positioning_xs_prereg.md` (2026-10-21) and fixes only what has changed since. The signal, the four books, the
windows' starts, the costs, the pick, the residual, the four pass rules and the kill rule (R's holdout Sharpe at or
below 0.1 at 10 bps) stay as registered there, word for word. Results go to `results/positioning_xs.md`.

## Is there an earlier number?

None was found. Searched on 2026-12-23: the repository and its whole history, `<data>/reports` with the studies' and
the lanes' reports, `<data>/_ops`, `<data>/agent-strategies` and the trial registry. There is the registration
(45ef5e7), the collector (af3fbab), the study's code with its tests (8352758) and no commit, report or file with a
result; the commit after those (6138bd3) holds the results of the three sister studies only. The registry's block
`hand:positioning_taker_hedged_pead` counts the 24 trials without a Sharpe. Why the run was left out is not written
anywhere.

What is known and could colour the reading: `taker_imbalance_xs` found the taker share pointing the contrarian way
(IC of the 7-day share with the next day -0.026 from 2024), one of the five inputs here; the low-vol book made a
Sharpe of 1.69 from 2024 in that study. The registered sign was the contrarian one before that.

## What has changed

1. **The panel.** The October copy of the `xs_daily` panel is gone, and it carried the leak fixed in
   `results/xs_daily_leak_fix.md` (older listings of a ticker without their perp). Used instead: the panel today's
   builder stored on 2026-12-23 at 06:16 UTC (file sha256 1908d3f1bb77), a copy outside the data folder, read only,
   not rebuilt. Its funding sums are rounded (`results/xs_fund_noise.md`).
2. **The end.** The holdout ends on 2026-06-30, not at the end of the funding archive: later data is the lab's
   lockbox (R6). As in M4S2, FCS2 and PNS2B the last decision day is 2026-06-28, whose holding ends on 2026-06-30 at
   01:00 UTC. Rows after it are dropped before the books are built, and an IC label (next day, 3 and 7 days) whose
   window runs past that hour is dropped too. So 2026 is half a year in pass rule 2.
3. **The pool.** The registered pool (1,353 hand trials, the factory ledger as read, the 24 registered together)
   decides "confirmed", as registered. Next to it the DSR of R and of the pick against today's registry of all (R5,
   `metrics.trial_pool`), which holds these 5 trials already.
4. **No download.** The metrics are the ones stored on 2026-10-22 (444 perps, to 2026-10-20). The information-only
   row on the coins Kraken Futures lists uses the listing the paper books stored on 2026-12-23, not a new request.

## Coverage, looked at before this text (no return was computed)

Of the 100 most liquid eligible perps of each day from 2022-03-15 to 2026-06-30, the share without a metrics row that
day is 1.8 % in 2022, 0.4 % in 2023, 0.1 % in 2024, 0.0 % in 2025 and 0.3 % in 2026. Four have no file at all: the older
listings of LUNA, FTT and STRAX, which had no perp in the October panel, and one coin of 2026. LUNA and FTT are missing
in the weeks they collapsed, both in the selection window. Five perps traded on in the top 100 after their metrics
ended, 1 to 6 days each (SRM, RNDR, AGIX, BTCST, MATIC). The study's own coverage (days with all five z-scores) is
computed and printed before any book. If the median day of any year has fewer than 90 of the 100 scored, the run stops
there and no return is computed.

## How it is judged

Once, by the registered rules. A sign that points the other way is reported and not traded, and is no reason for a
second run. The added tables (coverage, the DSR over today's registry) judge nothing. A pass proposes a disabled paper
book under its own registration; nothing is added to a job, a book or an engine here.

## Trials

0 new trials: the 4 books and R are the 5 registered on 2026-10-21, in R5 since its seed; the run registers nothing.
