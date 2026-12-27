# Young against old perps of equal volatility: does steady new supply pull young coins down? (pre-registration)

Registered 2026-12-27 and committed alone, before the study's code, before any pair was formed and before any return. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's
windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox from 2026-07-01), the readiness ladder
(`lab.ops.ladder`). Code, written after this file: `lab.experiments.perp_age`. Result: `results/perp_age.md` and `.json`. Nothing
here may change once a pair exists. Paper only: no download, key, order or book; nothing a live bot, a wallet or the engine
reads changes.

## Question

Each month short perps listed for 90 to 540 days and long perps older than 1,080 days, matched one to one by 28-day volatility and
turnover, held for a month: does the short side fall behind by more than the costs?

**Who pays.** Young tokens release large amounts to teams, investors and farmers over their first two years. The receivers sell, and
holders who ignore the coming supply pay. Unlock calendars and point-in-time supply are not available
(`proposals/2026-12-01-new-edge-ideas.md`; `results/supply_collector.md` has about a year to go), but the age of the perp is known on
every day without look-ahead.

**Why it may fail.** The unlocks are public and may be in the price. Shorts in weak young coins may pay funding. One young coin that
multiplies costs more than ten that halve bring in. The perp's age is not the token's: an old coin with a new perp counts as young.

**Closest.** `hl_listing_short_n3` and `listings` look at the first 30 days after a listing, which this leaves out; `cb_listing_t7`
is a filter for the first month. M4 (`xs_daily`) has age as one of 51 features but mostly ranks calm against wild coins, and young
coins are wild. The matching on volatility is the point: without it this would be `family_lowvol` again, which failed.

## Looked at before writing: counts only

No pair, distance, volatility difference or return was computed.

- The archive starts on 2020-01-01, so no perp is older than 1,080 days before 2022-12-16. **The first month with an old coin is
  2023-01**; 2022 is cash by construction. Of the 53 decision months from 2022-01 to 2026-05, 41 have at least 5 eligible coins on both
  sides (2023-01 with 7 old ones; from 2023-02 on 16 to 44 young and 17 to 43 old). At most 41 months can trade.
- 48 perps lack the bars of 2022-02-26 to 02-28 in the store, while their funding goes on: a hole in the store, not a new listing.
- Bars without volume follow the end of dead perps. After dropping them, apart from the hole, about 18 tickers have a gap of more than
  3 days (ICP 2022, BNX 2022 and 2023, LUNA 2022, TLM, CVC, CTK, CVX, SLP, LIT, PUMP, AERGO, AIA, MAVIA among them); no open lies
  tenfold from the close before it without such a gap.
- No stock, metal, index or pegged coin that could be young in time is missing from `upbit_fade_control.NEVER` (names read by hand).

## Data

`<data>/hist/binance_um/klines_1d` and `funding`, every USDT perp, delisted ones included. **No row from 2026-07-01 on is kept or
used.** A bar without volume is no bar. Out for good: `upbit_fade_control.NEVER` (BTC, stocks, metals, indices, pegged coins).

**Reused tickers** as in `xs_daily` (`picks.hourly_segments`), on daily bars: more than 3 days between two bars' opens, or an open
tenfold away from the close before it, starts a new perp whose age begins again. The hole of 2022-02-26 to 02-28 is no break. So a coin
whose perp was halted for weeks and came back (ICP) counts from its return; how many pairs that touches is reported.

**Age** on day t = days from the perp's first bar to t. For perps that start with the archive the true age is higher and not used.

## The rule

- **Decision**: the close of the first day t of each month (UTC), from bars and funding to t.
- **Eligible**: not in NEVER; 28 daily log returns and 28 turnovers to t without a missing bar; a funding settlement on t; median daily
  quote volume of the 28 days at least 5 million USD. Of these **the 100 with the highest median turnover**.
- **Young**: age 90 to 540 days, both included. **Old**: age above 1,080 days.
- **Distance** of a young y and an old o: `sqrt((ln(vol_y / vol_o) / ln 1.35)^2 + (ln(turn_y / turn_o) / ln 3)^2)`, vol the standard
  deviation of the 28 daily log returns, turn the median turnover. **Largest distance 1**: at equal turnover the volatilities differ by
  at most a factor 1.35, at equal volatility the turnovers by at most 3. Why 1.35: the ratio of two 28-day volatilities of coins with
  the same true one has a standard error of about 0.3 in logs at the fat tails of these coins (excess kurtosis 3), so a tighter limit would sort by noise.
