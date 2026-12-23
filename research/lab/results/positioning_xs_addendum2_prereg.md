# Cross-sectional positioning on perpetuals: second addendum to the pre-registration

Registered 2026-12-23 and committed alone. The first attempt under `results/positioning_xs_addendum_prereg.md` stopped
at its coverage check, before the return matrices were loaded and before any book: **no return of these books has been
computed yet.** This text says what the check found and replaces the stop. All else stays as in
`results/positioning_xs_prereg.md` and the first addendum.

## What the check found

**Binance's metrics archive holds no top-trader ratios for most of 2022, for any perp.** The two top-trader ratios are
empty from about 2022-01-02 to mid December 2022 but for some weeks in May and June, the taker ratio from 2022-01 to
May 2022. The rows exist (open interest is complete), so the count of rows in the first addendum did not show it. The
recorder's own copy of the raw files (`hist/binance_um/metrics`, BTC) has the same holes: it is the source, not the
collector. A z-score needs 60 of its 90 days and all five are needed, so:

- the first day on which at least 40 of the 100 most liquid perps are scored is **2023-02-12**; every day after it has
  at least 40, the median day 95 in 2023, 98 in 2024 and 100 in 2025 and 2026;
- the registered selection window (2022-03-15 to 2023-12-31, 657 days) has scores on its last 323 days only. Before
  them the books hold nothing and earn 0. The registration's "the first with 90 days of metrics plus the 7-day growth
  for most perps" was wrong about the data; it was written before the download.

The holdout, the only window judged, is covered.

## What changes

1. **The stop** (a year's median day under 90 of 100 scored) was the first addendum's own addition, not part of the
   registration, and was meant to protect the judged window. It now applies to 2024, 2025 and 2026 only. These pass, as
   the numbers above show: this is a correction made after seeing the coverage and before any return.
2. **Judged word for word**: the pick is the highest Sharpe over the registered selection window, the betas are fitted
   over the registered window, both with the empty days in them as zeros. For the pick that is about the order over 323
   days, less than half of what was planned. For the betas it matters: a book that is flat for half the fit window gets
   betas pulled towards 0, so R keeps some of the low-vol book and BTC it should have lost.
3. **One line reported next to R, judging nothing**: R's holdout Sharpe at 10 bps with the betas of the same pick fitted
   from 2023-02-12 to 2023-12-31. If it lies on the other side of a bar (0.3, or the kill at 0.1) the results file says
   so, and the registered R decides all the same.

## Trials

0 new trials: the same 4 books and R as registered on 2026-10-21; the line of point 3 is the same R read with another
fit window, chosen by the data's first day and before any return, and picks nothing.
