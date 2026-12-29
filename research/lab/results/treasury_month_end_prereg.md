# Long Treasuries in the last three sessions of a month (pre-registration)

Registered 2026-12-29 and committed alone, before the study's code and before any return of TLT. Context: `results/review_2026-10-27.md`
(sections 2 and 3), R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31,
validation 2024-01-01 to 2026-06-30, lockbox from 2026-07-01), the readiness ladder (`lab.ops.ladder`). Code, written after this
file: `lab.experiments.treasury_month_end`, the second program `lab.experiments.treasury_month_end_check`. Result:
`results/treasury_month_end.md` and `.json`. Nothing here may change once a return is known. No download, key, order or book.

## Question

Bond indices are put together again at each month end: new issues come in, short ones drop out, the index's duration grows. Index funds
must buy long Treasuries at that moment whatever they cost, and dealers want paying to hold the bonds ready. Hartley and Schwarz
("Predictable End-of-Month Treasury Returns", 2019) find much of the Treasury premium in these few days. The payer is the index fund
that trades on its fixing day. Does somebody who holds TLT over the last three sessions of each month earn it, after costs?

## What is known, and how little of this is unseen

- **The effect was published on data up to about 2018.** A good number before that repeats the paper and proves nothing new. Only the
  time after it is close to unseen, so the block from 2019-07 is the one that counts.
- **The lab has seen the neighbour of this number.** `month_end_rebalance` (finished today) reports that IEF earned +23.3 bps over the
  last four sessions of a month, whatever its rule's side, against +1.4 on an average day, 2002-09 to 2026-06. Three of those four sessions are the ones
  held here, and TLT moves with IEF, about twice as far. **Conditions 1, 2 and 5 below are therefore half known and should hold.** IEF's
  months are in that study's `.json`; they were not split by date for this file.
- Not known: any return of TLT over these days, any split of IEF's by time, IEF's three sessions alone.
- `turn_of_month` tested SPY, QQQ and IWM, never bonds, and mostly the days after the turn. `etf_trend` holds bond funds by trend.
- **Overlap with the other payer.** When stocks have beaten bonds in the month, balanced funds buy bonds in the same days
  (`month_end_rebalance`). That is another flow. The months are split by it below, the two are not combined. From that study's published numbers
  it follows that IEF's four sessions made about +21.7 bps in the 182 months in which that flow buys bonds and +26.1 in the 104 in which it
  sells them, so it does not look like the source.

**Expected: open, and decided by condition 3.** TLT swings by roughly 0.9 % a day (round figure from memory), three sessions by 1.6 %.
The later block has 84 months, a standard error of about 17 bps: its mean can miss half of the earlier one by luck, and can reach it by luck.
A published effect usually shrinks.

## Data and calendar

`<data>/etf/daily/TLT.csv`: adjusted closes with dividends in them, from 2002-07-30, one download, so its adjustment is of one piece. `IEF.csv` and
`SPY.csv` for the reported parts. **No row from 2026-07-01 on is read.** Which session is the fourth last comes from the exchange's published
calendar as in `month_end_rebalance` (weekdays without the NYSE's holidays, Juneteenth from 2022), never from the days the file has. The
three files hold the same sessions, and these are the calendar's except for six closures nobody could plan (2004-06-11, 2007-01-02, 2012-10-29 and
10-30, 2018-12-05, 2025-01-09). Only October 2012 touches the rule: bought 10-26, sold 10-31 as planned, one session traded in between instead of three.

## The rule, no variants

For every month from 2002-08 to 2026-06, 287 months: **buy TLT at the close of the month's fourth last planned session, sell at the close of its
last.** Three sessions are held. Cash at 0 % otherwise. The buy needs no signal: its day is known years ahead, so an order for that day's
closing auction can be placed before it.

**Numbers** are bps of the money put in, simple returns from fill to exit. **Costs**: 5 bps a side, 10 bps a month. 2 and 10 bps a side are reported.

## Judged, all needed, at 5 bps a side

1. mean net above 15 bps a month;
2. the held sessions beat all other sessions: Welch t above 2.5 on TLT's daily returns before costs, held against every other session from 2002-08-01
   to 2026-06-30;
3. the block from 2019-07 (84 months): mean net above 0 and at least half of the mean net of the block to 2019-06 (203 months);
4. mean net above 0 without the three best months;
5. IEF has the same sign: its mean net over the same days at the same costs is above 0 (with condition 1, TLT's is). Net is the stricter reading.

The DSR over the whole registry is reported (`metrics.dsr` on the book's daily returns after costs, days without a position as 0), not judged.
One line says what the mean would earn a year on 1,000 EUR (mean net times 12, currency and tax left out).

**Pass**: a proposal for a paper book on Alpaca under its own registration, nothing more. **Fail**: the idea ends, without a second window or fund.

## Reported, never judged

- IEF on the same days: a shorter duration should earn less.
- Each planned session from the eighth last to the third of the new month: TLT's mean daily return before costs and its t. A planned session on which
  the exchange stayed shut is left out for its month; 2026-06's three new sessions lie in the lockbox.
- **Does it come back?** From the month's last close to the close of the third session of the new month, before costs, 286 months.
- Quarter ends (March, June, September, December) against the other months.
- Months with TLT down over the year: its close at the fill below its close 252 sessions before; against the months with it up. The first year has no such close.
- Months in which stocks had beaten bonds (`month_end_rebalance`'s gap at the sixth last session above 0: balanced funds buy bonds too) against the others.
- 2 and 10 bps a side, before costs, R6's two windows, the years, the best and worst months.

## Checks

- **Leak**: `lab.leak.check` on the days bought and sold, cut at fills and exits and at the session before each. A leak: the run stops without a number.
- **Tests** on made-up closes: the calendar, fill, exit and costs by hand, the storm, each condition alone, a version that takes its days from the end of the
  file turns the check red, nothing from 2026-07 on is read.
- **A second program** without shared code, with the calendar taken another way (the file's own sessions plus the six closures), must give the same months: days,
  returns, nets, IEF, both blocks, the mean without the best three and the Welch t.

## Trials

One trial, `hand:treasury_month_end:rule`, family hand, registered in R5 before the numbers (the run's registry copy) and declared in
`lab.ops.trial_audit` with the code. IEF, other costs, blocks, sessions and splits are readings of the same rule and pick nothing.

No number.
