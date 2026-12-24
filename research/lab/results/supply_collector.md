# Circulating supply per coin and day: what is collected, what was refused, when a study can start

2026-12-24. Pre-registration: `results/supply_collector_prereg.md`. Code: `lab.collect.supply`, job `free-supply`,
daily at 01:45 UTC, feed row `supply`. Data only, 0 trials, no return computed. Third attempt: lanes 12102 and 12105
built it and were stopped by the file guard.

**State.** The code is tested on made-up answers; about 15 single requests checked the source's format, and one run
over four coins into a scratch folder read their 30 days and flagged MON's change. No full run against the source was
made: how many of the 515 coins and of the 100 most liquid have a value is known only after the first run on the
server (`<data>/free/supply/health.json`, note `coverage`). Lane 12105 drew 10 of the 100 at random and all 10 had
one.

## Sources

The first line was checked again for this attempt; the reasons for the two refusals are lane 12102's and 12105's.

| source | what it gives free | decision |
|---|---|---|
| Binance's open interest statistics (`openInterestHist`, field `CMCCirculatingSupply`) | CoinMarketCap's circulating supply per perp, daily rows, the last 30 days, no key | taken |
| Coin Metrics (community data) | the issued supply only, not the circulating one, for at most 24 of the 100 most liquid perps, though back to 2009 | refused: another quantity, and under the bar of 60 |
| DefiLlama (unlocks, supply) | | refused: its terms forbid fetching it |

## What the numbers are

- **Another party's estimate.** CoinMarketCap decides what counts as circulating, partly on what projects report.
- **Up to a day late.** The row of a day is the value at 00:00 UTC. On the one coin looked at by the hour the figure
  changed once a day, between 02:30 and 03:00 UTC.
- **In the contract's unit.** 1000PEPE's value is PEPE's supply divided by 1,000; the column `unit` turns it into coins.
- **Two kinds of rows.** Live ones, known when collected, and backfilled ones (the first run's 30 days, a missed day),
  whose value at the time nobody here saw. The notes count the coins whose stored days the source later gives
  differently (`rewritten`); while that stays empty the backfilled days are more credible, not proven.
- **Today's coins.** The map holds the coin perps trading on 2026-12-24. Coins delisted before are missing, so a study
  on the backfilled weeks would look at survivors. From now on a coin that is delisted keeps its rows.

## Coverage rule

The feed row is red when, on the run's day, under 80 % of the 515 mapped coins (under 412) have a value, or under 60 of
the 100 most liquid coin perps by the 24 hour volume, mapped or not. A day of the last 7 under 80 % keeps it red until
it is filled; a missed run can be made up for three days. If the first run shows under 60 of 100, the source does not
carry the study and the job should go.

The 80 % count against the whole map, so delistings wear it down. The notes `not_trading` and `unmapped` name the coins
to take out of `COINS` and to add; about a hundred delistings without that turn the row red.

## Jumps

A change of more than 20 % between two stored values of a coin is a row in `jumps.parquet` with both raw values, named
"jump, not judged"; one within 2 % of a power of ten is named "power of ten, not judged". **Real large unlocks fall under
the same flag** (MON on 2026-11-26 more than doubled, probably one), and they are what a dilution study is about. It must
not drop flagged rows as errors, nor count them all as dilution. It needs a rule that separates them, for example
against a published unlock date or by whether the value comes back within days, fixed before it looks at a return.

## When a dilution study can be registered

**2027-12-25 at the earliest**, if the first run on the server is on 2026-12-25; a later first run moves it by as many
days. The conditions: 365 days seen live, the feed green on at least 90 % of them, the terms settled. The reasons:

- **Only live rows are point in time.** The 30 backfilled days are too few to matter and their history is unseen.
- **Large unlocks come monthly, quarterly or once a year.** A year holds each coin's calendar once and gives about 12
  separate monthly periods, which is still little. Under a year one season of unlocks would be the whole sample. The
  year is a judgement, not a power calculation; the study's registration has to make one.
- **R6's windows.** Every day this source can ever give lies after 2026-07-01, in the lockbox. There is no in sample and
  no validation part to choose a rule on, so the study is one rule fixed in advance and one look, not a search.

## Open points for the owner

- **The source's terms.** Binance's terms for market data could not be read from the server. Please read them once in a
  browser. Until then the values are for the lab's own use and none is published: none is in this repository.
- **Not in the backup.** The source keeps 30 days, so a lost table cannot be fetched again. This task was not allowed to
  change the `backup` section of `research/ops/jobs.yaml`. The line to add under its `include:` is

      - free/supply/supply.parquet

  (`jumps.parquet` is computed again from it on the next run.)
