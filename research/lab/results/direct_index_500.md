# Direct index at 500 USD: te 100 with a trade threshold (result)

Pre-registered in `results/direct_index_500_prereg.md`. Code: `python -m lab.experiments.direct_index_500`. M9's point-in-time S&P 500 panel to 2026-12-08, SPY from the same file. te 100 as in `direct_index`, 500 USD start, a leg traded only when it is k % of the book's value away from target, exits in full, 5 bps a side, cash at 0 %.

Pick (lower tracking error 2008 to 2015): **k 0.5%**. Verdict: **FAIL**.

## The rules (validation, the pick, 500 USD, 5 bps)

| rule | value | pass |
|---|---|---|
| tracking error against SPY at most 3.0% | 2.35% | yes |
| CAGR minus SPY's at least -1.0 point a year | +0.03% | yes |
| maximum drawdown at most 3 points deeper than SPY's | -0.7% | yes |
| average cash share at most 2% | 2.52% | no |

## Validation 2016-01-04 to 2026-12-08

| run | CAGR | SPY CAGR | gap | Sharpe | max DD | SPY max DD | tracking error | turnover a year | cost a year | names held | orders a month (mean, max, first) | cash share (mean, max) | buys or trims under 1 USD | exits under 1 USD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| k 0.5% (pick) | +14.3% | +14.3% | +0.03% | 0.86 | 33.0% | 33.7% | 2.35% | 3.46 | 0.173% | 72 | 33.0, 70, 70 | 2.52%, 6.43% | 0 | 47 |
| k 1.0% | +13.7% | +14.3% | -0.60% | 0.86 | 32.6% | 33.7% | 3.04% | 2.35 | 0.117% | 58 | 14.6, 46, 46 | 8.41%, 21.69% | 0 | 21 |

## Before 2008-01-02 to 2015-12-31 (picks the threshold)

| run | CAGR | SPY CAGR | gap | Sharpe | max DD | SPY max DD | tracking error | turnover a year | cost a year | names held | orders a month (mean, max, first) | cash share (mean, max) | buys or trims under 1 USD | exits under 1 USD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| k 0.5% (pick) | +6.5% | +6.6% | -0.06% | 0.40 | 48.4% | 51.9% | 3.83% | 3.74 | 0.187% | 71 | 32.9, 56, 55 | 1.94%, 7.02% | 0 | 52 |
| k 1.0% | +6.8% | +6.6% | +0.20% | 0.42 | 44.9% | 51.9% | 4.22% | 2.70 | 0.135% | 58 | 16.0, 43, 43 | 7.17%, 20.15% | 0 | 37 |

## The pick, reruns (validation)

| run | CAGR | SPY CAGR | gap | Sharpe | max DD | SPY max DD | tracking error | turnover a year | cost a year | names held | orders a month (mean, max, first) | cash share (mean, max) | buys or trims under 1 USD | exits under 1 USD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 10 bps a side | +14.1% | +14.3% | -0.14% | 0.85 | 33.1% | 33.7% | 2.35% | 3.46 | 0.346% | 72 | 32.9, 70, 70 | 2.50%, 6.41% | 0 | 48 |
| filled a day later | +14.4% | +14.2% | +0.18% | 0.86 | 33.2% | 33.7% | 2.38% | 3.46 | 0.173% | 72 | 32.8, 70, 70 | 2.50%, 7.57% | 0 | 45 |
| 1,000 USD start | +14.3% | +14.3% | +0.03% | 0.86 | 33.0% | 33.7% | 2.35% | 3.46 | 0.173% | 72 | 33.0, 70, 70 | 2.52%, 6.43% | 0 | 17 |

## Validation years (the pick against SPY)

| year | book | SPY | difference |
|---|---|---|---|
| 2016 | +14.6% | +13.6% | +0.99% |
| 2017 | +21.5% | +21.7% | -0.21% |
| 2018 | -3.0% | -4.6% | +1.60% |
| 2019 | +30.6% | +31.2% | -0.60% |
| 2020 | +14.1% | +18.4% | -4.23% |
| 2021 | +28.1% | +28.7% | -0.62% |
| 2022 | -18.4% | -18.2% | -0.26% |
| 2023 | +28.5% | +26.2% | +2.31% |
| 2024 | +20.9% | +24.9% | -3.98% |
| 2025 | +20.8% | +17.7% | +3.09% |
| 2026 | +8.9% | +7.1% | +1.83% |

Five worst months of the difference: 2020-05 -1.61%, 2020-04 -1.45%, 2026-04 -1.44%, 2024-02 -1.34%, 2026-05 -1.31%.

Closing a position worth under 1 USD: Alpaca's fractional trading page names 1 USD only for buying ("starting at $1") and its close position call takes a quantity to 9 decimals without a dollar minimum; neither page states the rule for a sale under 1 USD. Such exits are counted above and assumed to fill.

Two trials (`hand:direct_index_500:*`) registered before the numbers.
