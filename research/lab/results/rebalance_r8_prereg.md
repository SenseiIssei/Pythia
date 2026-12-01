# R8: rebalancing premium with bands, BTC, ETH and gold, spot (pre-registration)

Pre-registered 2026-12-01, before the study's code and before any return was computed. Idea 8 of
`proposals/2026-12-01-new-edge-ideas.md`: rebalancing volatile, weakly correlated assets back to fixed weights earns a
diversification return over holding them (gross in crypto: Quantpedia; after costs doubtful: arXiv 2501.12841). With
wide bands there are only a few trades a year, which suits a small account. A benchmark, not alpha.

What was looked at before writing: the lake's layout only. Binance spot daily candles
`hist/binance_spot/klines_1d/symbol=XUSDT/YYYY-MM.parquet` (columns day, open, high, low, close, ...): BTCUSDT and
ETHUSDT from 2017-08 to 2026-10; no gold token (PAXG, XAUT) in the lake. The lab's ETF closes `etf/daily/GLD.csv`
(Date, Close) from 2004-11-18 to 2026-11-30. No price was read.

## The data

Daily closes (UTC day) of BTCUSDT and ETHUSDT, and GLD's close as gold, carried forward over days without a US session
(gold held as a token would move on those days; GLD's next close catches up). A day is used from the first day all
three have a value. Span: 2017-09-01 to 2026-10-31.

- **Before (reported, not judged):** 2017-09-01 to 2021-10-31.
- **Validation (judged):** 2021-11-01 to 2026-10-31, five years; every book starts fresh at 1/3 each on 2021-11-01.

## The books (fixed, nothing fitted)

Start weights 1/3 each, checked once a day at the close, traded at that close.
- **Hold:** never rebalanced (the benchmark).
- **Band b:** when any weight is b or more away from 1/3 (absolute), all three go back to 1/3. b = 5, 10 and 15
  percentage points. **b = 10 is the judged book**; 5 and 15 are reported.
- **Monthly:** back to 1/3 at the close of each month's first day (reported).

Costs: a rebalance costs the cost rate times the traded notional (the sum of the absolute changes of the three
positions). **10 bps** (Hyperliquid spot, taker with spread) is judged; **80 bps** (Kraken's small-account fee with
spread) is reported. The minimum order at a 50 EUR book (10 USD a leg on Hyperliquid): the share of rebalance legs
below 10 USD at a 54 USD start is reported, not judged; the books trade fractions.

## The pass (validation, band 10, 10 bps; all must hold)

1. the band book's CAGR minus the hold book's CAGR at least **2 points a year**;
2. a moving block bootstrap of the three assets' joint daily returns (blocks of 20 days, 2,000 draws, seed 1), both
   books rerun on each draw: the 5th percentile of that CAGR difference **above 0**;
3. the band book's maximum drawdown **at most 5 points deeper** than the hold book's.

Also reported, not judged: each book and cost rate in both periods (CAGR, volatility, Sharpe, maximum drawdown),
rebalances a year, turnover, cost drag, each validation year's difference, and the before period. A band that looks
better alone is no finding; only band 10 counts.

## What follows from it

Pass: a pre-registration for a paper book on Hyperliquid spot (needs a gold token there); still no money. Fail: the
idea ends as a record; holding the three without rebalancing stays the plain benchmark.

## Trials

Four trials, family hand, one per rebalancing rule (`hand:rebalance_r8:band05`, `band10`, `band15`, `monthly`),
registered in R5 before the numbers (the run's registry copy) and declared in trial_audit.

No number.
