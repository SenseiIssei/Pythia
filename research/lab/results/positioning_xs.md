# Cross-sectional positioning on perpetuals

Run once, 2026-12-23, as registered in `results/positioning_xs_prereg.md` (2026-10-21) with
`results/positioning_xs_addendum_prereg.md` and `results/positioning_xs_addendum2_prereg.md`, each committed before any
return. Code: `lab.experiments.positioning_xs`; the stored `xs_daily` panel of 2026-12-23 (file sha256 1908d3f1bb77),
copied and only read, and the metrics stored in October. 13 seconds under the heavy lock. Paper only: no book, job or
download. The tables below the marker are generated.

## What it says

**Kill. Going long the least crowded perps and short the most crowded loses money, before and after low vol and BTC.**

| registered rule (the pick, from 2024) | needed | got | |
|---|---|---|---|
| 1 Sharpe at 10 bps / at 20 bps | above 0.5 / above 0 | -0.57 / -1.15 | fails |
| 2 years above 0 (2024, 2025, half of 2026) | 2 of 3 | 0 of 3 (-0.02, -1.06, -0.53) | fails |
| 3 one day late at 10 bps | above 0 | -0.22 | fails |
| 4 residual R at 10 bps / its 5 % bound | above 0.3 / above 0 | -0.38 / -1.43 | fails |
| kill: R at 10 bps | at or below 0.1 | -0.38 | **killed** |

- **The pick** is 20/20 in weekly tranches (0.67 in the selection window). From 2024 it loses 8 % a year with a
  drawdown of 31 %. Costs are not the reason: at 2 bps, the maker level, it is still at -0.10, and all four books are
  negative from 2024 at every cost.
- **The residual** has a wide band (-1.43 to 0.65). The pick leans slightly against low vol (beta -0.07), and low vol
  made 1.36 from 2024, so R gets a little of the low-vol book added back and is negative all the same.
- **It is not low vol under another name.** The pick shares 14 % of its longs and 12 % of its shorts with the low-vol
  book; 20 names drawn from 100 by chance would share 20 %.
- **By year** (table below): 0.90 in 2023, the only selection year with scores, then about 0, -1.06 and -0.53. In 2025
  and 2026 the uncrowded longs fell more than the crowded shorts (-61 against +54 % of capital a year in 2025).
- **DSR** 0.0000 for R and for the pick, over the registered pool (3,777) and over today's registry (8,054 trials, bar
  3.56 a year).

## Why: the five inputs do not point the same way

The information coefficients (reported, not judged; score with the contrarian sign, next day, from 2024):

| input | IC | t | reads as |
|---|---|---|---|
| top traders' accounts | -0.031 | -8.2 | the other way: coins whose top accounts are unusually long do better |
| top traders' positions | -0.006 | -2.0 | nothing much |
| taker buy/sell ratio | -0.006 | -2.0 | nothing much |
| open interest, 3 days | +0.010 | +3.4 | as registered, small |
| open interest, 7 days | +0.022 | +7.6 | as registered: growing open interest comes before lower returns |
| the mean of the five | -0.001 | -0.4 | nothing |

- The account ratio and open interest have the same signs in the selection window (-0.042 and +0.025), over 3 days they
  hold too, and in the mean they cancel. Hong and Yogo's case for open interest (growth predicts higher returns),
  named in the registration as the main way to be wrong, is not what happened here; the top accounts are.
- **This is not traded.** Dropping or turning inputs now would be a choice made after seeing the holdout: new trials
  under their own registration, against a window that is spent. An IC of 0.02 to 0.03 on the next day also faces the
  turnover that sank `taker_imbalance_xs`. That study's contrarian sign for taker flow (a 7-day share) does not show in
  the day's ratio used here.
- The ICs run over every scored coin (about 180 to 230 a day), not only the 100 the books trade. t uses every h-th day
  only, so for 7 days it can differ in sign from the mean.

## What was different from the plan

- **Binance's archive has no top-trader ratios for most of 2022**, for any perp (the recorder's own copy has the same
  hole). Scores start on 2023-02-12, so the registered selection window holds 323 scored days of 657 and the pick rests
  on ten months. The holdout is covered: on the median day 98 to 100 of the 100 most liquid perps are scored.
- **The first attempt stopped at the coverage check**, before any return: the first addendum had added a stop for any
  year with a median day under 90 scored. That stop was not part of the registration; the second addendum limited it to
  the judged years, knowing the coverage and no return.
- **The empty days pull the fitted betas towards 0.** With the betas of the scored days only (low vol -0.15, BTC -0.03)
  R is -0.11: also below the kill line, so the verdict does not hang on it.
