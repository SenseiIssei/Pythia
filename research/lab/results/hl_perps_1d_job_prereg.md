# Daily candles of every Hyperliquid perp as a job: a collector. Pre-registration

Registered 2026-12-25, committed before the collector is changed and before its first run on the server. Data only: no
signal, book, order or account, and nothing a bot, a wallet or the engine reads changes. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry, R6's windows, the readiness ladder. Code:
`lab.collect.hl_perps_1d` (N3's collector, ran once in a scratch folder: 235 perps, 209,202 candles), changed after this
file. Report: `reports/hl_perps_1d/latest.md`.

Looked at before writing: `meta` (235 perps, 58 of them delisted) and six single `candleSnapshot` answers for their
fields, dates and row counts, no price; the run times of the Hyperliquid jobs in December. No return was computed.

## Why

`results/upbit_listing_fade.md` names the missing venue prices as a limit, and the M4 book on Hyperliquid is replayed on
Binance's bars. The server's data folder has Hyperliquid's funding of every perp and no daily price of its own.

## Source (public, no key)

`POST api.hyperliquid.xyz/info`: `meta` once a run, then `candleSnapshot` at 1d per perp, live and delisted. What the
single requests showed:
- A candle is a UTC day, stamped 00:00. The day still open is in the answer and is not stored.
- A delisted perp still answers, with its candles up to its last day (MATIC to 2024-09-09).
- An unknown name answers HTTP 500, a perp without a candle in the asked days an empty list.
- Some histories start on 2023-01-01, the first day asked for and before the venue's first perp traded: **the first day
  stored is not a listing day.**

## A run (job `free-hl-perps-1d`, 01:02 UTC)

- A perp without stored days is asked for everything since 2023-01-01, the others from 3 days before their newest stored
  day. Live perps go first, the ones longest behind before the others, then the delisted ones.
- One request every 2.5 s: 235 perps in about 10 minutes, the first run too, at about 840 of the 1,200 weight a minute
  the venue allows an address on the first run and 480 after. Between :00 and :15 only the two 5-minute jobs
  (`perps-books`, `upbit-quotes`) ask the venue; `free-perps-all` (:35) took at most 17 minutes in December.
- A 429 waits Retry-After, at least 60 s; the third one, a wait over 10 minutes, a 403 or a 418 ends the run, and so do
  30 minutes. What was read is stored, the next run goes on. Other failures are tried 3 times, then the next perp.
- The client name is generic and names no person, project or address.
- A `meta` with no perp, or with under 80 % of the last one's, is refused.

## Storage

Point in time with `lab.collect.pit` under `<data>/free/hl_perps_1d/`:
- `candles.parquet`, key (coin, ts_us): open, high, low, close, volume (base units), collected_us, known_us,
  backfilled. Closed days only; **the first value stored stays**. A row read within a day of its close is live and known
  when collected; an older one is backfilled and known at its close, as N3 stored it.
- `changed.parquet`: a candle the source now gives with other values than it did before, as it is given now, with the
  time it was seen. The stored candle is not touched. The same change is written once.
- `meta.json`: the perps and which are delisted, at the last run. `health.json`.

## Health rule (feed `hl-perps-1d`)

Red when under 95 % of the live perps have yesterday's candle; when a day of the last 7 has under 95 % of today's live
perps that had started by then; when `meta` was not read; when the newest good day or the last run is too old. A single
perp that failed, an empty answer and a changed candle are notes, not red.

## What may be read

Counts and dates only, in the report, the health file and the log: perps live and delisted, first and last stored day,
missing days between them, live perps without yesterday's candle, changed candles (perp, day, which fields). **No price,
no price change, no return and no volume is shown or computed.**

## What it makes possible, not run here

1. The Upbit fade's events on Hyperliquid's own prices and funding (`free/perps_all/hyperliquid` has the funding).
2. m4_hl_small's replay on the venue's own prices. The candles are trades, not the mark price: the study has to say
   what that leaves open.

Each needs its own registration. Days from 2026-07-01 lie in R6's lockbox: storing them is no look at it.

## Trials

**0 trials.** No configuration's performance is computed and nothing is searched. Declared in `lab.ops.trial_audit`.
