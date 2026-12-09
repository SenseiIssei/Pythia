# D2: the same underlying on two HIP-3 dexes, collecting the funding gap (pre-registration)

Pre-registered 2026-12-01, before the study's code and before any funding value was looked at. Idea 2 of
`proposals/2026-12-01-new-edge-ideas-round2.md`: several builder dexes list the same underlying, each market has its
own funding and open interest cap; a tiny account shorts the expensive market and buys the cheap one, both legs on
Hyperliquid. Differs from T11 (`hl_funding_t11`: Hyperliquid's main dex against Binance) and from `funding_carry`.

What was looked at before writing (layout only): `perpDexs` (10 builder dexes: xyz, flx, vntl, hyna, km, abcd, cash,
para, mkts, io); `meta` per dex: 24 names listed (not delisted) on exactly two dexes each (xyz with io: 12, xyz with
para: 11, para with io: 1), every one in growth mode with `deployerFeeScale` 1.0; the first `fundingHistory` time of
each of the 48 markets (from 2025-11-12 for xyz:NVDA to 2026-11-24 for io:GOOGL; the later of each pair's two starts
is the pair's start, so overlaps run from about a week to about six months) and its fields (coin, fundingRate,
premium, time); `candleSnapshot` 1h for xyz:NVDA and io:NVDA (5,000 candles at most an answer). No funding rate,
premium or price was read.

## Pairs

A pair is two markets whose names are exactly equal after the `dex:` prefix, both listed and not delisted on
2026-12-01 (a name listed on three dexes would give three pairs; none is). Different names for one underlying are
not paired. 24 pairs.

## Data (history)

Per market: every `fundingHistory` row (hourly settlements, fundingRate per hour) and hourly `candleSnapshot` closes,
from the pair's start (the later market's first funding row) to 2026-12-01 00:00 UTC. One request a second at most.
An hour missing in either market earns no funding for that pair in that hour; the last close carries forward.

## The rule (one rule, nothing fitted)

- Gap of a pair at hour t: `rate(A) - rate(B)` per hour, annualized x 8,760, A and B in the pair's fixed order.
- **Entry** at the close of hour t when the mean gap over the 168 hours up to t (all present in both markets) is
  above 30 % a year in absolute size, the pair has no open trade, and fewer than 2 trades are open overall (more
  candidates than room: the largest absolute gap first). Short the market with the higher funding, long the other,
  10 USD each at the closes of hour t (units fixed at entry).
- **Funding:** each following settlement hour the short receives `rate x units x close` of its market and the long
  pays its market's `rate x units x close` (a negative rate the other way).
- **Exit** at the close of the first hour when the mean gap over the last 24 hours, in the trade's direction, is below
  5 % a year, or 14 days (336 hours) after entry, or at the data's end (counted, marked `end`).
- **Price P&L:** short `units x (entry - exit)` plus long `units x (exit - entry)`, so a drift between the two marks
  counts in full.
- **Costs:** four taker orders per trade, each `fee + half spread` on 10 USD. Fee: Hyperliquid's HIP-3 taker fee of
  9 bps (twice the 4.5 bps base) times `deployerFeeScale`, cut by 90 % in growth mode (all 48 markets today: 0.9 bps).
  Half spread: history has none, so a fixed 3 bps a side (conservative against today's 0.5 to 1.5 bps). Reported
  also: the same at the full 9 bps fee.
- **Return per trade:** net P&L (funding + price - costs) over the gross 20 USD.
- The open interest and spread filters of the idea cannot run on history (no record of either): history runs
  without them, and that is stated in the result.

## Forward and the judgment

Forward from 2026-12-01 00:00 to 2027-01-31 24:00 UTC: the same rule on `fundingHistory` and hourly closes fetched
again after the end, plus two filters at the entry hour from C3's record (`free/hip3/ctx.parquet`, the newest row at
or before the hour): both markets' `(impact_ask - impact_bid) / mid` below 5 bps, and the smaller market's
`open_interest x mark` above 100,000 USD; the half spread then is half of that measured spread, the fee as above.

**Judged on 2027-02-01**, history and forward trades together; all must hold:
1. at least 20 trades;
2. mean net return per trade above 30 bps;
3. t statistic of the net returns above 2;
4. both halves (trades by entry time, split at the middle) with a positive mean;
5. no trade below -3 %.
Pass: a proposal to the owner for real 10 USD legs, his decision. Fail: the idea ends.

Now only the history runs, reported, not judged.

## Trials

One trial, `hand:hip3_spread_d2:rule`, registered in R5 before the numbers (the run's registry copy) and declared in trial_audit.

No number.
