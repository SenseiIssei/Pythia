# Stink bids: the order size limit from recorded Hyperliquid books (pre-registration)

Registered 2026-12-26 and committed alone, before the study's code and before any cost, spread or depth of these books was
computed for it. Context: `results/review_2026-10-27.md` (sections 2 and 3), `results/stinkbid_capital.md` (the 103 USD limit),
`results/event_books_capital.md` (that limit binds first, from 2,877 EUR at 2x), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox from
2026-07-01), the readiness ladder (`lab.ops.ladder`). Code, written after this file: `lab.experiments.stinkbid_exit_depth`.
Result: `results/stinkbid_exit_depth.md` and `.json`. Nothing here may change once a number exists. Paper only: no download,
account, key, order or book; nothing a live bot, a wallet or the engine reads changes, and no paper book, job or catalog entry.

## Question

`stinkbid_capital` lets an order be at most 5 % of the USD traded in its exit minute, which gives 103 USD. That is a stand-in
for depth. What does a market exit cost at each size on the books the lab has recorded, and which size do they carry?

## Said openly

- **0 trials.** No rule, level, exit, coin or leverage changes and nothing is searched: a cost measurement on fills already counted.
  Declared in `lab.ops.trial_audit`. The pair of `event_books_capital` is stored at 9 bps only; section 5 charges its
  bids the 20 bps `stinkbid_capital` already counted. That is a dearer reading of a counted cell, picks nothing and is
  no evidence for an edge.
- **About a month of recording holds few cascades and nothing like 2025-10-10**, when books may have been far thinner. Whatever comes
  out, the result **proposes no real money and no larger size**.
- **Looked at before writing**: layout, coins, slots and times of the books, two kPEPE books of 2026-12-10 (to learn that
  price and size are per 1,000 PEPE), the depth `event_books_capital` published for other coins, and the number of stressed
  snapshots per coin (from candles alone). No exit cost of any size.
- **What that count showed, and the choice it forced.** Hyperliquid's own minutes begin 2026-11-28 10:24 UTC for BTC, ETH and SOL
  and 2026-12-06 08:50 for the other 17, after the window's one cascade across all coins (2026-12-03 to 12-05). On these
  minutes alone 6 coins have a stressed set (BTC, ETH, SOL, DOGE, FIL, NEAR) and 14 have none, though their books were recorded in
  that cascade. So section 2 fills the time before with Binance spot's minutes, the stand-in S1 and X17 were judged on:
  19 coins then have at least 30 stressed snapshots, TRX has none. The version on Hyperliquid's minutes alone is reported
  beside it with its own limits and reading.

## 1. Books

`<data>/perps_books/hyperliquid`, slots of the full UTC days 2026-11-24 to 2026-12-25: 32 days, 9,216 slots a coin, up to 20 levels a
side, the 20 coins of `stinkbid_capital` (PEPE is kPEPE).

- A book without an ask, or whose best bid is not under its best ask, has no mid: it is **broken**, left out, counted, and lacks
  in the coverage. A book with an ask but **no bid** is unfilled at every size.
- **Coverage** per coin: usable books over 9,216. A coin under 90 % is named and left out: no limit of its own.
- **Scale check**: the median of mid over the last finished Hyperliquid minute's close must be within 1 % of 1 for every coin,
  otherwise the run stops (kPEPE's thousand).

**The walk.** An order of S USD is the quantity S / mid. It sells into the bids from the best one down. Cost in bps = 1 less the
average price over the mid. If the levels end first the order is **unfilled** at that size: no cost, nothing extrapolated. Sizes:
50, 100, 250, 500, 1,000, 2,000 USD.

Per coin and size: number of books, unfilled, mean over the filled ones, and median, 90th and 99th percentile over all, where an unfilled
book ranks as dearer than every filled one (a percentile that falls on one is shown as "unfilled").

## 2. The three sets

1. **All** usable snapshots.
2. **Stressed**: in the 6 hours before the snapshot's book time a minute already finished had a low at or under 0.96 times the last close
   before that minute's full UTC hour (S1's reference price, its 4 % bid, its 6 hours of holding; without the 0.2 % through).
   Minutes: Hyperliquid's (`free/hl_candles/m1.parquet`) from the coin's first full hour there on, before it Binance
   spot's (`hist/binance_spot/klines_1m`). Only a price against its own reference is read, so the venue's scale does not matter.
