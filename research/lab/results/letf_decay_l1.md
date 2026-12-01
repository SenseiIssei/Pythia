# L1: leveraged ETF decay, short both 3x legs on HIP-3

Pre-registration: `research/lab/results/letf_decay_l1_prereg.md`. Four trials, `hand:letf_decay_l1:*`.

**Verdict: fail** (each book judged on its own)

## A, short SOXL and SOXS (50 % each): fail

| rule | value | pass |
|---|---|---|
| CAGR above 8% at 5 % funding | +3.3% | no |
| Sharpe above 0.8 at 5 % | 0.26 | no |
| max drawdown below 25% at 5 % | +50.4% | no |
| at least 4 of 6 years positive at 5 % | 4 | yes |
| CAGR above 0 at 10 % funding | -1.8% | no |

| run | period | CAGR | Sharpe | max DD | worst month |
|---|---|---|---|---|---|
| monthly 0% | validation | +8.6% | 0.41 | 49.6% | 2026-04 -38.9% |
| monthly 0% | in_sample | +10.8% | 0.53 | 18.3% | 2020-11 -9.0% |
| monthly 5% | validation | +3.3% | 0.26 | 50.4% | 2026-04 -39.4% |
| monthly 5% | in_sample | +5.5% | 0.33 | 21.0% | 2020-11 -9.4% |
| monthly 10% | validation | -1.8% | 0.10 | 56.3% | 2026-04 -39.9% |
| monthly 10% | in_sample | +0.3% | 0.13 | 27.4% | 2020-11 -9.9% |
| band 0% | validation | +4.4% | 0.43 | 21.0% | 2026-11 -7.6% |
| band 0% | in_sample | +1.6% | 0.22 | 16.9% | 2020-09 -6.0% |
| band 5% | validation | +1.0% | 0.14 | 27.1% | 2026-11 -8.0% |
| band 5% | in_sample | -3.4% | -0.31 | 28.7% | 2020-09 -6.4% |
| band 10% | validation | -3.2% | -0.21 | 36.1% | 2026-11 -8.4% |
| band 10% | in_sample | -6.3% | -0.63 | 39.6% | 2020-09 -6.8% |

Years at 5 % funding (validation): 2021 +24.3%, 2022 +4.3%, 2023 -23.5%, 2024 +22.2%, 2025 +32.9%, 2026 -24.7%
A straight month of +30 % / -30 % in the index: -31.1% / -57.6% on the book.

## B, short TQQQ against 3x QQQ long: fail

| rule | value | pass |
|---|---|---|
| CAGR above 8% at 5 % funding | -2.2% | no |
| Sharpe above 0.8 at 5 % | -1.12 | no |
| max drawdown below 25% at 5 % | +13.4% | yes |
| at least 4 of 6 years positive at 5 % | 0 | no |
| CAGR above 0 at 10 % funding | -7.0% | no |

| run | period | CAGR | Sharpe | max DD | worst month |
|---|---|---|---|---|---|
| monthly 0% | validation | +2.9% | 1.51 | 1.7% | 2026-04 -0.9% |
| monthly 0% | in_sample | +0.5% | 0.17 | 3.4% | 2020-04 -2.8% |
| monthly 5% | validation | -2.2% | -1.12 | 13.4% | 2026-04 -1.4% |
| monthly 5% | in_sample | -4.5% | -1.44 | 20.5% | 2020-04 -3.3% |
| monthly 10% | validation | -7.0% | -3.65 | 35.7% | 2026-04 -1.8% |
| monthly 10% | in_sample | -9.2% | -3.03 | 38.4% | 2020-04 -3.8% |
| band 0% | validation | +2.4% | 1.68 | 1.4% | 2026-04 -0.6% |
| band 0% | in_sample | +0.9% | 0.58 | 1.7% | 2020-10 -0.6% |
| band 5% | validation | -2.2% | -1.49 | 13.4% | 2022-01 -1.1% |
| band 5% | in_sample | -4.4% | -2.66 | 20.4% | 2020-02 -1.8% |
| band 10% | validation | -7.2% | -4.96 | 36.2% | 2022-06 -1.6% |
| band 10% | in_sample | -9.4% | -5.66 | 39.1% | 2020-02 -2.1% |

Years at 5 % funding (validation): 2021 -3.6%, 2022 -2.1%, 2023 -3.4%, 2024 -1.3%, 2025 -0.0%, 2026 -2.2%
A straight month of +30 % / -30 % in the index: -6.9% / -5.9% on the book.

## Funding on real perps (reported, not judged)

- binance_soxlusdt: {'rows': 511, 'mean_annual': 0.14759210852941176}
- xyz:SOXL: {'hours': 1, 'mean_annual': 0.05475}
- xyz:SOXS: {'hours': 1, 'mean_annual': -0.010736256}
