# Stink bids with a BTC short beside every filled bid (pre-registration)

Registered 2026-12-28 and committed alone, before the study's code and before any hedged number was computed. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's
windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox from 2026-07-01), the readiness ladder
(`lab.ops.ladder`). Code, written after this file: `lab.experiments.stinkbid_hedge`. Result: `results/stinkbid_hedge.md` and
`.json`. Nothing here may change once a number exists. Paper only: no download, key, order or book; nothing a live bot, a wallet or
the engine reads changes. F1, F2 and C1, their jobs and their judging dates stay as they are.

## Question

At 2x the stink bids would have lost 87 % of the starting equity on 2025-10-10, so the lower end needs over 30,000 EUR for
180 EUR a month. Does a BTC short of the same size, opened when a bid is filled, take the market's fall out and leave what the bid
is paid for?

**Who pays.** Forced sellers push a single coin under the market; that overshoot pays the bid. The fall of the whole market is a risk
the bid takes without being paid. **Why it may fail.** If the rebound itself is mostly the market's, the short gives it back, and
its costs come on top. It also comes a minute late, so whatever BTC does up to then stays in the result. Then the idea ends, and the
split below says what the edge is made of.

**Closest.** `stinkbid_cap` (fewer positions: the drop halved, the best paid fills skipped), `stinkbid_vol` (other distances),
`stinkask` (the mirror, failed), `flush_long` (long BTC after a flush). None holds a hedge.

## Said openly

- **No new evidence for the edge.** The fills and the crashes were known before, and the wish for a hedge comes from them. A pass is
  a reason for a paper twin with its own registration, not evidence.
- Known of the unhedged rule on this window (`results/stinkbid_cap.md`): 4,276 fills at +47.3 bps at 20 bps, the parts +38.6, +69.3,
  +55.9 and -1.2 bps, the levels +6.4, +144.0 and +237.3 bps; at 2x a worst drop of 86.7 % at 2025-10-10, 18.22 net a year per 100,
  6.74 at the lower end, 32,044 EUR for the goal there.
- **The bar of 30 bps leaves the short at most about 17 bps a fill** for its costs (about 13) and for BTC's rebound together.
- **Not known:** any return of BTC over the hold of a bid, any hedged fill or account.
- One hedge ratio (1), one hedge coin, one delay. No other is computed, not in a test on real prices and not beside the result.
- Binance spot stands in for Hyperliquid's perps, BTC's too. `results/stinkbid_hl_lows.md` puts the difference at about -11 bps a
  fill for the bids; that is not in this study and holds with and without the short.

## Data and the stops

`<data>/hist/binance_spot/klines_1m`, the 20 coins of S1 and X17; funding from
`<data>/free/perps_all/hyperliquid/funding/BTC.parquet`. Before any hedged number:
1. **The fills.** S1's rule on the minutes before 2026-12-01 must give the 346 and 4,261 judged fills stored in `stinkbid_s1.json`
   and `stinkbid_x17.json` in every field.
2. **The accounts.** `stinkbid_capital.account` on them must give the six stored accounts and lower ends of
   `stinkbid_capital.json` (`stinkbid_cap.stored_again` does both). This study's own account without a short must give
   `stinkbid_capital.account`'s result on this window in every field.
3. **The leak check**, below, must be clean.

If one fails the run stops. The rebuild is the only thing that reads minutes from 2026-07-01 on; the study itself runs on minutes
and funding before 2026-07-01 00:00 UTC only. A position open at the cut closes at the last close, its short with it.

## The rule

- **Bids.** `lab.experiments.stinkbid_s1` unchanged, on the 20 coins: bids 4, 7 and 10 % below the last close before every full UTC
  hour, out at +3 % or after 6 hours, one position per coin and level.
- **The short.** Every filled bid in a coin other than BTC gets a short in the BTC perp of the bid's notional at entry, opened at
  BTC's close of the minute after the fill minute, closed at BTC's close of the minute after the bid's exit minute. The number of
  BTC stays fixed in between. A minute BTC lacks takes its last close.
- **BTC's own bids** stay unhedged.
- **One position.** The shorts of all open bids are one BTC position. Its result is the sum of the parts. Where one part opens and
  another closes in the same minute only the difference would trade; **that saving is not credited** to any bar, it is stated beside.

## Costs

- The bid: 20 bps a round trip, as in the closest studies. Its own funding is left out, as there (about 0.4 bps a fill).
- The short: Hyperliquid's base taker fee, 4.5 bps, plus 2 bps, a side, so 6.5 bps of the notional at entry and 6.5 bps of the notional at
  exit. Today's fee for the whole window, though it was 2.5 and 3.5 bps before 2025-05.
