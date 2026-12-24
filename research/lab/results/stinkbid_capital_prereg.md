# Stink bids: capital, margin and order size behind 180 EUR a month (pre-registration)

Registered 2026-12-24 and committed alone, before the study's code and before any of its numbers. Context:
`results/review_2026-10-27.md` (sections 2 and 3), `results/stinkbid_s1.md` and `results/stinkbid_x17.md` (both passed),
R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation
2024-01-01 to 2026-06-30, lockbox from 2026-07-01), the readiness ladder (`lab.ops.ladder`). Code:
`lab.experiments.stinkbid_capital` (written after this file). Result: `results/stinkbid_capital.md` and `.json`. Nothing
here may change once a number exists. Paper only: no download, account, key, order or book; nothing a live bot, a
wallet or the engine reads changes. F1, F2, C1, their jobs and their judging dates stay as they are.

## Question

X17 earns 11.67 USD a year per 100 USD tied, with full cash behind every resting bid. What equity would the unchanged
rule need for 180 EUR net a month at 1x, 2x and 3x, and does the market take the order size that needs? No rule, coin,
level or leverage is chosen.

**What is known before writing.** Every published number of S1, X17 and SB2: 346 fills at +84.7 bps, 4,261 at
+55.9 bps, the worst fill -4,629 bps in Y3, the book's drawdown 7.7 % on 2025-02-03. The two studies' judged USD on one
book of 600 USD are about 11 USD a year per 100, so the mean alone would need about 20,000 USD at 1x. F1's and F2's
journals to 2026-12-24 (15 and 3 closed fills). Of the stored minutes only layout, coins and first and last minute
were looked at. **Not known:** any volume, any ratio of the two venues, how many positions stand open at once, any
marked loss inside a cascade, any margin number.

**No fresh evidence.** The window is the one S1 and X17 were judged on; it overlaps R6's in sample and five months of
R6's lockbox (2026-07 to 2026-11), both already read by those studies. The result says what the past would have asked
for, not that the edge is real: S1 failed step 2 of the ladder on deflation (SB2).

## 1. Fill series

`lab.experiments.stinkbid_s1` unchanged on the 20 coins (S1's 3, X17's 17), `<data>/hist/binance_spot/klines_1m`,
minutes open before 2026-12-01 00:00 UTC. Judged fills: fill minute from 2022-12-01 to 2026-11-30. They must equal
those stored in `stinkbid_s1.json` (346) and `stinkbid_x17.json` (4,261) in every field (coin, level, times, prices,
exit, gross, net); otherwise the run stops before any number. 4,607 fills, 60 slots (20 coins x 3 levels).

## 2. Concurrency (10 USD an order, no margin)

A position is open from its fill minute to its exit minute, both included. Per minute of the 4 years: open positions
and their notional at entry; share of minutes by count (0, 1 to 5, 6 to 10, 11 to 20, 21 to 40, 41 to 60), quantiles
over the minutes with a position, the maximum. A **cascade** is an unbroken run of minutes with at least one open
position. Its depth is the lowest sum of the open positions marked at the minute's low plus what the run has already
realized (9 bps charged at the fill). The 20 deepest: start, length, fills, coins, most positions at once, depth, net at
the end. Share of all fills, and of the net P&L, in the 10 UTC days with the most fills (ties: the earlier day).

## 3. One margin account over the 20 coins

- **Leverage** L = 1, 2, 3: all 60 resting bids together are L times the starting equity E0, so an order is
  `q = L x E0 / 60`, the same for every coin and level, fixed for the four years. SUI and PEPE (from 2023-05) have
  their share of E0 from the start.
- **Initial margin** is notional / L, for a resting bid as for an open position (marked at the last close).
- **When equity is short**: at a full hour H the account has `equity(H)` (cash plus open positions at the last close).
  If the free margin, equity less the margin of open positions, does not cover all bids wanted at H (the slots without
  an open position), all of them shrink by the same factor, down to 0. No coin or level goes first. The fills stay the
  judged ones, only their size changes; the share of fills with a smaller order and the mean factor are reported.
- **Income leaves the account**: at 00:00 UTC on the first of each month what cash and equity both hold above E0 is
  taken out. Without this, old profits would cover later losses, which an account paying a monthly income cannot
  count on. Losses are not topped up, except after a liquidation (below).
- **Marking**: every minute, all open positions at that minute's low, from the fill minute to the exit minute, both
  included, all coins' lows at the same moment. A missing minute carries the last close. No wick is filtered. This is
  harder than the venue, which liquidates on a mark price built from several exchanges.
