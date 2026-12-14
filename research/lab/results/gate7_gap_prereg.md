# Gate 7 gap of the perps books: pre-registration

Registered 2026-12-14, before any number of this study was computed. Context: `results/review_2026-10-27.md`
(sections 2 and 3), R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to
2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox from 2026-07-01), the readiness ladder (`lab.ops.ladder`),
gate 7 as `results/gate7_perps_prereg.md` registered it. Code: `lab.paper.gate7_gap` on `lab.paper.review_perps`'s
replay. Write-up: `results/gate7_gap.md` (above the marker by hand, below generated) and `results/gate7_gap.json`.
Nothing below may change once the first number is in the write-up; a change is a new registration with a new name.

## Question

`reports/paper_review/latest.md` says gate 7 fails on the daily correlation for m4_perps (0.36, paper +28.1 %
against the replay's +12.0 %), funding_carry (0.41) and perps_neutral (0.59): "low: find out why before going
further". `results/gate7_perps.md` named candidates (thin coins crashing or doubling between the replay's 01:00 fill
and the later paper run: PORTAL and WLFI on 2026-11-28, STRK on 12-05; a panel hole on 11-30) but measured none.
For these three books, per journal row: which part of paper minus replay comes from what? Measurement only: no book,
rule, cost model, sizing, band, gate, live job, wallet or engine input changes. m4_hl_small (it tracks, 0.75) is not
part of the question.

## The rows

Gate 7's own rows (`review_perps.journal`, `spans`, `over`): the journal's last row of a date, row d after the row of
date p is the paper return over the UTC days p to d-1, the first row left out, a row of several days compounded as one.
The replay is `review_perps.replay` run in this study on today's xs_daily panel exactly as the job runs it (its check
on M4L's frozen panel first: m4_perps and FCS2's band within **5e-11**; a book whose check fails gets no
decomposition), over every paper row it covers. The stored replay (`results/gate7_perps.json`) is compared with it on
the days both hold (largest daily difference reported, not a gate).

## The components, each the swap of one input of the replay for the paper book's own, in this order

The swaps are made one after another, each on top of the ones before, so the parts add up to paper minus replay per
row exactly (points of equity, the row's replay compounded over its days):

- **(a) fill time.** The replay's weights of each fill held from the paper run's time instead of the fill hour
  (01:00 UTC; perps_neutral's LowVol leg 00:00, the sweep panel's close), both priced on the stored Binance bars: the
  coin's 1-minute close of the minute holding the time where `<data>/hist/binance_spot/klines_1m` has it, else the
  1-hour close nearest the time (`klines_1h`). The paper run's time: the `generated_ms` of the book's dated signal of
  that date (`<data>/signals/<book>/<date>.json`, written by the same run as the journal row; the journal itself holds
  no time but m4_perps' `entry_hour_utc`), else the job's last successful run of that date in `<data>/_ops/runs`,
  else 01:00. A row of several days: the first day from the paper's time, the inner days at the same time of day, the
  last up to the next paper time. (a) = the replay's weights at the paper times minus the same weights at the fill
  hours, both on the bars. A coin without a bar at either time keeps the panel's day return (no timing part); the
  weight share priced that way is reported.
- **(b) target weights.** The paper book's own weights (the dated signal's targets, the journal's `weights` where a
  signal is missing) instead of the replay's, both at the paper's times on the bars. (b) is split in two and reported
  as two parts: **(b1) panel hole**, the rows whose days include a decision day without perp rows in the panel
  (`replay["holes"]`, today 2026-10-28, 10-31, 11-30), and **(b2) targets**, every other row (different coins or sizes:
  the paper's own retrain, its signal age, the listing). Listed beside them: the panel holes, and per row the coins
  the paper holds that the replay's panel has no row for on that day (missing coins) with their weight.
- **(c) marks source.** The paper's own gross return (m4_perps and funding_carry: the journal's `gross_ret_pct`;
  perps_neutral, whose journal books price and funding as one `ret_pct`: that less the Binance funding its signal's
  weights earn over the row from `<data>/hist/binance_um/funding`, the rows `m4_ls.settled_funding` books) instead of
  its weights on the bars, plus the replay's gross on the panel instead of its weights on the bars at the fill hour.
  It holds the mark source (Binance USD-M mid against the spot bar), drift inside a row and the compounding of a
  multi-day row.
- **(d) funding.** The paper's funding over the row (`funding_pct`; perps_neutral: the funding above) instead of the
  replay's over the row's days (`fund`, received positive; perps_neutral: each leg's funding at the replay's book
  weights).
- **(e) costs.** The paper's booked cost of the row (`paper_cost_bps`) instead of the replay's cost model over the row's
  days (`cost`, the replay less the same replay at zero cost; perps_neutral: each leg's at the book weights plus the
  reweight's 10 bps). Beside it, not in the sum: the same swap at C2's recorded books (`review_perps.c2_bps`:
  turnover x (Kraken's 5 bps taker + 11.0 bps for m4_perps, 6.6 bps for the other two), `results/m4_fill_c2.md`).
- **Unexplained**: what is left, the paper's equity step less its gross plus funding less its cost (the journal's own
  arithmetic: rounding, a perp closed at its last mark, the cost taken from the equity after the return).

## Measures per book

- Each part's **share of the cumulative difference**: its sum over the rows over the sum of paper minus replay over the
  rows (the shares add to 1; the compounded totals of paper, replay and the replay after (a) beside them).
- Each part's **share of the tracking variance**: cov(part, paper - replay) / var(paper - replay) over the rows (adds
  to 1).
- The daily correlation with the paper after each swap (the replay, then after (a), (b1), (b2), (c), (d), (e)).
- The **ten largest rows** by |paper - replay| with each part and the largest part named as the reason, the holes and
  missing coins of that row.
- **Does the paper's lead survive (a)?** The compounded paper return against the compounded replay after (a): the lead
  survives when paper is still above it.

## The decision rule (fixed now)

A part **explains** the gap when adding it lifts the daily correlation with the paper to **0.8 or more** (from under
0.8 before it), or when it removes **at least half of the cumulative difference** (its share 0.5 or more, the sign of
the difference). What no part explains is named **unexplained** with its size (points and share). The plain sentence
per book says whether its paper lead (or gap) over the replay is **timing** (a), **a data hole** (b1), **targets**
(b2), **marks** (c), **funding** (d), **costs** (e) or **unexplained**, naming every part that explains and the size of
what is left. A large (c) is reported with the weight share the bars could not price, since a coin priced on the panel
moves its whole timing into (c).

## Outputs, job, trials

`results/gate7_gap.md` and `.json` (`python -m lab.paper.gate7_gap`, heavy: `flock <heavy lock>`; reads only, the
scores and bars cached under `<reports>/paper_review`). A weekly job in `research/ops/jobs.yaml` refreshes the replay
gate 7 reads (`python -m lab.paper.review_perps --replay`, Sunday night, heavy lock), so the daily review judges
current rows. Tests on a small fixture (a day with a late fill, a day with a panel hole).

**No trial**: no variant picks anything, no parameter is chosen, the replay and the paper books are what already runs;
R5's registry does not change (declared 0 in `lab.ops.trial_audit`).
