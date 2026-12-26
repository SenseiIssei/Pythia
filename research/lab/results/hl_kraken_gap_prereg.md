# Price gaps of the same perp between Hyperliquid and Kraken Futures (pre-registration)

Registered 2026-12-26 and committed alone, before the study's code and before any gap was computed. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's
windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox from 2026-07-01), the readiness ladder
(`lab.ops.ladder`). Code, written after this file: `lab.experiments.hl_kraken_gap`. Result: `results/hl_kraken_gap.md` and
`.json`. Nothing here may change once a number exists. Paper only: no download, account, key, order or book; nothing a live
bot, a wallet or the engine reads changes, and no collector, job or catalog entry.

## Question

Do gaps between the same coin's perp on Hyperliquid and on Kraken Futures close often and far enough to pay four taker fills?

**Why it should exist and who pays.** Leveraged traders push one venue's perp during a rush or a liquidation, few accounts
hold margin on both venues, and the pushed side pays whoever brings the prices together.

**Closest.** `results/dex_funding_gap.md` (funding against dYdX and Lighter; it says itself that the price gap is not in it),
`results/hl_funding_t11.md` (Hyperliquid against Binance funding), `results/kraken_funding_gap.md` and
`results/hl_funding_hour_r4.md` (one venue, hedged with BTC). None gave a tradable result. New here: the price gap itself,
the same coin on both sides, at recorded executable prices.

## Said openly

- **What is known.** INIT stood 49 % under Binance's spot on Hyperliquid on 2026-12-22 (`results/gate7_gap_hl.md`: 2 % on
  12-21, 37 % on 12-23, 26 % on 12-24). That is one of the reasons for this study. **INIT is not in it**: Kraken Futures does
  not list it, so there was no second leg. The largest gap the lab knows of was not tradable by this rule. It also shows that a
  gap can widen for a day and stay for days.
- **The recording lies wholly after 2026-07-01, in R6's lockbox.** There is no older data to choose or test on: the lab has
  recorded both venues' books only since 2026-11-23 (`results/perps_books_c2_prereg.md`), and neither venue's public endpoint
  returns past books. Candles are older but hold trades, not prices one could have had. So this spends the
  lockbox's days 2026-11-24 to 12-25 for this one rule. The rule's numbers come from the task, not from these books.
- **Looked at before writing**: columns, coins, symbols, slots, book times and level counts of the books, the hours stored in the
  funding files and the venues' listings. No price of one venue against the other and no return.
- **What that showed.** 86 coins on Hyperliquid, 80 on Kraken, 69 on both, 13 of them for less than 20 days, because the
  recorded universe is the books' own and changes at 00:00 UTC. ACE left Kraken on 2026-11-27. Kraken's book is taken about 20 s into a
  slot, Hyperliquid's about 53 s: a median of 32 s apart, 145 of 537,188 slots over 120 s. For 27 of Kraken's coins its
  funding file ends up to three hours before the window does.

## Data

- `<data>/perps_books/hyperliquid` and `/kraken_futures`: 20 levels a side every 5 minutes, slots of the full UTC days
  2026-11-24 to 2026-12-25 (32 days, 9,216 slots).
- **Names.** Kraken's `coin` column is the plain ticker (BTC for PF_XBTUSD). Hyperliquid's kPEPE, kBONK and kSHIB are a thousand
  coins each: price divided by 1,000, size times 1,000.
- **Pair**: both venues' books of a coin in one slot, each with both sides and its best bid under its best ask, book times at
  most **120 s** apart. Everything else is dropped and counted by reason. The seconds between the two are reported.
- **Same coin**: a coin whose median mid ratio over the window is more than 1.5 times off either way is another coin or unit
  under the same name; it is left out and named.
- **Funding**: `<data>/free/perps_all`, hourly, both venues, positive means longs pay.

## The rule (one)

All prices are walked: the average price of taking the quantity from the best level down.

- **Size**: 100 USD a leg. The quantity is 100 USD over the mean of the two mids of the slot in question; the entry's
  quantity, equal on both legs, is kept to the exit.
- **Signal**: in two consecutive slots (5 minutes apart), selling on the same dear venue and buying on the other gives at least
  **60 bps** (sale over purchase less 1).
