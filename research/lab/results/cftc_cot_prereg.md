# The CFTC's trader positioning in crypto, metals, energy and index futures: a collector. Pre-registration

Registered 2026-12-28, committed before the collector's code and its first run. Data only: no signal, book, order or
account, and nothing a bot, a wallet or the engine reads changes. **No return is computed, here or in the collector.**
Context: `results/review_2026-10-27.md` (sections 2 and 3), R5's registry, R6's windows, the readiness ladder. Pattern:
`lab.collect.supply`. Code: `lab.collect.cftc_cot` (written after this file).

Looked at before writing: four requests to the CFTC's API (of at most five): the names and dates of the financial
contracts, both datasets for the markets below, the names of similar commodity contracts. From them: fields, dates,
units, names and the time each row was loaded. Beside them the public notices on delays, read through a web search:
cftc.gov answers this server with 403, the API does not.

## Why

Hedgers accept a worse price to be rid of a risk, and whoever takes the other side is paid for it. The CFTC publishes
how hedgers, asset managers and leveraged funds stand in US futures. The lab has nothing like it. This collects it with
the time each number became known; the study is registered on its own, later.

## Source (public, no key)

The CFTC's public reporting API (`publicreporting.cftc.gov/resource/<id>.json`), futures only, not combined with options:

- `gpe5-46if`, traders in financial futures (**tff**): dealers, asset managers, leveraged funds, other reportables, the
  rest.
- `72hh-3qpy`, the disaggregated report for commodities (**disagg**): producers and merchants, swap dealers, managed
  money, other reportables, the rest.

One request a dataset and run, the whole history of the listed codes each time (11,628 rows, about 5 MB compressed with
every field, less with those below), so that a revision of any week is seen. A neutral client name without contact data.

## Markets, by contract code

| code | report | contract | first report | note |
|---|---|---|---|---|
| 133741 | tff | Bitcoin, CME, 5 BTC | 2018-04-10 | |
| 133742 | tff | micro Bitcoin, CME, 0.1 BTC | 2021-05-04 | its own series, never added to 133741 |
| 146021 | tff | Ether, CME, 50 ETH | 2021-04-06 | |
| 146022 | tff | micro Ether, CME, 0.1 ETH | 2021-12-14 | its own series, never added to 146021 |
| 13874A | tff | E-mini S&P 500, CME, 50 USD | 2006-06-13 | renamed 2022-02-08, same code |
| 13874+ | tff | S&P 500 consolidated, CME | 2010-06-15 | the CFTC's sum of the S&P contracts, contains 13874A. **Unit 250 USD to 2023-04-25, 50 USD from 2023-05-02**: every position is about five times larger from one week to the next |
| 209742 | tff | E-mini Nasdaq 100, CME, 20 USD | 2006-06-13 | renamed 2022-02-08, same code |
| 20974+ | tff | Nasdaq 100 consolidated, CME | 2010-06-15 | contains 209742. **Unit 100 USD to 2023-04-25, 20 USD from 2023-05-02** |
| 098662 | tff | US dollar index, ICE, 1,000 USD | 2006-06-13 | renamed 2022-02-08, same code |
| 088691 | disagg | gold, COMEX, 100 oz | 2006-06-13 | not 088695 (micro gold) |
| 084691 | disagg | silver, COMEX, 5,000 oz | 2006-06-13 | not 084694 (micro silver) |
| 085692 | disagg | copper, COMEX, 25,000 lb | 2006-06-13 | renamed 2022-02-08; not 085699 (micro copper) |
| 067651 | disagg | WTI crude oil, NYMEX, 1,000 bbl | 2006-06-13 | renamed 2022-02-08; not 067411 (ICE), 06765A (financial) |
| 023651 | disagg | natural gas Henry Hub, NYMEX, 10,000 MMBtu | 2006-06-13 | renamed 2022-02-08; not 03565B, 03565C, 023391 (look-alikes) |

A row is taken by its code and nothing else. Name and unit are stored as the source writes them (outer blanks and quotes
removed); a change of either inside a code is listed in the report. Two codes are never joined.

## Fields

Per code and report day: open interest, number of traders; per group long, short and spread positions (the producers and
the rest have no spread) and the number of traders long, short and spread where given (the source leaves out small
counts: null, never 0; none for the rest). The report's day, the source's load and change times, the times below.