- **Missing perps**: LUNA and FTT have no metrics file, but in 2022 nothing is scored anyway. In the holdout STRAX (to
  2024-02-01) and one coin of 2026 (60 days) are missing, and RNDR, AGIX and MATIC for 1 to 5 days when their metrics
  ended before their trading. Of the 165 perps that outlived their metrics nearly all had left the 100 by then.
- The holdout ends with the holding of 2026-06-28; nothing from the lockbox was read.

## What follows

No paper book is proposed (it needed a pass) and nothing is changed. 0 new trials: the four books and R are the five
in the registry since October (`hand:positioning_taker_hedged_pead`).

<!-- generated below by lab.experiments.positioning_xs; edit above this line only -->

# Cross-sectional positioning on perpetuals: results

Generated 2026-12-23T15:08:16+00:00. Registered in `results/positioning_xs_prereg.md` before the run.

Positioning from Binance's daily futures metrics (444 perps, `lab.collect.um_metrics`), each of five inputs (top-trader account and position ratio, taker buy/sell ratio, open-interest growth over 3 and 7 days in contracts) a z-score against the perp's own previous 90 days; score = minus their mean (long the least crowded). Scores `s_acct` to `s_oi7` in the IC table are the single components with the same contrarian sign.

Selection 2022-03-15 to 2023-12-31, holdout 2024-01-01 to 2026-06-28 (910 days); residual fitted 2022-03-15 to 2023-12-31. Books among the 100 most liquid USDT perps with a score, half the capital per side, funding paid and received, costs per unit of one-way turnover.

## Verdict

**Kill.** The residual after the low-vol book and BTC is at or below 0.1. Pick: **crowding · 20/20 · weekly tranches**.

- 1 holdout Sharpe above 0.5 at 10 bps and above 0 at 20 bps: no
- 2 positive in 2 of 2024, 2025, 2026: no
- 3 one day late above 0 at 10 bps: no
- 4 residual above 0.3, bootstrap 5 % above 0: no

The pick from 2024: Sharpe -0.57 at 10 bps (2 bps -0.10, 20 bps -1.15, 41 bps -2.37), -8.0 % a year, drawdown 30.8 %, correlation with BTC -0.11, years -0.02 / -1.06 / -0.53, a day late -0.22. Residual R -0.38 (band -1.43 to 0.65). Deflated p of R over the pool 0.0000, of the pick itself 0.0000.

## All books

| variant | sel_2bps | sel_10bps | hold_2bps | hold_10bps | hold_20bps | hold_41bps | hold_cagr_pct | hold_dd_pct | corr_btc | y2024 | y2025 | y2026 | turnover_yr | fund_hold_pct |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| crowding · 10/10 · 3-day tranches | 0.28 | -0.29 | -1.21 | -1.78 | -2.50 | -4.01 | -36.92 | 76.71 | -0.07 | -0.34 | -2.73 | -2.16 | 173.86 | -5.63 |
| crowding · 10/10 · weekly tranches | 0.95 | 0.58 | -0.37 | -0.75 | -1.23 | -2.22 | -14.40 | 45.16 | -0.10 | 0.02 | -1.27 | -1.12 | 87.34 | -1.95 |
| crowding · 20/20 · 3-day tranches | 0.46 | -0.30 | -0.82 | -1.56 | -2.48 | -4.41 | -23.21 | 56.18 | -0.07 | -0.46 | -2.05 | -2.34 | 147.98 | -1.49 |
| crowding · 20/20 · weekly tranches | 1.15 | 0.67 | -0.10 | -0.57 | -1.15 | -2.37 | -7.96 | 30.83 | -0.11 | -0.02 | -1.06 | -0.53 | 76.32 | 0.49 |

`sel_*` and `hold_*` are Sharpes (daily x sqrt 365) at that cost; CAGR, drawdown, correlation with BTC and the years at 10 bps; `fund_hold_pct` is the funding the book received (+) or paid (-) a year in the holdout, both legs.


## The pick against the low-vol book of its shape and BTC

| cost | alpha_fit_ann | se_alpha_fit_ann | b_lowvol | se_b_lowvol | b_btc | se_b_btc | r2_fit | corr_fit | corr_hold |
|---|---|---|---|---|---|---|---|---|---|
| 2bps | 0.077 | 0.047 | -0.069 | 0.011 | -0.011 | 0.005 | 0.060 | -0.230 | -0.335 |
| 10bps | 0.045 | 0.047 | -0.069 | 0.011 | -0.011 | 0.005 | 0.060 | -0.230 | -0.335 |
| 20bps | 0.005 | 0.047 | -0.069 | 0.011 | -0.012 | 0.005 | 0.061 | -0.230 | -0.335 |
| 41bps | -0.080 | 0.047 | -0.069 | 0.011 | -0.012 | 0.005 | 0.061 | -0.229 | -0.335 |


