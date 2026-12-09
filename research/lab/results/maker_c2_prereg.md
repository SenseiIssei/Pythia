# Maker instead of taker execution for the perps books on the recorded C2 books. Pre-registration

Registered 2026-12-01 and committed before the study's first number. While scoping I read the columns and the slot
spacing of one day's file per venue under `<data>/perps_books/` (one snapshot per symbol every 5 minutes, slots
300 s apart), the paper journals' columns (m4_hl_small, perps_neutral, m4_perps) and perps_neutral's state keys; no
fill, saving or cost was computed. Known before: `results/m4_fill_c2.md` (the taker side on the same books:
Hyperliquid at 11.5 USD median 1.3 bps per side, Kraken Futures at m4_perps' size 4.6). Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's trial registry, R6's windows (the books' C2 days are all in
the lockbox period after 2026-07-01; this study fits nothing and selects no strategy, it measures an execution rule
on recorded books), the readiness ladder (`lab.ops.ladder`). Data: `results/perps_books_c2_prereg.md` (C2). Code:
`lab.experiments.maker_c2` (written after this file). Result: `results/maker_c2.md`. Nothing here may change once a
number exists; a change is a new registration. Paper only: no cost model, book, bot, wallet or engine changes.

## Question

What would a passive (post only) execution of the perps books' rebalance orders save against crossing as taker at
the rebalance snapshot, and what would it risk (orders not filled, the price running away before the cross)?

## Data (read only, no download)

- C2's snapshots, `<data>/perps_books/<venue>/<day>.parquet`, 20 levels a side every 5 minutes: Kraken Futures
  (m4_perps' universe, about 65 symbols) and Hyperliquid (m4_hl_small's, about 73).
- Rebalance days 2026-11-24 (the first full day) to 2026-12-01: 8 rebalances a venue. The rebalance snapshot of a
  (day, symbol) is the row marked `rebalance` (05:15 UTC Kraken Futures, 06:00 Hyperliquid), else the one nearest the
  book's minute within 5 minutes (`m4_fill_c2.rebalance_rows`).
- The time of day profile: every snapshot of the full days 2026-11-24 to 2026-11-30 as a start, the following
  snapshots up to 30 minutes later (into 2026-12-01 where needed).
- Turnover: `<data>/paper/m4_hl_small/journal.csv` and `<data>/paper/perps_neutral/journal.csv` (`turnover`, one-way,
  per unit of equity), every row after the first (the first is the build of the book).

## The passive rule

At the snapshot t0, both sides for every symbol: a buy posts at the best bid b0, a sale at the best ask a0, the
order's size in coins being N USD / mid0. It rests unchanged (no re-pegging). If the fill model fills it at a later
snapshot k <= N, it is filled at its own price. Otherwise, at the snapshot N steps after t0, it is cancelled and
crosses as taker, walking that snapshot's recorded levels (`m4_fill_c2.walk`). N in {1, 3, 6}: 5, 15, 30 minutes.
The later snapshots are the symbol's rows in the slots t0 + 1 .. N slots; a missing one is skipped for the fill
check; the cross uses the slot t0 + N, else the next stored slot up to t0 + N + 2; with neither, the order is
dropped and counted. An order the cross snapshot's 20 levels cannot fill is dropped and counted.

## The fill models

1. **Trade-through (the primary).** A resting buy at b0 fills at the first later snapshot whose best ask is at or
   below b0 (a sale: best bid at or above a0). While our order rested at b0, no ask at or below b0 could stand
   without trading against it, so the touch itself is a fill, all of it (no partial fill).
2. **Queue (beside it).** The size ahead is the whole level at b0 at t0 (we join behind it). At each later snapshot
   the size at b0 is read: from the bid levels when b0 is among them, 0 when b0 lies strictly between the best bid
   and the best ask (the level emptied), unknown (skipped) when b0 is below the 20th level. Every decrease of that
   size from one read to the next counts as size that left the level by trading. The order fills when the size that
   left reaches the size ahead plus its own size, or by the trade-through rule, whichever is first.

**The models' optimism, stated.** The trade-through model sees only 5-minute snapshots, so a touch between two
snapshots that reverts is missed (pessimistic on the fill rate), and it fills the whole order on a touch (optimistic
for orders larger than what traded at the touch, irrelevant at 11.5 USD). The queue model counts every decrease as a
trade ahead of us: cancellations ahead and behind us are counted as fills (optimistic), arrivals between snapshots
net against departures (pessimistic). Neither model knows whether a post only order would have been accepted at
b0 or whether our own order changes the book. Both are reported; the reading uses the trade-through model, the
queue model's number is the upper bound shown beside it.

