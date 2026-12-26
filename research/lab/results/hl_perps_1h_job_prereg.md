# Hourly candles of every Hyperliquid perp as a job: a collector. Pre-registration

Registered 2026-12-26, committed before the collector's code and before its first run on the server. Data only: no
signal, book, order or account, and nothing a bot, a wallet or the engine reads changes. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry, R6's windows, the readiness ladder. Code:
`lab.collect.hl_perps_1h`, written after this file on top of `lab.collect.hl_perps_1d`. Report:
`reports/hl_perps_1h/latest.md`.

Looked at before writing: two single `candleSnapshot` answers at 1h (BTC and the delisted MATIC) for their fields, dates
and row counts, no price; the counts and dates of `free/hl_perps_1d`; the end times of the Hyperliquid jobs on
2026-12-26. No return was computed.

## Why

The lab stores the venue's daily candles of all perps and minutes of 20 coins. The API keeps about the newest 5,000
candles of an interval, so an hour of a live perp is gone after about 208 days, and every day without this job loses one.

## Source (public, no key)

`POST api.hyperliquid.xyz/info`: `meta` once a run, then `candleSnapshot` at 1h per perp. What the two requests showed,
both asked from 2023-01-01 on:
- BTC: 5,000 candles, 2026-06-01 02:00 to the open hour of 2026-12-26 09:00. The cap cuts the oldest ones.
- MATIC: 5,000 candles, 2024-02-14 00:00 to 2024-09-09 07:00. A delisted perp keeps its last 5,000: **what expires are
  the live perps' hours**, so they go first.
- A candle is stamped with its hour's start (UTC), the open hour is in the answer and is not stored. Fields: t, T, s, i,
  o, h, l, c, v, n. No hour was missing in either answer and none had n = 0, so whether the venue leaves an hour without
  trades out is **not known** from them; the rule below holds either way.

## Fields

`<data>/free/hl_perps_1h/`, point in time with `lab.collect.pit`:
- `candles.parquet`, key (coin, ts_us = the hour's start): open, high, low, close, volume (base units), collected_us,
  known_us, backfilled. Closed hours only; **the first value stored stays**. An hour read within 48 h of its close is live
  and known when collected, an older one is backfilled and known at its close.
- `changed.parquet`: a stored hour the source now gives with other values than it last did, as given now. The stored
  candle is not touched, the same change is written once.
- `empty.parquet`, key (coin, ts_us), collected_us: an hour the venue gave no candle for, though the same answer had
  candles before and after it. A candle that comes later is stored and counts instead.
- `meta.json` (the perps at the last run), `health.json`.

## A run (job `free-hl-perps-1h`, 01:55 UTC)

- A perp without stored hours is asked for everything, the others from 6 hours before their newest stored hour, or from
  before their oldest missed hour while the venue still has it. Live perps first, the ones longest behind before the
  others, then the delisted ones: a cut run goes on where it stopped.
- **Pace**: an address has 1,200 weight a minute; a snapshot weighs 20 and 1 per 60 candles, so 104 at most and 21 on a
  later day. A request blocks the next one for its own weight at 290 a minute, so any 60 s hold under 400, a third.
- **Length**: by the daily candles stored, 235 perps have about 1.16 million hours to give, 24,150 weight: **about 84
  minutes for the first run, 17 for a later one.** The run ends itself after 110, the job's timeout is 2 h.
- **Slot**: 01:55 to 02:12 on a normal day: after the 01:02 job (30 minutes at most) and `free-hl-candles` (:50, about 30
  s), before `free-hyperliquid` (:15). The first run and the longest possible one end before 04:00, the paper books'
  first. The first run meets the hourly jobs; the dearest minute is :15 (34 requests in about a minute, 714 weight, with
  `perps-books` and three snapshots under 1,200).
- A 429 waits Retry-After, at least 60 s; the third one, a wait over 10 minutes, a 403 or a 418 ends the run. What was
  read is stored. Other failures are tried 3 times, then the next perp. A `meta` with under 80 % of the last list is
  refused. The client name is generic.

## Health rule (feed `hl-perps-1h`)

Red when
1. under 95 % of the live perps have all 24 hours of yesterday. An hour in `empty.parquet` counts as had. A perp is
   expected from its first stored hour on; one without any stored hour is expected and lacks the day.
2. any perp, live or delisted, has a missed hour between its first and its last stored one: neither a candle nor in
   `empty.parquet`. The next run asks for it again; one the venue no longer has stays red until somebody decides.
3. `meta` was not read, or the last run or the last hour of the newest day that meets rule 1 is over 29 h old: a missed
   run is red from 04:00.

A single perp that failed, an empty answer, a changed candle and the venue's own empty hours are notes or counts, not
red. Hours after a perp's newest candle are no empty hours: a late or stopped venue is seen by rule 1.

## Storage

The daily file takes 23 bytes a row. The first run is then about 27 MB, a day with 177 live perps 4,248 rows, **about 0.1
MB a day**, under the 2 MB allowed. The report shows the measured number. Kept forever. The folder is not in the backup;
the report names the line, the owner decides.

## What may be read

Counts and dates only, in the report, the health file and the log: perps, first and last hour, missed and empty hours,
changed candles (perp, hour, which fields), MB a day. **No price, no price change, no return and no volume.**

## What it makes possible, not run here

Each with its own registration: gate 7 replays of m4_hl_small at 06:00 on venue prices; the Upbit book's 00:30 entry and
hourly liquidation check; gaps such as INIT on 2026-12-22 (`results/gate7_gap_hl.md`). The candles are trades, not the
mark price. Hours from 2026-07-01 lie in R6's lockbox: storing them is no look at it.

## Trials

**0 trials.** No configuration's performance is computed and nothing is searched. Declared in `lab.ops.trial_audit`.