| cost | pick_sel | lowvol_sel | pick_hold | lowvol_hold | btc_hold | late_hold | R_hold | R_hold_mean_ann | boot_p05 | boot_p95 | boot_above0 | R2024 | R2025 | R2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2bps | 1.15 | 0.01 | -0.10 | 1.43 | 0.48 | 0.24 | 0.12 | 0.01 | -0.91 | 1.12 | 0.57 | 0.79 | -0.36 | -0.11 |
| 10bps | 0.67 | -0.07 | -0.57 | 1.36 | 0.48 | -0.22 | -0.38 | -0.05 | -1.43 | 0.65 | 0.27 | 0.24 | -0.82 | -0.59 |
| 20bps | 0.08 | -0.18 | -1.15 | 1.26 | 0.48 | -0.80 | -1.00 | -0.13 | -2.09 | 0.05 | 0.06 | -0.45 | -1.39 | -1.19 |
| 41bps | -1.17 | -0.39 | -2.37 | 1.06 | 0.48 | -2.02 | -2.30 | -0.29 | -3.47 | -1.22 | 0.00 | -1.89 | -2.61 | -2.45 |

R = pick - b_lowvol x lowvol - b_btc x BTC with the betas fitted at each cost and frozen (intercept kept). Bootstrap: stationary, mean block 20 days, 4000 draws, seed 20261021. `late_hold`: the pick on the previous day's scores. Judged row: 10bps.


## Where the pick's money comes from (per year, % of capital a year)

| year | long_px_pct | short_px_pct | long_fund_pct | short_fund_pct | costs_10bps_pct |
|---|---|---|---|---|---|
| 2022 | 0.0 | 0.0 | 0.0 | 0.0 | -0.0 |
| 2023 | 18.8 | -9.9 | 4.8 | 1.0 | -6.9 |
| 2024 | 22.6 | -15.7 | -4.4 | 5.0 | -7.8 |
| 2025 | -61.5 | 54.1 | 8.6 | -8.6 | -7.5 |
| 2026 | -53.3 | 52.7 | 22.3 | -21.3 | -7.4 |

On an average holdout day the pick's fresh long list shares 14 % of its names with the low-vol book's, the short list 12 %.


Restricted to the coins of the 195 PF perpetuals Kraken Futures lists today (not survivorship-free): selection 0.22, holdout -0.13 at 10 bps.


## Signal skill (information only)

| score | label | window | ic_mean | ic_t | days |
|---|---|---|---|---|---|
| s_crowd | fwd1 | selection | -0.012 | -2.270 | 323 |
| s_crowd | fwd1 | holdout | -0.001 | -0.449 | 910 |
| s_crowd | net3 | selection | -0.006 | -1.698 | 323 |
| s_crowd | net3 | holdout | 0.001 | -0.020 | 908 |
| s_crowd | net7 | selection | -0.003 | -0.779 | 323 |
| s_crowd | net7 | holdout | 0.005 | -0.172 | 904 |
| s_acct | fwd1 | selection | -0.042 | -6.713 | 323 |
| s_acct | fwd1 | holdout | -0.031 | -8.156 | 910 |
| s_acct | net3 | selection | -0.043 | -4.145 | 323 |
| s_acct | net3 | holdout | -0.031 | -5.884 | 908 |
| s_acct | net7 | selection | -0.052 | -4.656 | 323 |
| s_acct | net7 | holdout | -0.030 | -3.030 | 904 |
| s_pos | fwd1 | selection | -0.012 | -2.223 | 323 |
| s_pos | fwd1 | holdout | -0.006 | -1.969 | 910 |
| s_pos | net3 | selection | 0.003 | 0.708 | 323 |
| s_pos | net3 | holdout | -0.003 | -0.664 | 908 |
| s_pos | net7 | selection | 0.017 | -0.430 | 323 |
| s_pos | net7 | holdout | 0.002 | 0.870 | 904 |
| s_taker | fwd1 | selection | -0.000 | -0.091 | 542 |
| s_taker | fwd1 | holdout | -0.006 | -1.999 | 910 |
| s_taker | net3 | selection | 0.000 | -0.473 | 542 |
| s_taker | net3 | holdout | -0.004 | -0.206 | 908 |
| s_taker | net7 | selection | -0.009 | -0.779 | 542 |
| s_taker | net7 | holdout | -0.002 | -0.976 | 904 |
| s_oi3 | fwd1 | selection | 0.019 | 4.907 | 657 |
| s_oi3 | fwd1 | holdout | 0.010 | 3.358 | 910 |
| s_oi3 | net3 | selection | 0.011 | 1.256 | 657 |
| s_oi3 | net3 | holdout | 0.010 | 2.015 | 908 |
| s_oi3 | net7 | selection | 0.010 | 0.374 | 657 |
| s_oi3 | net7 | holdout | 0.011 | 0.714 | 904 |
| s_oi7 | fwd1 | selection | 0.025 | 6.152 | 657 |
| s_oi7 | fwd1 | holdout | 0.022 | 7.555 | 910 |
| s_oi7 | net3 | selection | 0.023 | 3.316 | 657 |
| s_oi7 | net3 | holdout | 0.020 | 3.579 | 908 |
| s_oi7 | net7 | selection | 0.024 | 2.332 | 657 |
| s_oi7 | net7 | holdout | 0.018 | 0.171 | 904 |

