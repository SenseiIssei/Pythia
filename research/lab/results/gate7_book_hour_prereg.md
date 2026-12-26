# Gate 7, a second replay line at each book's own fill hour: pre-registration

Registered **2026-12-26**, before the line's code exists and before any number of it was computed. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`),
R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox from 2026-07-01), the readiness
ladder (`lab.ops.ladder`), gate 7 as `results/gate7_perps_prereg.md` and `results/gate7_replay_fix_prereg.md` registered
it. Code: `lab.paper.review_perps` with `lab.paper.gate7_gap`'s pricing. Write-up: `results/gate7_book_hour.md`.
**0 trials**: no rule, parameter, coin set or limit is chosen; the replay is each band's rule on days the paper book
already trades. A change to the text below after the first new number is an addendum of its own.

## Said openly

**This change makes the gate easier to pass, and the old rows' values are known.** The replay fills at 01:00 UTC, the
books run at 05:15 (m4_perps), 05:45 (funding_carry), 06:15 (perps_neutral) and 06:00 (m4_hl_small). Known before this
text, the correlation with the fill hour as it is and aligned:

| book | 01:00 | the book's hour | rows to | from |
|---|---|---|---|---|
| m4_perps | 0.34 | 0.38 | 2026-12-13 | `results/gate7_gap.md` |
| funding_carry | 0.54 | 0.83 | 2026-12-13 | `results/gate7_gap.md` |
| perps_neutral | 0.65 | 0.79 | 2026-12-13 | `results/gate7_gap.md` |
| m4_hl_small | 0.73 | 0.83 | 2026-12-24 | `results/gate7_gap_hl.md` |

Judged on those rows, two books would turn from fail to pass by a choice made after seeing them. So those rows never
count for the new line, and the old line stays as it is beside it. The reason for the change is not the numbers: the
gate asks whether a book does what its backtest does, and the hours between 01:00 and the book's run are neither its
mistake nor its merit.

## The new line, fixed now

1. **Fill hour.** The replay fills when the book really ran. A row's replay return is the replay's return over the row's
   days plus, for the weights it holds, their return between the paper's runs less their return from 01:00 to 01:00
   (the low vol leg 00:00 to 00:00), both on the same bars: `gate7_gap`'s part (a), by the same code. The price is the
   nearest hourly close of Binance spot; the lab's 20 coins with minute bars take the minute, as there. A coin without a
   bar at one of the four times keeps the panel's return, no shift. The run's time is the dated signal's `generated_ms`,
   else the job's last good run of that date in `<data>/_ops/runs` (m4_hl_small writes no signal), never a constant: a
   changed hour in `research/ops/jobs.yaml`, or a late run, is followed from that day on. A row with neither is left out
   and named. So is a row with more than half of its weight without bars (they may not be recorded yet; each weekly run
   computes every row again).
2. **A decision day without perp rows** trades nothing: the replay keeps its book and lets it drift, as the paper books
   do. The two M4 books decide once more on the last day that has perp rows, which through the rank buffer means
   keeping what they hold (as `gate7_gap`'s "after a hole"); the carry tranches and the low vol weights stay untouched.
3. **The signal's age stays in the comparison.** The books mostly decide on bars two days old, the replay on one day.
   That is a real weakness of the books and is not aligned, nor are the model, the coins, the marks, funding and costs.
4. **The limits stay**: 30 days, 30 rebalances (turnover over 0.01), booked costs at most 1.5x the model, daily
   correlation at least 0.70 over 11 rows or more. 0.70 is not rounded.
5. **Only rows after the registration day count**: a journal row dated 2026-12-27 or later. Days, rebalances, both
   cost sums and the correlation of the new line start at zero there. The first such row runs from the books' runs in
   the morning of 2026-12-26, so an hour or two of it lie before this text; no return of it was looked at.

Until 30 days and 30 rebalances are there the line reads "not yet, N of 30 rebalances", and its correlation is not
shown, so that nobody reads a verdict early. The old rows at the book's hour stand beside it as a **description that is
never judged**, in the report and in the code.

## What does not change

The old line, to the digit; it stays the one that the ladder, the weekly page's flags and the promotion code read. No
book, model, cost model, limit, job, schedule, engine input, live file or wallet. If the old line has no replay of a
book (an error, a failed check on M4L's frozen panel), the new one has none either. A book whose new line fails is
named with its reason, the old line and the other books are written, and the run ends with exit 1, as registered for
the old line in `results/gate7_replay_fix_prereg.md`.

## Checks before it is committed

- The old line of the code before and after, on the same panel and journals: every number the same to the digit.
- On the old rows the new code against `lab.paper.gate7_gap` on the same panel: with the holes left as they are the
  aligned correlations must be the same; what rule 2 then changes is given per book, and what the refreshed panel
  changed against the table above.
- The weekly job `gate7-replay` computes both lines in one run: its time and memory before and after, against its limit
  of 1 hour and 6 GB.
- Tests: a hole day keeps the book, a changed run hour is followed, no row dated on or before the registration day
  enters the verdict, one failing book does not stop the others.
