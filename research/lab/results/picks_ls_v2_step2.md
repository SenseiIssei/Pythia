# PLS2: step 2 of the readiness ladder for picks_ls_v2, and its backtest band (registered nachträglich)

Registered after the fact in `results/picks_ls_v2_retro_prereg.md` (on 2026-12-01, committed first; the book started
2026-10-07 on a rule picked from numbers already seen, so this is no pre-registration). Code:
`lab.experiments.picks_ls_v2_step2`, tests `tests/test_picks_ls_v2_step2.py`; the ladder and the forward report read
`results/picks_ls_v2_step2.json`. The tables below the marker are generated.

<!-- generated below by lab.experiments.picks_ls_v2_step2; edit above this line only -->

Generated 2026-12-01T14:32:34+00:00. Registered nachträglich (2026-12-01; the book started 2026-10-07). M2 v2's walk-forward scores 7b5b39d8b3ca (written 2026-11-10), picks_ls.perp_panel cut at 2026-06-30; judged decision days 2024-01-01 to 2026-06-23 (their daily returns); in sample 2022-01-01 to 2023-12-31; nothing from 2026-07-01 read for a number.

Check (the backtest replay at 10 bps against picks_ls.long_short's own weekly returns, all 16 variants): matches over 234 weeks (largest difference 6.3e-16).

20 lines in R5's registry, 158 trials (hand: the development block of 139 counted after the fact and this study's 19 with their in-sample Sharpes, before any judged number); pool 7,661 (hand 2,540), noise bar 3.33 a year.

## Step 2, one row per requirement

| requirement | result | number |
|---|---|---|
| leak check passed (T1) | the ladder's | T1's weekly row `picks_ls_v2` (new); run once here: RED: leak: (rows) at 2025-12-26 moves when the data after 2026-05-13 13:00 changes (nan, shift, shuffle) |
| one close late still positive | pass | late CAGR 32.8 % a year, Sharpe 1.13, drawdown 22.9 % |
| costs of their era | pass | on time at the era's costs CAGR 26.0 %, Sharpe 0.94; Binance USD-M's 5 bps taker for the whole window (no dated schedule); T4's depth (Binance USD-M's own book) on 99.3 % of the judged turnover, T5's tiers on the rest (2024 0 %, 2025 1 %, 2026 2 %) |
| DSR over R5 >= 0.95 | fail | 0.000 over 7,661 trials |
| DSR over its family >= 0.95 | fail | 0.000 over the hand family's 2,540 |
| PBO < 0.2 | fail | 0.61 over picks_ls's 16 variants |

## The cases

| case | Sharpe | CAGR | max DD | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|
| one close late, era costs, as the paper book trades (tested) | 1.13 | 32.8 % | 22.9 % | 0.42 | 1.50 | 1.88 |
| on time, era costs, as the paper book trades | 0.94 | 26.0 % | 27.8 % | 0.12 | 1.83 | 0.60 |
| the band: on time, 10 bps, as the paper book books it | 0.89 | 24.2 % | 28.0 % | 0.03 | 1.82 | 0.52 |

DSR of the late case (higher is better): all 0.000, hand 0.000, small 0.059.

## Costs (on time)

T4's depth prices 99.3 % of the judged turnover (0.3 % beyond the hour's depth), T5's tiers the rest: 2024 0.3 %, 2025 0.6 %, 2026 2.1 %.

## PBO (CSCV, 16 blocks, every split, in sample and judged days together)

| family | PBO | candidates | splits | days | median logit |
|---|---|---|---|---|---|
| picks_ls's 16 variants (top/bottom 5 or 10 of 50 or 100, paying shorts or not, M2 v1 and v2; 10 bps, on time) | 0.61 | 16 | 12,870 | 1638 | -0.36 |

## The band for gate 7

PLS2 (nachträglich): picks_ls_v2's paper rule on M2 v2's walk-forward scores 7b5b39d8b3ca of 2026-11-10 (10 bps, Binance's funding, as the paper book books it): 903 days 2024-01-07 to 2026-06-27, Sharpe 0.89, CAGR 24.2 %, worst dip 28.0 %. The forward report bootstraps it when reports/forward/backtest/picks_ls_v2.json is absent.
