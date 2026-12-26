# Gate 7, a second replay line at each book's own fill hour

Pre-registered in `results/gate7_book_hour_prereg.md` (3d9f9ee4, committed first). Code: `lab.paper.review_perps`
(`BookHour`, `hour_rows`, `hour_review`) with `lab.paper.gate7_gap`'s pricing; tests `tests/test_review_perps.py` and
`tests/test_gate7_gap.py`. Run 2026-12-26 on the journals through 2026-12-26 and the xs_daily panel of 06:15 UTC, into a
scratch folder. **0 trials.** No book, model, cost model, limit, job, schedule or live file changed.

## What there is now

`reports/paper_review` shows two gate 7 lines per perps book. The first is the old one, unchanged. The second fills the
replay when the book really ran, keeps its book on a day without perp rows and counts only journal rows dated after
2026-12-26. Today it reads "not yet, 0 of 30 rebalances (0 of 30 days)" for all four books.

**The new line is easier to pass, and that was known before it was built.** The rows up to 2026-12-26, at the book's
hour, stand in the report as a description that no verdict reads:

| book | old line (verdict) | known rows at the book's hour, never judged | rows |
|---|---|---|---|
| m4_perps | 0.40 (fail) | 0.60 | 60 |
| perps_neutral | 0.63 (fail) | 0.77 | 61 |
| funding_carry | 0.56 (fail) | 0.77 | 60 |
| m4_hl_small | 0.74 (pass) | 0.82 | 53 |

Read with the bar of 0.70 they would turn perps_neutral and funding_carry from fail to pass; that is why they do not
count. m4_perps stays under it at its own hour too: its gap is other coins and an older signal, not the clock.

**Which of the two lines should count later is the owner's decision; until then the ladder, the weekly page's flags and
the promotion code see only what they saw before: where they use this gate, it is the old line.**

## The old line is the same to the digit

The code before and after on the same panel and journals: `gate7_perps.json` is equal in every field but the time stamp
and the added part `book_hour`, and every field of the six rows in `paper_review`'s json is equal.

## Against `gate7_gap` on the same panel

With the holes left as they are, the new code gives `gate7_gap`'s aligned return on every row of all four books (largest
difference 5e-11, the json's rounding), so its correlations too. `gate7_gap` was run with the code from before this
change. Two things move the numbers from the published ones:

| book | rows to | published | same rows, today's panel | with the book kept on hole days | all known rows, holes as they are | kept |
|---|---|---|---|---|---|---|
| m4_perps | 2026-12-13 | 0.38 | 0.46 | 0.54 | 0.53 | 0.60 |
| funding_carry | 2026-12-13 | 0.83 | 0.83 | 0.83 | 0.77 | 0.77 |
| perps_neutral | 2026-12-13 | 0.79 | 0.80 | 0.81 | 0.75 | 0.77 |
| m4_hl_small | 2026-12-24 | 0.83 | 0.83 | 0.82 | 0.83 | 0.82 |

- **Panel refresh.** The panel's history changed since 2026-12-14; among other things the archive now has 2026-11-30,
  a hole then. It moves m4_perps by 0.08 and the others by 0.01 at most. Which change did it was not traced.
- **Kept book on hole days** (decision days 2026-10-28 and 10-31). It lifts m4_perps by 0.07 to 0.08, mostly on the
  rows 10-30 (+1.9 points of replay return) and 11-02 (+1.0), and perps_neutral by 0.02. It lowers m4_hl_small by
  0.01: the rank buffer carries the other book on for weeks. On both days every leg holds the same coins as the day
  before.
- **New rows.** funding_carry fell from 0.83 to 0.77 and perps_neutral from 0.81 to 0.77 with the 12 rows since
  2026-12-13. The room above 0.70 is small, so a pass at the end of the 30 days is not a given.

## Time and memory of `gate7-replay`

| | before | after | limit |
|---|---|---|---|
| time, fresh cache | 57 s | 61 s | 1 h |
| memory at its peak | 2.56 GB | 2.66 GB | 6 GB |

One run each. The job's command and entry in `jobs.yaml` are unchanged.

## Limits of the line

- The hour comes from the dated signal, for m4_hl_small from the job's run log, never from a constant. A row without
  either, or with most of its weight without a bar, is left out and named; today there is none.
- The price is Binance spot's nearest hourly close (the minute for the lab's 20 coins): a run at 05:15 is priced at
  05:00 for most coins. Marks against the venue, the signal's age, the model and the coins stay in the comparison.
- Each weekly run computes all rows again on that week's panel, as the old line does, so a value near 0.70 can move.
- A book whose new line fails is named, everything else is written, and the job ends with exit 1.

## What the owner sees and when

The job runs next on Sunday 2026-12-27 at 22:30 UTC; the review of the next morning then shows the known rows. Until
then the second line says "after the next weekly replay". The books that rebalance daily (funding_carry, perps_neutral)
reach 30 counted rows on 2027-01-25; m4_perps and m4_hl_small rebalanced on 24 and 20 of their last 30 rows and need
until early February at that pace. `results/gate7_perps.md` and `.json` in the repository stay as they are: the server keeps its own.
