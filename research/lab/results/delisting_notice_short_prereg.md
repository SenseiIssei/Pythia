# Short the perp after Binance's spot delisting or monitoring notice (pre-registration)

Registered 2026-12-24 and committed alone, before the study's code, its event table and any return. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox
from 2026-07-01, not read), the readiness ladder (`lab.ops.ladder`), T4 (`results/book_depth_t4.md`). Code:
`lab.experiments.delisting_notice_short` (written after this file). Event table:
`results/delisting_notice_short_events.csv` (committed before the run). Result: `results/delisting_notice_short.md`.
Nothing here may change once a number exists. Paper only: no account, key, order or book; nothing a live bot, a wallet
or the engine reads changes.

## Question

After Binance says it will delist a coin's spot market, or puts the monitoring tag on it, does the coin still fall
against BTC from the next daily close on, by enough to pay for the trade?

**Why it should exist and who pays.** After a spot delisting notice, holders on Binance must sell or withdraw before a
fixed date; after a monitoring tag many are restricted or leave. Those who sell late pay. **Against it:** the first
drop comes within minutes, and shorts may pay heavy funding. The question is only what is left from the next daily
close on.

**Closest in the lab.** `delist_hazard` predicts delistings before any notice and found no use as a filter;
`upbit_listing_fade` has the same trade on the opposite event and passed. Every other study uses the notices only to
drop coins (`lab.universe`).

## Data (all stored, read only)

- **Notices**: `<data>/book_depth/delistings.parquet`, kinds spot and monitoring with an announcement time, `known_us`
  as the clock; kind perp for the perps' own notices.
- **Perps**: Binance USD-M daily bars and funding, `<data>/hist/binance_um/klines_1d` and `funding`, delisted perps
  included. **Venues**: `<data>/free/perps_all`, as in the listing study.
- Everything from 2026-07-01 00:00 UTC on is cut on loading.

**Looked at before this text**: the notices, tickers, which days have a bar and volume, and Binance's public article
titles and texts. No price after a notice and no return was computed.

**Two gaps of the stored table, found while writing:**
1. **Notices that also end a perp.** 14 of the spot notices from 2023-03-17 to 2026-06-05 say in their text that Binance
   Futures settles the perps of the same coins 3 to 8 days later. The table has no perp row for them, because the
   collector reads a perp delisting only from an article of its own. The bars agree: each of these 35 perps last traded
   on exactly the day the text names.
2. **Missing tags.** The collector's title reader skips a tag notice that also removes tags. Missing up to 2026-06-23
   are those of 2024-01-04, 2024-07-01, 2024-10-03, 2025-01-02, 2025-04-03, 2025-10-09, 2026-03-06 and 2026-04-14, and
   the spot notice after the vote of 2025-04-08.

The event source stays the stored table: the second gap is not filled here, it is named in the result. The first is a
fact the exclusion below needs, so it is filled by hand.

## Events

One row a notice and coin, known by 2026-06-23. **d** is the UTC day whose close is the first one at least one hour
after `known_us`. A row is an event if none of these holds, tried in this order:
1. **no perp**: no USDT perp of the coin among the stored ones (`upbit_listing_fade.symbols_of`: its ticker table and
   multiplied contracts; by hand also DODO as DODOX);
2. **a later notice**: the coin's first notice lies at most 60 days before. The first counts, whatever became of it; the
   next one after more than 60 days is a first again;
3. **own perp's delisting announced** by the close of d: a perp row of the same symbol in the table, or the spot
   notice's own text (by hand, each with its settlement day). An old notice counts too when the perp was opened again
   (TLM). BLZ's of 2022 does not, Binance took it back;
4. **perp under 30 days old**: its first bar is later than d - 30;
5. **perp dead or reused**: `upbit_listing_fade.broken` on the days d - 30 to d;
6. **swap or rename**: Binance completed one of the coin from d - 30 to d + 7. By hand from its titles, listed in the
   code with the day. Older ones are no reason, their perp carries the new name.

The table names every row with its reason, and the venues that listed the coin's perp on d.

## The rule (one)

`lab.experiments.upbit_listing_fade`'s trade, unchanged but for the costs:
- **Entry** at the daily close of d: short the coin's perp, long BTC's perp, equal notional N a leg.
- **Exit** at the close of d + 7, both legs, or at the perp's last close with volume, BTC on the same day. No stop.
- **Return on N**: -(coin's return) + BTC's return + the coin's funding received - BTC's funding paid - costs, each
  settlement as it was.
- **Costs**: 60 bps of N for the round trip of the pair, these coins are thin; stress 120 bps.

**One observation is an announcement day**: the plain mean of all events with the same d. Coins of one notice move
together.

## What is reported

Over announcement days: mean, median, share won, t (mean over sd / sqrt(n)); the 5 % bound of the listing study's
bootstrap with each day as its own block (10,000 draws, seed 0); both halves (its cut); without the three best days; at
120 bps. Beside it, judging nothing: spot and monitoring apart, by year, by R6's window, the subset live on Hyperliquid
or Kraken Futures on d; the split into price, funding and costs; the move against BTC from the last daily close before
the notice to the entry, which the rule misses; the worst day and the worst coin; the highest price against a short;
days whose hold overlaps the one before.

## Reading rule

**Stop before the numbers.** With fewer than **30** announcement days in the committed table the verdict is "not
judged, too few". The run then ends there: it computes no return and registers no trial. A mean that may not be judged
would still colour every later version of the idea. **Expected:** counted by hand for this text, about 20 days are left,
so this is the likely end.

Otherwise **pass** only if all hold, at 60 bps unless said otherwise:
1. at least 30 announcement days;
2. mean net per announcement day above 150 bps;
3. t above 2.5;
4. the 5 % bound of the bootstrap over announcement days above 0;
5. both halves' means above 0;
6. the mean at 120 bps above 0;
7. the mean without the three best days above 0.

A fail ends the idea with no second threshold or hold. A pass proposes only a paper registration and says on how few
independent days it rests.

## Trials

One trial, `hand:delisting_notice_short:rule`, family hand, registered in R5 before the first return (the run's registry
copy) and declared in `lab.ops.trial_audit`. No grid; stress, halves, kinds and subsets are readings of the same rule.
Stopped at the count, the study computes no return: 0 trials.

No number.
