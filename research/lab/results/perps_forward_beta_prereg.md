# The perps long/short paper records split into market exposure and residual: pre-registration

Pre-registered 2026-11-30, before the code that fits and before its first run. From the review
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`),
R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox from 2026-07-01) and the readiness
ladder (`lab.ops.ladder`). Paper only: nothing a live bot, a wallet or the engine reads changes; the capital rule and
the weekly page stay as they are.

## Why

`reports/forward/latest.md` puts m4_perps at about +20 % in 35 days, perps_neutral +11 %, funding_carry +10 %,
m4_hl_small +7.5 % and picks_ls_v2 +18 %, while BTC fell about 29.6 % over the same weeks. The weekly page turns the
m4_perps record into "2.983 EUR for 180 EUR a month". A book that is market-neutral on paper but still leans short,
is short high beta or long low vol earns exactly such a record in a crash, and none of it is the model's. This study
asks how much of each record is exposure to the market and to known factors, and how much is left.

## Books and windows

| book | forward record | its backtest series |
|---|---|---|
| m4_perps | `<data>/paper/m4_perps/journal.csv`, 2026-10-21 on | M4L: `<data>/reports/forward/backtest/m4_perps.json` (frozen panel, decision days 2024-01-01 to 2026-06-28) |
| m4_hl_small | `<data>/paper/m4_hl_small/journal.csv`, 2026-10-30 on | M4L: `<data>/reports/forward/backtest/m4_hl_small.json` (the same) |
| perps_neutral | `<data>/paper/perps_neutral/journal.csv`, 2026-10-21 on | M4S2's tested series, `results/m4_step2.json` `oos_returns` (one close late, return days 2024-01-02 to 2026-06-29) |
| funding_carry | `<data>/paper/funding_carry/journal.csv`, 2026-10-21 on | none stored: rebuilt here as the paper rule runs (F7, 10/10, three 3-day tranches, the 100 most liquid perps Kraken Futures lists that day, funding both ways, 10 bps per unit of turnover, `xs_daily.book`) on M4L's frozen panel `<data>/lab-cache/m4l_panel.parquet`, decision days 2024-01-01 to 2026-06-28 |
| picks_ls_v2 | `<data>/paper/picks_ls_v2/journal.csv`, 2026-10-07 on | none: no daily backtest series on disk (its forward band is the approximate one from its report's CAGR and volatility), left out |

Forward window: each book's first journal date to the row of 2026-11-30, whose run (05:15 to 06:15 UTC) closes the
last full UTC day the panel holds, 2026-11-29. The equity is the journal's `equity`, the last row of a date, from
10,000. Row d with the previous row on date p covers the UTC days p to d-1 (19 of each day's 24 hours fall into the
run to run interval; the rest is a stated limit, not corrected); a row after missing dates (m4_perps 11-04 to 11-10)
is one observation over its days, every regressor compounded over the same days. The first row (entry, its cost) is
in the record and not in the regression. Backtest: a decision day t's return is matched to UTC day t+1 (M4L fills at
01:00 of t+1); M4S2's series is on its return days. All of it is in R6's validation window; no lockbox look is made
for any rule and no rule is judged for promotion.

## Regressors

Built only from data on disk, no download: the daily panel `<data>/lab-cache/xs_daily_panel.parquet` for the forward
window and M4L's frozen panel for the backtests, each coin's close to close UTC return `ret`.

1. **BTC**: BTCUSDT's daily return.
2. **U, the book's own universe**: the equal-weight return on day t of the N most liquid eligible perps by `perp_adv28`
   at the close of t-1, among the coins the book's venue lists on day t (T12b's listing history
   `<data>/free/perps_all/<venue>/listings.json`, read as `lab.experiments.reachable_venues_t12`): Kraken Futures for
   m4_perps, funding_carry and perps_neutral, Hyperliquid for m4_hl_small, N 100; picks_ls_v2 the 50 most liquid
   Binance perps, no venue cut.
3. **LV, low vol minus high vol of that universe**, built as `results/funding_carry.md`'s low-vol book of the same
   shape: long the 10 lowest 28-day volatility, short the 10 highest, half the capital a side, three overlapping 3-day
   tranches (`xs_daily.book`), price return only (no costs, no funding), scores at the close of t-1.

If a regressor cannot be built from local data for a series it is left out of that series' fits and the result says
so.

## Method

Per book and series, three OLS fits with an intercept per day (the intercept's column is the number of days the row
covers, so a row over 6 days carries 6 days of alpha):

- (a) y on BTC: the beta to BTC;
- (b) y on U: the beta to its universe;
- (c) y on BTC, U - BTC and LV: the judged fit. Its intercept is the residual.

Reported per fit: the betas, the residual return over the window (the daily intercept times the days), R squared,
and the record at zero beta: (1 + the first row's return) times the product over the rows of (1 + y - the fitted
exposure), minus 1, for (a) and (c). The exposure part is the record minus the zero-beta record.

Band: a circular moving block bootstrap of the rows (block 5 rows forward, 20 days backtest), 2,000 draws, seed
20261130, every fit refitted on each draw; 5 % and 95 % of the residual return over the window and of each beta.

## Reading rules (fit c, forward)

- **"not explained by exposure"**: the residual band's 5 % above 0.
- **"worse than its exposure"**: the residual band's 95 % below 0.
- otherwise **"explained by exposure"** when the record is above 0 and the exposure part is at least half of it;
  **"too short to tell"** when not.
- A book **leans short** when fit (a)'s BTC beta band lies below 0, **leans long** when it lies above 0.
- **Backtest against forward**: a beta "matches" when the backtest's point estimate is inside the forward band of the
  same beta (5 % to 95 %), else "differs". Shown per beta of fits (a), (b) and (c).
- **Capital line**: when a book's verdict is not "not explained by exposure", the result writes a proposal for the
  owner (the capital line from the residual's band instead of the record); the rule and the page are not changed here.

## Trials

One per book and series, each set of three fits counted once: 5 forward and 4 backtest, 9 in R5's registry, family
hand, counted only (no Sharpe, no variance), ids `hand:perps_forward_beta:<book>:<forward|backtest>`, registered
before the first number. No number is written here.
