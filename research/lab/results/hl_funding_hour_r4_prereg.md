# R4: the funding hour, does taking the side that is paid extreme funding on Hyperliquid pay? (pre-registration)

Registered 2026-12-09 and committed before the study's first number. Proposed in the Hyperliquid lane on 2026-12-09
(round 4, R4a) and approved by the owner the same day. Context: `results/hl_funding_t11.md` (T11),
`results/funding_carry.md`, `results/m4f_funding_filter.md` (M4F), `results/hype_fees_r2.md` (R2), R5's registry
(`metrics.trial_pool`), R6's windows (lockbox from 2026-07-01, not read). Code: `lab.experiments.hl_funding_hour_r4`
(written after this file). Result: `results/hl_funding_hour_r4.md` and `.json`. Nothing here may change once a number
exists; a change is a new registration. Data and study only: no account, key, order or book.

**What was seen before writing.** Three relatives are known and none is a clean pass: T11 (delta neutral between
Hyperliquid and Binance, 33 large coins) failed, M4F (a funding filter on M4's legs) failed, and `funding_carry` (daily
signals on Binance, held for days) passed its gates but not deflation; its long leg collected large negative funding on
falling small caps and lost it in price, which speaks against this idea. The pilot's MEME short paid 1.60 USD of
funding. On 2026-12-09, counts and dates only, no price move: in the window below 661 hourly rates of at least 20 bps
stand one hour before a 4-hour boundary (82 coins, 257 days, 94 % negative, so longs are paid; 183 in the first half,
478 in the second), 417 of them without one 4 hours earlier; the most frequent coins are 0G (44), LAYER, TNSR and OM.
Hyperliquid serves the last 5,000 candles of a length, so its 4-hour candles reach back to 2024-08-28, for the delisted
coins checked too. The half spread of the 70 live coins with the most events, at one moment: median 4.6 bps, 90th
percentile 9.1. No return after a signal was computed.

## Question

Hyperliquid settles funding every hour and lets it reach 4 % an hour. When a rate is extreme, the crowd pays to stay in.
Does a small account that steps onto the paid side just before a settlement, and stays only while the rate is extreme,
keep more funding than it loses in price, fees and spread?

## Data

- **Hourly funding** of every main-dex perp, live and delisted, from
  `<data>/free/perps_all/hyperliquid/funding/` (read only; positive: the longs pay).
- **4-hour candles** (UTC, from 00:00) of the same perps and BTC from Hyperliquid's public `candleSnapshot`, asked for
  with an end of 2026-07-01 00:00 UTC, so nothing later is downloaded. Fetched once into a scratch folder and kept
  packed; a coin without candles is named. No other venue's prices.
- Candles closing after and settlements at or after 2026-07-01 00:00 UTC are cut before anything is computed.

Window: 2024-10-01 00:00 to 2026-07-01 00:00 UTC, halves split at 2025-08-16 00:00. The fetch has to happen before
about 2027-01-10, when the 5,000 candles no longer reach the start; a later fetch would be a new registration.

## The rule (one trial)

At every 4-hour boundary H (00, 04, 08, 12, 16, 20 UTC):

- **Signal**: the rate settled at H - 1 hour, known for an hour, is at least 20 bps in size (0.20 % an hour). The rate
  of H itself is never used for a decision. Side: long when it is negative, short when it is positive (the paid side).
- **Tradable**: the coin has all six candles of the last 24 hours, together at least 1 million USD of volume (volume
  times close), and the candle ending at H has a trade.
- **Entry** at the close of the candle ending at H, the last trade before the settlement, so the position is there for
  H's settlement. **Held** while the signal stays on the same side at the next boundary, without a trade; **closed** at
  the first boundary without it, at that candle's close, before that hour's settlement. A position held one block
  therefore takes four settlements (H to H + 3 hours). The side flips by a close and an entry.
- **Size**: 25 % of the equity at entry, at most 4 positions; those held come first, then the largest rates, ties by
  name. The units stay fixed while held.
- **Hedge**: every position has a BTC perp leg of the same size against it, opened and closed with it.
- **Funding** of both legs at every settlement held, with its real sign, on the units times the close at the last
  boundary (no hourly price exists that far back).
- **Costs a fill**: 4.5 bps taker plus 10 bps half spread and slippage on the coin, 4.5 plus 0.5 bps on BTC; 39 bps a
  round trip of the pair. One block at the threshold brings at most 80 bps if the rate stays.
- **Delisting**: without a later candle a position is closed at the last close with its cost; a missing rate counts as
  no signal at a boundary and as 0 at a settlement, and is counted. What is open at the window's end is closed there.

The book's daily net return is the change of its equity from 00:00 to 00:00 UTC; days without a position count at 0.

## Reading rule

**Worth a forward paper book** when all hold:
1. at least 100 round trips on at least 60 entry days (else the study rests without a verdict);
2. the mean net return of a round trip, on the coin leg's size, above 0 with t above 2, standard errors clustered by
   the entry's UTC day;
3. the yearly net return of the book above 8 % and above HLP's over the same days (HLP from
   `lab.experiments.hlp_h1`'s steps through P9's `hlp_over`);
4. the 5th percentile of a bootstrap of the daily net returns in blocks of 7 days (2,000 draws, seed 0) of the mean
   above 0;
5. the book's net return above 0 in both halves;
6. the sum of the round trips' net returns above 0 without the best coin, and above 0 without the five best entry days.
Else **not worth it**, each failed rule named.

Reported, not judged: the split of the mean round trip into the coin's price, BTC's price, funding and costs; the rate
at the signal against the rates then received; the same rule without the hedge; longs and shorts apart; thresholds of 10
and 30 bps; the coin's half spread at 5 and at 20 bps; entry one block late; per coin and per quarter; skipped signals
by reason; the largest drawdown and the worst price against an open position within a candle (high or low); DSR over R5
and the hand family; a 150 USD account (two orders of at least 10 USD a position).

A "worth" proposes a forward paper book under its own pre-registration, with fills through the real order book; no
money, no order.

## Expected weaknesses

Funding is extreme because the price is expected to move, so the price may take back what the funding brings
(`funding_carry` saw exactly that). The last trade before a boundary can sit on the wrong side of a wide spread, and
spreads in the hours that matter are wider than today's: the 10 bps are an assumption, so a pass still has to prove
itself on real books. Most signals lie in the second half and in falling small caps. Four hours is the finest grid the
history allows: a faster exit right after a settlement is not tested and would need its own recording.

## Trials

1 trial, family hand: `hand:hl_funding_hour_r4:paid_side`, registered in R5 before the numbers (the run's registry
copy). The other thresholds, the spreads, the late entry and the unhedged form beside are views of the same rule, never
a pick. Declared in `lab.ops.trial_audit`.

No number.
