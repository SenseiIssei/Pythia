# After a market-wide crash hour, long the coins that fell furthest beyond their beta, against BTC (pre-registration)

Registered 2026-12-28 and committed alone, before the event table, the study's code and any return. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's
windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox from 2026-07-01), the readiness ladder
(`lab.ops.ladder`). Code, written after this file: `lab.experiments.cascade_residual`. Events: `results/cascade_residual_events.csv`,
committed before the trade's code. Result: `results/cascade_residual.md` and `.json`. Nothing here may change once an event is
known. Paper only: no download, key, order or book; nothing a live bot, a wallet or the engine reads changes.

## Question

In an hour in which the whole market falls, some coins fall much further than their usual link to BTC explains. Do they catch up over
the next day by more than the costs?

**Who pays.** Leveraged longs are closed by force at any price, and in thin coins nobody stands on the other side for a while. The
liquidated traders pay whoever buys after them. **Why it may fail.** The hardest hit coins often have a reason (a hack, a delisting, an
unlock), and the rebound may be over within minutes, before this rule enters.

**Closest.** `family_reversal` bought losers every 1 to 7 days regardless of a crash and failed. `flush_long` bought BTC or five majors
after a three-day flush (23 events, not shown). `stinkbid_s1` and `stinkbid_breadth` are resting bids filled inside the minute, long only,
6 hours; the wider coin set made about 11 bps a fill. `stinkbid_hedge` found most of that rebound in the coins and not in BTC, on 20
large coins and inside 6 hours. New here: entry after the hour is over, hedged, held a day, picked by the residual.

## Looked at before writing: counts only

- The director counted the hours with a median at or under -4 %, without any return after them: 251 hours on 179 days from 2020-01 to
  2026-06, only 4 days in 2026, on coins that have a perp file at any time. The count here will differ: only coins whose perp is listed
  at that hour, 28 days of history needed, and at most one event in 24 hours. Both counts stand in the result.
- Coins with both a spot pair and a live perp, median of the month: 8 in 2020-01, 24 in 2020-03, 54 in 2020-09, 108 in 2021-04, 141 in
  2022-05, 226 in 2023-12, 367 in 2026-06. So before about 2021-04 "the 100 most liquid" is every coin there is.
- The daily closes of each perp and its spot pair agree up to a power of ten, except on a perp's or pair's last days: no ticker
  stands for two coins at once. No coin has two live perps on one day.
- BTC's hourly bars have 15 gaps of 1 to 5 hours (Binance outages), the last on 2023-03-24.
- No event of this study, no residual and no return after an hour was computed.

## Data

`<data>/hist/binance_spot/klines_1h` (prices, quote volume), `hist/binance_um/funding`, `hist/binance_um/klines_1d` (only whether a perp
is listed), `free/perps_all/hyperliquid/listings.json`. Delisted coins included. **No file and no row from 2026-07-01 on is read**; an
event whose exit would close after 2026-07-01 00:00 UTC is not taken.

- A bar without volume is no bar. **Reused tickers** as in `picks.hourly_segments`: more than 3 days without a bar, or a tenfold move
  from one bar to the next, starts another coin.
- **Coin and perp** are matched by `picks_ls.perp_base` on both names (1000PEPE is PEPE), and LUNA2 is LUNA's, DODOX DODO's, RAYSOL RAY's.
- Left out for good: `upbit_fade_control.NEVER` and `universe.NOT_COINS` (pegged and wrapped coins, gold, stocks, indices). BTC is the
  hedge and not one of the coins. Binance spot's JUP and SYRUP are missing in the store.
- **Spot stands in for the perp.** The long would be a perp; in a crash its price can differ from spot's. Not measurable
  here, since no hourly perp bars are stored for this span.

## The event

Hour t is the bar that opens at t; a return is close over the close of the bar before it, both present. For each hour:

- **A coin counts** when its perp is listed: a daily perp bar with volume on one of the 4 days before t's day (the store lacks three days of
  2022-02 for 48 perps), and a funding settlement in the 24 hours up to t's open; and it has at least 640 of the 672 hourly returns of the 28 days before t
  (t itself not in them) and a return in t.
