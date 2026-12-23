# CP1 chart patterns: pre-registration

Written and committed on 2026-12-23 before any outcome below was computed on real data. Known when this was
written: the lab README (candlesticks, day-trading rules, most breakout and reversal ideas failed after costs), the
detector `lab.chartpatterns` and its tests on hand-built and random bars, how often each signal fires on a random
walk, and which data exist. No real bar had been read by the detector. Nothing here is changed after the first
result; anything added later goes into `chart_patterns.md` and says so.

The question: does a classic chart pattern reach its target before its invalidation more often than the same bet at
a random entry on the same bar, and does trading it earn money after real costs, out of sample?

## Signals

The 49 signals (name and direction) of `lab.chartpatterns.SIGNALS` with the fixed definitions of `shapes.py`. No
parameter is tuned, there is one version of each, the same for every market and bar size. Both scales count as one
signal (the larger one when both fire on a bar).

## Data

| set | bars | instruments | in sample | out of sample |
|---|---|---|---|---|
| C1 | crypto 1 hour | the 50 most liquid coins of the last complete UTC day (28-day volume, 60 days old, 1 M USD a day) that have a USDT perpetual; delisted ones included | 2020-08-01 to 2023-12-31 | 2024-01-01 to 2026-06-30 |
| C4 | crypto 4 hours | the same | same | same |
| CD | crypto daily | the same | same | same |
| EF | US ETFs daily | X15's 25 | 1998 to 2015 | 2016-01-01 to 2026-06-30 |
| SP | S&P 500 members daily | point-in-time members, X15's file | same | same |

Crypto bars are built from Binance's spot hours like X15's. The **twin** of a crypto set is the coins of rank 51 to
120 on the same day: no instrument-day in common. Every bar after 2026-06-30 is dropped at load (the lockbox).
**Minutes** are not run. For 5 and 15 minutes only the cost share is measured (BTC, ETH, SOL): the round trip over the
median distance from entry to invalidation, no outcome. Above 10 % the bar size is ruled out; at or below it a
registration of its own would follow.

## The trade

- Signal at the close of bar t, entry at the open of t+1. Target and invalidation are the pattern's own. The trade is
  left out (and counted) when at that open either is closer than 0.5 A (A = the 14-bar average true range at t) or
  already passed.
- Exit at the invalidation (at the open if the bar opens beyond it), at the target, or at the close after the
  pattern's own length in bars (10 to 60). A bar that holds both counts as the invalidation.
- **Random entries**: 10 other eligible instruments drawn on the same bar (seed 7), same direction and holding limit,
  target and invalidation at the same distances in their own A. Same exit rules.
- **Costs a side**: crypto 6 bps (Hyperliquid's taker fee of 4.5 bps and 1.5 bps slippage; both directions as
  perpetuals) and the day's real funding for the time held; SPY and QQQ 1 bp, other ETFs 2 bps, stocks 5 bps, with
  the SEC fee on sales. Stock lending is not charged. The break-even cost a side is reported, so dearer venues
  (Alpaca, Coinbase) can be read off.

## Tests

One cell is a signal in a set: 49 x 5 = 245. Each has two tests, both against the mean of the 10 random entries:

- **hit**: 1 when the target came first, else 0 (a trade that times out is no hit);
- **money**: the result before costs in units of the trade's risk (entry to invalidation).

The t of the mean difference is clustered in calendar time (month for daily bars, week for C4 and C1).

1. **Screen, in sample**: at least 100 trades and t of 2 or more. A trade whose holding limit crosses the split is left
   out.
2. **Holds**: out of sample at least 50 trades, one-sided p below the Holm threshold over every candidate test of
   all sets together (family 0.05), and for crypto the twin's difference above 0.
3. **Tradeable**: holds, and out of sample all of: mean result after costs above 0 with t of 2 or more (clustered by
   quarter for daily bars, by month else); above 0 when entered one bar later; above 0 with costs doubled; above 0 in at least 2 of
   2024, 2025, 2026 (7 of 11 years for EF and SP); DSR of its book at 0.95 or more over the registry's pool with
   this study's trials added. The book: 20 slots of equal size, trades in time order, the more liquid first.

**Check of the machinery** (no gate): the same tests with the first random entry in the pattern's place against the
other nine. About 2.5 % of those cells should show t of 2 or more; clearly more means the t is too generous and the
report says so.

## Trials

Each cell with at least one trade is one trial (at most 245), family hand, `hand:cp1:<set>:<name>:<dir>`, with its
book's in-sample Sharpe; plus one for every twin, late and double-cost number computed. The server's registry is not
written; the report states the count.

## What happens then

- A tradeable signal is proposed as a paper shadow, nothing more. No live bot, no paper book, no running service changes here.
- Either way the patterns become a display in the app, with the out-of-sample hit rate and the random one side by
  side (`stats` in `docs/CHART-PATTERNS.md`, cells with at least 50 trades).