- **Maintenance margin**: 5 % of the notional marked at the low. No venue margin table is stored (searched on
  2026-12-24: `free/hyperliquid`, `free/perps_all`, `perps_books`, `free/hip3`), so 5 % is a stand-in for all 20 coins:
  meant to be conservative, unverified, and too low for a coin the venue allows less than 10x (if maintenance is half
  the initial margin at the highest leverage). The lowest margin ratio is reported so that another rate can be read
  against it.
- **Liquidation**: a minute with equity at the lows below 5 % of that notional. All positions close, the account is
  worth 0, the hour's other bids are gone, and E0 is paid in again at the next full hour, counted as a loss, only so
  that the rest of the period can still be read. No replacement fills. For each: the minute, the open positions, and
  the ratio at the same minute's closes, to show whether one wick decided.
- **Costs**: 9 bps and 20 bps a round trip, charged in full at the fill. Funding (a few hours a position) and tax are
  left out, as in S1.

**Six cells** (3 leverages x 2 costs). Per cell: liquidations, lowest margin ratio, drawdown (from the running peak of
hourly wealth to a minute's low, and at hourly closes, in % of E0; wealth is equity plus money taken out less money
paid in), net profit a year per 100 USD of E0, Sharpe (daily change of wealth over E0, x sqrt 365), and beside it the net
in R6's three windows. **A cell with a liquidation is out.** Expected beforehand: a cascade like 2025-10-10 decides
2x and 3x.

## 4. Order size

- **Limit of an order**: 5 % of the USD traded in the coin on Hyperliquid in that minute, shared equally by all orders of
  the rule in that coin and minute (fills and time exits). For the fill minute, and for the exit minute of exits by
  time.
- **Hyperliquid's volume** = Binance spot `quote_volume` of the minute x the coin's ratio. Ratio: sum of Hyperliquid's
  volume x close over the sum of Binance's `quote_volume`, on the minutes both stores hold (`free/hl_candles`, from
  2026-11-28 for BTC, ETH and SOL, from 2026-12-06 for the others; minutes before 2026-12-24 00:00 UTC). Spread: 10th,
  50th and 90th percentile of the ratio by UTC day (days with 99 % of their common minutes). Only volumes and the close
  that prices them are read there, no return.
- Reported per coin and level: number, median and 10th percentile of the limit, fills and time exits apart.
- **The size limit** of the study: the 10th percentile, over all 4,607 fills, of the smaller of a fill's limit at entry
  and (for time exits) at exit. It **binds** when the order q a cell needs is above it, that is when more than one fill
  in ten could not be done at that size. Shown beside it: the same with every coin's ratio at its 10th and at its 90th
  daily percentile, and in how many of the coin and level cells q is above the cell's own median.
- Kind to the rule: the whole minute's volume counts, although only what traded below the bid could have filled it; the
  ratio of a calm December 2026 is applied to four years and to cascades.

## 5. Equity for 180 EUR a month

Needed equity = 2,160 EUR / (net profit a year per unit of E0); a ratio, so the currency matters only for the order in
USD (the day's stored EUR/USD, `lab.ops.capital.eurusd`). From the mean, and from the **lower end of a 95 % bootstrap by
week**: wealth change in blocks of 7 days from 2022-12-01 (208 blocks and a last one of 5 days), 10,000 draws with
replacement, seed 0, the same draws for every cell, sum over days, 2.5th percentile. At or below 0: no equity is enough.
Per cell: both equities, the order q each needs, whether the limit binds. F1's and F2's forward records stand beside
the table (days, closed fills, net a fill, drawdown), never in it.

## The reading (no pass or fail for an edge)

At 9 bps, the cost S1 and X17 were judged at:

- **"could carry the goal"** only if for some leverage without a liquidation the needed equity at the lower bound is
  under 10,000 EUR and the size limit does not bind at that equity;
- otherwise **"too small for the goal, a side income at most"**.

The 20 bps cells change nothing in the reading; if it holds at 9 bps only, the result says so in the same sentence.
Neither reading proposes real money, a leverage or a change to F1, F2 or C1.

## Trials

Six trials, family hand: `hand:stinkbid_capital:L1_9`, `L2_9`, `L3_9`, `L1_20`, `L2_20`, `L3_20`, one per cell because a Sharpe is read per cell.
Counted only (no Sharpe stored: the six are one fill series and would shrink the pool's variance), registered in R5
before the numbers (the run's registry copy) and declared in `lab.ops.trial_audit`. The windows, the liquidation's
closes and the ratio's spread are readings of the same cells and pick nothing.

No number.
