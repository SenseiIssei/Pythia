# Stink asks: resting sell orders 4, 7 and 10 % above the last hour's close, the mirror of S1 (pre-registration)

Registered 2026-12-27 and committed alone, before the study's code and before any fill of the new rule was counted. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's
windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox from 2026-07-01), the readiness ladder
(`lab.ops.ladder`). Code, written after this file: `lab.experiments.stinkask`. Result: `results/stinkask.md` and `.json`. Nothing
here may change once a number exists. Paper only: no download, key, order or book; nothing a live bot, a wallet or the engine
reads changes. F1, F2 and C1, their jobs and their judging dates stay as they are.

## Question

Does the exact mirror of S1's rule earn: post-only sells resting 4, 7 and 10 % above the last close before every full UTC hour on
the 20 coins with stored minutes, covered 3 % lower or after 6 hours?

**Who pays.** Shorts whose margin runs out must buy at any price, and market makers pull their offers just as they pull their bids
in a crash. The forced buyer pays the resting seller. **Why it may fail.** Upward jumps are more often news than forced buying and
need not come back, and a short's loss has no limit. The listing shorts (`results/hl_listing_short_n3.md`,
`results/coinbase_listing_fade.md`) lost their edge to exactly such jumps.

**Closest.** `stinkbid_s1`, `stinkbid_x17`, `stinkbid_vol`, `flush_long`, all on the long side. The sell side is in none of them.

## Said openly

- **S1's result on the other side is known**, and so is X17's on the same 20 coins and minutes: 346 fills at +84.7 bps and 4,261 at
  +55.9 bps net at 9 bps a round trip, about 11 less at 20; 4 of 4 years positive. The levels, the target and the 6 hours are S1's, taken over and not
  chosen here. That the coins fell and jumped in these years is known in general; that all 20 still trade is hindsight.
- **Not known:** any fill, count, return or account of the sell side.
- No other level, exit or coin list is computed, not in a test on real prices and not beside the result.
- Binance spot stands in for Hyperliquid's perps, as in S1. `results/stinkbid_hl_lows.md` puts the difference at about -11 bps a
  fill on the bid side; for the sell side it is not known.

## Data

`<data>/hist/binance_spot/klines_1m` of S1's 3 and X17's 17 coins, only the files of months before 2026-07, from each coin's first
month on. **Nothing from 2026-07-01 on is read**, of prices or funding; of S1's and X17's stored fills only those that were out before
that day are used. Funding: `<data>/free/perps_all/hyperliquid/funding`.

First stop, before any number: S1's own code on these minutes must give every judged fill stored in `stinkbid_s1.json` and
`stinkbid_x17.json` that was out before 2026-07-01 again, in every field. `lab.experiments.stinkbid_s1` itself is not changed.

## The rule

- **Ask.** At every full UTC hour H, per coin, `close(H) x (1 + d)` for d = 4, 7 and 10 %, close(H) the close of the last minute before H
  (within the hour before it; else no ask). It stands for [H, H + 60 min).
- **Fill.** The first minute of the hour whose high is at least 0.2 % above the ask (`high >= ask x 1.002`), in full at the ask.
- **Cover.** A take profit at `entry x 0.97`, live from the minute after the fill minute, filled at that price when a minute's low is
  at least 0.2 % below it (`low <= 0.97 x entry x 0.998`); else at the close of the first minute that ends 6 hours or more after the fill
  minute's end. Both in one minute: the higher, so the worse, of the two prices. No stop.
- **One position per coin and level**; the next ask is the one of the first full hour after the exit minute.
- A position still open at the last minute read is covered at its close.
- **Gross** a fill = `1 - exit / entry`, the short's gain over its entry notional. It has no lower limit.

## Costs

- **20 bps a round trip is the judged level**, 9 bps is shown beside it.
- **Funding** of the perp is added over the hold: the short receives rate x price at every settlement from the first full hour after the
  fill minute to the end of the exit minute, and pays when the rate is negative; price is the last spot close over the entry (`stinkbid_hl_lows.pays`,
  its sign turned). A fill in a time without stored funding (before the coin's first settlement, or no hour of the hold stored) gets 0, and
  the share of such fills is stated; single missing hours take the mean of the hold's stored ones.
- **Net = gross + funding - costs. The bars read this net.** The bars without funding stand beside it and decide nothing.

## The book

10 USD an order, 60 slots (20 coins x 3 levels), 600 USD cash that funds every order at once. Equity on an hourly grid: cash, realized net,
open positions marked at the hour's last close; drawdown from the running peak in % of the peak (S1's book, mirrored).

## Judged, pooled over all coins and levels at 20 bps, fills 2022-12-01 to 2026-06-30 by fill minute

**Pass** only if all hold:
- (a) at least 300 fills;
- (b) mean net above 40 bps a fill;
- (c) t above 3 with the fills summed by day: per UTC day of the fill minute the sum of the net of its fills, over the days with a fill,
  mean / (standard deviation / square root of the number of days);
- (d) summed net above 0 in at least 3 of 4 equal parts of 327 days, from 2022-12-01, 2023-10-24, 2024-09-15 and 2025-08-08, the last one
  among them;
- (e) at least 60 % of the coins with 10 or more fills with a summed net above 0;
- (f) drawdown of the 600 USD book under 15 %;
- (g) mean net a fill still above 0 without the fills of the three UTC days with the highest summed net.

All hold: a registration for a forward paper record on Hyperliquid's own minutes is proposed to the owner, no money. One fails: the idea
ends, and no single level or coin is rescued.

## Beside, judging nothing

- By coin, by level, by part and by R6's windows; gross, funding and net at 20 and 9 bps; the time before 2022-12-01.
- The ten worst fills with the highest price of the hold.
- The most positions open at once and when.
- **The worst minute of an uncapped 1x account marked at the highs**: 600 USD, every order 10 USD whatever is open already, open positions
  marked at every minute's high: the largest fall from the running peak of the equity at minute closes, and the lowest equity over open notional
  (5 % is `stinkbid_capital`'s stand-in for a liquidation). It goes on after a breach.
- **The weekly correlation** with S1's and X17's stored fills: net summed per 7 days from 2022-12-01 by fill minute at 20 bps,
  weeks without a fill 0; the asks with funding, S1's and X17's as stored without; with each study and both together.

## Checks

- **Leak.** `lab.leak.check` on the rule from the raw minutes of all 20 coins, 2024-11-05 to 2024-12-04 (taken because the market is
  known to have risen fast then, before any fill was counted): outputs are each entry and each exit, known at the end of their minute.
  Cuts at the harness's quantiles, at the last three entries and the last three exits, and a minute before each. No entry in these days
  or a leak: the run stops without a number. A test plants an entry known a minute early, and the check must turn red.
- **Tests** on hand-built bars, among them a coin that doubles inside the hold, a take profit in the minute of the time exit, each bar at its
  edge, and prices turned upside down.
- **A second program** that imports nothing of the study walks the raw minutes and must give every judged fill again and the mean net at 20 bps
  with and without funding.

## Trials

One trial, `hand:stinkask:rule`, family hand, registered in R5 before the numbers (the run's registry copy) and declared in
`lab.ops.trial_audit` with the code. The levels are one rule; the costs, coins, parts and the time before are readings of it.

No number.
