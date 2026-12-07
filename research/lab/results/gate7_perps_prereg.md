# Gate 7 for the perps paper books: pre-registration

Registered 2026-12-07, before any replay, correlation, cost ratio or restated return of this study was computed.
Context: `results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox
from 2026-07-01), the readiness ladder (`lab.ops.ladder`), W2's capital line (`results/weekly_capital_line_prereg.md`).
Code: `lab.paper.review_perps`, called by `lab.paper.review`. Write-up: `results/gate7_perps.md` (above the marker by
hand, below generated) and `results/gate7_perps.json` (the replay series the daily review reads). Nothing below may
change once the first number is in the write-up; a change is a new registration with a new name.

## Question

`lab.paper.review` (gate 7: 30 days, 30 rebalances, paper costs within 1.5x of the model, paper returns that move with
the backtest) covers tsmom and tsmom_regime only. The forward report says funding_carry and perps_neutral are "Ready
for the gate 7 review". For **m4_perps, perps_neutral, funding_carry and m4_hl_small**: is gate 7 pass, fail or not
yet, with which numbers and why; and what is each paper return at the costs C2's recorded order books charged?
Measurement only: no book, cost model, sizing, band, gate, live job, wallet or engine input changes.

## Gate 7 as `lab.paper.review` applies it today (no threshold is picked here)

- `MIN_DAYS, MIN_REBALANCES = 30, 30`: at least 30 days of record and 30 rebalances, a rebalance a journal row with
  `turnover > 0.01`.
- Costs: the sum of the journal's `paper_cost_bps` over the sum of its `model_cost_bps`, **fine at 1.5 or below**
  (`cost_ratio <= 1.5`), "too much" above.
- Returns: the Pearson correlation of the paper's daily returns with the backtest's on the same rows, the first row
  left out, computed only with **11 or more** rows that have both; **fine at 0.7 or above** (`corr >= 0.7`), "low"
  below.
- Verdict per book (the rule review.py's text implies, made explicit): **not yet** while days < 30 or rebalances < 30
  or the correlation cannot be computed (no replay, under 11 rows); then **pass** when the cost ratio is at most 1.5
  and the correlation at least 0.7, else **fail**, naming the condition that failed.

Two counting rules of the perps books, both already the forward report's (`forward_report.record_days`,
`forward_report.model_cost_bps`, from `results/m4_perps_forward_audit.md`): days of record are the distinct journal
dates (m4_perps ran three times on 2026-10-21), and m4_perps' rows booked at m4_residual's 41 bps model are restated
at its band's 8.8 bps (`MODEL_RESTATED`). The tsmom rows keep review.py's own count and stay unchanged (tested).

## Paper returns

Each journal's equity, the last row of a date, from 10,000. Row d after the row of date p is the paper return over the
UTC days p to d-1 (`perps_forward_beta.forward_rows`, the alignment checked on btc_gated there); the first row (the
entry) is left out of the correlation. A row covering more than one day (the book did not run: m4_perps and
perps_neutral 2026-11-06 to 11-09) is one row with the days compounded, never zero days.

## The backtest series: the band's replay run over the paper days only

For each book the code path that reproduces its stored band (the forward report's `--export-funding` replay matched
the bands within 5e-11), run on today's xs_daily panel `<data>/lab-cache/xs_daily_panel.parquet` cut at its last day,
over the decision days from the day before the book's first row (m4_perps, funding_carry, perps_neutral 2026-10-20;
m4_hl_small 2026-10-29) to the panel's last day, **starting from an empty book** as the paper book did. A decision day
t books its return on day t+1 (01:00 UTC fill), so the series is indexed by that UTC return day and compounded over
each journal row's days.

- **m4_perps**: M4L's series (`m4h.SERIES["m4_perps"]`): `m4h.simulate` with k 10, gross 1, the ideal account,
  Kraken's 5 bps taker plus DT1's spread proxy, Binance's funding, the base fill, among the 100 most liquid scored
  perps Kraken Futures lists on the fill day (`dt.kf_listings`).
- **m4_hl_small**: M4L's series (`m4h.SERIES["m4_hl_small"]`): the same with the 230 USD account (Hyperliquid's size
  decimals and 10 USD minimum), Hyperliquid's 4.5 bps taker plus the proxy, Hyperliquid's funding (Binance's where it
  has none), Hyperliquid's listing.
- **funding_carry**: FCS2's band case as `--export-funding` replays it: `m4_step2.carry_matrices` of the panel, F7 on
  Kraken's coins (`coin_listed`, `kraken_by_coin`), `xs_daily.book(F, s, 10, 3, 100, True)` at FCS2's 10 bps a unit
  traded, Binance's funding; net = gross + funding - cost.
- **perps_neutral**: PNS2B's band legs on the paper days at the band's 10 bps (BAND_COST) and Binance's funding: M4 =
  `m4_step2.m4_run(..., "m4_perps", ...)` on Kraken's coins, Carry = `m4_step2.carry_run` on Kraken's coins, LowVol =
  `m4_step2.lowvol_targets` / the sweep panel (`fam_common.load_panel`, vol 60d, top 50, beta-neutral, weekly) on
  Kraken's coins with a perp, the last weekly target before the first paper day taken on that day (the paper book's
  `lowvol` "rebalanced on 2026-10-19"). The book weights are the rule's own before 60 days of leg history
  (`perps_neutral.START_WEIGHTS`, M4 0.30, Carry 0.38, LowVol 0.32), set on the first day and on the first day of each
  month, drifting with the legs in between, a reweight charged 10 bps per unit of weight moved; PNS2B's ERC needs 60
  days of the three legs and the paper book has had fewer, so ERC does not apply on these days.
- **The scores** (M4 books and perps_neutral's M4 leg): reg7n's walk-forward as the band made it
  (`two_leads_t6b.reg7n_scores`: quarterly folds from `xs_daily.FIRST_TEST`, 8 days of embargo, `xs_daily.REG_PARAMS`),
  only the folds whose test quarter holds a decision day of the paper window (2026Q4: one fit on the panel's rows
  before 2026-09-23). The hourly bars, Hyperliquid's funding and the listings are read to the panel's last day
  (`m4h.CUT` and `m4h.LOCKBOX` set past it for this run only, the module's constants untouched).
- **The lockbox.** The paper days lie inside R6's lockbox (from 2026-07-01). The rows 2026-07-01 to 2026-09-22 enter
  only as the 2026Q4 fold's training rows and as the features' history (28 days, LowVol's 60 days), exactly as the
  walk-forward and the paper books use them; no return, Sharpe or other number of 2026-07-01 to the paper start is
  computed, shown or stored. This is not a lockbox look of any rule (A4's look is unchanged).

**Data holes are kept, not repaired.** The panel has no perp row on 2026-10-28 and 10-31
(`results/perps_forward_beta.md`); the replay runs on them as the band's rule would (no liquid set: the M4 books hold
nothing that day, carry's tranche is empty). The rows they touch are named.

**Check first.** On M4L's frozen panel (`m4l_panel.parquet`, its stamp checked) with its cached reg7n scores, the same
calls with the module's constants as they are must give m4_perps' and m4_hl_small's stored series
(`<data>/lab-cache/m4_perps_kraken.parquet`, `m4h_judged.parquet`) and FCS2's band (`results/funding_carry_step2.json`)
within **5e-11** a day. A book whose check fails or cannot run gets no replay and gate 7 "not yet (no replay)".
perps_neutral has no such check (PNS2B's band needs the point in time panel's refit); its M4 and Carry legs are the
same calls as the checked ones, its LowVol leg PNS2B's.

## Costs twice

1. **As booked against the model** (gate 7's ratio, above).
2. **As C2's recorded order books would have charged** (`results/m4_fill_c2.md`, its numbers, nothing recomputed):
   each row's paper cost restated as `turnover x (the venue's taker + C2's book cost per unit traded)`:
   - m4_perps: Kraken's 5 bps taker + **11.0 bps** (the book's own rebuilt orders, notional weighted, on Kraken's
     book at 05:15; the journal books 1.4 bps of Binance's half spread);
   - m4_hl_small: Hyperliquid's 4.5 bps taker + **1.3 bps** (the median at its own size, 11.5 USD); the paper
     orders' notional weighted 11.6 bps beside it as the dear reading, not judged;
   - funding_carry and perps_neutral (no orders of their own in C2): Kraken's 5 bps taker + **6.6 bps** (the mean
     at 500 USD, about their order size; the median 4.4 beside it).
   The C2 ratio is that restated cost over the same model cost; gate 7's verdict is stated a second time with it,
   the first verdict is the one that counts.

## Paper return at C2 cost and the weekly capital line

Each book's return restated row by row: equity x (1 - C2 cost) / (1 - booked cost), shown as a second line under the
booked one. W2's capital line (`lab.ops.weekly`: the lower end of the 95 % band of the mean daily return times 30,
180 EUR a month over it, nothing under 30 days of record) is computed on the journal's rows as booked and as restated,
both read with `weekly.lower_monthly` and `weekly.GOAL_EUR` (the rule itself is not changed and the page keeps reading
the forward report). The write-up says what the restatement would change: the monthly lower end and the capital
figure, or "keins" when the lower end falls to 0 or below.

## Where paper and backtest differ most

Per book the five rows with the largest |paper - backtest| in points, each with the reasons that are visible, in this
order: **panel** (a return day of the row has a decision day without perp rows in the panel), **gap** (the row covers
more than one day), **funding** (the journal's `funding_pct` against the replay's funding over the same days, named
when it is a third or more of the difference), **costs** (the journal's paper cost against the replay's cost on those
days, the replay's net less the same replay at zero cost, a third or more), **legs** (perps_neutral: the leg whose
start-weighted difference is largest, from the journal's `ret_<leg>_pct`), else "none visible (marks, timing,
targets)".

## Outputs and trials

`reports/paper_review/latest.md` and `.json` as today with four more rows (the replay from `results/gate7_perps.json`,
over the days it covers; later rows wait for the next replay run), `results/gate7_perps.md` and `.json`. The replay is
heavy (`flock <heavy lock> python -m lab.paper.review_perps --replay`); the daily review only reads.

**No trial**: no new rule, no parameter, no variant; the replay is each band's rule on days the paper book already
trades, the gate's thresholds are review.py's. R5's registry does not change (declared 0 in `lab.ops.trial_audit`).
