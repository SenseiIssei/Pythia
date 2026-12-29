# Hourly candles of Hyperliquid's HIP-3 markets as a job: a collector. Pre-registration

Registered 2026-12-29, committed before the collector's code and before its first run on the server. Data only: no
signal, book, order, return or account, and nothing a bot, a wallet or the engine reads changes. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry, R6's windows, the readiness ladder. Code:
`lab.collect.hip3_1h`, written after this file on top of `lab.collect.hl_perps_1h` and `hl_perps_1d`. Report:
`reports/hip3_1h/latest.md`.

Looked at before writing: four `candleSnapshot` answers (xyz:GOLD at 1h and 1d, io:TCNT and mkts:BVIV at 1h) for their
fields, dates, row and trade counts, no price; the names, day volumes and delisted flags of `free/hip3/ctx.parquet`; how
long the Hyperliquid jobs took in December. No return was computed.

## Why

The lab stores hourly quotes of every HIP-3 market but no high and no low, so no resting order can be asked there. The
API keeps about the newest 5,000 candles of an interval: xyz:GOLD's first hour is 2026-06-04 02:00 today, though its days
go back to 2025-12-22. Every day without this job loses one day of hours of the older markets.

## Markets

- **Every market on any HIP-3 dex with at least 1,000,000 USD of day volume (`day_ntl_vlm`, the venue's last 24 hours) in
  any stored hour of `free/hip3/ctx.parquet`**, read at the start of the run, so only what was known then.
- **Once in, never out**: the list is kept in `meta.json` with the hour a market first met the bar. A market delisted
  later, or gone from `ctx.parquet`, stays in and is still asked; one delisted before it ever met the bar is not in.
- On 2026-12-29 09:00 that is **139 markets**: 107 on xyz, 25 on io, 6 on para, 1 on mkts (delisted on 2026-12-28). The 84
  of the task are those above the bar in a single hour; the rule counts every stored day.
- `ctx.parquet` starts on 2026-12-01. A market that was large only before that is not known to the rule: the record
  is free of survivors from December 2026 on, **not for the hours before it**. A study must say so.
- Live or delisted is the market's newest row there; one without a row in the newest 24 hours counts as gone. No list is
  asked from the venue, so a run costs candles only.

## Fields

`<data>/free/hip3_1h/`, point in time with `lab.collect.pit`. `coin` is the full name (`xyz:GOLD`), `dex` stands beside it,
since the same ticker exists on several dexes.
- `candles.parquet`, key (coin, ts_us = the hour's start): dex, open, high, low, close, volume (base units), collected_us,
  known_us, backfilled. Closed hours only; **the first value stored stays**. An hour read within 48 h of its close is live
  and known when collected, an older one is backfilled and known at its close.
- `changed.parquet`: a stored hour the source now gives with other values, as given now. The stored one is not touched.
- `empty.parquet`, key (coin, ts_us), collected_us: an hour the venue left out between two candles of one answer.
- `days.parquet`, `days_changed.parquet`: the same for the 1d candles, for the past before the oldest hour.
- `meta.json` (the markets, since when, their last answers), `health.json`.

**Hours without a trade.** The venue gives such an hour as a candle with volume 0, but only after the market's next trade
(io:TCNT: 682 of its 2,045 hours, none left out). So the newest hours of a quiet market are not there yet; they are
counted as **quiet**, apart from missed ones, and the next run reads them.

## A run (job `free-hip3-1h`, 07:02 UTC)

- First the hours of every market: one without stored hours is asked for everything, the others from 6 hours before their
  newest stored hour. Live ones first, the longest behind before the others, so a cut run goes on where it stopped.
  Then the days of the 40 markets whose days were read longest ago: days do not expire, so every market's turn comes
  about twice a week and a normal run stays short.
- **Pace: one request every 2.5 s.** A later day's answer weighs 21, so that is 504 of the 1,200 weight a minute an address
  has. A first answer of 5,000 candles weighs 104: at 2.5 s that would be 2,496 a minute, twice the limit. So **an answer
  of more than 60 candles blocks the next request for its own weight at 290 a minute**, the pace of `free-hl-perps-1h`,
  and after the run's first 12 minutes every answer does. It is never faster than 2.5 s.
- **Budget:** 30 minutes, then the run ends itself; the job's timeout is 45. A later run has 139 + 40 requests, about **8
  minutes**. The first needs at most 50 minutes for the hours, so **two nights for the hours and about five for the
  days**; the feed is red until the hours are through. With all 371 markets of today in, a run would take 21 minutes.
- A 429 waits Retry-After, at least 60 s; the third one, a wait over 10 minutes, a 403 or a 418 ends the run. What was read
  is stored. Other failures are tried 3 times, then the next market. The client name is generic.

**Slot.** The jobs that ask Hyperliquid, from `research/ops/jobs.yaml` and the run log:

| Job | When (UTC) | Takes |
|---|---|---|
| `perps-books`, `upbit-quotes`, `free-hip4` | every 5 minutes (:00, :00, :04) | 70 s, 3 s, up to 34 s |
| `free-hlp-positions` | :08, :23, :38, :53 | 24 s |
| `free-hyperliquid` / `hl-live-watch` | :15 / :17 | 65 s / 5 s |
| `free-hl-liq-list` / `free-hip3` | :18 / :25 | 2 s, once a day 16 minutes / 29 s |
| `free-perps-all`, `free-hlp` | :35 | 10 minutes, 2 s |
| `free-hl-candles` / `free-hl-liq-levels` | :50 / :55 | 29 s / 4 minutes |
| `paper-weekend-fade` / `free-hl-leaders` / `hlp-live` | Mon and Tue 00:00 / 00:05 / 00:50 | 7 s / 71 s / 5 s |
| `paper-upbit-fade` | 00:30 to 03:30, hourly | 4 s |
| `free-hl-perps-1d` / `free-hl-perps-1h` | 01:02 / 01:55 | 10 / 17 minutes |
| `paper-m4-hl-small` / `paper-m4-hl-5x5` / `hl-live-send` | 06:00 / 06:15 / 06:40 | under 25 minutes |

No daily job asks the venue between 06:41 and 23:59, and at :02 of an hour none starts. A normal run is through at :10,
before `free-hyperliquid` and the live account's check. In it 504 a minute meet at most `perps-books` (240), `free-hip4`
(128) and `free-hlp-positions` (38): 910. A first run is still there at :15 and goes at 290 then, as
`free-hl-perps-1h`'s first run did without a 429.

## Health rule (feed `hip3-1h`)

Red when
1. **under 95 % of the live markets have all 24 hours of yesterday.** An hour in `empty.parquet` counts as had, and a market
   is expected from its first stored hour on. A **quiet** market leaves both sides of the share and is counted apart: it
   answered after the day's end, its answer ends before the day does, **and its day volume in `ctx.parquet` did not rise in
   any hour after its newest candle**. That volume runs over 24 hours, so a rise means a trade. A market that
   traded and has no candle is therefore lacking, and a venue that stands still goes red. No market left: red;
2. any market has a missed hour (no candle, not in `empty.parquet`) between its first and its last stored one;
3. the market list could not be read, or the last run or the last hour of the newest day that meets rule 1 is over 33 h
   old: a missed run is red from 08:00.

A failed market, an empty answer, a changed candle, a cut run and the days are notes or counts, not red by themselves.

## Storage

At 23 bytes a row, as `free/hl_perps_1h` measured: at most 16 MB after the first runs, then 139 x 24 = 3,336 rows, **about
0.1 MB a day**, under the 2 MB allowed. The report shows the measured number. Kept forever. The folder is not in the
backup; the report names the line, the owner decides.

## What may be read

Counts and dates only, in the report, the health file and the log: markets, first and last hour, missed, empty and quiet
hours, changed candles (market, hour, which fields), MB a day. **No price, no price change, no return, no volume.**

## The first study, not run here

These markets trade at night and at weekends while their shares do not, with fewer market makers; forced selling should
overshoot most there. **The forced sellers would pay**, whoever has a bid there is paid for it. Two questions wait, each
with its own registration and trials: S1's stink bids there, and `weekend_fade`'s exits.

**The earliest date is 2027-03-31 and the least sample is all of**: 90 full days recorded live (backfilled hours do not
count), 12 whole weekends, 30 markets, and 100 fills on at least 20 separate days. A day is full when rule 1 held. The
fills are counted before any return is computed. With fewer the study waits; it does not lower the number.

**What hours can and cannot say.** An hour's low decides a fill exactly, but on Binance the exits by time were off by 26.5
of 33.6 bps a fill (`results/stinkbid_hl_hours.md`), so a study on hours alone can count fills and may not be able to
judge what they earn. It must first show its error on known minutes, or bring minutes for the hours after a fill. The
candles are trades, not the mark price. Every hour here lies in R6's lockbox (from 2026-07-01) or in the month before it:
storing them is no look at it.

## Trials

**0 trials.** No configuration's performance is computed and nothing is searched. Declared in `lab.ops.trial_audit`.
