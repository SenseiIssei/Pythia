# Split drift: S&P 500 stocks in the year after a stock split (pre-registration)

Pre-registered 2026-12-09, before the study's code and before any return of these books was computed. Idea 8, the
third of the second Alpaca round; the owner asked for it ("Idee 8 vorregistrieren und rechnen").

## Why

Ikenberry and Ramnath (2002, "Underreaction to Self-Selected News Events: The Case of Stock Splits", Review of
Financial Studies 15) report a drift of 9 % in the year after a split is announced; Ikenberry, Rankine and Stice (1996)
had 7.9 %. The reason given is that managers split when they are confident and the market is slow to believe them. A
working paper on 1975 to 2011 (Auckland, 2017) finds about 5 % a year, falling to 3.3 % in one specification, and calls
it hard to exploit. The rule is long-only, trades little and uses single US shares, which a German retail investor may
buy. The lab has not tested it.

What was looked at before writing: the split entries of M9's price file among the members, per year, with their ratios,
and how many members have one in the last 252 sessions at each month's end. Two things follow from that. The file
enters spin-offs as splits with odd ratios (ABT 2.084 in 2013), so a ratio test is needed. And splits became rare: 70 to
100 a year among members before 2000, about 30 a year in 2004 to 2006, about ten a year since 2009, with one to
fifteen names a month inside the year after their split. No return was computed.

## The data

M9's point-in-time S&P 500 set (`lab.experiments.equities_ranking`): adjusted closes, membership with the dead names,
SPY, and the split column; from 1996-06-01, fetched fresh when the study runs. Names whose series ends keep their last
price (no delisting returns). The file has the day the split takes effect, not the day it is announced, which is
usually some weeks earlier. The jump on the announcement is therefore not in this test, only the drift after it.

## The book (one trial, no choice to make)

Decided on the session before each month's last one (t-1), filled at the month's last close (t), held to the next
month's last close.

- **a split:** a ratio of at least 1.5 that is a multiple of one half (3 for 2, 2 for 1, 3 for 1 and so on; spin-offs
  and stock dividends are out, reverse splits too). Two share classes of one company count as two names.
- **split names:** the S&P 500 members at t-1 with a price on each of the last 252 days and a split that took effect in
  the last 252 sessions up to t-1.
- **the benchmark A:** all members with a price on each of the last 252 days, equal weight.
- **the book D:** each split name at 10 % of the book, or at 1/n when there are more than ten; the rest is held in A. So
  a month with one split name is not a bet on one stock, and a month with none is A.

Costs: 5 bps a side on every traded dollar (10 bps as stress), in D and in A.

There is no selection window, because there is nothing to select. **Judged: 2003-01-01 to the last full month**, the
years after the paper. That is ten years more than ideas 6 and 7 used, because the events are so few. 1998 to 2002 is
reported beside it.

## The pass (2003 on, 5 bps a side; all must hold)

1. the mean monthly return of D minus A, both after costs, **above 0 with a t statistic of at least 2.0** (one value a
   month);
2. that mean **above 0 in both halves**: 2003 to 2014 and 2015 to the end;
3. D's **Sharpe after costs at least SPY's** (daily returns, cash at 0 %).

If 1 and 2 hold and 3 does not, the verdict is still FAIL, and the result says that the effect is there.

Also reported, not judged: D minus A before costs, at 10 bps, and with D filled one session later; the split names
against their momentum twins before costs (for each split name the ten other members nearest to it in 12-month return,
because companies split after a strong year and a pass could be plain momentum); rule 1 without the one name that helped
most; the same from 2013 on; names held, turnover and cost a year; CAGR, volatility, Sharpe and maximum drawdown of D, A
and SPY; each year; the largest moves held; and a rough after-tax CAGR for a German private investor as in
`dividend_month_prereg.md`.

## Why it could fail

- Known since 1996; the later estimate is half the first one.
- The announcement comes before the effective day, and part of the drift may be over when the book buys.
- Few names: with three to fifteen at a time the result hangs on a handful of stocks. The published 9 % a year would
  reach a t of 3 or so, half of it would not reach 2. A FAIL on rule 1 alone is weak evidence against a small effect.
- Companies split after large gains; what is left may be momentum, which failed here (`vol_momentum`).

## What follows from it

Pass: a pre-registration for a paper book on Alpaca's paper account (an autopilot only with the owner's yes), still no
money. Fail: the record stays; no split book.

## Trials

One trial, family hand, `hand:split_drift:D`, registered in R5 before the numbers and declared in trial_audit. The
stress, late, gross, twin, leave-one-out, from-2013 and after-tax figures are reruns, not trials.

No number.
