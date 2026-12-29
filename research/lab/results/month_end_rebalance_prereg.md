# Against stocks or bonds in the last week of a month, after one has run ahead (pre-registration)

Registered 2026-12-29 and committed alone, before the study's code and before any return. Context: `results/review_2026-10-27.md`
(sections 2 and 3), R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31,
validation 2024-01-01 to 2026-06-30, lockbox from 2026-07-01), the readiness ladder (`lab.ops.ladder`). Code, written after this
file: `lab.experiments.month_end_rebalance`, the second program `lab.experiments.month_end_rebalance_check`. Result:
`results/month_end_rebalance.md` and `.json`. Nothing here may change once a return is known. No download, key, order or book.

## Question

Pension and balanced funds hold fixed shares of stocks and bonds and restore them near the end of the month. When stocks have beaten
bonds they must sell stocks and buy bonds, whatever the price, on days everybody knows (Harvey, Mazzoleni and Melone, "The Unintended
Consequences of Rebalancing", 2025). Is whoever takes that side a few days early paid for it, after costs?

## What is known

- `turn_of_month` (failed) held SPY, QQQ or IWM over fixed days whatever had happened before. From 2016 SPY made 19.2 bps on the
  last session but one, 1.1 on the last, 13.6 on the first of the new month and 5.0 on all days outside its windows. So **two of the
  four sessions held here are known, without the condition on the gap, and SPY rose on them**. That speaks against a rule that is
  short SPY more often than long. The sign here comes from the month's own gap, both legs are held, and the days lie before the turn.
- `rebalance_r8` rebalances the lab's own BTC, ETH and gold and says nothing about this.
- No return of SPY less IEF, no gap and no month of this rule has been computed. Looked at: the two files' first and last dates, that both
  hold the same sessions from 2002-07-30 to 2026-06-30, and those dates against the calendar below.

**Expected: a fail, for lack of power if nothing else.** Four sessions of SPY less IEF should swing by roughly 2 to 3 % (stocks near 19 % a
year, ten year bonds near 7 %, round figures from memory). Over 286 months the standard error of the mean is then 12 to 18 bps,
so t above 3 needs about 35 to 55 bps a month after costs. The 15 bps of condition 1 will hardly be what decides.

## Data

`<data>/etf/daily/SPY.csv` and `IEF.csv`: adjusted closes, dividends in them (the short leg pays them, the long leg gets them). Each file is one
download, so its adjustment is of one piece. **No row from 2026-07-01 on is read.**

## The calendar

Which session is the sixth last comes from the exchange's published calendar: weekdays without the NYSE's holidays by its rules
(`lab.collect.xstocks.us_holidays`), Juneteenth from 2022 on, never from the days the file has. Closures nobody could plan are not in it. There
were six: 2004-06-11, 2007-01-02, 2012-10-29 and 10-30, 2018-12-05, 2025-01-09. Everything else in the file agrees with it. A planned
day on which the exchange stayed shut takes the next session's close. That happens once, at a fill of the placebo (2025-01-09).
In October 2012 the storm's two days lie inside the held window: decided 10-24, filled 10-25, closed 10-31, as planned.

## The rule, no variants

For every month from 2002-09 to 2026-06, 286 months:

1. **Gap**: at the close of the month's sixth last planned session, SPY's return less IEF's since the last close of the month before.
2. **Side**: gap above 0: short SPY and long IEF; below 0: long SPY and short IEF; exactly 0: nothing, the month counts as 0.
   Equal notional, no change on the way.
3. **Fill** one close late: at the fifth last session's close. **Out** at the month's last close. Four sessions are held.

**All numbers are bps of one leg's notional**, simple returns from fill to exit. On the capital of both legs they are half.

**Costs**: 5 bps a side on each leg (EQ2's measured half spread), four fills, 20 bps a month; 0.5 % a year on the short leg for the calendar days
between fill and exit, over 365. 2 and 10 bps a side are reported. No interest on cash or on the short's proceeds.

## Placebo

The same rule on a window of the same length in the middle of the month: M is the last planned session on or before the 15th. Decided at the
fifth session before M, filled at the fourth before it, closed at M's close; the gap since the close of the M of the month before. Same months, same
costs. **Month-end less placebo** is the difference of the two nets of the same calendar month, 286 pairs.

## Judged, all needed, at 5 bps a side

1. mean net above 15 bps a month;
2. t over months (mean over its standard error) above 3;
3. mean net above 0 in both halves (2002-09 to 2014-07 and 2014-08 to 2026-06, 143 months each) and in the months from 2016-01 on;
4. mean net above 0 without the three best months;
5. month-end less placebo: mean above 0 with t above 2 (one sample, over the pairs).

The DSR over the whole registry is reported (`metrics.dsr` on the book's daily returns, days without a position as 0), not judged.

**Pass**: a proposal for a paper book on Alpaca under its own registration, nothing more. **Fail**: the idea ends; no other day, fund or threshold is tried.

## Reported, never judged

- **Does it come back?** The same position from the month's last close over the first five sessions of the next month, before costs. Without
  2026-06, whose five sessions lie in the lockbox: 285 months.
- Quarter ends against the other months; gaps whose size is above against below the median size of all months.
- Each leg alone, before costs and at 10 bps a round trip (borrow when short).
- **Without the funds' own drift**: from each leg's return its fund's mean daily return (all sessions from 2002-09-03 to 2026-06-30) times the
  sessions held is taken off; and, more strictly, the fund's mean over these 286 windows, which leaves only what the sign adds.
- R6's two windows, the years, the share of months short SPY, the best and worst months, 2 and 10 bps, before costs.

## Checks

- **Leak**: `lab.leak.check` on gap and side, cut at decision days and at the session before. A leak: the run stops without a number.
- **Tests** on made-up closes: the calendar (Good Friday at a month's end, Juneteenth, the storm), dates, side, fill, costs, placebo, each condition,
  a leaking version turns the check red, nothing from 2026-07 on is read.
- **A second program** without shared code, with the calendar taken another way (the file's own sessions plus the six closures), must give the same months:
  dates, side, gap, net, placebo, and the same means and t.

## Trials

One trial, `hand:month_end_rebalance:rule`, family hand, registered in R5 before the numbers (the run's registry copy) and declared in
`lab.ops.trial_audit` with the code. The placebo, other costs, halves, legs and splits are readings of the same rule and pick nothing.

No number.