3. **Real exits**: for every closed exit by time of F1 (`paper/stinkbid`, rows of venue hyperliquid) and F2
   (`paper/stinkbid_f2`) in the window, the usable snapshot nearest to the end of the exit minute, at most 5 minutes away. An exit
   without one is counted.

For each set: snapshots, separate UTC days, and per coin both.

## 3. The size limit per coin

Round trip = 1.5 bps maker fee at the entry + 4.5 bps taker fee at the exit + the measured mean exit cost in the stressed set. **The limit
is the largest of the six sizes at which that is at or under 20 bps** (exit cost at or under 14 bps), `stinkbid_capital`'s dearer case.

- A size with an unfilled stressed book does not pass: its mean would leave out the worst books.
- No interpolation between sizes and nothing above 2,000 USD: a limit of 2,000 means "2,000 or more". If 50 USD fails the limit
  counts as 0.
- **Under 30 stressed snapshots (or left out by coverage): no limit of its own, the old one stays**, for the reading 103 USD and in
  section 4 the coin's own 5 % of the exit minute.

## 4. The study's limit

As in `stinkbid_capital`: per judged fill (4,607) the smaller of its limit at entry and, for exits by time, at exit; the study's limit is
the **10th percentile over all fills**. Only the exit's part changes: the coin's new limit, shared equally by the rule's own orders that
leave that coin in that minute. The entry keeps its 5 % of the fill minute, because a resting bid's fill is not measured here.
Beside it the smallest limit of any coin, the point from which the first coin's exit is too large.

## 5. In the accounts, 1x and 2x at 20 bps

- `stinkbid_capital`: its stored cells at 20 bps.
- `event_books_capital`: the stink bids alone and the pair with the bids at 20 bps instead of 9, everything else as stored: the same fills
  and events, the fade's 40 bps, its stored N (the split is not computed again) and its stored depth of 992 USD.
- Per cell: the equity from which the bids' limit binds (limit over the order's share of the equity, each study's own stored
  EUR/USD), for the pair also which limit binds first, and the income a month up to there, from the mean and from the lower end
  of the bootstrap by week, **before tax**, funding of the stink bids left out as before. Old and new limit side by side, and
  the stored 9 bps cells beside them.

**The check that comes first.** With the old limit the stored numbers of both studies must come back: the fills, the volume
ratios, the limit's cells and percentiles, the accounts at 1x and 2x with their weeks, the equities, `event_books_capital`'s cells
at 9 bps and its equities from which the limits bind. Equal means every stored field, within 1e-12 relative (a double's
rounding); the largest difference is stated. Otherwise the run stops and there is no result.

## The reading, fixed now

The median of the limits of the coins that have one of their own (section 3):

- **"the limit was the proxy"** at 250 USD or more;
- **"the limit is real"** under 150 USD;
- otherwise **"in between"**.

With it, not deciding: how many coins have a limit of their own, the same median over all 20 with 103 USD for the others, and the reading
on Hyperliquid's minutes alone. If one of them would read differently, the same paragraph says so.

## Limits known now

- One snapshot every 5 minutes, about 50 seconds into its slot: the seconds in which a cascade empties a book are mostly missed.
- Stressed snapshots come in runs of 72 after one touch, most of them hours later. They are few events, not many: the days say more
  than the snapshots.
- A recorded book is what was shown. Quotes can be pulled before an order arrives, and all of the rule's users leave six hours after
  the same minute.
- The entry side keeps the volume stand-in; fees are the base tier.

No number.