- Funding of the BTC perp by `stinkbid_hl_lows.pays`, its sign turned: the short receives rate x price over its entry at every
  settlement from its opening minute to the end of its closing minute, and pays when the rate is negative. Before the first stored
  settlement (2023-05-12) it counts 0; the share of such fills is stated.
- **Net a fill** = the bid's gross - 20 bps + the short's gross + its funding - its costs, per unit of the bid's notional. A BTC bid: its
  gross - 20 bps.

## The account

`stinkbid_capital.account` (orders of L x E0 / 60, income above the start out monthly, 5 % maintenance margin as a stand-in, a
liquidation costs the account), 2022-12-01 to 2026-06-30, at 20 bps, with and without the short, at 1x, 2x and 3x; 2x is judged. With it:
- the bids' size follows the same rule and looks at the bids alone, so no bid is skipped or shrunk for the short's margin; the
  short's notional counts in the margin ratio, a BTC bid is not set off against it. The largest notional of both sides over the
  equity is stated;
- **marks: bids at every minute's low, the short at BTC's high of the same minute.** Both extremes do not happen at once, so this
  overstates the drop. The same with the short at BTC's close stands beside it and decides nothing;
- the short's fee leaves at each side in its minute, gross and funding come at its close.

Equity for 180 EUR net a month from the mean and from the lower end (2.5th percentile of 10,000 draws of whole weeks, seed 0),
before tax, EUR/USD as stored in `stinkbid_capital.json`; whether a bid's order there is above the 1,943 USD of
`stinkbid_exit_depth`.

## Judged, fills 2022-12-01 to 2026-06-30 by fill minute, all coins and levels, BTC's own bids included

**Pass** only if all five hold for the hedged rule:
- (a) mean net a fill at least 30 bps;
- (b) t above 3 with the fills summed by day (`stinkask.day_t`: per UTC day of the fill minute the sum of the net, over the days with a
  fill);
- (c) worst drop at 2x at most 45 % of the starting equity (the account's `dd_low`: from the running peak of hourly wealth to a minute's
  worst mark);
- (d) summed net above 0 in all 4 equal parts of 327 days, from 2022-12-01, 2023-10-24, 2024-09-15 and 2025-08-08;
- (e) equity for 180 EUR a month at the lower end at 2x below the unhedged account's in the same run; no equity being enough is a
  fail.

All hold: a registration for a paper twin is proposed to the owner, nothing more. One fails: the idea ends, no second ratio, coin or
delay.

## The split: what the edge is made of

Per hedged fill, before costs: **BTC's part** is BTC's return while the short is open (what the short gives back when BTC rises), **the
coin's part** is the bid's gross less BTC's part. By level (4, 7, 10 %) and for all: fills, gross, both parts with their t by day,
the short's costs and funding, net without and with it. BTC's own bids stand apart. BTC's part over the gross is the
share of the rebound that was the market's. A beta of 1 is the hedge's, not an estimate.

## Beside, judging nothing

- Both rules: fills, net, t by day, worst fill; by part, by level, by coin and by R6's in sample and validation windows.
- The 20 deepest cascades of the unhedged rule (`stinkbid_capital.concurrency`), each with and without the short: depth and net.
- The largest BTC short, the saving from netting, the fills without stored funding.

## Checks

- **Leak.** `lab.leak.check` on the rule from the raw minutes of all 20 coins, 2025-09-20 to 2025-10-14 (`stinkbid_cap`'s days, the
  deepest cascade is in them): outputs are each entry and exit and each opening and closing of a short with its price, known at the
  end of their minute. Cuts at the harness's quantiles and at the last three of each kind and a minute before each. No short in these
  days or a leak: no number. A test plants a short that uses the next minute's close, and the check must turn red.
- **Tests** on hand-built minutes: the two delays, BTC unhedged, a gap in BTC's minutes, the cut, fees and funding, the account
  without a short equal to `stinkbid_capital`'s, an account by hand with it, the split, each bar at its edge.
- **A second program** that imports nothing of the study walks the raw minutes and must give every judged fill, every short's entry,
  exit and funding, the mean net, and the 2x account's drop, net a year and lower end again.

## Trials

One trial, `hand:stinkbid_hedge:rule`, family hand, registered in R5 before the numbers (the run's registry copy) and declared in
`lab.ops.trial_audit` with the code. The leverages, marks, levels, coins, parts and cascades are readings of it; the unhedged rule is
S1's and X17's, already counted.

No number.
