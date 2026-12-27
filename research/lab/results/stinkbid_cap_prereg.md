# Stink bids with a cap of 20 open positions (pre-registration)

Registered 2026-12-27 and committed before the study's code and before any fill of the new rule was counted; only the
trial's line in `lab.ops.trial_audit` goes with it. Context: `results/review_2026-10-27.md` (sections 2 and 3), R5's
registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation
2024-01-01 to 2026-06-30, lockbox from 2026-07-01), the readiness ladder (`lab.ops.ladder`). Code, written after this file:
`lab.experiments.stinkbid_cap`. Result: `results/stinkbid_cap.md` and `.json`. Nothing here may change once a number exists.
Paper only: no download, key, order or book; nothing a live bot, a wallet or the engine reads changes. F1, F2 and C1, their
jobs and their judging dates stay as they are.

## Question

Does S1's rule on the 20 known coins, unchanged except that **no bid rests while 20 or more of the 60 slots are open**,
cut the loss in a cascade and the capital the goal needs?

**Who pays.** The first bids filled in a cascade are paid by forced sellers for liquidity. When a third of all slots across all
coins is full, the fall is a market-wide repricing, and further fills buy the same risk again. **Why it may fail.** The fills
after the 20th may be the best paid ones (the deep levels earn most in S1 and X17). And a cap that acts from the next minute on
helps against a fall that takes hours, not against one that takes a minute: if the count jumps far past 20 within a
minute, the loss stays.

**Closest.** `stinkbid_capital` (no cap: 2x loses 87 % of the starting equity on 2025-10-10, 3x is liquidated), `stinkbid_vol`
and `stinkbid_breadth` (other distances, more coins, both failed). This changes neither distance nor coins, only the total
exposure.

## Said openly

- **No new evidence for the edge.** The fills and the table of the 20 deepest cascades were seen before: the ten busiest days
  hold 15 % of the fills and -17 % of the net, which is what suggests a cap. A pass is a better account design on known data.
- **20 is one third of the slots, chosen as a round number. No other cap is computed**, not in a test on real prices and not
  beside the result.
- Known of the uncapped rule on this window: 4,276 fills at +58.3 bps at 9 bps (so about +47 at 20), 2x at 20 bps over the longer
  window loses 86.7 % at the worst minute and needs 31,018 EUR at the lower end, 3x is liquidated at 2025-10-10 21:19 UTC.
- `results/stinkbid_hl_lows.md`: at Hyperliquid the fills would have earned about 11 bps less each. That is not in this study;
  it holds for both rules alike as far as anyone knows.
- **Not known:** any fill, count or account of the capped rule.

## Data and the stops

`<data>/hist/binance_spot/klines_1m`, the 20 coins of S1 and X17. Before any number of the new rule:
1. **The fills.** The new simulation with the cap off, on the minutes before 2026-12-01, must give the 346 and 4,261 judged fills
   stored in `stinkbid_s1.json` and `stinkbid_x17.json` in every field (`stinkbid_capital.same_as_stored`).
2. **The accounts.** `stinkbid_capital.account` on those fills must give the six stored accounts of
   `results/stinkbid_capital.json` (1x, 2x, 3x at 9 and 20 bps) again in every field, and the stored lower ends.
3. **The leak check** (`lab.leak.check`) on the capped rule's own decisions, below, must be clean.

If one fails the run stops. Then both rules, capped and uncapped, run on minutes open before 2026-07-01 00:00 UTC only: the capped
rule reads no minute of R6's lockbox. A position open at the cut closes at the last close (S1's exit `end`).

## The rule

Everything but the cap is `lab.experiments.stinkbid_s1`: at each full UTC hour bids 4, 7 and 10 % below the last close before
it, standing for that hour, filled at the bid when a minute's low is 0.2 % through it, out at +3 % (0.2 % through) or at the close
6 hours after the fill, one position per coin and level, a slot bids again at the first full hour after its exit.

- **Open** in a minute is every position from its fill minute to its exit minute, both included (as in `stinkbid_capital`).
- **The pull.** When a minute's fills bring the count to 20 or more, all fills of that minute still count, all of them. From the
  next minute on no bid rests, to the end of that hour, even if positions close in between.
