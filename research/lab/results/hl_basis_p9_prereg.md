# P9: spot long against perp short on Hyperliquid itself, the funding carry of one venue (pre-registration)

Registered 2026-12-09 and committed before the study's first number. Idea 9 of
`proposals/2026-12-01-new-edge-ideas.md`; the owner chose it for registration on 2026-12-09. Context:
`results/hl_funding_t11.md` (Hyperliquid's funding above Binance's, a gap that closed; funding collected fell from
15.6 % a year in 2024 to 1.0 % in 2026 to June on that study's pairs), `results/dex_funding_gap.md` (the gaps are
large but short, and at this size the fixed cost decides), `results/hlp_history.md` (H1, HLP +15.2 % a year over 24
months, the last 12 months +10.1 %), R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's
windows (lockbox from 2026-07-01, not read), the readiness ladder (`lab.ops.ladder`). Code:
`lab.collect.hl_spot` and `lab.experiments.hl_basis_p9` (both written after this file). Result:
`results/hl_basis_p9.md` and `.json`. Nothing here may change once a number exists; a change is a new registration.
Data and study only: no account, no key, no order, no book; nothing a live bot, a wallet or the engine reads changes.

What was looked at before writing, on 2026-12-09: Hyperliquid's `spotMeta` and `spotMetaAndAssetCtxs` (the pairs,
their quote tokens, the tokens' full names and today's day volume in USD), `meta` (which perps exist), and the first
date and count of `candleSnapshot` for eight spot pairs at 1d and 1h (daily from 2024-04-16 for PURR, 2024-11-29 for
HYPE, 2025-02-03 for UBTC, 2025-03-26 for UETH, 2025-05-10 for USOL, 2026-03-09 for UZEC; hourly only about 5,000
candles back, to 2026-05-15). Also seen: the owner's pilot pays funding on its shorts (on other coins, not this
universe). No funding level, basis, spread or return of any spot pair was computed.

## Question

On one venue there is no collateral move between exchanges and no second fee schedule. When an account holds a coin
on Hyperliquid's spot market and shorts the same coin's perp at equal notional, it collects the perp's funding
(positive funding: the longs pay the shorts; with the premium near zero Hyperliquid's funding is its interest part,
0.01 % per 8 hours, about 11 % a year). Does that carry clear the fees, spreads and basis moves by enough to be worth
a forward book for an account of 50 to 150 USD, and does it beat simply parking the same money in HLP?

## Data

- **Spot and perp daily candles** (`lab.collect.hl_spot`, written after this file): `candleSnapshot` at interval 1d
  for every candidate spot pair below and for its perp, from the pair's first candle; stored point in time
  (`lab.collect.pit`) in `free/hl_spot/candles.parquet`, key (market, ts_us), with open, high, low, close and the
  base volume; notional volume = volume x close. Only closed days. One request a second, public endpoint, no key.
- **Funding**: `<data>/free/perps_all/hyperliquid/funding/<coin>.parquet` (T12b, hourly settlements, positive when
  the longs pay), the perp's name as Hyperliquid writes it.
- **Spreads**: at the run, three `l2Book` snapshots 5 minutes apart for every studied spot pair and perp; the half
  spread is the median of the three (ask - bid) / 2 / mid in bps. Today's spread stands for the whole history
  (stated, a known optimism for the early months of the Unit tokens). Saved in the result's JSON.
- **HLP**: H1's stored raw series (`results/hlp_history.json`, key `raw`, from `lab.experiments.hlp_h1`), step
  returns as H1 computes them, for the benchmark below.
- Every row after 2026-06-30 23:59 UTC is cut before anything is computed (the lockbox is not read).

## Universe (point in time)

1. **Candidates**: spot pairs quoted in USDC whose base token's name equals a perp's name, or is "U" followed by a
   perp's name (Unit's bridged tokens), plus UFART for FARTCOIN, UUUSPX for SPX and UVIRT for VIRTUAL (Unit tokens
   whose name does not follow the pattern). Kilo-priced perps (kBONK, kMOG and the like) are left out. The list is
   built from `spotMeta` and `meta` at the run and printed in the result; delisted perps count, a spot pair that no
   longer exists cannot be seen (stated).
