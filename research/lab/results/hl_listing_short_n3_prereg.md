# N3: new Hyperliquid perps short against BTC, from day 3 after the listing (pre-registration)

Registered 2026-12-09 and committed before the study's first number. A variant of idea 3 of
`proposals/2026-12-01-new-edge-ideas.md` (young coins short against BTC), proposed in the Hyperliquid lane on
2026-12-09 and chosen by the owner for registration the same day. Context: `results/listings.md` (W6), R5's registry
(`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (lockbox from 2026-07-01, not read), the
readiness ladder (`lab.ops.ladder`). Code: a collector of daily perp candles and `lab.experiments.hl_listing_short_n3`
(both written after this file). Result: `results/hl_listing_short_n3.md` and `.json`. Nothing here may change once
a number exists; a change is a new registration. Data and study only: no account, key, order or book; nothing a live
bot, a wallet or the engine reads changes.

**What was seen before writing, and why this is not a clean idea.** W6 measured first listings on Binance spot
against BTC: out of sample a buyer lost on average 9.0 % at 7 days and 15.8 % at 30 days net of 35 bps a side (from
the first day's close), its pick negative in 2024, 2025 and 2026. That result is the reason for this study, so N3 is not
independent of W6: many Hyperliquid listings follow a Binance listing. N3 asks what W6 could not: whether the effect
can be taken as a short on Hyperliquid's perps, with a short's own costs (funding, squeezes, margin) and Hyperliquid's
own listings, many of which Binance never lists. Also looked at on 2026-12-09, dates only: `meta` (235 perps, 56
delisted), `<data>/free/perps_all/hyperliquid/listings.json` (the first funding day per perp) and, for the 205 perps
whose first funding day lies from 2023-06-01 to 2026-06-30, the first date of `candleSnapshot` at 1d (all 205 answer,
delisted ones included; for 109 the first candle is at most 1 day before the first funding, for 16 two to seven days,
for 80 more than seven). No price, return or funding level of any listing was computed.

## Question

From the third day after a new perp starts trading on Hyperliquid, does a short in it, hedged by a long in BTC's perp
of the same notional and held a fixed number of days, earn enough after taker fees, spreads, funding and the risk of a
squeeze to be worth a forward paper book for an account of about 150 USD?

## Data

- **Daily perp candles** (a collector written after this file, `free/hl_perps_1d/candles.parquet`, point in time as
  `lab.collect.pit`): `candleSnapshot` at 1d for every perp in `meta`, live and delisted, from its first candle;
  only closed days; one request every 0.5 s, public endpoint, no key.
- **Funding**: `<data>/free/perps_all/hyperliquid/funding/<coin>.parquet` (T12b, hourly settlements, positive when the
  longs pay) and `listings.json` there (first funding hour per perp).
- Every row at or after 2026-07-01 00:00 UTC is cut before anything is computed (the lockbox is not read).

## Events

- **Listing day L**: the day of a perp's first daily candle on Hyperliquid.
- **An event** is a perp with L from 2023-06-01 (after the launch batch of May 2023) whose exit day (below) is at the
  latest 2026-06-30, other than BTC, and whose first funding settlement comes at most 7 days after L. The last rule
  leaves out pre-launch hyperps (traded before regular funding) and perps whose candle history starts long before
  their funding (relistings); every perp left out is counted and named in the result.
- A perp with fewer than 3 candles after L is not entered (it cannot be); counted.

## The trade (per event, on a notional N, the same for both legs)

- **Entry** at the close of day L + 2: short the new perp, long BTC's perp. Both legs at 2x margin.
- **Exit** at the close of day L + 2 + H, H in {7, 30} days; earlier at the last close when the perp is delisted
  inside the hold.
- **Squeeze stop**: when the new perp's daily high reaches 1.40 x the entry price, the short is closed at
  max(1.40 x entry, that day's open) and BTC's leg at that day's close (a 2x short is near liquidation there; the stop
  books the loss instead of assuming the position survives). Counted.
- **Return on N**: -(exit / entry - 1) of the new perp + (exit / entry - 1) of BTC + the funding received on the short
  (the sum of the new perp's hourly rates over the held hours, positive funding pays the short) - BTC's funding paid
  on the long - costs.
- **Costs**: four taker fills (two legs, in and out) at Hyperliquid's base tier 4.5 bps plus a half spread: 15 bps on
  the new perp's leg (judged; new listings' books are thin in their first weeks and today's spreads of delisted perps
  cannot be measured) and 1 bp on BTC's; 5 and 40 bps on the new perp shown beside, not judged.

## Rules (the trials)

- **h30**: H = 30 days.
- **h7**: H = 7 days.

## Reading rule

Per rule, on all events (net of costs at 15 bps), **worth a forward paper book** when all hold:
1. at least 40 events;
2. mean net return per event above 100 bps of N;
3. t-statistic of the mean above 2, and the 5th percentile of a bootstrap over listing months (2,000 draws, seed 0)
   above 0;
4. mean net return above 0 in both halves by listing day (to 2024-12-31 and from 2025-01-01).
Else **not worth it**, each failed rule named. Beside each rule, not judged: the median and the share of events
won; the yearly split of the mean into the coin's price, BTC's price, funding and costs; the squeeze stop's count
and its losses; the events whose coin was delisted inside the hold; the same at 5 and 40 bps; a 150 USD account
that takes every event at N = 10 USD a leg (the minimum order) while its margin allows (N per event at 2x on both
legs), as a yearly return, largest drawdown and the most events open at once; DSR of that account's daily returns
over R5 and the hand family. A "worth" proposes a forward paper book under its own pre-registration; no money, no
order.

## Trials

2 trials, family hand: `hand:hl_listing_short_n3:h30` and `hand:hl_listing_short_n3:h7`, registered in R5 before
the numbers (the run's registry copy). The cost stresses, the halves and the 150 USD account are views of the same
two rules, not new configurations. Declared in `lab.ops.trial_audit`.

No number.
