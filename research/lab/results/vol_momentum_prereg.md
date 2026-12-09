# Vol-managed momentum: the 50 strongest S&P 500 stocks with risk control (pre-registration)

Pre-registered 2026-12-09, before the study's code and before any return of the new books was computed. Idea 5 of the
Alpaca round of 2026-12-09 ("Vola-gesteuertes 12-1-Momentum, Top 50 Einzelaktien"); the owner asked for it ("Idee 5
vorregistrieren und rechnen").

## Why

Stock momentum (the return from 12 months to 1 month ago) is one of the best documented anomalies, but it crashes
hard in rebounds (2009). Barroso and Santa-Clara (2015, "Momentum has its moments") and Moreira and Muir (2017) report
that scaling the momentum book by its own recent volatility keeps most of the return and removes most of the crashes.
A long-only version with 50 names suits Alpaca's fractional shares at zero commission and trades once a month.

**What is already known:** M9 (`equities_ranking.md`) ran plain 12-1 momentum, top 50 by equal weight, weekly, as a
baseline on the same panel. From 2016 it made a Sharpe of 0.72 against SPY's 0.88. So the plain book's out-of-sample
result has been seen, and the plain trial below is no fresh test. The new parts are the monthly rebalancing, the
inverse-vol weights and the volatility scaling. What was looked at before writing this file: M9's and X16's result
pages and the code of `direct_index` and `equities_ranking`. No return of a scaled or inverse-vol book was computed.

## The data

- **Stocks:** M9's point-in-time S&P 500 panel (`lab.experiments.equities_ranking`: split and dividend adjusted
  closes, membership with the dead names, SPY in the same file), from 1998-06-01, fetched fresh when the study runs.
- **Selection window (picks the book):** 2000-01-01 to 2015-12-31.
- **Out of sample (judged):** 2016-01-01 to the data's last day.

## The books

On each month's last trading day t, among the members at t with a price on each of the last 252 days:

- **signal:** the close of t-21 over the close of t-252, minus 1 (12-1 momentum);
- **names:** the 50 with the highest signal;
- **weights** (two choices): **ew**, equal; or **iv**, proportional to 1 / (the name's daily standard deviation over
  the last 63 days);
- **scaling** (two choices): **raw**, fully invested; or **vs**, the weights times an exposure of
  min(1, 15 % / σ), where σ is the annualised standard deviation of the chosen 50 names at their new weights over the
  last 126 days (the book's own recent risk, point in time). The rest is cash at 0 %. No leverage.

Filled at the next day's close, 5 bps a side on every traded dollar (10 bps as stress), held to the next rebalance.
Four trials: ew raw, ew vs, iv raw, iv vs. **The judged book** is the one with the highest Sharpe (daily, after
costs) in the selection window.

## The pass (out of sample, the judged book, 5 bps a side; all must hold)

1. the book's **Sharpe at least SPY's** over the same days;
2. the book's **maximum drawdown at most SPY's**;
3. the book's **Sharpe at least SPY's in both halves**: 2016 to 2020 and 2021 to the data's end.

Also reported, not judged: all four books in both periods (CAGR, volatility, Sharpe, maximum drawdown, information
ratio and tracking error against SPY, average exposure, turnover and cost a year), the judged book at 10 bps and filled
a day late, each year against SPY, the worst months, and a block bootstrap (20-day blocks, 2,000 draws) of the
out-of-sample Sharpe difference to SPY.

## Why it could fail

- Plain momentum already trailed SPY's Sharpe from 2016 (M9); scaling has to close that gap and more.
- Long-only momentum is mostly market beta; the published gains of scaling come largely from the short leg and from
  2009, which falls in the selection window.
- Out of sample is a strong market for mega caps, a high bar for any book that is not cap weighted or sits in cash.
- For a German retail investor single US shares are buyable, but there is no partial exemption, and every monthly
  sale realises gains. That is written beside the result.

## What follows from it

Pass: a pre-registration for a paper book on Alpaca's paper account (the judged book; an autopilot only with the
owner's yes), still no money. Fail: the record stays; the S&P 500 stays a savings plan.

## Trials

Four trials, family hand, `hand:vol_momentum:<ew_raw|ew_vs|iv_raw|iv_vs>`, registered in R5 before the numbers (the
run's registry copy) and declared in trial_audit. The stress, late, bootstrap and yearly figures are reruns, not
trials.

No number.
