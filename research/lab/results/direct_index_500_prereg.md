# Direct index at 500 USD: the same tracking book with a trade threshold (pre-registration)

Pre-registered 2026-12-09, before this study's code and before any of its returns were computed. The owner asked for a
follow-up of `direct_index` at a 500 USD start ("Folgestudie für den S&P-Index mit 500 $ Start vorregistrieren").

## What is already known (seen before writing)

`direct_index.md` (2026-12-09) failed on its rule 4 alone. Its pick, te 100 (long-only tracking weights on the top
100 members by 63-day dollar volume, monthly, filled at the next close, 5 bps a side), tracked SPY from 2016 at
2.23 % a year, +0.16 points a year, drawdown 33.2 % against 33.7 %. At a 100 USD start 69 % of its legs were under
Alpaca's 1 USD minimum (tracking 2.64 %, +0.19 points); at 500 USD 22 % (tracking 2.24 %, +0.13 points, drawdown
33.4 %, 87 names held). Those runs skipped a small leg after the fact; the book itself kept chasing every small
weight change each month (turnover 4.6 a year).

So this is not a fresh question. It asks whether a book that does not try to make small trades in the first place,
started at 500 USD, stays as close to SPY, and how much money it leaves idle. The book, the universe, the weights and
the window are fixed by `direct_index` and are not chosen again.

## The data

As `direct_index`: M9's point-in-time S&P 500 panel (`lab.experiments.equities_ranking`, downloaded fresh when the
study runs, to the data's last day), SPY from the same price file.

- **Before (picks the threshold, reported):** 2008-01-01 to 2015-12-31.
- **Validation (judged):** 2016-01-01 to the data's last day; the book starts with 500 USD in cash on 2016-01-01.

## The book

te 100 exactly as in `direct_index` (targets decided on each month's last trading day, filled at the next day's close,
5 bps a side), with one change in how a target is reached, at a start of 500 USD (the value moves with the book):

- **Threshold k:** a leg is traded only when its difference from the target is at least k % of the book's value at
  that fill. A smaller difference is left alone (the name keeps its drifted value).
- **Exits:** a name that is no longer in the target is sold in full, whatever its size. Whether Alpaca accepts
  closing a position worth under 1 USD is checked against its pages when the code is written and stated in the
  result; such exits are counted and reported either way.
- **Cash:** what is not invested stays as cash at 0 % and counts in the book's value.

Two trials, k = 0.5 % and 1.0 % (2.50 and 5.00 USD at the start). **The judged threshold** is the one with the lower
annualized tracking error in the before window, run the same way at 500 USD (ties: 0.5 %). The other is reported.

## The pass (validation, judged threshold, 500 USD, 5 bps; all must hold)

1. annualized tracking error against SPY **at most 3.0 %**;
2. the book's CAGR minus SPY's **at least -1.0 point a year**;
3. the book's maximum drawdown **at most 3 points deeper** than SPY's;
4. the book's average cash share (cash over value, over all days) **at most 2 %**.

Also reported, not judged: both thresholds in both windows (CAGR, volatility, Sharpe, maximum drawdown, tracking error,
correlation, turnover, cost a year, names held, orders a month on average and at most, average and largest cash
share), every order under 1 USD that the rule still sends (expected none above the threshold; exits are counted),
the judged book at 10 bps, a day late, and at a 1,000 USD start, each validation year's difference against SPY and the
five worst months.

## Why it could fail

- A threshold leaves weights off target for months: tracking can get worse than the 2.24 % already seen.
- Names entering with a small target are not bought; their weight sits in cash until the target grows, and cash
  drags against a rising SPY.
- Everything written beside `direct_index` still holds: single shares lose the German partial exemption for funds
  (Teilfreistellung), dividends are taxed in full, the US withholds 15 %, Alpaca's live accounts for German residents
  and the cost of the EUR to USD transfer are open.

## What follows from it

Pass: a pre-registration for a paper book of the judged rule at 500 USD on Alpaca's paper account (an autopilot only
with the owner's yes), and a short German memo against SXR8 through a savings plan after tax. Fail: the record stays
and SXR8 through a savings plan stays the lab's answer for the S&P 500.

## Trials

Two trials, family hand, `hand:direct_index_500:<k050|k100>`, registered in R5 before the numbers (the run's registry
copy) and declared in trial_audit. The stress, late and 1,000 USD runs are reruns of the judged book, not trials. The
six trials of `direct_index` stay counted there.

No number of this study.
