# R5: announced big orders, does the price follow large TWAPs on Hyperliquid? (pre-registration)

Registered 2026-12-09 and committed before the study's first number. Proposed in the Hyperliquid lane on 2026-12-09
(round 4 as R4b, round 5 as R5a) and approved by the owner the same day, first as a recording of three months. It became
a test on history when the exchange's own endpoint turned out to keep the past orders; nothing is recorded and no job is
needed. Context: `results/hl_funding_hour_r4.md` (R4, whose candles and simulation are used unchanged), R5's registry
(`metrics.trial_pool`), R6's windows (lockbox from 2026-07-01, not read). Code: `lab.collect.hl_twaps` and
`lab.experiments.hl_twap_flow_r5` (written after this file). Result: `results/hl_twap_flow_r5.md` and `.json`. Nothing
here may change once a number exists; a change is a new registration. Data and study only: no order, key or book.

**What was seen before writing.** Counts and dates only, no price move after a signal. 260 random accounts of the 5,000
with the largest all-time volume: 120 have TWAPs, 15,250 were started in the window below, 11,481 of them on main-dex
perps, 1,661 of those planned for 4 hours or more. Their announced flow alone is at least 10 % of the coin's usual volume
at 155 pairs of coin and 4-hour boundary (53 coins, 63 days, 77 of them new, 106 buys). 8 of the 260 accounts hit the
endpoint's limit of 2,000 rows, so their older orders are missing. R4 showed the same coins' prices after extreme
funding, not after TWAPs. A third party's list of running TWAPs was looked at for one day (533 orders) and is not used,
because its terms do not clearly allow collecting it.

## Question

A TWAP order on Hyperliquid splits a size over minutes or days, and everybody can see coin, side, size and length once it
runs. When the running TWAPs of a coin add up to a large share of its usual volume, does the price go on moving in their
direction by more than it costs to follow them?

## Data

- **TWAP history** per account from Hyperliquid's public info endpoint (`twapHistory`), for the 5,000 accounts with the
  largest all-time volume on its public leaderboard on the day of the fetch. Chosen by volume, never by profit. Kept: the
  account's rank, coin, side, size, planned minutes, status and the two times. Fetched once, slowly, not from the
  server whose address the running jobs share.
- **Candles and funding**: R4's files (4-hour candles of 220 perps, sha256 98bbb108ce75383f, and the lake's hourly
  funding).
- Orders started at or after 2026-07-01 00:00 UTC, and every status dated after it, are dropped when read; candles and
  funding are cut as in R4.

Window and halves as in R4: 2024-10-01 to 2026-06-30, split at 2025-08-16.

## The rule (one trial)

At every 4-hour boundary H (UTC), for every main-dex perp except BTC:

- **Announced flow**: over the TWAPs activated before H that have not ended by H and whose planned end is at H + 4 hours
  or later, the sum of side x size / planned minutes x 240, times the close at H: the USD they announce for the next 4
  hours, buys minus sells. Divided by the coin's mean 4-hour volume (volume times close) over the 42 candles before H. An
  early end counts only from the moment it happened; what was executed is never used.
- **Signal**: this share is at least 10 % in size. Side: with the flow (long for buys, short for sells).
- Everything else is R4's rule: the filters (all six candles of the last 24 hours, 1 million USD in them, a trade in the
  last one), entry at the close of the candle ending at H, held while the signal stays on the same side, closed at the
  first boundary without it, 25 % of the equity a position and at most 4 (held ones first, then the largest shares), a BTC
  leg of the same size against it, funding of both legs, 14.5 bps a fill on the coin and 5 on BTC (39 bps a round trip of
  the pair), delistings and the window's end.

## Reading rule

R4's, unchanged. **Worth a forward paper book** when all hold:
1. at least 100 round trips on at least 60 entry days (else the study rests without a verdict);
2. a round trip's mean net return above 0 with t above 2, standard errors clustered by the entry's UTC day;
3. above 8 % a year and above HLP over the same days;
4. the 5th percentile of a 7-day block bootstrap of the daily net returns (2,000 draws, seed 0) above 0;
5. both halves positive;
6. the round trips' sum positive without the best coin, and without the five best entry days.
Else **not worth it**, each failed rule named.

Reported, not judged: the split into price, BTC, funding and costs; shares of 5 and 20 %; the coin's half spread at 5 and
20 bps; without the hedge; longs and shorts apart; signals one block late; the coin's move against BTC, in the flow's
direction, in the 24 hours before the entry and in the 24 hours after the exit (does it come back?); per quarter and per
coin; the accounts with orders and at the row limit; DSR; a 150 USD account.

A "worth" proposes a forward paper book under its own pre-registration. It would first need an allowed live source of
all running TWAPs, which is open. No money, no order.

## Expected weaknesses

Everybody sees the same orders, so fast traders may have moved the price before the next 4-hour boundary. Large TWAPs may
follow a trend instead of making one: the move before the entry is reported for that. An announced size need not be
real: an order can be stopped, or fail for lack of margin. Only the 5,000 largest accounts are seen, and the busiest of
them lose their oldest orders. The all-time volume is that of the day of the fetch, after the window; it says nothing
about a price, but it favours accounts that stayed active.

## Trials

1 trial, family hand: `hand:hl_twap_flow_r5:follow`, registered in R5 before the numbers (the run's registry copy). The
views beside are the same rule, never a pick. Declared in `lab.ops.trial_audit`.

No number.
