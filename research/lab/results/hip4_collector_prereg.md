# Hyperliquid's daily outcome markets (HIP-4) with books, trades and settlement: a collector. Pre-registration

Registered 2026-12-27, committed before the collector's code and before its first run on the server. Data only: no
signal, order, account, key or wallet, and nothing a bot or the engine reads changes. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry, R6's windows, the readiness ladder; idea 5 of
`proposals/2026-12-01-new-edge-ideas-round2.md`. Code: `lab.collect.hip4`, written after this file on `lab.collect.pit`
and the client of `lab.collect.hl_perps_1d`. Report: `reports/hip4/latest.md`.

Looked at before writing, all single calls without a key: `outcomeMeta`, BTC's perp in `metaAndAssetCtxs`, both sides'
book and trades of today's BTC contract, trade ids and times of the other three, and about 50 `settledOutcome` answers
while searching for the number of a settled daily contract. So a few outcomes of 2026-12-26 and one book were seen. No
hit rate, calibration, fair value or return was computed.

## Why

Do buyers of cheap, unlikely outcomes overpay, so that a resting order at a fair price earns? Who would pay: people who
buy lottery tickets. The venue gives no history: no candles, and once a contract is settled its book answers `null` and
its trades HTTP 500. Only a record started now can answer it. Closest in the catalog: `polymarket` and
`polymarket_coherence` (another venue, closed to the owner) and `btc_vrp` (options of 30 days).

## Which markets

The markets exist and are public. `outcomeMeta` lists 386 contracts today. **Kept are only the protocol's own daily price
binaries on BTC, ETH, SOL and HYPE:** name `Recurring`, no deployer's `venue`, `class:priceBinary`, `period:1d`. One a
coin at a time, 4 a day, from 06:00 UTC to 06:00 UTC. Yes pays 1 USDC when the perp's mark at the expiry (interpolated
between the two mark updates around it) is at or above the target, else No does. The target is about the price at the
start.

Left out on purpose: sports and event markets; other deployers' price markets (`skew`, `fox`, `out`: own price sources
and rules, minutes to weeks, their daily strike grids too); the protocol's BTC `priceBucket` (three ranges, no binary).

## Source: `POST api.hyperliquid.xyz/info`

1. `outcomeMeta` (weight 20): number, target, expiry.
2. `metaAndAssetCtxs` (20): mark, mid and oracle price of the four perps.
3. `l2Book` of `#<number>0`, the Yes side (2): 20 levels a side. The No side (`#<number>1`) is the same book mirrored at
   1 minus the price; both were compared level by level and are equal, so it is not asked.
4. `recentTrades` of the Yes side (20, and 1 per 20 trades): **the newest 10 trades, not more.** The No side again is the
   mirror.
5. `settledOutcome` (20): `null` until settled, then `settleFraction` (1.0 or 0.0) and `details` (`price:<price>`). A
   contract of 2026-12-05 still answers, so an outcome is not lost when the collector is down for days.

## Fields

