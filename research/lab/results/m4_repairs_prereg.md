# m4_repairs: three repairs of the M4 paper books, the plan

Written on 2026-12-23, before any of the three changes exists and before any number of the changed code. The owner said
yes to preparing all three. Covered: code, tests, texts and local commits, one commit a repair so that each can be
rolled out or taken back alone. Not covered: a push, a deploy, touching a running book or its state on the server, a
forced retrain. **0 new trials**: no rule, parameter, coin set or model setting is chosen, and no performance is
computed; bands and old reports are not recomputed.

Known when this was written: `results/xs_fund_noise.md` (f74ab8c), today's code and journals. m4_ls has 71 rows
(2026-10-08 to 2026-12-23), an empty new tranche on every one, nothing held since the run of 2026-10-10.

## Real-money programs

`hl_live`, `hlp_live` and `cb_live` stay byte for byte as they are (sha256 before and after in the result), and so do
`hl_dryrun`, `m4_hl_small` and `m4_hl_5x5`. None of the three calls a function changed here or reads the panel. Two
links exist: importing them loads `xs_daily`, `m4_ls` and `m4_perps` (so an import error there would stop them; the
import is tested in the lab image), and `hl_live` reads the followed paper book's `state.json`.

## 1. Rounding and a fixed order for ties

- `xs_daily.perp_daily`: `fund1`, `fund7` and `fund_hold` rounded to `picks_ls.FUND_DECIMALS` (12) right after their
  sums. Every rate is a multiple of 1e-8, so no real value moves by more than 5e-13.
- One ranking, best score first; equal scores: the more liquid perp first, then the name. The short side reads the
  same list from its end, as today. In `funding_carry.candidates`, and by a stable sort in `xs_daily.book`,
  `book_buffer` (the same two lines) and `gate7_gap.book_kept` (the copy of `book`).
- `m4_ls.candidates` keeps its sort: model scores, not funding sums. Its ties are counted and reported.

Proof, on the server's files:

1. Two builds of the panel with the new code: every column equal in every row. A reg7n and a rank3 model fitted on each
   (in memory, thrown away): the same trees and the same picks on the last 30 days with perps.
2. The four stored models and funding_carry's rule on the decision day of today's runs: the pick on today's stored
   panel with today's code against the pick on the new build with the new code. Every difference is named, book by
   book.
3. T1 green on `xs_daily.build_panel`, `m4_perps`, `m4_hl_small` and `funding_carry`.

A part that fails is reported as failed; the change is not adjusted until it passes without saying so here first.

## 2. Every M4 model kept with its date

- `m4_ls.model_for` (all four books use it) leaves one gzip file per training under
  `<data>/models/m4/<book>_<model>_<decision day>.json.gz` with the metadata and the model text together, written to a
  temporary name and renamed. A run that finds its cached model not yet archived archives it, so today's four models
  are kept at the first run and a failed attempt is made up on the next day.
- A failure never stops the book. It is printed, written into the cached metadata as `archive_error`, and turns a line
  of the hourly health check red (`lab.ops.jobs`), which posts after two runs. The next success clears it.
- Measured: the size of a file. Checked: backup, disk overview, readers of `models/`. Proposed, not set: a retention.

## 3. m4_ls decides on the last complete day

- The step back of `m4_perps.main` (at most `MAX_LAG_DAYS` days while fewer than `MIN_SCOREABLE` perps can be scored)
  becomes one function in `m4_ls`, used by both books; m4_perps decides exactly as before (tested). `m4_hl_small` keeps
  its own loop with the same constants, because it is not touched.
- Still under `MIN_SCOREABLE`: nothing is traded, no journal row and no state is written, the reason is printed. The
  alarm is the existing health line "paper m4_ls" (no row for today), which posts after two hourly runs. The job itself
  ends with 0 on purpose: the server's care script makes a task out of every job that failed 3 times in a row (3, read
  in the script on 2026-12-23, not 8), and missing data is not a bug it could fix.
- The journal is never rewritten. The forward report counts nothing up to the last row on which the book held and
  traded nothing: it shows those days as a gap with dates and count, and the fresh record starts by itself with the
  first run after it, measured from the equity at that point. No date has to be entered on the day of the rollout.
- Restart: with all tranches empty, the first run fills the older tranches from the previous days' scores, as a new
  book does, and writes `restarted` into the state. Otherwise the book would be invested a third, then two thirds.
- Other books that could idle silently are looked for and reported only.
