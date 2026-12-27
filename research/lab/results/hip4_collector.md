# Hyperliquid's daily outcome markets: the collector's first measurements

2026-12-27, a Sunday. Registration: `results/hip4_collector_prereg.md`. Code: `lab.collect.hip4`, job `free-hip4`, report
`reports/hip4/latest.md`. Counts and spreads only; no outcome was held against a price. 0 trials.

## The markets are there

`outcomeMeta`, `l2Book`, `recentTrades` and `settledOutcome` answer without a key. The protocol's own daily price
binaries run on BTC, ETH, SOL and HYPE, one a coin, settled at 06:00 UTC. After the settlement the book answers `null` and
the trades HTTP 500, the outcome stays readable (one of 2026-12-05 still is).

## How often do two reads leave a gap?

An answer holds the newest 10 trades. Trade ids and times, read once a minute from 09:49 to 09:58 UTC, reach back to:

| contract | record from | trades | most in 5 min | most in 15 min | gaps between the minute reads |
|---|---|---|---|---|---|
| BTC | 09:01 | 15 | 8 | 9 | 0 of 9 |
| ETH | 06:59 | 10 | 2 | 2 | 0 of 9 |
| SOL | 06:00 | 6 | 4 | 4 | 0 of 9 |
| HYPE | 06:00 | 4 | 4 | 4 | 0 of 9 |

**No gap in this sample at 1, 5 or 15 minutes, but BTC came to 9 of the 10 an answer holds.** The sample is one hour of a
quiet Sunday for BTC and says nothing about a weekday or the last hour before a settlement. The trades are therefore read
every 5 minutes from the start (registered so); the books stay at 15. The real rate stands in every report. If BTC's reads
show gaps there, the trades have to be asked more often still: a read of the four weighs 80 of the 1,200 a minute.

## Dry run and two real runs into a scratch folder

A full run took 23 s for 10 requests, every field was found. The run after it asked only the 4 trade lists and stored no
trade twice. BTC's and ETH's first read carries the gap flag, as it should: the job began in the middle of their day.
Median spread at that moment: BTC 1.7, ETH 0.5, SOL 9.2, **HYPE 98 cents: its book was all but empty.** One snapshot is no
average, but if it stays so, HYPE gives a study settled contracts and hardly any prices. A study should fix in its own
registration, from these counts alone, how a contract without a real market is treated.

## When a study can be registered

90 settled days and 300 settled contracts with 90 % of their snapshots. With the first run before 2026-12-28 06:00 UTC
the first whole contracts settle on 2026-12-29 and the 90th day on **2027-03-28**, with 360 contracts at most. Every lost
day moves that by one.

Open before any money: whether a private person in Germany may trade these contracts is unchecked.
