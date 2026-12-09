# V6: Hyperliquid user vaults picked by their record, against HLP

Pre-registration: `research/lab/results/user_vaults_v6_prereg.md`. Fetched 2026-12-01: 9481 listed vaults, 0 unreadable, 123 ever eligible. One trial, `hand:user_vaults_v6:top5`.

**Verdict: fail**

| rule | value | pass |
|---|---|---|
| mean excess over HLP above 5% a year | -6.6% | no |
| bootstrap 5th percentile of the excess above 0 | -31.5% | no |
| unreadable vaults below 10% (every unreadable one counted as eligible) | 0.0% | yes |

| period | steps | picks a year | HLP a year | mean excess a year | worst 28 d (picks / HLP) | picks closed inside a month | eligible |
|---|---|---|---|---|---|---|---|
| validation 2025-03-06 to 2026-11-12 | 22 | +4.5% | +14.4% | -6.6% | -13.3% / -0.7% | 2 of 110 | 10 to 57 |
| last 12 months 2025-12-11 to 2026-11-12 | 12 | +22.0% | +10.3% | +12.2% | -12.7% / -0.5% | 0 of 60 | 34 to 57 |

Returns from allTime history points about 7 to 13 days apart, interpolated to the 28-day grid: a loss inside a step is smoothed, a vault's worst days are not visible. The profit share is charged every month without a high water mark (conservative). Vaults deleted from the list cannot be seen; closed vaults are in it.
