# The CFTC's trader positioning: what is recorded, when it was known, what can be studied

2026-12-28. Pre-registration: `results/cftc_cot_prereg.md`. Code: `lab.collect.cftc_cot`, job `free-cftc-cot`, Monday to
Friday at 21:10 UTC, feed row `cftc-cot`. Data only, 0 trials, no return computed.

**State.** Five requests were made in all, the last one through the collector's own code. The collector ran on the saved
answers in a scratch folder: 11,628 rows, 14 contracts, 0.6 MB, no missing report, a second run added nothing. The
record on the server starts with the job's first run.

## What was found

- **The CFTC publishes twice a week since 2026-12-16** (release 9336-26): Monday's positions on Wednesday, Wednesday's on
  Friday. The task assumed a weekly report of Tuesdays; that holds up to 2026-12-08. The collector reads the report's day
  and knows both calendars. A study that crosses the change must not compare a change over a week with one over two days.
- **The publication rule was checked against the source's load times.** For all 225 report days loaded since autumn 2022
  (3,150 rows) the rule, or the table for the two known delays, gives the very day the row was loaded. For earlier weeks
  there is no such check.
- **Three years of the history were not known at the time.** The CFTC published both reports' history back to 2006
  after it started them in 2009 and 2010. A study that starts in 2006 on these numbers looks ahead.
- **The consolidated index contracts change their unit** on 2023-05-02 (250 to 50 USD, 100 to 20 USD): about five times
  the contracts from one week to the next, without a trade. Use shares of the open interest, or 13874A and 209742.
- The numbers add up: long and spread positions of all groups equal the open interest, exactly in commodities, within 3
  contracts in the financial report (rounding in the consolidated ones).

## Usable weeks (R6's windows)

| contracts | usable from | in sample to 2023 | 2024 to 2026-06 | unusable |
|---|---|--:|--:|--:|
| gold, silver, copper, WTI | 2009-09-01 | 733 | 131 | 183 |
| natural gas | 2009-12-01 | 720 | 131 | 196 |
| S&P 500, Nasdaq 100 (each E-mini and consolidated), dollar index | 2010-07-27 | 687 | 131 | 229, consolidated 20 |
| Bitcoin | 2018-04-10 | 289 | 131 | 10 |
| Ether | 2021-04-06 | 143 | 131 | 0 |
| micro Bitcoin | 2021-05-04 | 139 | 131 | 0 |
| micro Ether | 2021-12-14 | 107 | 131 | 0 |

The 12 reports of the 2025 shutdown came out within five weeks, up to 50 days old. They are dated well, but they are not
12 separate chances to act.

## Limits

- The history holds the numbers as they stand today. Which of them the CFTC revised is known only from now on (and for
  one report of 2022-10-04, from its change time).
- Traders are sorted into groups by the CFTC, before 2009 and 2010 by later classifications.
- cftc.gov answers this server with 403, so the delays before 2022 come from the CFTC's releases as quoted elsewhere.
  Where only a plan was found, the week is unusable (2013, 2018 to 2019).
- Presidents close the offices at short notice around Christmas. The days are a list in the code (`CLOSED`); a new one
  makes a report look due a day early, never known too early, because new reports are dated by when they were seen.

## At most two study questions

1. **Do metals and energy pay whoever takes the producers' risk?** Long the contracts whose producers are net short by
   more of the open interest than in their own past year, short or flat the others. *Who pays:* producers who sell
   forward and accept a lower price for it. *Closest entry:* `hip3_commodity_r3` (the same commodities as perps, a weekend
   rule, at the bar). *Independent weeks:* 733 in sample (natural gas 720) and 131 in validation; held four weeks, about
   183 and 32 periods, in five markets that partly move together. The prices have to come from the futures or funds, the
   perps are too young.
2. **Does leveraged funds' short in Bitcoin and Ether futures announce the perps' funding?** Their short is mostly the
   hedge of a spot holding, so it grows when buyers pay up for leverage. *Who pays:* buyers of leverage, through the
   futures' premium and the funding. *Closest entry:* `positioning_xs` (crowding in Binance's own ratios, killed);
   `hl_basis_p9` is the trade it would time. *Independent weeks:* Bitcoin 289 and 131, Ether 143 and 131; the two count
   as little more than one.

Either one needs its own pre-registration, and no more than one of the two at a time: each trial raises the bar.