- **Pairs**: young coins from the highest turnover down; each takes the unused old coin with the smallest distance, if that is at most
  1 (ties: by name), until 10 pairs stand. **Fewer than 5 pairs: the month is cash.**
- **Trade**: short y and long o, equal notional N a leg, equal weights over the pairs. Entry at the close of t + 1, one close late; exit at
  the close of the second day of the next month, which is the next entry. No stop, no rebalancing inside the month. A pair with a leg that has no bar on the
  entry day is not opened.
- **A perp that ends** inside the month (its last bar, or a ticker break) is held to its last bar's close, and the pair closes there on both legs.
- **Months**: decisions 2022-01-01 to 2026-05-01; the last exit is the close of 2026-06-02. The decision of 2026-06-01 would leave in the
  lockbox and is not taken.

## Costs

40 bps a pair and month, of N (four fills of 10), is the judged level, 80 bps the stress. Every month pays in full even when a coin stays.
Funding on both legs from the stored settlements after the entry close up to and including the exit's 00:00, each on the last daily close over the entry's
(`upbit_listing_fade.fund_sum`): the short receives a positive rate, the long pays it. Days held without a stored settlement count 0 and are reported.

**A month's net** = the mean over its pairs of long leg + short leg + funding - costs, in bps of one leg's notional N.

## First stop: the count

The pairs alone are formed first, with no return. **Fewer than 36 months with at least 5 pairs: the study stops there**, reports that and
computes no return; no limit is moved.

## Judged: the months that trade, at 40 bps

Cash months are no observations of the rule and stay out of the mean and the t (they are flat in the equity). **Pass** only if all hold:

- (a) mean net above 100 bps a month;
- (b) t above 2.5 over the months (mean over standard error, ddof 1);
- (c) both halves of the traded months in time order above 0 (the first half has the smaller number if odd);
- (d) mean net above 0 at 80 bps;
- (e) after BTC and the low-volatility book: OLS of the monthly net on both with an intercept, the intercept above 0 with t above 1.5
  (`m4_residual.ols`, `ols_se`);
- (f) the largest fall of the equity under 25 %: capital = N at each month's start, both legs on it, marked at every daily close, costs paid at the
  entry, months compounded;
- (g) mean net above 0 without the three best months.

The two factors, over the same days: **BTC** = its perp from the entry close to the exit close. **The low-volatility book** = `m4_residual`'s: 10/10 of the
100 most liquid perps by 28-day volatility, rank buffer 50 %, `xs_daily.book_buffer` on the lab's stored panel (only rows up to 2026-06-02
kept), funding in, at 10 bps per unit of turnover (the 40 bps of a pair's four fills), days compounded. Its days run from 01:00 to 01:00 UTC.

All hold: a paper book is proposed under its own registration, no money. **One fails: the idea ends, and no second age limit, distance or hold is tried.**

## Beside, judging nothing

Per year; long leg, short leg, funding and costs apart; the mean with cash months as 0; the two betas and R2, and each factor alone; the worst and the
best pair; the share of the chosen coins that Hyperliquid listed on the decision day (`<data>/free/perps_all`); the pairs' distances and
volatility ratios; pairs with a restarted ticker; pairs that ended early; the DSR of the daily series over the registry's pool.

## Checks

- **Leak.** `lab.leak.check` on the choice of pairs from the raw arrays (open, close, turnover, funding), cut at the
  harness's quantiles and at the first, middle and last traded decision, and a day before each. A leak: the run stops without a number. A test plants a
  choice that knows the next day, and the check must turn red.
- **Tests** on made-up perps: the ages at their edges, the hole and a real break, the greedy choice, fewer than 5 pairs, a leg that ends, funding's
  sign and hours, the equity, each bar.
- **A second program** that imports nothing of the study reads the raw files and must give every pair and every pair's net again, and the mean.

## Trials

One trial, `hand:perp_age:rule`, family hand, registered in R5 before the numbers (the run's registry copy) and declared in
`lab.ops.trial_audit` with the code. The costs, years, legs and factors are readings of it.

No number.