- **Entry** at the next slot's pair, whatever the gap is by then. No pair there, or a side that does not hold the quantity:
  no trade, counted.
- **Exit** at the coin's next pair after the first one, the entry's own included, at which the mid gap (dear venue's mid over the
  other's less 1, the direction fixed at the entry) is **10 bps or less**; or at the first pair **72 hours** or more after the
  entry's slot, if that is earlier. A side that does not hold the quantity: the next pair that does.
- **One position per coin**, at any number of coins. The next signal's two slots both lie after the exit's.
- **End of the recording**: a coin's pairs with more than an hour between them belong to two stretches. A position still open at the end
  of its stretch or of the window is closed at the stretch's last pair that holds the quantity, judged like any other and
  counted.

## Costs

4.5 bps a fill on Hyperliquid and 5 bps on Kraken Futures of that fill's value; the walk is in the prices; both venues' funding at every
full hour after the entry's and up to the exit's book time, on the quantity at that venue's last recorded mid. An hour without a
stored rate takes the last stored one before it and is counted. Kraken accrues inside the hour; booking it at the hour as
the lab's files do moves at most one hour's rate. **Stress**: 10 bps more a round trip.

Net is in bps of one leg (100 USD). As planned, a gap taken at 60 and closed at 10 leaves about 30 bps after 19 of fees and before
the exit's half spreads.

## Reading rule

**Pass** only if all hold:
1. at least **40 round trips in at least 10 coins**; otherwise the verdict is **"too few"**, stated with both counts;
2. mean net above **20 bps**;
3. t above **2**, the round trips that start on one UTC day as one cluster (`korea_volume_fade.clustered_t`);
4. the mean under stress above 0;
5. both halves of the window above 0 (entries before 2026-12-10 00:00 UTC, and from then on);
6. no coin brings more than **30 %** of the net profit (its summed net over the sum of all; a sum of 0 or less fails).

With "too few" the other five are shown and decide nothing.

**What follows.** One month is short: a pass only proposes a second look on fresh days with the rule unchanged, and builds nothing.
A fail ends the idea: no other threshold, size, exit, holding time or subset of coins. "Too few" is no pass and proposes nothing.

## Reported, judging nothing

- Mid gaps and executable edges per coin (median, 90th and 99th percentile and largest size of the gap, the share of pairs at 60 bps or
  more executable) and per UTC hour.
- Time to close, how each trade ended, the split of the mean into price, fees and funding.
- The worst loss while open: closing at a pair in between, walked, with all fees and the funding so far. How often the mid gap
  widened by more than 500 bps over the entry's.
- **The round trips a month a 1,000 USD account on each venue could have held**: at 1x, so at most 10 positions at a time, taken in order of
  time, the larger edge at the signal first; per 30 days, with their mean.
- The trades without those closed at the end of a recording.

**The leak check**, before the numbers are believed: `lab.leak.check` on the study's own decision function over real pairs, cut at
entries. A look ahead by one slot must turn it red (in the tests).

**A second program** that does not import the study computes every trade again from the raw files. A difference above 1e-6 bps is
explained before anything is said about the result.

## Limits known now

- **Margin on two venues ties up twice the capital**: 100 USD a leg at 1x is 200 USD for one position, so a return on capital is at most
  half the net per leg. **A transfer between them takes time** (a withdrawal, a bridge or the bank, a deposit), so a
  leg that loses during a widening cannot be refilled from the winning one. No liquidation is modelled.
- The two books of a slot are about half a minute apart. In a fast market that alone looks like a gap; two slots in a row are asked
  for that reason, and the legs are filled as far apart.
- One book every 5 minutes: gaps that open and close in between are not seen.
- A shown book may be pulled before an order arrives, and a market the venue has suspended may still show one. Order steps and
  minimums are not modelled.
- 32 days, one market phase, coins that move together: few independent days.

## Trials

One trial, `hand:hl_kraken_gap:rule`, family hand, registered in R5 before the numbers (the run's registry copy) and
declared in `lab.ops.trial_audit`. The stress, the halves, the account of 1,000 USD and the views beside are readings of the same
rule and pick nothing.

No number.
