# Q1: the weekend move of HIP-3 equity perps, faded (or followed) over the Monday (pre-registration)

Registered 2026-12-09 and committed before the study's first number. Proposed in the Hyperliquid lane on 2026-12-09
(round 2, Q1) and chosen by the owner for registration the same day. Context: `results/hip3_leaders_prereg.md`
(C3, HIP-3's index and gold perps as a cheap holding place, recording), `results/hip3_spread_d2.md` (D2),
`results/earnings_hip3_e4.md` (E4), R5's registry (`metrics.trial_pool`), R6's windows (lockbox from 2026-07-01, not
read). Code: a collector of HIP-3 daily candles and funding and `lab.experiments.hip3_weekend_q1` (both written
after this file). Result: `results/hip3_weekend_q1.md` and `.json`. Nothing here may change once a number exists; a
change is a new registration. Data and study only: no account, key, order or book.

**What was seen before writing.** The README rows of C3/C4, D2 and E4 (D2: a funding spread rule between dexes
churned and lost 6.9 bps a trade at 0.9 bps fee plus 3 bps half spread; E4: the earnings premium on HIP-3 lost to
funding). On 2026-12-09, names and dates only: `perpDexs` (xyz 128 live markets, para 35, io 22, mkts 1, six empty),
xyz's market list, and the first daily candle of xyz:XYZ100 (2025-10-13), xyz:TSLA (2025-11-13), xyz:NVDA
(2025-11-12), xyz:SP500 (2026-03-18) and xyz:GOLD (2025-12-22); hourly candles reach back 5,000 hours only (to
2026-05-15). No price, return or funding level of a HIP-3 market was computed.

## Question

xyz's equity perps trade through the weekend while their stocks do not. Crypto traders move them on news, mood and
crypto's own weekend. If they overshoot, the weekend move reverses on Monday when the stock market sets the price
again; if they are early, Monday continues it. Does trading against (or with) the weekend move, from Sunday's close
to Monday's close, pay after HIP-3's costs and funding?

## Data

- **Daily candles and funding** of every xyz perp, live and delisted (a collector written after this file,
  `free/hip3_1d/`, point in time as `lab.collect.pit`): `meta` of dex xyz, `candleSnapshot` at 1d (the day is
  00:00 to 24:00 UTC) from each market's first candle, `fundingHistory` per market; public endpoint, one request
  every 0.5 s, no key.
- **US market days**: `lab.collect.xstocks.us_holidays` (the NYSE's full-day closures by its published rules).
- Every candle closing after 2026-07-01 00:00 UTC and every funding settlement after it is cut before anything is
  computed.

## Universe

xyz perps on a single US-listed stock or a US equity index (a fixed list in code: every xyz market that is not a
commodity, a currency, a rate, a crypto index or a non-US stock or index; the list and every name left out are in the
result). A market takes part in a weekend when it has daily candles on the Friday, Saturday, Sunday and Monday and
its Friday candle traded at least 1,000,000 USD (its notional volume, the candle's volume times its close).

## The weekend and the trade

- A **weekend** is a Saturday and Sunday whose Friday and Monday are US market days (a holiday on either side drops
  it). Weekends from the first with at least 5 markets in the universe to the one ending 2026-06-28.
- **Weekend move** w of a market: its close of Sunday (Monday 00:00 UTC) over its close of Friday (Saturday 00:00
  UTC), minus 1. Friday's close already holds the evening after the US close; the move is the perp's own, no stock
  price is used.
- **Trade**: at Monday 00:00 UTC, in every market with |w| of at least k = 1 %, a position of the same notional,
  out at Monday's close (Tuesday 00:00 UTC, after the US close). Return on notional: the position's sign times
  (Monday close / Sunday close - 1), plus the funding it receives over the 24 hours (fundingHistory; a market
  without funding rows for the hours is counted and taken at 0), minus costs.
- **Costs**: a round trip of two taker fills at 9 bps (HIP-3's base taker rate outside growth mode, the conservative
  case) plus 3 bps half spread each, 24 bps; at 0.9 bps (growth mode) plus 3 bps and at 9 plus 14 bps shown beside,
  not judged.
- **A weekend's return**: the equal-weight mean of its positions' net returns (0 positions: no return, the weekend
  is not counted).

## Rules (the trials)

- **fade**: the position's sign is -sign(w).
- **follow**: the position's sign is +sign(w).

## Reading rule

Per rule, on the weekends with at least one position, **worth a forward paper book** when all hold:
1. at least 25 weekends and 150 positions;
2. mean weekend net return above 20 bps;
3. t-statistic over weekends above 2, and the 5th percentile of a bootstrap over weekends (2,000 draws, seed 0)
   above 0;
4. mean weekend net return above 0 in both halves of the weekends, split by count.
Else **not worth it**, each failed rule named. Reported, not judged: k of 0 and 2 %; the slope of Monday's move on
w over all market-weekends; the index perps apart from the single stocks; per market; the costs beside; funding's
share; a 150 USD account that takes each weekend the 5 largest |w| at 10 USD each (the minimum order), as a yearly
return and its largest drawdown; DSR of the weekend series over R5 and the hand family. A "worth" proposes a forward
paper book on xyz's hourly data under its own pre-registration; no money, no order.

## Trials

2 trials, family hand: `hand:hip3_weekend_q1:fade` and `hand:hip3_weekend_q1:follow`, registered in R5 before the
numbers (the run's registry copy). k, the costs, the index split and the account are views of the same two rules.
Declared in `lab.ops.trial_audit`.

No number.