Point in time with `lab.collect.pit` under `<data>/free/hip4/`. Every row has ts_us, collected_us, known_us (=
collected_us) and backfilled (false). **A stored row is never overwritten.** `books`, `trades` and `reads` are one file per
expiry day (`<table>/<YYYY-MM-DD>.parquet`), so a contract's whole life is in one file.
- `contracts`, key outcome: coin, target, expiry_us, quote; ts_us is when it was first seen.
- `books`, key (slot_us, outcome): ts_us (the venue's book time), slot_us (the quarter hour), coin, target, expiry_us;
  bid_px, bid_sz, bid_n, ask_px, ask_sz, ask_n (lists, best first, an empty side is an empty list); perp_us (when the
  perps were read, in the same run), mark, mid, oracle; surface_us (below).
- `trades`, key (outcome, tid): ts_us (the trade's time), coin, side (as the venue gives it: B or A), px, sz. The two
  accounts' addresses and the hash are in the answer and are not stored.
- `reads`, key (outcome, ts_us = just before the trades were asked): coin, returned, new, gap, gap_from_us, gap_to_us.
- `outcomes`, key outcome: ts_us (the expiry), coin, target, settle_fraction, settle_price. Written once.
- `health.json`.

**A gap:** a read is without one when its answer holds a trade already stored, or when nothing is stored yet and it holds
fewer than 10. Otherwise gap is true, and trades may be missing between gap_from_us (the newest stored trade, or the
contract's start) and gap_to_us (the oldest trade in the answer). What came after a contract's last read is missing too.
**A later study may count fills only from a contract's start to its last read, without the gaps.**

## What a fair value needs

Target, time left, mark: in the row. Volatility: by reference, not copied. `surface_us` is the ts_us of the newest row of
that coin in `free/deribit/surface.parquet` (hourly, BTC and ETH) known at the time. What is missing:
- BTC, ETH: the surface's shortest expiry is about 7 days, there is **no one-day implied volatility**.
- SOL: no option surface. Minute candles of the perp are there (`free/hl_candles`), so a realised volatility is possible.
- HYPE: no option surface **and no minute candles**, only the perp's hours (`free/hl_perps_1h`) and hourly marks.

## A run (job `free-hip4`, every 5 minutes at :04, :09 to :59)

- **The first run of a quarter hour:** the list, the perps, then book and trades per live contract: 10 requests, about 25
  s, weight **128**. **The two others:** only the trades, 4 requests, weight 80. In the run after a settlement 4
  `settledOutcome` more: at most **212** of the 1,200 a minute an address has. About 1,200 in a whole hour.
- **Why trades every 5 minutes:** on this quiet Sunday morning BTC's contract had 8 trades within 5 minutes, and an answer
  holds 10. A 15 minute read would lose trades in a busy hour, and what is lost cannot be asked again. The books stay
  at 15 minutes. The measured gaps go into `results/hip4_collector.md` and every report.
- **Slot:** no other Hyperliquid job starts in these minutes; the 5 minute ones (:00, :05) are through after about 70 s,
  `free-hlp-positions` starts at :08, :23, :38 and :53 and takes 25 s. The last read is a minute before the settlement.
- One request every 2.5 s. A 429 waits Retry-After, at least 60 s; the third one, a 403 or a 418 ends the run, and so do
  200 s. What was read is stored. Other failures are tried 3 times, then the next request.
- An answer that lacks a field, or holds something that is no number, stores nothing. If a slot's book is missing, the
  next run of the slot asks again. An empty book is stored as empty.
- After its expiry a contract is asked for its outcome in every run until it is there, for 7 days.

## Health rule (feed `hip4`)

Red when
1. the last run is older than 45 minutes;
2. a live contract has no snapshot (book and mark) or no read of its trades for 45 minutes;
3. an expired contract has no outcome after 24 hours;
4. one of the four coins has had no live contract for 45 minutes (the series ended, or the list changed its form).

One request that failed, a gap and an empty book are notes, not red. Budget: **5 MB a day**; one contract day is 384 books
of 40 levels, well under 1 MB. More is a note and stands in the report. Kept forever, not in the backup; the report names
the line, the owner decides.

## What may be read

Counts only, in the report, the health file and the log: contracts live and settled, snapshots, trades, gaps, MB, and the
median spread in cents. **No price of a contract, no target, no share of Yes, no calibration and no profit.**

## The least record for a study

**90 settled days and at least 300 settled contracts**, counting only contracts with 90 % of their 96 snapshots and an
outcome. At 4 a day the days decide. The study needs its own registration and its own trials, before the first look at
prices against outcomes. The four contracts of a day move together, so it must count days, not contracts, as independent.
All of this record lies in R6's lockbox window (from 2026-07-01): storing it is no look at it.

Open, and to be settled before any money: whether a private person in Germany may trade these contracts is unchecked.

## Trials

**0 trials.** No configuration's performance is computed and nothing is searched. Declared in `lab.ops.trial_audit`.