Daily Spearman IC of each score (in the direction the book trades it) with the next day's log return (`fwd1`) and the next 3 and 7 days' funding-net log return, over every eligible coin with a score; t on non-overlapping blocks of the label's length.


Scored coins per day (the pick's score):

| year | median_scored | min_scored |
|---|---|---|
| 2022 | 0.00 | 0 |
| 2023 | 152.00 | 0 |
| 2024 | 205.00 | 189 |
| 2025 | 232.00 | 175 |
| 2026 | 177.00 | 153 |

## Pool

Pool: 3,777 trials (1,353 hand before this registration, 2400 factory as read now, 24 registered together on 2026-10-21: positioning_xs 5, taker_imbalance_xs 13, hedged_breakout 2, pead_xbrl 4); the best noise trial sits at an annual Sharpe of about 2.76. The next study starts from 1,377 hand trials.

## By year at 10 bps (2022 and 2023: selection window)

| year | days | pick | pick_ret_pct | lowvol | btc | R |
|---|---|---|---|---|---|---|
| 2022 | 292 | 0.00 | 0.00 | 0.73 | -1.48 | 0.16 |
| 2023 | 365 | 0.90 | 7.72 | -0.75 | 2.41 | 0.95 |
| 2024 | 366 | -0.02 | -0.93 | 1.11 | 1.71 | 0.24 |
| 2025 | 365 | -1.06 | -14.71 | 2.18 | 0.04 | -0.82 |
| 2026 | 179 | -0.53 | -3.76 | 0.13 | -1.47 | -0.59 |

Sharpes, and the pick's return in the year's days; R with the frozen betas.


## R with the betas of the scored days (judges nothing)

Fitted 2023-02-12 to 2023-12-31 (323 days) instead of the registered window with its empty days: betas -0.15 on low vol and -0.03 on BTC (registered -0.07 and -0.01), R -0.11 in the holdout (registered -0.38).


## The DSR against today's registry

R 0.0000, the pick 0.0000 (higher is better, pass at 0.95) over 8,054 trials of all families, the 5 of this study in them; the best noise trial sits at 3.56 a year.


## Coverage (before any book)

How many of the day's 100 most liquid eligible perps have all five z-scores:

| year | days | median_scored | min_scored | days_under_90 |
|---|---|---|---|---|
| 2022 | 292 | 0.00 | 0 | 292 |
| 2023 | 365 | 95.00 | 0 | 92 |
| 2024 | 366 | 98.00 | 87 | 15 |
| 2025 | 365 | 100.00 | 94 | 0 |
| 2026 | 179 | 100.00 | 98 | 0 |

165 perps were still eligible after their metrics ended (22,089 days, 18 of them among the 100): the collector stops at a perp's last day in the top 120. Among the 100 without a file or after its end:

| perp | metrics_to | days_in_top_100_after | from | to |
|---|---|---|---|---|
| STRAXUSDT | no file | 96 | 2023-10-17 | 2024-02-01 |
| FTTUSDT | no file | 65 | 2022-04-21 | 2022-11-14 |
| 币安人生USDT | no file | 60 | 2026-04-30 | 2026-06-28 |
| LUNAUSDT | no file | 57 | 2022-03-15 | 2022-05-12 |
| SRMUSDT | 2022-11-21 | 6 | 2022-11-22 | 2022-11-27 |
| RNDRUSDT | 2024-07-16 | 5 | 2024-07-17 | 2024-07-21 |
| AGIXUSDT | 2024-06-26 | 4 | 2024-06-27 | 2024-06-30 |
| BTCSTUSDT | 2022-01-30 | 2 | 2022-04-01 | 2022-04-02 |
| MATICUSDT | 2024-09-08 | 1 | 2024-09-09 | 2024-09-09 |
