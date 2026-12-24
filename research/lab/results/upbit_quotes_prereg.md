# Venue books and funding around each new Upbit won listing: a collector. Pre-registration

Registered 2026-12-24, committed before the collector's code and its first run. Data only: no signal, book, order or
account, and nothing a bot, a wallet or the engine reads changes. Looked at before writing: one answer each of Upbit's
market list, Kraken Futures' ticker of BTC and Hyperliquid's `metaAndAssetCtxs`, to learn their formats, and the number
of won markets Upbit opened per month. No return, cost or fill was computed. Pattern:
`results/perps_books_c2_prereg.md`.
Code: `lab.collect.upbit_quotes` (written after this file). Report: `reports/upbit_quotes/latest.md`.

## Why

`results/upbit_listing_fade.md` used Binance's prices and funding; "reachable" only meant that Hyperliquid or Kraken
Futures listed the coin. This records what a short would really have met there from the first hour of each new won
market: the books, the mark price and the funding rate. A study that reads it is registered on its own.

## Sources (public, no key)

| what | call | when |
|---|---|---|
| Upbit's market list | `GET api.upbit.com/v1/market/all`, the `KRW-` markets | once a run, one try |
| Hyperliquid's listing, mark, funding rate | `POST /info metaAndAssetCtxs` (weight 20) | once per run with a snapshot due |
| Hyperliquid's book | `POST /info l2Book` (weight 2), 20 levels a side | per coin and snapshot |
| Kraken Futures' listing | `GET /derivatives/api/v3/instruments` | once per new market |
| Kraken Futures' book | `GET /derivatives/api/v3/orderbook`, cut to 20 levels a side | per coin and snapshot |
| Kraken Futures' mark price, funding rate | `GET /derivatives/api/v3/tickers/<symbol>` | per coin and snapshot |

Funding is the venue's current rate, a share of the price per hour, positive when longs pay (Hyperliquid `funding`,
Kraken `relativeFundingRate`).

## New markets

- The first run only seeds: every won market of that answer is known, none is watched. A first answer with under 200 won
  markets (308 on 2026-12-24) seeds nothing.
- An answer with under 80 % of the last accepted one's won markets is skipped (`lab.ops.listings`' rule). So is one with
  more than 10 new markets at once. A skipped answer does not count as a read list, so one that stays wrong turns the
  feed red after 2 hours.
- A market once seen stays known. One that vanishes and comes back opens no watch.
- A new market opens a watch with the time first seen and the time of the last list read before it: the market appeared
  between the two. That is the market list's time; trading can open later, and Upbit's stored candles show when.

## Watch

- **Perps.** The coin is mapped once, at the first answer of each venue's listing, by ticker: `m4_hl_small.hl_coin`
  (PEPE is kPEPE) and `m4_perps.coin_of` on Kraken's listing. A failed listing is asked again by the next run. A perp a
  venue opens later is not watched. Two different coins can share a ticker; the row keeps Upbit's English name so that a
  later study can check.
- **No perp on either venue:** one row says so, and the watch ends there.
- **Snapshots.** The coin and, beside it, BTC on every venue that has the coin's perp: 20 levels a side, mark price and
  funding rate. Every 5-minute slot for 24 hours from the slot first seen, then once per clock hour until 8 days are
  over. An hour's snapshot is taken by the first run of that hour that gets it. BTC is stored once for all watches.

## Pace

The job runs every 5 minutes. One call every 0.5 s per venue (`perps_books.Venue`), a 429 waits Retry-After or 2, 4 and
8 s, then the venue stops for the run; no new call after 120 s. Upbit is asked once, never again within a run. Calls:
with nothing watched 1 a run, 0.2 a minute. One coin on both venues in its first 24 hours: 1 Upbit, 3 Hyperliquid
(weight 24) and 4 Kraken Futures, 8 a run, **1.6 a minute** on average; after that 0.3 a minute.

## Storage

Point in time with `lab.collect.pit` under `<data>/free/upbit_quotes/`: `listings.parquet` (one row per new market),
`books/<UTC day>.parquet` (one row per venue, symbol and slot; the first value stays), `state.json`, `health.json`.

**Budget: under 5 MB a day.** `perps_books` stores 0.2 to 0.26 kB a snapshot in full files; at 0.5 kB one coin on both
venues is 0.6 MB on its first day and about 1 MB over its 8 days, so under 0.1 GB a year. Ten new markets on one day are
3.2 MB. The feed is red when the last finished day is over 5 MB. Nothing is deleted.

## Health rule (feed `upbit-quotes`)

- Red when the list was not read for 2 hours (failed and skipped answers alike).
- Red when an open watch has under 90 % of its slots on a finished UTC day. A slot counts per symbol, coin and BTC, and
  only with book, mark price and funding rate. It stays red until the watch ends, since the hole cannot be filled.
- Red over the storage budget.
- With no watch open it is green and says "no listing being watched".

## Report

Per listing: the time first seen, the venues, half spread and cost of 100, 500 and 2,000 USD on each leg (the coin sold
into the bids, BTC bought from the asks, half spread and impact against the mid by `m4_fill_c2`'s walk, no fee) at first
sight, after 1 hour and at the next 00:00 UTC, funding so far, coverage. The snapshot is the first one within 30 minutes
from each of the three times, shown with its own time. Funding so far is the sum over the finished clock hours since
first sight of the last rate recorded in each, with the number of hours that have one: an approximation of what the
venue settled. **No price, return or profit figure**, so that a later registration stays clean.

Upbit opened 85 won markets in 2025 and 95 in 2026 so far; about 40 a year had a perp that was old enough
(`results/upbit_listing_fade.md`: 40 events in 2025). About 40 usable listings a year are a few a month: no verdict can
be read from this in January 2027.

## Trials

**0 trials.** No configuration's performance is computed and nothing is searched. Declared in `lab.ops.trial_audit`.
