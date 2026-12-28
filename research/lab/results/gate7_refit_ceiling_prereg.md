# Gate 7, the ceiling: how well two faultless M4 replays agree with each other. Pre-registration

Registered **2026-12-28**, before the study's code exists and before any number of it was computed. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`),
R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox from 2026-07-01), the readiness
ladder (`lab.ops.ladder`), gate 7 as `results/gate7_perps_prereg.md` registered it. Code:
`lab.paper.gate7_refit_ceiling`, second program `lab.paper.gate7_refit_ceiling_check`. Write-up:
`results/gate7_refit_ceiling.md` and `.json`. A change to the text below after the first number is an addendum.

## Question

Gate 7 asks a paper book for a daily correlation of 0.70 with its replay. `results/m4_bagged.md` shows that two M4 fits
on panels differing in 0.1 % of the training rows share only 16 of 20 names; `results/gate7_gap.md` that m4_perps' gap
is mostly its targets. How well do two correct replays of the same rule agree with each other over the paper days? That
is about the most a faultless paper book can reach.

## Known before this text

The correlations of the paper books with their replay (rows to 2026-12-26, `<data>/reports/paper_review`, 2026-12-28):

| book | fill at 01:00 (the gate) | at the book's hour, a description | rows |
|---|---|---|---|
| m4_perps | 0.40, fail | 0.60 | 61 |
| perps_neutral | 0.63, fail | 0.77 | 62 |
| funding_carry | 0.56, fail | 0.77 | 61 |
| m4_hl_small | 0.73, pass | 0.82 | 54 |

Also known: the parts of `results/gate7_gap.md` (m4_perps with the paper's own weights: 0.97) and
`results/gate7_gap_hl.md` (the signal's age moves m4_hl_small from 0.86 to 0.84), the overlap of 16 of 20 names over
2024 to 2026, and that the panel's refresh alone moved m4_perps' correlation by 0.08 (`results/gate7_book_hour.md`).
**Not known**: any correlation between two replays over these days, for any book.

## The replays

- **Replay**: `lab.paper.review_perps.replay` with `BookHour` (the book's own run hour from the dated signal or the run
  log, the book kept on a day without perp rows) and `lab.paper.gate7_gap`'s pricing, both unchanged. The daily returns
  are `hour_rows`' returns, one per journal row, as gate 7's second line reads them.
- **Panel**: today's xs_daily panel (the 06:00 UTC build of 2026-12-28), copied once with the journals and signals, so
  every replay reads the same bytes.
- **Window**: each book's journal rows from its start (2026-10-21, m4_hl_small 2026-10-30) to the newest day the panel
  covers. A row that one replay cannot price is left out for all and named.
- **Copies**: 10. Copy p = 1 to 10 misses 0.1 % of the labelled rows, drawn by `m4_bagged.drop_rows` with the seed
  `[20261228, 1000 + p]`; only the walk-forward fold(s) of reg7n that the window's decision days need are fitted (all of
  them lie in 2026Q4). Parameters, features, embargo as they are. Copy 0 misses nothing: it must give the unchanged
  replay to the digit (else no number), and it is in no pair. If one fit takes over 12 minutes, 6 copies, said so.

## Measures

1. **Refit alone**, m4_perps, m4_hl_small, perps_neutral: the correlation of the daily returns of every pair of copies
   (45). Median, 5th and 95th percentile (numpy, linear), the names shared a day on the same side (of 20; for
   perps_neutral its M4 leg), the spread of the total return over the rows (lowest, median, highest).
2. **One day older.** The books mostly decide on bars one day older than the replay does
   (`reports/um_daily_rest/latest.md`). Same replay, with scores, volumes, the carry signal and the low vol targets of
   the day before. All four books: copy 0 against copy 0 one day older. For funding_carry, which has no model, only this
   number. For the three M4 books also **both together**: copy i against copy j one day older, i not j (90).
3. **The stored fits.** `<data>/models/m4` keeps the fits the books used from 2026-12-24 on (m4_perps' of 12-22, which
   perps_neutral trades too, m4_hl_small's of 12-18 and 12-25). For the runs whose journal names an archived fit, copy 0
   with that fit's scores, on the replay's decision day and on the day before. Reported with the number of rows: the
   sum of |paper less replay| over the rows, the signed sum, and the share of the first that closes. No correlation
   under 11 rows (gate 7's own minimum).
4. **A planted fault**: copy 0 with its signals shifted by three days (scores, volumes, carry signal, low vol targets of
   three days before), against copies 1 to 10 and against copy 0 itself.
5. Beside, judging nothing: the correlation of the paper book with each copy, so how far the gate's own number moves with
   the refit.

## The reading, fixed now

By measure 1's 5th percentile, at the book's hour, per book:

- **0.70 or more**: the gate's line is reachable and a fail is the book's.
- **Below 0.70 with a median of 0.70 or more**: a fail is weak evidence.
- **Median below 0.70**: the line cannot be met by this model, whatever the paper book does.

0.70 is not rounded. funding_carry gets no verdict, only its number. Measure 2 is given beside with the same three
sentences in mind, but never replaces the verdict.

**A lower line** is proposed only together with a rule that still catches a broken book, shown on measure 4. The one
candidate tested: a book's own line at the 5th percentile of "both together". It catches the fault when the median
correlation of the faulty replay with copies 1 to 10 is under that line. If it does not, no lower line is proposed for
that book, and it is said whether 0.70 itself would catch the fault.

The write-up ends with a proposal for the owner in at most five sentences. Nothing of it is applied.

## Limits, said before

- The pairs share ten copies, so 45 pairs are far fewer than 45 independent draws, and all of them see the same two
  months of market. The percentiles describe the refit, not other months.
- 0.1 % missing rows stand for any small difference of the panel. The books also refit every 7 days where the replay
  keeps one fit a quarter, so the ceiling of a real paper book is rather lower than measure 1.
- Marks, funding source and costs differ between book and replay too and are not in the ceiling.

## Checks and trials

- The second program computes measure 1 for m4_perps from the copies' stored scores with its own account, prices and
  correlations, without importing the study, `review_perps`, `gate7_gap` or `m4h`. Median, 5th and 95th percentile must
  agree within 0.01; a larger difference is explained before anything is read.
- Tests on made-up series. Heavy lock, under 6 GB, scratch folder; `<data>` is only read.
- No change to gate 7, the ladder, a book, a model, a job, a live file or a wallet.
- **0 trials**: no rule, parameter or variant is chosen by a return; R5's registry does not change (declared 0 in `lab.ops.trial_audit`).