## When a number became known, the core of this task

**The report's day is read, never assumed.** It is a Tuesday, or a day beside it in a holiday week (17 of 1,073).
**Since 2026-12-14 it is a Monday or a Wednesday: the CFTC publishes twice a week since 2026-12-16** (release 9336-26,
Monday's positions on Wednesday, Wednesday's on Friday). So the record is no longer weekly. A study has to say which of
the two it uses.

**The rule.** Published at 15:30 New York time on the third federal working day after the report's day, the second one
from 2026-12-14 on. That is Friday in a normal week and the Monday after with a holiday between. Not working days:
weekends, federal holidays, and the days a president closed the offices (a list in the code). It was compared with the
API's load times, which exist since autumn 2022: the rule fits every report outside the two known delays.

**History** (everything the first run finds) gets known_us = the rule's time plus one trading day, backfilled true. If
the source loaded or changed the row later than that, the later time counts: 2022-10-04's financial rows were changed a
week after they came out. The two bulk loads (disagg 2022-08-01, tff 2022-09-13) say nothing about publication and are
not used. **New reports** get the time they were first seen, backfilled false; so does a report the first run sees before
the rule's time plus the margin has passed.

**Known longer delays**, a table in the code with the source of each date:

| report days | why | dated by | usable |
|---|---|---|---|
| 2013-10-01 | shutdown | CFTC release 6745-13: 2013-10-25 | yes |
| 2013-10-08 to 10-29 | shutdown | only a plan by week | **no** |
| 2018-12-24 to 2019-02-26 | shutdown | only a plan, and two versions of it (Monday and Thursday, or Tuesday and Friday) | **no** |
| 2023-01-31 to 03-14 | ION outage | the API's load times | yes |
| 2025-09-30 to 12-16 | shutdown | the API's load times, release 9147-25 | yes |
| 2012-11-27 | reissued corrected on 2012-12-05 | CFTC announcement: the numbers of today are known from then | yes |
| 2010-02-09 | offices in Washington closed for snow for days | no release day found | **no** |

**Before a report existed, its numbers were not known.** The CFTC started the disaggregated report on 2009-09-04 and the
financial one in July 2010, and published their history back to 2006 later (disagg 2009-10-20 for the first 22 markets,
2010-05-07 for the rest; tff 2010-12-03, release 5943-10 of 12-06), with traders sorted by later classifications. Those
weeks are stored, **unusable**, known from the day the history came out. Usable from the report day 2009-09-01 (gold,
silver, copper, WTI: in the CFTC's September 2009 files), 2009-12-01 (natural gas: only the second list of 2009-12-04 is
certain for it), 2010-07-27 (tff: the first weekly report's day is not confirmed, a week later is safe).

`usable` false means that the week cannot be dated safely; its known_us is then an upper bound, never too early.

**A revised number** is a new row with the next version number, known when seen, beside the first one, which stays. What
the CFTC revised before the first run cannot be seen: the history holds the values as they stand today. That is the limit
of every backfilled week, and the load times show it for no week before autumn 2022.

## Storage

`<data>/free/cftc_cot/` with `lab.collect.pit`: `tff.parquet` and `disagg.parquet`, one row per code, report day and
version; `health.json`. Under 20 MB in total.

## Job, health, report

- Job `free-cftc-cot`, Monday to Friday at 21:10 UTC (16:10 or 17:10 in New York): the run after a release reads it, the
  next weekdays' runs are the further tries, and catch a release a holiday moved. A run with nothing new adds nothing.
- Red (feed `cftc-cot`) when a market's next report is 5 days overdue: 5 days past the rule's time of the first report
  day after its newest stored one. Also when a request fails or a code is missing from the answer. A report the CFTC
  skips is not red once a later one is there: its calendar has none on 2026-12-25. The next shutdown turns the row red
  until it ends; that is meant.
- `reports/cftc_cot/latest.md`: per market first and last report, missing ones, revisions, unusable weeks, changes of name
  or unit. Counts and dates only.

## Trials

**0 trials.** No configuration's performance is computed and nothing is searched. Declared in `lab.ops.trial_audit`.
