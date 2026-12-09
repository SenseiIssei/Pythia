# Q3: gold against gold on Hyperliquid, PAXG's perp against xyz:GOLD (pre-registration)

Registered 2026-12-09 and committed before the study's first number. Proposed in the Hyperliquid lane on 2026-12-09
(round 2, Q3) and chosen by the owner for registration the same day. Context: `results/hip3_spread_d2.md` (D2),
`results/hl_basis_p9.md` (P9), `results/hip3_weekend_q1.md` (Q1), R5's registry (`metrics.trial_pool`), R6's windows
(lockbox from 2026-07-01, not read). Code: `lab.collect.hip3_1d` with xyz:GOLD's funding added and
`lab.experiments.hip3_gold_q3` (both written after this file). Result: `results/hip3_gold_q3.md` and `.json`. Nothing
here may change once a number exists; a change is a new registration. Data and study only: no account, key, order or
book.

**What was seen before writing.** D2's result (a funding spread rule between two HIP-3 dexes churned and lost 6.9 bps
a trade), P9's (spot against perp on Hyperliquid earned +12.2 % a year on funding but stayed under HLP's +18.2 %) and
Q1's, run today (HIP-3 equity perps: Monday took back 0.37 of the weekend move over market-weekends, but per weekend
nothing was left after costs). On 2026-12-09, dates and fields only: PAXG's perp has daily candles from 2025-03-27 and
its funding in `<data>/free/perps_all/hyperliquid/funding/PAXG.parquet`; xyz:GOLD has daily candles from 2025-12-22
and funding from 2025-12-22 15:00 UTC; xyz:GOLD's meta shows no growth mode and a deployer fee scale of 1.0; PAXG's
maximum leverage is 10, xyz:GOLD's 25. No price, spread or funding level of either market was computed; the ratio of
their prices is not known (xyz:GOLD's unit may differ from one ounce), so only its deviation from its own recent
mean is used.

## Question

PAXG's perp follows PAXG, a token for one ounce of gold traded on crypto venues every day; xyz:GOLD follows gold's
spot price, whose markets close at the weekend. Both sit on Hyperliquid, one on the main dex, one on xyz. Does a pair
that is long the cheaper and short the richer of the two earn, after both venues' fees and funding, from the gap
between them returning to its usual level (zspread) or from the difference of their funding (carry)?

## Data

- **Daily candles** (00:00 to 24:00 UTC) of PAXG (`free/perps_all` has funding only; the candles come from
  `lab.collect.hl_perps_1d`, N3's collector) and of xyz:GOLD (`lab.collect.hip3_1d`, Q1's).
- **Hourly funding**: PAXG from `free/perps_all/hyperliquid/funding/PAXG.parquet`, xyz:GOLD from `free/hip3_1d/`
  (positive: the longs pay).
- Every candle closing after 2026-07-01 00:00 UTC and every settlement after it is cut before anything is computed.
- Days with both candles only; a day missing either leg is skipped (no signal, a held pair is marked at the next day
  with both).

## The pair

On a capital C, each leg has notional N = C / 2, held at 1x on its own dex (the two margins are separate). The day's
P&L of a held pair: N times the long leg's return minus N times the short leg's return, plus the funding the short
leg receives and minus the funding the long leg pays over the day's settlements (the sign of each rate taken as it
is), minus costs on the days of entry and exit. All per day as a fraction of C.

- **Costs a fill**: PAXG 4.5 bps taker plus 2 bps half spread; xyz:GOLD 9 bps taker (HIP-3's base rate at a deployer
  fee scale of 1.0) plus 3 bps half spread. A round trip of the pair: 2 x 6.5 + 2 x 12 = 37 bps of N. Beside, not
  judged: xyz:GOLD in growth mode (0.9 bps) and both half spreads doubled.

## Rules (the trials)

- **zspread**: s = ln(PAXG's close / xyz:GOLD's close) each day; z = (s - mean) / sd over the 30 previous common
  days. Flat and |z| >= 2 at a day's close: enter at that close, short PAXG and long xyz:GOLD when z > 0, the reverse
  when z < 0. Out at the close of the first day with |z| <= 0.5 or the sign of z turned, or after 10 days. One pair at
  a time; a new entry from the day after an exit.
- **carry**: g = the mean over the last 168 hourly settlements of (PAXG's rate - xyz:GOLD's rate), times 8,760 (a
  year). Flat and |g| >= 10 % a year at a day's close: enter, short the leg with the higher rate, long the other. Out
  at a close with |g| < 2 % or g's sign turned, not before 7 days held.

Days from the first with 30 previous common days (zspread) or 168 settlements of both (carry) to 2026-06-30; a pair
still held then is closed at that day's close with its costs.

## Reading rule

Per rule, over its days in range (the days flat count at 0), **worth a forward paper book** when all hold:
1. zspread at least 10 round trips; carry at least 60 days held;
2. the yearly net return on C above 8 % and above HLP's over the same days (HLP from `lab.experiments.hlp_h1`'s
   steps, as P9 did);
3. the 5th percentile of a bootstrap of the daily returns in blocks of 7 days (2,000 draws, seed 0) of the mean
   above 0;
4. the net return above 0 in both halves of the days.
Else **not worth it**, each failed rule named. Reported, not judged: every round trip (entry, exit, why, days, price
part, funding part, costs); the share of P&L from pairs entered on a Saturday, Sunday or Monday; the costs beside; the
largest drawdown on C; DSR over R5 and the hand family. At 10 USD a leg (the minimum order) C is 20 USD. A "worth"
proposes a forward paper book under its own pre-registration; no money, no order.

## Trials

2 trials, family hand: `hand:hip3_gold_q3:zspread` and `hand:hip3_gold_q3:carry`, registered in R5 before the
numbers (the run's registry copy). The cost views are views of the same two rules. Declared in `lab.ops.trial_audit`.

No number.
