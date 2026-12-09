# R2: HYPE and Hyperliquid's fees, does a day of unusually high volume lead HYPE's next day? (pre-registration)

Registered 2026-12-09 and committed before the study's first number. Proposed in the Hyperliquid lane on 2026-12-09
(round 3, R2) and approved by the owner the same day. Context: `results/hl_basis_p9.md` (P9),
`results/hl_listing_short_n3.md` (N3), `results/hip3_carry_r1.md` (R1), R5's registry (`metrics.trial_pool`), R6's
windows (lockbox from 2026-07-01, not read). Code: `lab.collect.hl_perps_1d` (N3's collector, unchanged) and
`lab.experiments.hype_fees_r2` (written after this file). Result: `results/hype_fees_r2.md` and `.json`. Nothing here
may change once a number exists; a change is a new registration. Data and study only: no account, key, order or book.

**What was seen before writing.** P9 and T11 reported the level of HYPE's funding (T11: 12.75 % a year on average on
Hyperliquid; P9: HYPE earned about a quarter of its P&L), so the long's funding cost is roughly known. N3 read the
daily candles of all perps for another question; HYPE's daily returns against volume were not computed there. HYPE's
broad price path in 2025 (a strong rise) is public knowledge, which is why a gain of the long alone proves nothing here
and reading rule 5 exists. On 2026-12-09, dates only: HYPE's perp has daily candles and funding from 2024-12-05. No
relation between volume and HYPE's return was computed.

## Question

Hyperliquid's Assistance Fund spends most of the exchange's trading fees on buying HYPE (the premise of the idea, taken
from public descriptions, not checked here). Fees rise with volume. If the buying follows the fees with a delay, or the
market is slow to price it, HYPE should do better on the day after a day of unusually high volume than on other days.
Does it, and does a small account earn from it after costs?

## Data

- **Daily candles** (00:00 to 24:00 UTC) of every perp on the main dex, live and delisted, from
  `lab.collect.hl_perps_1d`, run once in a scratch folder. No fee history is used; volume stands in for the fees.
- **V(t)**: the sum over all main-dex perps except HYPE of volume times close on day t, in USD. HYPE's own volume is
  left out, because it moves with HYPE's own price. HIP-3 dexes and spot are not in V.
- **HYPE's hourly funding** from `<data>/free/perps_all/hyperliquid/funding/HYPE.parquet` (read only; positive: the
  longs pay).
- **BTC's** daily candles for the comparison in reading rule 5.
- Every candle closing after 2026-07-01 00:00 UTC and every settlement after it is cut before anything is computed.

## The rule (one trial)

- **Signal** at 00:00 UTC after day t: z(t) = (ln V(t) - mean) / sd, over ln V of the 30 days before t (t itself not
  in the window, sd with n - 1).
- **Position**: long HYPE's perp at 1x of the capital C over day t + 1 when z(t) >= 1, else flat. Entered at day t's
  close; held on without a trade while z stays at 1 or more; closed at the first close with z < 1. Long only: the
  premise is buying.
- **Daily net return on C**: HYPE's close-to-close return, minus the day's funding settlements (the sign taken as it
  is), minus costs at each entry and exit.
- **Costs a fill**: 4.5 bps taker plus 1 bp half spread, 11 bps a round trip. Beside, not judged: the half spread at 3
  bps.

Days: t + 1 from HYPE's 32nd daily candle (30 days of history behind the first signal) to 2026-06-30. A position still
open then is closed at that day's close with its cost.

## Reading rule

Over those days (flat days count at 0), **worth a forward paper book** when all hold:
1. at least 20 round trips and at least 60 days held;
2. the yearly net return on C above 8 % and above HLP's over the same days (HLP from `lab.experiments.hlp_h1`'s
   steps, as P9, Q3 and R1 did);
3. the 5th percentile of a bootstrap of the daily net returns in blocks of 7 days (2,000 draws, seed 0) of the mean
   above 0;
4. the net return above 0 in both halves of the days;
5. the signal itself: the mean of HYPE's return minus BTC's on the days after a signal is above the mean on all other
   days, with Welch's t above 2. Without this the gain is HYPE's or the market's drift, not the volume.
Else **not worth it**, each failed rule named.

Reported, not judged: always long HYPE over the same days with its funding; the same rule long HYPE and short BTC at
equal notional (BTC's funding and 4.5 plus 0.5 bps a fill on that leg); thresholds z >= 0.5 and z >= 1.5; the signal
used one day later; the correlation of z(t) with HYPE's return on day t and on day t + 1; HYPE's raw next-day mean on
signal and on other days; the round trips; the largest drawdown; DSR over R5 and the hand family; a 150 USD account
(one order of at least 10 USD).

A "worth" proposes a forward paper book under its own pre-registration; no money, no order.

## Expected weaknesses

One coin and about 540 days, so the power is low: a small true effect would not pass. High volume comes with large
moves, so the signal picks volatile days. The premise is public, so it may be priced.

## Trials

1 trial, family hand: `hand:hype_fees_r2:long`, registered in R5 before the numbers (the run's registry copy). The
thresholds, the hedge and the delay beside are views of the same rule. Declared in `lab.ops.trial_audit`.

No number.
