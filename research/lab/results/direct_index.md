# Direct index: the S&P 500 from a few dozen fractional shares (result)

Pre-registered in `results/direct_index_prereg.md`. Code: `python -m lab.experiments.direct_index`. M9's point-in-time S&P 500 panel to 2026-12-08; SPY is the same file's adjusted close (one calendar with the members). Monthly decisions, filled at the next close, 5 bps a side.

Pick (lowest tracking error 2008 to 2015): **te weights, top 100**. Verdict: **FAIL**.

## The rules (validation, the pick, 5 bps)

| rule | value | pass |
|---|---|---|
| tracking error against SPY at most 3.0% | 2.23% | yes |
| CAGR minus SPY's at least -1.0 point a year | +0.16% | yes |
| maximum drawdown at most 3 points deeper than SPY's | -0.5% | yes |
| at 100 USD, at most 10% of the legs skipped for the 1 USD minimum | 68.7% | no |

## Validation 2016-01-04 to 2026-12-08

| trial | CAGR | SPY CAGR | gap | vol | Sharpe | max DD | SPY max DD | tracking error | correlation | turnover a year | cost a year | names held |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dv:20 | +21.5% | +14.3% | +7.23% | 29.4% | 0.81 | 48.2% | 33.7% | 16.83% | 0.8589 | 1.82 | 0.091% | 20 |
| dv:50 | +19.4% | +14.3% | +5.18% | 26.0% | 0.82 | 41.1% | 33.7% | 12.70% | 0.8978 | 1.72 | 0.086% | 50 |
| dv:100 | +17.9% | +14.3% | +3.65% | 24.0% | 0.81 | 35.7% | 33.7% | 10.00% | 0.9275 | 1.65 | 0.082% | 100 |
| te:20 | +13.6% | +14.3% | -0.65% | 19.7% | 0.75 | 34.3% | 33.7% | 5.93% | 0.9547 | 4.80 | 0.240% | 17 |
| te:50 | +14.7% | +14.3% | +0.46% | 17.9% | 0.86 | 32.8% | 33.7% | 2.93% | 0.9865 | 4.11 | 0.205% | 45 |
| te:100 (pick) | +14.4% | +14.3% | +0.16% | 17.8% | 0.85 | 33.2% | 33.7% | 2.23% | 0.9922 | 4.64 | 0.232% | 84 |

## Before 2008-01-02 to 2015-12-31 (picks the book)

| trial | CAGR | SPY CAGR | gap | vol | Sharpe | max DD | SPY max DD | tracking error | correlation | turnover a year | cost a year | names held |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dv:20 | +5.5% | +6.6% | -1.10% | 28.7% | 0.33 | 64.9% | 51.9% | 11.92% | 0.9221 | 2.09 | 0.104% | 20 |
| dv:50 | +5.4% | +6.6% | -1.16% | 26.4% | 0.33 | 61.5% | 51.9% | 8.37% | 0.9560 | 1.85 | 0.093% | 50 |
| dv:100 | +5.6% | +6.6% | -0.99% | 26.1% | 0.34 | 60.8% | 51.9% | 7.36% | 0.9672 | 1.72 | 0.086% | 100 |
| te:20 | +6.3% | +6.6% | -0.30% | 22.7% | 0.38 | 46.4% | 51.9% | 5.68% | 0.9682 | 4.77 | 0.239% | 19 |
| te:50 | +6.9% | +6.6% | +0.30% | 21.9% | 0.41 | 45.8% | 51.9% | 4.03% | 0.9833 | 4.26 | 0.213% | 46 |
| te:100 (pick) | +6.5% | +6.6% | -0.06% | 22.2% | 0.40 | 49.4% | 51.9% | 3.80% | 0.9853 | 4.90 | 0.245% | 81 |

## The pick, reruns (validation)

| run | CAGR | gap | tracking error | max DD | names held | legs skipped |
|---|---|---|---|---|---|---|
| 10 bps a side | +14.2% | -0.10% | 2.23% | 33.3% | 84 | - |
| filled a day later | +14.6% | +0.33% | 2.25% | 33.2% | 84 | - |
| 100 USD start, 1 USD minimum | +14.4% | +0.19% | 2.64% | 35.0% | 87 | 9153 of 13325 |
| 500 USD start, 1 USD minimum | +14.4% | +0.13% | 2.24% | 33.4% | 87 | 2825 of 12626 |

## Validation years (the pick against SPY)

| year | book | SPY | difference |
|---|---|---|---|
| 2016 | +14.7% | +13.6% | +1.16% |
| 2017 | +22.4% | +21.7% | +0.67% |
| 2018 | -3.9% | -4.6% | +0.67% |
| 2019 | +31.9% | +31.2% | +0.71% |
| 2020 | +16.0% | +18.4% | -2.36% |
| 2021 | +28.5% | +28.7% | -0.23% |
| 2022 | -18.1% | -18.2% | +0.04% |
| 2023 | +28.5% | +26.2% | +2.35% |
| 2024 | +20.9% | +24.9% | -4.01% |
| 2025 | +20.7% | +17.7% | +3.03% |
| 2026 | +6.8% | +7.1% | -0.28% |

Five worst months of the difference: 2026-04 -1.81%, 2024-02 -1.46%, 2026-06 -1.22%, 2020-05 -1.16%, 2020-10 -1.09%.

Six trials (`hand:direct_index:*`) registered before the numbers.
