# Gate 7 gap of m4_hl_small: pre-registration

Registered 2026-12-25, before any number of this study was computed. Context: `results/review_2026-10-27.md`
(sections 2 and 3), R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to
2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox from 2026-07-01), the readiness ladder (`lab.ops.ladder`),
gate 7 as `results/gate7_perps_prereg.md` registered it, the split of the other three books in
`results/gate7_gap_prereg.md`. Code: `lab.paper.gate7_gap --hl` on `lab.paper.review_perps`'s replay. Write-up:
`results/gate7_gap_hl.md` (above the marker by hand, below generated) and `results/gate7_gap_hl.json`. Nothing below
may change once the first number is in the write-up; a change is a new registration with a new name.

## Question

`results/gate7_replay_fix.md`: m4_hl_small's daily correlation with its replay fell from 0.757 on the 34 old rows to
0.671 on all 50 (0.70 needed). The 16 rows since then did it, the widest 2026-12-07 (paper +0.8 %, replay +5.5 %),
12-18 (+0.6 %, -2.8 %) and 12-21 (+0.1 %, -3.2 %); why was not looked into. Per journal row: which part of paper minus
replay comes from what? Measurement only: gate 7's rule and limits, the book, its orders, cost model, sizing, live
programs, wallets and engine inputs do not change.

Known before this text, from the book's own files and no return computed from them: the orders files name the decision
day of each run (mostly the run's day less two, the replay decides on the day less one); the journal's
`orders_skipped` is 0 or 1 to 12-08 and 12 to 19 on the days the account is above 250 USD; one fit of the book is
archived (decision day 2026-12-18).

## The rows

Gate 7's own rows (`review_perps.journal`, `spans`, `over`), as in `results/gate7_gap_prereg.md`, over every row the
replay of this run covers. Two readings, each with every measure below: **all rows**, and **the rows from 2026-12-06**
(the rows whose return days begin on 2026-12-06 or later, so the row dates from 12-07: the 16 of the question and those
the panel covers since). The replay is `review_perps.replay` run in this study on today's panel exactly as the job
runs it, its check on M4L's frozen panel first (5e-11; a failed check: no decomposition). It is compared with the
stored `results/gate7_perps.json` on the days both hold (reported, not a gate).

## The paper book's own numbers

- **Run time**: the job's last successful run of that date in `<data>/_ops/runs` (`paper-m4-hl-small`; the book writes
  no signal), else 06:00 UTC.
- **Positions**: the journal holds no weights. The units held after each run are the sum of the orders in
  `<data>/paper/m4_hl_small/orders/<date>.json`, a coin in the journal's `gone` dropped. Check: the units after the
  last run equal `state.json`'s (1e-9 relative) and the number of coins equals `held` on every row; a row that fails is
  named and has no paper weights.
- **Target**: the units held plus the units of the run's skipped orders (`skipped` in the same file).
- **Weights**: units x the coin's price on the bars at the run (a k coin is 1,000 of the spot coin; without a bar the
  price of the coin's last own order) over the account's `equity_usd` after the run.

## The components, in this order

One input of the replay swapped for the paper book's own after another, each on top of the ones before, as registered
in `results/gate7_gap_prereg.md`, so the parts add up to paper minus replay on every row exactly:

- **(a) fill time**, **(b1) panel hole**: as registered there (the replay's fill 01:00 UTC; the bars are Binance spot).
- **(b2) targets**, every row that (b1) does not take: the paper's **target** instead of the replay's weights, split
  into four, each a run of the replay's own account (`m4h.simulate`: 230 USD, k 10, Hyperliquid's coins, the 10 USD
  minimum) from the same first day with one more input swapped, its weights priced at the paper's times on the bars:
  - **(b2h) after a hole**: a decision day without perp rows keeps the scores and volumes of the day before it. The
    replay as it is sells everything on such a day and buys a new book the day after; the rank buffer then carries that
    new book on, beyond the rows (b1) takes.
  - **(b2a) signal age**: each run decides on the paper's decision day (`decision_day` in the orders file); a day
    without a run keeps the last run's.
  - **(b2m) model**: the runs whose fit is stored (`<data>/models/m4/m4_hl_small_reg7n_<day>.json.gz`, the current one
    in `<data>/lab-cache`), matched by the journal's `model_trained`, score with that fit instead of the replay's
    quarterly refit. On every other run the part has no stored fit and nothing is swapped; the days are listed.
  - **(b2r) rest**: the paper's target less the last of these: the fits that are not stored, the book's own past
    (the buffer keeps what it holds), the panel's history as it was on the day, the 250 USD sizing cap, rounding.
- **(s) orders not sent**: the units held instead of the target (the orders under 10 USD in `skipped`). On every row,
  also the ones (b1) takes. The replay has the same minimum; its own skipped orders are inside its weights.
- **(c) marks**, **(d) funding**, **(e) costs**: as registered there, with the journal's `gross_ret_pct`,
  `funding_pct` (Hyperliquid's hourly funding) and `paper_cost_bps` against the replay's; (e) at C2's recorded books
  beside it (4.5 bps taker + 1.3 bps). (c) holds Hyperliquid's mid against the Binance spot bar.
- **Unexplained (u)**: what is left, shown on every row and in every table.

## Beside the parts, not in the sum

- **The fits that are not stored, built again.** The book fits every 7 days on all rows whose label is known; the replay
  uses one fit for the whole quarter. Each missing fit is made again with the book's parameters on today's panel, on
  the rows to its day less 8 (the stored fit's own `last_label_day`), and (b2m) and (b2r) are given a second time with
  them. These are not the fits the book used: the panel's history changed since. How near they come is measured on
  the stored day: the rank correlation of the scores of the rebuilt and the stored fit, and the shared names of both
  ends. This figure never enters the rule.
- **One step of the rule.** Per run: the buffer rule on today's panel from the paper's own holdings before the run, on
  its decision day with its fit (stored, else rebuilt): how many of the paper's target names it gives again. Near all:
  the rest is the book's own past; far fewer: it is the panel or the fit.

## Measures and the decision rule (fixed now, those of `results/gate7_gap_prereg.md`)

Per reading: each part's points, its share of the cumulative difference, its share of the tracking variance and the
correlation with the paper after it; the ten largest rows with each part and the largest named; 2026-12-07, 12-18 and
12-21 one by one, each with its largest coins (weight difference x return).

A part **explains** the gap when adding it lifts the daily correlation with the paper to **0.8 or more** (from under 0.8
before it), or when it removes **at least half of the cumulative difference** (what is left after it at most half of
it in size: a share of 0.5 to 1.5). The four parts of (b2) are read by the same rule one by one. What no part explains is named
**unexplained** with its size.

## Outputs, checks, trials

`python -m lab.paper.gate7_gap --hl` (heavy lock; reads only; scores and bars cached under `<reports>/paper_review`, a
scratch folder here). Run once. The other three books: the code before and after this change on the same panel and
journals must give the same results to the digit. Tests on hand-built rows: the skipped orders, the signal age, the
sum on every row. The write-up closes with one proposal in words; nothing of it is applied.

**0 trials**: no variant picks anything, no parameter is chosen, the replay and the paper book are what already runs;
R5's registry does not change (declared 0 in `lab.ops.trial_audit`).
