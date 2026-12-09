# Funding gaps between Hyperliquid and two no-KYC perp DEXes (dYdX v4, Lighter). Pre-registration

Registered 2026-12-01 and committed before the study's first number. While scoping I asked each candidate venue's
public endpoints what they answer (the endpoint, the page size, the first date of BTC's history, the market lists
and their overlap with Hyperliquid's live perps, the fee fields); no gap, persistence or cost was computed. The data
come from `lab.collect.dex_funding` (committed before this file). Approved by the owner on 2026-12-01 as one trial
family, an exception to the Pflege und Messung rule. Context: `results/hl_funding_t11.md` (Hyperliquid against
Binance: a gap that was real and closed), `results/review_2026-10-27.md` (sections 2 and 3), R5's registry
(`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01
to 2026-06-30, lockbox from 2026-07-01, not read), the readiness ladder (`lab.ops.ladder`). Code:
`lab.experiments.dex_funding_gap` (written after this file). Result: `results/dex_funding_gap.md`. Nothing here may
change once a number exists; a change is a new registration. Data and study only: no account, no key, no order, no
book; nothing a live bot, a wallet or the engine reads changes.

## Question

Are the hourly funding gaps between Hyperliquid and another perp DEX that needs no KYC large and lasting enough to be
worth anything to an account of 50 to 100 USD, after both venues' fees, spreads and the cost of moving collateral
between the venues?

## Venues

The inventory (which venue has a public hourly funding history without a key, how far back, the overlap with
Hyperliquid, fees, minimum order) is a table in the result, from the endpoints' answers of 2026-12-01. Two venues
have a usable history and are studied: **dYdX v4** (hourly from 2023-10-26, 1,000 settlements a request) and
**Lighter** (hourly from 2025-01-17, 720 hours a request). Aevo (hourly, 50 a request), Paradex (an 8-hour rate
sampled every 5 seconds) and Drift (its data API does not resolve from the lab, its archive bucket is empty) are in
the table, not studied.

## Data (no other download)

- Hyperliquid: `<data>/free/perps_all/hyperliquid/funding/<coin>.parquet` (T12b, every perp listed or delisted),
  `funding_rate` per hour, positive when the longs pay; the base of `kPEPE` is PEPE (`perps_all.hl_base`).
- dYdX v4 and Lighter: `<data>/free/dydx/` and `<data>/free/lighter/` (`lab.collect.dex_funding`), the same columns;
  the agent run reads its own backfill of the same collector (`PYTHIA_FREE`), named in the result.
- A coin is a base listed on both venues of a pair (Lighter's `1000PEPE` is PEPE). An hour of a coin counts when both
  venues have its settlement (so only hours both listed it); rows after 2026-06-30 23:00 are cut before anything is
  computed.
- Spreads: one top-of-book snapshot of every studied coin on each of the three venues, three times 5 minutes apart at
  the run (Hyperliquid `l2Book`, dYdX `orderbooks/perpetualMarket/<ticker>`, Lighter `orderBookOrders`, public, no
  key); the half spread is the median of the three (ask - bid) / 2 / mid in bps. A coin without a book on a venue
  (delisted) gets the venue's 90th percentile half spread over the coins that have one. Saved in the result's JSON.
  Today's spread stands for the whole history (stated).

## Measures

Per venue pair (dYdX against Hyperliquid, Lighter against Hyperliquid), per coin with at least 720 common hours in
the window:

1. **The gap.** g_t = f_other,t - f_HL,t, a share of the price for hour t (positive: the other venue's longs pay
   more). Shown in % a year (x 8,760 x 100): the mean, the mean of |g|, the median and the 90th percentile of |g|,
   the share of hours with g > 0; per coin, pooled over coins, and by half year (does it close, as T11's did).
2. **Persistence.** The hourly half-life: rho the lag-1 autocorrelation of g over consecutive common hours, half-life
   ln(0.5) / ln(rho) hours (rho <= 0: under one hour; rho >= 1: none). The same on the daily mean gap (UTC days
   with at least 20 common hours) in days. The median over coins and the pooled rho beside.
3. **Capture.** At hour t the gap g_t is known; a pair is entered at once in its direction, short where funding is
   higher and long where lower (s_t = sign(g_t); g_t = 0 enters nothing), and held H hours. It collects
   K_t(H) = s_t x (g_{t+1} + ... + g_{t+H}) of the notional (a missing hour counts 0). H in {24, 168}. Only t whose
   H following hours lie inside the window. The price gap between the two venues' perps at entry and exit is not
   in K (no hourly mark history of Lighter; dYdX's oracle price is stored but Hyperliquid's mark is not): stated,
   not measured.
4. **Costs of one round trip** (open and close both legs, taker both sides), in bps of one leg's notional N:
   2 x (fee_HL + fee_other) + 2 x (half spread_HL + half spread_other) + M / N x 10,000.
   Fees, the venues' base tier read 2026-12-01 and charged for the whole history: Hyperliquid 4.5 bps (taker, tier
   0, as `results/maker_c2_prereg.md`), dYdX 5.0 bps (taker, fee tier 1, the chain's `perpetual_fee_params`:
   500 ppm), Lighter 0 (taker, standard account, `orderBooks` taker_fee 0.0000). The collateral move: **M = 1 USD a
   move, one move per round trip** (the margin of the losing leg refilled from the other venue once: a withdrawal
   and a deposit across chains; Hyperliquid's withdrawal fee is 1 USDC, the other side's gas and bridge fees are
   assumed inside it). Capital C in {50, 100} USD: half on each venue as collateral at 2x, so N = C per leg (50 and
   100 USD; above every venue's 10 USD minimum).
5. **The share.** Per pair, C and H: the share of coin-hours t with K_t(H) above the round trip cost, pooled over
   coins, per coin, and by half of the validation. Beside, not judged: the same with M = 0 (collateral already on
   both venues and never moved).
6. **The visible pick.** The coin-hours where the gap known at t already pays the cost over H if it stays
   (|g_t| x H x 10,000 above the cost): their count, the mean net capture K_t(H) - cost (bps of N), its 90 % interval
   from a bootstrap over UTC days (2,000 resamples of the days with replacement, seed 0), and the same in each half.

Windows: R6's. dYdX's in sample is 2023-10-26 to 2023-12-31 (shown, not judged: nothing is fitted); the judged
window is the validation, 2024-01-01 to 2026-06-30, for Lighter 2025-01-17 to 2026-06-30. Halves: dYdX 2024-01-01 to
2025-03-31 and 2025-04-01 to 2026-06-30; Lighter 2025-01-17 to 2025-09-30 and 2025-10-01 to 2026-06-30.

## Checks first (the run stops if one fails)

- Sign: the correlation of BTC's and of ETH's hourly funding between each venue and Hyperliquid over the validation
  is above 0 (a wrong sign or percent in the collector would show here).
- Units: each venue's median |f| over BTC's validation hours lies between 0.01 and 10 bps an hour.
- No row after 2026-06-30 23:00 is read.

## Reading rule

Per venue pair, at C = 100 USD (and the same rule at 50 USD, reported):
- **worth a forward look** when for at least one H: the pooled share of measure 5 is at least 20 %, the visible
  pick's mean net capture (measure 6) has its 5th percentile above 0, and its mean is above 0 in both halves;
- else **not worth it at this size**. One condition missing is named.
A "worth a forward look" proposes only a forward record of the gap (no book, no order, no account): what the owner
would need to decide next, written down. A "not worth it" answers the owner's question for 50 to 100 USD.

## Trials

8 in R5's registry (the run's copy of it), family hand, counted only (no Sharpe): `hand:dexgap:<venue>:c<C>:h<H>`
for the venues dydx and lighter, C in {50, 100} and H in {24, 168}, one per share measured. Declared in
`lab.ops.trial_audit`. No strategy variant or parameter search beyond these: the windows, costs, sizes, horizons and
the rule are fixed above.
