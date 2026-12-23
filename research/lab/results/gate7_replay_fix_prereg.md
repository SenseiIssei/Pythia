# Gate 7's weekly replay repaired: pre-registration

Registered 2026-12-23, before the fix exists and before any correlation, cost ratio or verdict of a new replay was
computed. Context: `results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox
from 2026-07-01), the readiness ladder (`lab.ops.ladder`), gate 7 as `results/gate7_perps_prereg.md` registered it.
Code: `lab.paper.review_perps`. Write-up: `results/gate7_replay_fix.md`. **0 trials**: no rule, parameter, coin set or
threshold is chosen; the replay is each band's rule on days the paper book already trades. A change to the text below
after the first new number is an addendum of its own.

## What is broken

The job gate7-replay ran once (2026-12-20 22:30 UTC) and ended with exit 1, so the daily review still compares the
rows of m4_perps, perps_neutral, funding_carry and m4_hl_small to 2026-12-05 only. Seen so far, on the server's files
of 2026-12-23, read only, with the code of 0f59e6b:

1. **The crash.** `lowvol_leg` takes the sweep panel from `<data>/agent-strategies`, whose file ends on 2026-10-11,
   before the books' first decision day: IndexError, and nothing is written for any book. The paper jobs keep theirs in
   `<data>/lab-cache` (to 2026-12-22).
2. **Carried rows.** `xs_daily` holds a dead coin at its last close for 10 days. PNUTUSDT's rows run to 2026-12-26, so
   the replay takes that as the panel's last day and as the name of its score cache. It also takes decision day
   2026-12-21 as replayable, though no living coin has its next return yet: one invented day of about 0 % per book.
3. **The next run's cache.** The failed run left `reg7n_scores_paper_2026-12-26.parquet`, with scores to 2026-12-19. A
   run on the panel that really ends on 2026-12-26 (Sunday 2026-12-27) would read it and hold no M4 position after that.
4. **New since that run: funding_carry's check.** Repair 1 of `m4_repairs` (4ad63b0, today) gave true ties in
   `xs_daily.book` a fixed order. FCS2's band was stored with the order before it, so the check on the frozen panel now
   fails (largest difference 3.9e-3, 158 of 910 days, tolerance 5e-11) and the book would silently get no replay. With
   the old order the same code gives the band again on all 910 days (5.0e-11).

## Which rows count, and the last panel day

- **Journal rows**: as registered in `gate7_perps_prereg.md`, unchanged (the last row of a date; row d after the row of
  date p covers the UTC days p to d-1; a row is compared when the replay has every one of its days).
- **Panel rows**: a row with a daily bar of its own (`close` not null) is real. A row without one is carried and never
  decides where the replay ends. Carried rows up to the last day stay in: the bands were made with them.
- **The panel's last day** is the last day with a real row. Rows after it are cut before anything is built. The score
  cache is named by that day and by the panel's hash, so neither a wrong name nor an older build can be read again.
- **The last decision day** is the last day on which, among the real rows, at least half have their next return, perp
  rows exist, and the funding of the holding day is complete (`xs_daily.add_net_labels`' own rule). The replay ends
  there for every book and leg; its return is booked on the day after.
- **Days left out** are named with the reason: after the last decision day (no next return yet, no perp rows, funding
  incomplete), or carried rows only. Days inside without perp rows (2026-10-28, 10-31, 11-30) stay as they are, holes
  kept and named as registered.

## The low vol leg

The sweep panel is the paper jobs' own (`<data>/lab-cache/cache`), read from a temporary copy, so that nothing in
`<data>/lab-cache` is written: other books read those files. A panel that does not reach the last return day is an
error that names both days, never a shorter series.

## funding_carry's check

Tolerance (5e-11), window, stored band and the rule "a failed check is no replay" do not change. The band is
reproduced in the tie order it was stored with, by the same `xs_daily.book` with only that order put back. The replay
over the paper days runs `xs_daily.book` as it is today, as every other user of it does (decided here, before either
result was seen). funding_carry's correlation with the old order is reported beside it and not judged.

## A book that fails

Each book is replayed on its own. One that raises, or whose check fails, is named with its reason in the json, the
generated tables, the review's sentence and the log. It gets no replay ("not yet", as registered), the others are
written, and the run ends with exit 1. A failure of what all share (the panel, the journals) still stops the run
before anything is written, and the stored replay stays.

## What is reported

Per book, old against new: correlation, rows, cost ratio (booked and at C2), verdict, days covered. Old is
`results/gate7_perps.json` (2026-12-07, return days to 2026-12-05). The new correlation is given over all rows, which is
the one judged, and over the old rows alone, so that a change of the replay and new days can be told apart.

**Known before the run.** The review of 2026-12-23 on the old replay: m4_perps 0.36 (fail), perps_neutral 0.59 (fail),
funding_carry 0.41 (fail), m4_hl_small 0.75 (pass, 31 rebalances). `gate7_gap` on 2026-12-14, rows to 2026-12-13:
0.34, 0.65 and 0.54 for the first three. The held task 12089 saw m4_hl_small fall to **0.697**, just under the bar of
0.7, on a panel to 2026-12-20. So its pass may well turn into a fail. A verdict that gets worse is reported as such,
and 0.7 is not rounded: 0.697 fails.

**Unchanged**: gate 7's rule and bars (30 days, 30 rebalances, costs 1.5x, correlation 0.7 over 11 rows or more), every
book, cost model, band and live program, the schedule of every job.

## Tests

On a small fixture, red on the old code and green on the new: a dead coin carried past the last bar does not move the
end or the cache's name; one failing book is named, the other three are written, exit 1.
