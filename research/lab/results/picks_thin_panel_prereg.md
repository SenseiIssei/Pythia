# The thin days of picks_ls_v2: pre-registration

Registered 2026-12-29, before any count, file time or panel of this study was read as a result and before any code
changed. Context: `results/gate7_picks.md` ("The spot panel, 22"), `results/review_2026-10-27.md` (sections 2 and 3),
R5's registry (`metrics.trial_pool`), R6's windows, the readiness ladder (`lab.ops.ladder`). Write-up:
`results/picks_thin_panel.md`. **0 trials**: nothing is chosen by a return, no return is computed; the guard is a data
check. Nothing is downloaded, `<data>` is read only. A change to the text below after the first number is an addendum.

## The question

On the rebalances of 2026-11-25, 12-09 and 12-16 the paper book ranked 89, 95 and 102 coins; today's panel has 162, 173
and 183 for the same days. Why were the others missing, and how is a half empty day kept from choosing a book.

**Already seen while scoping**: the code (`recorder.backfill`, `picks.build`, `picks_ls.pick_book`), the run records of
`backfill` for 2026-12-01 to 12-20 (all "ok", 9 to 15 minutes), and the listing of two folders of hourly files, BTCUSDT
and PENGUUSDT. One thing there bears on the question: PENGUUSDT's file for 2026-12-03 was written on 12-05, not on 12-04,
so a day can come a night late. November's day files are gone, glued into a month file on 12-01. No file of the three
days was compared with the recorded ranks, and no panel was built.

## How a coin gets into the last day

`backfill` (03:30 UTC) asks Binance's archive once a night for each day of the running month a symbol lacks. A 404 is
counted ("missing"), an exception is logged ("failed_jobs"); both leave no file, both end with exit 0. The book (05:30)
builds the panel from the files it finds and takes the newest day that at least 20 coins have.

## The suspects

"The missing coins" are those on today's panel for the ranked day and not in the recorded ranks.

| | suspect | confirmed by | ruled out by |
|---|---|---|---|
| A | the archive's file of the last day was not there at 03:30 for part of the coins | the missing coins' day file was written after the book ran, the ranked coins' before it | missing coins whose file was there in time |
| B | a file partly written when the book read it | a file time within the book's run, or fewer rows than the day has | files are written aside and renamed (`write`); 24 rows, file time before 05:30 |
| C | the 20 hour, age or volume filter on an incomplete day | missing coins with a file in time and under 20 rows, or that pass the filter only with later rows | the panel rebuilt without the late files gives the recorded coins exactly |
| D | a stale list of symbols | missing coins that are not in the list of that morning, or listed only since | the missing coins have older files, written on the nights before by the same list |
| E | a failed download (exception, checksum) and not a 404 | the backfill's output, if kept | the same; without the output A and E leave the same file times, and only a pattern (one block of the list, or scattered) hints at one |
| F | the code of that morning counted differently | the count on today's files with the code before 2026-12-22 is the recorded one | it is today's count |

Reading: a suspect is "confirmed" only by a trace of that day, "ruled out" the same way, otherwise "not provable". For
2026-11-24 (the day ranked on 11-25) the day files are deleted, so file times cannot speak; other stored records of that
night (run durations, file counts of the disk job) are looked at and named as weak.

**The rebuild**: today's panel for each December rebalance, with every last-day file taken out whose file time is later
than the book's record of its ranks; compared by name with the recorded ranks. For 11-25 the last day's rows are taken
out for the missing coins only; that shows no more than that a missing row is enough, not why it was missing.

## The table by day

For each day from 2026-10-07 to the newest: coins on that day, the median of the seven days before and their ratio,
(1) on today's panel, (2) as a book at 05:30 the next morning would have found it: from the recorded ranks on rebalance
days, and from the file times for every day whose day file is still stored. Days without either trace say so.
Rebalance days are marked.

## Who else reads the last day

picks_ls, the shadow ranking, the engine's export, the low vol leg of perps_neutral, and whoever else the code graph
shows building a daily panel from `klines_1h` each morning. For each: which file, at what hour, on which day it decides,
and whether it met the three days (stored output, else "not provable").

## The guard

In `lab.paper.picks_ls` only (both books run that file). Counted on the panel as the book finds it: when the last day has
under X % of the median number of coins of the seven days before, the book does not rebalance, marks and books funding as
on any other day, keeps its positions, prints the reason, writes its journal row with the same columns and
`rebalanced` False, and is due again on the next daily run. It looks before the fit, so the shadow records no ranking of
such a day either.

**X = 80 is the task's number and must be borne out by the table before the code is written**: every one of the three
days lies below it, every other rebalance since October above it. X and the distance to the nearest day on both sides are
committed here as an addendum before the code. If one line cannot separate them, no guard is written and the write-up says so.

## Tests and checks

A panel cut to half its coins (positions, state and due date stay, the reason is printed, the next run rebalances on a
full panel); an ordinary day (rebalances); an ordinary run with the code before and after: journal, state and printed
row the same byte for byte. Gate 7's row of picks_ls_v2 is computed with the code before and after and must be the same.

## Addendum 2026-12-29: the 80 % against the table, before the guard's code

Written after the table and the rebuild (`lab.experiments.picks_thin_panel`), before any change to `lab.paper.picks_ls`.

| rebalances of picks_ls_v2 since 2026-10-07 | coins against the median of the seven days before |
|---|---|
| 2026-11-25, 12-09, 12-16 | 0.53, 0.55, 0.57 |
| the seven others with recorded ranks | 0.94 (2026-11-11) to 1.02 |
| 2026-10-07 and 10-14, no recorded ranks, today's panel | 1.01 and 1.02 |

**X stays 80 %**: 23 points above the fullest thin day, 14 under the emptiest other one. The complete panel's own lowest
day since October, no rebalance, is 0.88 (2026-11-12, the market's volume was falling), so the line must not go much
higher. Among the mornings no book was due, three lie under it: the days 12-02 (0.79, a quarter of the files late), 12-03
(0.48) and 12-26 (0.47). 12-02 shows the line has no room there: a day with a fifth of its coins missing passes.

The recorded counts are set against the median as the book found it (December, from the file times) or as today's panel
has it (before, where no file time is left). The guard counts both on the panel it has just built.

Two things the registration did not foresee, both looked at only by names and counts, no return: the books on the
`xs_daily` panel (`listed_universe` in their journals) and `breakout_top10`, which reads the last day at 04:15.
