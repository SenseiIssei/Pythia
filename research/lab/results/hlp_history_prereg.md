# H1: Hyperliquid's HLP vault as a place for the small account, pre-registration

Pre-registered 2026-12-01, before any return was computed. The idea is the first of
`proposals/2026-12-01-new-edge-ideas.md`: a deposit into HLP (Hyperliquid's protocol vault, address
`0xdfc24b077bc1425ad1dea75bcb6f8158e10df303`), which earns from market making and liquidations and is the one
structural yield a 50 EUR account can reach without a minimum order problem. It is a benchmark and a parking place for
idle budget, not an edge of Pythia's own.

What was looked at before writing this: the shape of the public `vaultDetails` answer only (series and their point
counts and dates): `allTime` has 104 points of `accountValueHistory` and `pnlHistory` from 2023-05-10 to 2026-12-01,
about one every 12 days; `perpAllTime` 85 points from 2024-05-01. No return, P&L or value was read.

## The data

- `vaultDetails` for the address, `portfolio.allTime`: `accountValueHistory` (value, deposits included) and
  `pnlHistory` (cumulative P&L), on the same timestamps. Fetched once, kept as `results/hlp_history.json` with the
  fetch time.
- BTC: Hyperliquid's `candleSnapshot` for BTC, interval 1d, closes at or before each timestamp.

## The numbers

- Return of step i: `(pnl[i] - pnl[i-1]) / value[i-1]`, so deposits and withdrawals do not count as returns. A step
  with `value[i-1]` at or below 0 is dropped and counted.
- Growth index: the product of `1 + r`. Annualised: `index ^ (365 / days) - 1` over the window.
- Worst 30 days: over every pair of points at least 28 and at most 45 days apart, the lowest index ratio minus 1.
- BTC correlation: Pearson of the step returns against BTC's return over the same steps.
- Moving block bootstrap (block 5 steps, 2,000 draws, seed 1) for a 90 % band of the annualised return.

## The rule (all must hold to call HLP a usable parking place)

Over the last 24 months to the newest point:
1. annualised return above 8 %;
2. the lower end of the 90 % band above 0;
3. worst 30 days better than -10 %;
4. BTC correlation below 0.3;
5. the last 12 months alone annualised above 8 % (the yield has not faded).

Also reported, not judged: the whole history, each calendar year, the JELLY week of March 2025, and the 4 % euro
area inflation of the readiness check as a line.

## What follows from it

Pass: a proposal (not a change) that the capital allocator parks unallocated budget in HLP, which needs a deposit
executor and the owner's yes; HLP's 4 day deposit lockup and the tax treatment (unclear, a question for a tax adviser)
named. Fail: HLP is the benchmark the small account's books are measured against, nothing else.

One trial, `hand:hlp_h1:history`, family hand, counted in R5 and declared in trial_audit.