## Fees (the venues' public schedules at the base tier, read 2026-12-01)

- Hyperliquid perps, tier 0 (base rate): taker 0.045 %, maker 0.015 % (4.5 and 1.5 bps), from the docs' Trading /
  Fees page (hyperliquid.gitbook.io/hyperliquid-docs/trading/fees).
- Kraken Futures, the lowest tier (30-day volume 0 USD): taker 0.05 %, maker 0.02 % (5.0 and 2.0 bps), from Kraken
  Pro's fee page (kraken.com/pro/fees, futures).

## Measure (bps of mid0, per side, a positive cost is paid)

- Taker at t0: the walk of N USD at t0 (half spread plus impact) plus the taker fee.
- Passive, filled: -(half spread at t0) plus the maker fee (the order earns the half spread against mid0).
- Passive, not filled: the cross's VWAP against mid0 (a buy (VWAP_N / mid0 - 1), a sale the opposite) plus the taker
  fee. The adverse move is mid_N against mid0 in the order's direction (a buy: mid_N / mid0 - 1), in bps.
- Net saving per order = taker at t0 less the passive cost, over every order (filled and not).
- Saving when filled = taker at t0 less the passive filled cost.

## Sizes (USD per order)

- 11.5 USD (m4_hl_small's position, 5 % of its 230 USD account).
- m4_perps' paper size: 5 % of its journal's equity of the day (as `m4_fill_c2`), about 600 USD.
- perps_neutral's paper size: the median absolute weight of its state's current weights times its journal's equity
  of the day, about 210 USD.
Every size on both venues; each book's own: Hyperliquid m4_hl_small 11.5 USD, Kraken Futures m4_perps' and
perps_neutral's paper sizes.

## Reported

1. Per venue, size and N at the rebalance snapshots, both sides: orders (dropped counted), fill rate within N under
   both models, the mean saving when filled, the mean and median adverse move when not filled, the mean net saving
   per order under both models with the trade-through model's 90 % interval from a bootstrap over the days (2,000
   resamples of the 8 days with replacement, seed 0), and the taker cost at t0 beside.
2. Time of day (UTC hour of t0, every snapshot of the full days) at each book's own size: the trade-through fill
   rate and the mean net saving for each N.
3. The yearly cost of m4_hl_small (Hyperliquid) and perps_neutral (Kraken Futures) at 50 and 500 USD of capital:
   turnover a year (the journal's mean daily turnover x 365) x capital x the cost per unit traded, for taker (the
   measured taker cost at t0) and for each N (taker less the mean net saving, both models), from the 11.5 USD row
   (at 50 and 500 USD these books' orders are 0.5 to 25 USD; at 11.5 USD nearly every order sits in the best
   level, so the cost per unit traded is close for those sizes; this is stated beside the table); the cost model
   each book books (m4_hl_small 4.5 + 4.4 bps, perps_neutral 10 bps) beside it. Orders under a venue's minimum
   size are not modelled.

## Reading rule

Per venue, book's own size and N, on the trade-through model's mean net saving S and its bootstrap interval:
- **maker saves**: the interval's 5th percentile above 0. **maker costs**: the 95th percentile below 0. Else
  **unclear**.
- If a book reads "maker saves" for one or more N, the proposed cost per side for that book under a passive executor
  following this rule is the book's model cost per side (fee plus slippage: m4_hl_small 8.9, m4_perps 8.8,
  perps_neutral 10.0 bps) less S at the N with the largest S among those, rounded to 0.1 bps. It is written down for
  the owner, not applied: no cost model changes in this task, and it holds only for an executor that follows the
  rule. Without a "maker saves", no number is proposed.
- Eight rebalances are a first look; the result says what more days would add.

## Trials

6 in R5's registry (the run's copy of it), family hand, counted only (no Sharpe): `hand:maker_c2:<venue>:n<N>` for
the two venues and N in {1, 3, 6}, one per passive rule measured. Declared in `lab.ops.trial_audit`. No strategy
variant or parameter search: the sizes, N, the fill models and the snapshots are fixed above.
