# FOMC drift: SPY around scheduled Fed announcements (pre-registration)

Pre-registered 2026-12-09, before the study's code and before any return around an FOMC date was computed. Idea 3 of
the Alpaca round of 2026-12-09; the owner asked for it ("Idee 3 vorregistrieren").

## Why

Lucca and Moench (2015, "The Pre-FOMC Announcement Drift") report that from 1994 to 2011 US stocks earned a large part
of their excess return in the 24 hours before scheduled FOMC announcements. Later work finds the drift weaker after
the paper. A trade on it is a few days a year with Alpaca's zero commission, so costs barely matter; the question is
whether anything is left from 2016 on. The lab tested the FOMC dates on BTC (`data_free_d2.md`, not significant) and
turn of the month and pre-holiday days in index ETFs (`turn_of_month.md`, failed), not FOMC days in SPY.

What was looked at before writing: the layout of the data only. `etf/ohlc/SPY.csv` (Date, Open, Close, AdjClose, Split:
Yahoo's daily bars, the cache `lab.experiments.overnight` fills; on the PC from 1993-01-29 to 2026-10-21, first and
last date only) and `lab/collect/macro_calendar.json` (FOMC statement days 2017 to 2027 with scheduled or unscheduled,
90 rows; its first and last row). No price was read.

## The data

- **SPY:** Yahoo's daily open and close through `lab.experiments.overnight`'s fetcher, refreshed when the study runs;
  open and close adjusted by the day's factor AdjClose / Close, so dividends do not show as returns.
- **FOMC dates:** the day the statement is released (the second day of a two-day meeting). 2017 on from
  `macro_calendar.json`. 1994-09-27 to 2016-12-31 collected from federalreserve.gov's historical FOMC pages
  (`fomchistorical<year>.htm`) into a fixed file `lab/collect/fomc_history.json` before any return is computed, each
  row with its source page. 1994-09-27 is where Lucca and Moench start (announcement times regular from then). Only
  scheduled meetings count; unscheduled meetings and conference calls are reported apart.
- **Selection window (picks the window):** 1994-09-27 to 2015-12-31.
- **Out of sample (judged):** 2016-01-01 to the data's last day.

## The windows (t = the FOMC day)

Four trials, one per window:

- **W1:** close of t-1 to close of t (the day before the statement and the statement itself; Lucca and Moench's daily
  version);
- **W2:** close of t-2 to close of t;
- **W3:** close of t-1 to open of t (the night before);
- **W4:** open of t to close of t (the day of the statement).

Each event's return is SPY's return over the window. The comparison is the same window on every other trading day
whose window touches no FOMC day. Costs: 5 bps a side, 10 bps a round trip per event (EQ2's half spread); 20 bps as
stress. **The judged window** is the one with the highest Welch t (events against other days, before costs) in the
selection window.

## The pass (out of sample, the judged window; all must hold)

1. the mean event return after 10 bps **above 0 with a t statistic of at least 2.0** (one sample, over events);
2. the mean event return before costs minus the other days' mean, **Welch t at least 2.0**;
3. the mean event return after 10 bps **above 0 in both halves**: 2016 to 2020 and 2021 to the data's end.

Also reported, not judged: all four windows in both periods (events, mean, median, share positive, t, Welch t), at
20 bps, the meetings with projections against those without, the unscheduled ones, each year's mean, and a sleeve that
holds SPY only in the judged window and cash at 0 % otherwise (CAGR, volatility, Sharpe, maximum drawdown, share of
days invested), beside SPY held.

## Why it could fail

- The drift was published in 2015; most later evidence says it shrank or vanished.
- About 85 events out of sample: an effect of the size the paper reports would show, a smaller one may not.
- Daily closes cannot reproduce the paper's 14:00 to 14:00 window; W1 includes the market's reaction to the statement,
  which can be large either way.
- For a German retail investor SPY is not buyable (PRIIPs); a UCITS S&P fund on Xetra closes at 17:30 CET, before the
  14:00 New York statement, so a real version would hold a different window. That is written beside the result.

## What follows from it

Pass: a pre-registration for a paper sleeve on Alpaca's paper account (SPY in the judged window, the dates from
`macro_calendar.json`; an autopilot only with the owner's yes), still no money. Fail: the record stays; no FOMC rule.

## Trials

Four trials, family hand, `hand:fomc_drift:<W1|W2|W3|W4>`, registered in R5 before the numbers (the run's registry
copy) and declared in trial_audit. The stress, projections, unscheduled and sleeve figures are reruns, not trials.

No number.