- **Universe**: the 100 of these with the highest quote volume summed over those 672 hours. Ties by name. Fewer than 20 coins: no event is possible, since
  the picks and the control need 10 each.
- **Event**: the median return of the universe in t is -4 % or lower, and the last event's hour opened at least 24 hours before. The first hour counts, not the
  deepest.
- An event counts only if BTC has a return in t and a bar in t + 1.

**The stop.** Fewer than 100 events: the study ends there, and no return is computed; no limit is moved.

## The rule

- **Beta** of a coin: the slope (with intercept) of its hourly returns on BTC's over the 672 hours before t, where both exist.
- **Residual** = the coin's return in t minus beta times BTC's return in t.
- **Picks**: the 10 lowest residuals. **Control**: of the rest, the 10 with the smallest absolute residual. Ties by name.
- **Entry** at the close of bar t + 1, one full hour after the event hour closed: buy the 10 in equal parts, together N, and short BTC for N.
  **Exit** at the close of bar t + 25, 24 hours later. No stop, no rebalancing. So no two events overlap.
- A coin without a bar in t + 1 is not bought; the others share N. A coin whose bars end or whose ticker breaks inside the 24 hours is closed at its last close, and so is one without a
  bar in the exit hour. Both are counted.
- **Funding on both legs**: every stored settlement after the entry up to and including the exit, on the last hourly close over the entry's. The long pays a
  positive rate, the BTC short receives it. A held coin without any stored settlement in the 24 hours counts 0 and is reported.

**Costs**: 30 bps a round trip on the coins (crash spreads are wide) and 10 on BTC, 40 bps of N an event. Also shown: 50 on the coins and 10 on BTC.

**Net of an event** = mean return of the coins - BTC's return - the coins' funding + BTC's funding - costs, in bps of N, the notional of one leg.
The control is the same trade with its 10 coins, same hours, same costs.

## Judged, all six at 40 bps

1. mean net above 60 bps an event;
2. t of that mean above 3, the events of one week (Monday 00:00 UTC, by the event hour) as one cluster
   (the formula of `korea_volume_fade.clustered_t`);
3. the first and the second half of the events in time order both above 0 (the first has one fewer if the number is odd);
4. the mean difference to the control above 0, with t above 2, clustered the same way;
5. mean net above 0 without the best three events;
6. mean net above 0 over the events from 2023-01-01 on with only those of the same 10 picks that Hyperliquid listed (on the event's
   day and the day before, `upbit_listing_fade.live_on`), in equal parts. The picks are not chosen again. An event without such a pick is left out; Hyperliquid's first
   listings are from 2023, so the first months of that year will be missing.

**All hold**: a paper book is proposed under its own registration, no money. None is built here. **One fails: the idea ends**, and no other threshold,
holding time or number of coins is tried.

## Beside, judging nothing

The means at 60 bps in all (50 and 10); the legs, funding and costs apart; per year and in R6's two windows; the control's own mean and t; the best and the
worst events; how often a coin was not opened or ended early; the size of the residuals; the DSR of the daily series (days without an
event are 0) over the registry's pool.

## Checks

- **Leak.** `lab.leak.check` on the whole choice (events, picks, control) from the raw arrays, cut at the first, the middle and the last event's hour,
  the hour before each, and the harness's quantiles; and at **every** event's hour on the choice from the 28 days before it. A leak: the run stops
  without a number. A test plants a choice that knows the next hour, and the check must turn red.
- **Tests** on made-up coins: the 24 hours between events, the limits of a coin, the picks and the control, a coin that ends, funding's
  sign and hours, nothing read from 2026-07 on, each condition at its edge.
- **A second program** that imports nothing of the study reads the raw files and must give every event, every pick and every event's net again, and the mean.

## Trials

One trial, `hand:cascade_residual:rule`, family hand, registered in R5 before the numbers (the run's registry copy) and declared in
`lab.ops.trial_audit` with the code. The costs, the halves, the control and Hyperliquid's coins are readings of it.

No number.
