# A minimum volume filter for M4's thin shorts: what the thin names cost and what they earn. Pre-registration

Registered 2026-12-01 and committed before the study's first number. While scoping I read the columns of M4L's frozen
panel, the day's 10th to 100th largest `perp_adv28` among the 100 most liquid on six dates (2022-06-30 to
2026-11-15: the 100th about 26 to 38 M USD in 2022 to 2025, 11 M on 2026-06-30, 10 M on 2026-11-15) and that value
on 2026-11-15 for the thin coins named before (PORTAL 1.4, ACE 5.3, BLUR 7.9, RUNE 12.8, STX 13.0, BAT 17.3, ICP 21.6,
SOPH 32.4, XPL 35.3, INIT 123.9 M USD), and m4_hl_small's dry-run orders' fields; no return, cost or saving was
computed. Known before: INIT and SOPH booked 50 bps (the paper walk's cap) and ICP 37 at about 11 USD on 2026-11-17;
`results/m4_fill_c2.md` found the tail on thin coins (ACE, BAT, PORTAL, STX, XPL, PENDLE on Kraken Futures; ACE,
BLUR, RUNE, INIT on Hyperliquid). Stated now: Binance's volume does not see Hyperliquid's book; INIT trades 124 M a day
on Binance and is removed by none of the thresholds below. Context: `results/review_2026-10-27.md` (sections 2 and
3), R5's trial registry, R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, the lockbox from
2026-07-01 not read by the backtest), the readiness ladder (`lab.ops.ladder`). Code: `lab.experiments.m4_minvol`
(written after this file). Result: `results/m4_minvol.md` and `.json`. Nothing here may change once a number exists;
a change is a new registration. Paper only: no book, cost model, bot, wallet or engine changes.

## Question

Does a minimum 28-day dollar volume on M4's universe save more in costs than it gives up in return, on the short leg
only or on both legs?

## The book and the filter

- **The book**: m4_hl_small's rule as M4S2 tested it (`results/m4_step2_prereg.md`): reg7n 10/10 of the 100 most
  liquid perps Hyperliquid lists on the fill day, rank buffer 50 %, 230 USD with Hyperliquid's size decimals and its
  10 USD minimum, Hyperliquid's funding (Binance's where it has none), `m4h.simulate`.
- **The measure**: `perp_adv28`, the 28-day mean daily dollar volume of the coin's Binance USD-M perp, the column the
  universe is ranked by, of the same row the book takes its liquid set from (known at the decision).
- **Thresholds, fixed**: 10, 25 and 50 M USD. Depth within 25 bps cannot be one: the recorded books exist from
  2026-11-23 only; the forward part reports the removed names' depth beside them.
- **Both legs**: a name under the threshold leaves the liquid set (after the 100 most liquid and the listing), as a
  delisting would: it is neither entered nor held on either side.
- **Short leg only**: the liquid set and the buffer's half (exit rank) stay as they are; a name under the threshold
  is not entered short and a held short under it leaves that day (target 0). Longs unchanged.
- No other change: k, the buffer, the account, the fills and the costs are the book's.

## Backtest (M4L's frozen panel, stamp 36774aa37afa)

- M4H's matrices on the frozen cut (`m4h.frozen_build`, reg7n's cached walk-forward scores), **one close late** (day
  t trades on t-1's scores, `m4_step2.late_score`), at the **costs of their era** (`m4_step2`: Hyperliquid's base
  taker of the period, 2.5 / 3.5 / 4.5 bps, plus T4's 1k USD depth cost at the fill hour, DT1's proxy where no depth
  file exists). T4's depth is Binance's book standing in for Hyperliquid's, which understates a thin coin's cost on
  Hyperliquid (said with the result; the forward part prices Hyperliquid's own books).
- **Check first**: the unfiltered run equals M4S2's stored late series of m4_hl_small (`results/m4_step2.json`,
  `oos_returns`) to 1e-9 on every judged day, or the study stops.
- In sample: decision days 2022-01-01 to 2023-12-31 on the Binance universe (no listing cut), as M4S2. Judged:
  decision days 2024-01-01 to 2026-06-28 (910 days).

## Reported per threshold and legs (and the unfiltered book beside), judged days

1. Names removed: the mean per day of the liquid listed set's names under the threshold, and the share of the
   unfiltered book's held position days (long and short) in them.
2. Turnover: the mean daily one-way weight traded.
3. Cost a year (fees plus depth or proxy, % of equity a year) and **cost saved** = unfiltered less filtered.
4. Gross a year (net mean x 365 plus cost a year: price return and funding) and **return lost** = unfiltered less
   filtered.
5. **Net** = cost saved less return lost (the filtered net mean a year less the unfiltered's).
6. Sharpe, CAGR, drawdown; the Sharpe difference against the unfiltered book with the stationary bootstrap's 5 % and
   95 % (`director_common.boot_band`, same resampled days); DSR (`metrics.dsr`) over R5's registry and over the small
   family with this run's trials.
7. **Positions that remain** at 50 and 100 USD: the account run (size decimals, 10 USD minimum) at those capitals for
   k 10 (m4_hl_small) and k 5 (m4_hl_5x5, the pilot's), the mean held long and short positions a day, and the mean
   eligible names a day. Counts only: no return of these accounts is reported, so they are no trial.

## Forward (m4_hl_small's record since 2026-10-30)

- The dry-run orders `<data>/paper/m4_hl_small/orders/<day>.json` from 2026-10-30 to 2026-12-01. Each order's coin
  gets `perp_adv28` of its decision day from the paper jobs' panel (`<data>/lab-cache/xs_daily_panel.parquet`, its
  build day stated; Hyperliquid's kX is 1000XUSDT); a coin without a value is kept and counted.
- The positions are the orders' units summed per coin. Short only: an order counts as removed when the coin is under
  the threshold on its decision day and the position before or after it is short; both legs: any side.
- **Cost saved**: the removed orders' cost on C2's recorded Hyperliquid books at the rebalance snapshot
  (`m4_fill_c2.order_cost` by the order's coins) plus Hyperliquid's 4.5 bps taker, on the days C2 has a book
  (2026-11-24 on); orders before or without a book are counted, not priced.
- **Return given up**: the price P&L of the removed names' positions, units held after each day's orders times the
  change of the coin's price to the next order day, the price being the panel's `P` (Binance's 01:00 price) of the
  order day; funding left out. The names that would have entered instead are not modelled forward (the backtest
  carries the whole rule); the forward net is cost saved less return given up, in USD and in % of the book's start.
- The removed orders' depth within 25 bps of the mid (both sides summed, USD) on C2's books beside, as a description.

## Reading rule

Per threshold and legs, on the backtest's judged days:
- **saves**: net above 0 and the Sharpe difference's bootstrap 5 % above 0. **costs**: net below 0 and its 95 %
  below 0. Else **unclear**.
- A variant that saves and whose forward net is not below 0 is written down as a proposal for a new variant (the
  owner decides; it would be a new paper book with its own record); among several, the one with the largest backtest
  net, named with the others. Nothing is applied: no book, universe or cost model changes in this task. Without a
  "saves", no variant is proposed.
- The forward record is about a month and few orders: it is reported, it decides nothing alone.

## Trials

6 in R5's registry (the run's copy of it), family small, each with its in-sample Sharpe registered before any judged
number: `small:m4_minvol:<short|both>:<10m|25m|50m>`. Declared in `lab.ops.trial_audit`. The forward numbers are the
same six rules measured again; the 50 and 100 USD account runs report counts only. No other threshold, measure or leg
rule is tried.