2. **Mapping check, not performance**: a candidate stays only if the median of |spot close / perp close - 1| over its
   first 30 days with both candles is below 2 %. This removes old spot tokens that only share a perp's name (for
   example the early HL spot tokens called TRUMP and PUMP). Every candidate dropped is named with its median.
3. **Eligible on day t**: the pair has at least 30 days of spot candles before t and the median notional spot volume
   over the 30 days before t is at least 1,000,000 USD, and the perp has a candle on t. Nothing from t itself or
   later decides eligibility.

## Book

- **Capital** C in USD; each pair holds spot notional N and a perp short of notional N with margin N / 2 (2x on the
  short, the owner's ceiling), so one pair needs 1.5 x N. Equal N over the pairs held: N = C / (1.5 x k).
- **The 10 USD minimum**: a book holds at most floor(C / 15) pairs (N at least 10 USD on both legs). When more are
  eligible it holds those with the highest 30-day median spot volume. Lot sizes are not rounded (stated).
- **Schedule**: decided on Sunday's daily close (with funding settled up to Sunday 23:00), filled at Monday's daily
  close (one close late), held to the next fill. At each fill both legs of every held pair go back to N; a pair that
  leaves is closed on both legs, a pair that enters is opened on both legs.
- **Margin guard**: if a held perp's daily high since the last fill reaches 1.35 x its fill price, the pair is resized
  at that day's close (both legs back to N, cash between the spot and perp balances moved by a class transfer, which
  is free): charged as a fill. The count of these is reported.
- **Daily P&L of a pair**: N x (spot close_t / spot close_t-1 - 1) - N_perp x (perp close_t / perp close_t-1 - 1),
  each leg's notional following its own price from the fill, plus funding received on the short:
  sum over the day's settled hours of funding_rate_h x the short's notional (positive funding pays the short).
  Idle cash earns 0. Returns are on C.
- **Costs** at every fill, on each leg's traded notional: fee plus half spread. Fees, Hyperliquid's base tier of
  2026-12-09 for the whole history: perp 4.5 bps taker, spot 7.0 bps taker (judged); maker 1.5 and 4.0 bps shown
  beside, not judged (results/maker_c2.md: resting orders cost more than crossing at this size).

## Rules (the trials)

- **always**: every eligible pair is held, as the book above.
- **carry_on**: a pair is held only when its funding over the 7 days before the decision, as a yearly rate (mean
  hourly rate x 8,760), is at least 10 % (about Hyperliquid's interest part); a held pair is closed when that rate is
  below 0. Between 0 and 10 % a held pair stays and an unheld one stays out. Fixed now, not fitted.

## Windows

From the first day any pair is eligible to 2026-06-30. Nothing is fitted, so the whole window is judged. Halves: to
2025-09-30 and from 2025-10-01. Capital C in {50, 150}: 150 is the owner's perp account today and is judged, 50 is
reported.

## Checks first (the run stops if one fails)

- Units: BTC's median |hourly funding| over the window lies between 0.01 and 10 bps.
- Mapping: UBTC against BTC passes rule 2 of the universe (a wrong pairing or price scale would show here).
- No row after 2026-06-30 23:59 UTC is read.

## Reading rule

Per rule, at C = 150 with taker costs, **worth a forward paper book** when all five hold:
1. net return a year on capital above 4 %;
2. daily Sharpe (x sqrt 365) above 1;
3. net return positive in both halves;
4. the worst 7-day return above -2 % (a neutral book; worse means basis or margin events);
5. net return a year above HLP's over the same days (H1's history, its points interpolated to the days).
Else **not worth it**, with each rule that failed named. Beside each rule, not judged: the yearly split into funding
received, basis (the price term), fees and spreads; the share of held days with negative funding per coin; the
margin guard's count; each coin's share of the P&L; the same at maker fees and at three times the spreads; DSR over
R5 and the hand family. A "worth" proposes a forward paper book under its own pre-registration; no money, no order.

## Trials

2 trials, family hand: `hand:hl_basis_p9:always` and `hand:hl_basis_p9:carry_on`, registered in R5 before the
numbers (the run's registry copy). C = 50, the maker and spread stresses and the per-coin shares are views of the
same two books, not new configurations. Declared in `lab.ops.trial_audit`.

No number.