- **The return.** At each full hour H the positions still open are counted (an exit in the minute before H is gone). Under
  20: every free slot bids for the hour as S1 does. 20 or more: no bid for the whole hour.
- **Simulated from the minutes, all coins together in time order**, not by dropping stored fills: a skipped fill leaves its slot
  free, so a later one can differ. The cap holds from the first stored minute on; judged are fills from 2022-12-01.

**The overshoot** is reported: for each time the count reaches 20, the count after that minute (each value, the median, the
most), and how many fills came in that minute.

## The account

`stinkbid_capital.account` unchanged, 2022-12-01 to 2026-06-30, both rules, 1x, 2x and 3x at 9 and 20 bps: orders of
L x E0 / 60, marks at every minute's low, income above the start out monthly, 5 % maintenance margin (a stand-in),
a liquidation costs the account. Equity for 180 EUR net a month from the mean and from the lower end (2.5th percentile of
10,000 draws of whole weeks, seed 0), before tax and without funding.

**Size limit: 1,943 USD an order** (`results/stinkbid_exit_depth.md`), the old 103 USD beside it, both as stored and not
computed again, EUR/USD as stored in `stinkbid_capital.json` (1.0685). Under 10,000 EUR an order is at most 534 USD at 3x, so the new
limit cannot bind where bar (d) holds and the old one would; the result says so.

## Judged, all at 20 bps a round trip, 2022-12-01 to 2026-06-30 by fill minute

**Pass** only if all hold for the capped rule:
- (a) no liquidation at 2x and at 3x;
- (b) worst drop at 2x under 45 % of the starting equity (from the running peak of hourly wealth to a minute's low, the
  account's `dd_low`);
- (c) mean net a fill not more than 5 bps below the uncapped rule's on the same window;
- (d) equity for 180 EUR a month at the lower end under 10,000 EUR at 2x or at 3x;
- (e) summed net of the fills above 0 in at least 3 of 4 equal parts of the window, 327 days each, from 2022-12-01, 2023-10-24,
  2024-09-15 and 2025-08-08.

All hold: a registration for a paper twin beside F1 and F2 is proposed to the owner, nothing more. One fails: the idea ends,
no second cap, no other minute or hour for the pull or the return.

## Beside, judging nothing

- Both rules side by side: fills, net a fill at 9 and 20 bps, worst minute (lowest margin ratio, drop), net a year, both equities.
- **The 20 deepest cascades** of the uncapped rule on this window (`stinkbid_capital.concurrency`: unbroken runs of minutes
  with a position, 10 USD an order, marked at the lows, 20 bps), each with and without the cap: fills, most open, depth, net at
  the end. The capped rule's fills belong to the cascade in whose time they fall, up to the start of the next one.
- The fills the cap skipped and the ones only the capped rule has, with their net; the hours without bids.
- R6's in sample and validation windows apart.

## Checks

- **Leak.** `lab.leak.check` on the capped rule from the raw minutes of all 20 coins, 2025-09-20 to 2025-10-14 (the deepest cascade is
  in it, so the cap acts): its outputs are each entry and exit (known at the minute's end), each pull (known at the end of the minute
  that reached 20) and each hour without bids (known at the hour). Cuts at the harness's quantiles, at the last three
  pulls, a minute before each, and at the first hour without bids after each. A test plants a pull that sees a minute ahead, and
  the check must turn red.
- **A second program** that imports nothing of the study walks the raw minutes once in time order and must give every
  capped and uncapped judged fill again, the pulls and their counts, and the mean net.
- Tests on hand-built minutes: the pull, the minute that overshoots, the return only at a full hour, a slot left free that fills
  later, the cap off equal to S1's code, each bar at its edge.

## Trials

One trial, `hand:stinkbid_cap:20`, family hand, registered in R5 before the numbers (the run's registry copy) and declared in
`lab.ops.trial_audit`. The costs, leverages, windows and cascades are readings of the same rule; the uncapped rule is
S1's and X17's, already counted.

No number.
