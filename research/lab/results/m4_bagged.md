# M4 as an average of ten refits (m4_bagged)

Pre-registered in `results/m4_bagged_prereg.md` (18093ef, committed first; the code in c21e62e before any score of a
bag). Code: `lab.experiments.m4_bagged`, tests `tests/test_m4_bagged.py`. The tables below the marker are generated.
Run 2026-12-23 in stages under the heavy lock. Paper only: no running book, stored model or band changed.

## Reading

**Fail, on both books. The idea ends here: no other share, number of fits, seed or averaging is tried, no shadow is
proposed.** The discarded first attempt failed by the same rule.

- **Bagging helps the names a little, not enough.** Between two panels that differ in 535 of 534,590 training rows the
  single fit keeps 16 of 20 names, the bag 17 (mean 15.9 to 17.2 and 15.6 to 17.4). 18 were needed.
- **m4_perps**: the range of the late Sharpe falls from 0.66 to 0.34; half (0.33) was needed, so it misses narrowly.
  The mean stays (0.92 and 0.96) and 20 bps leaves every panel above 0. It fails on range and overlap.
- **m4_hl_small** fails all four, and three of them because of one panel. On panel 2 the bagged 230 USD account fell
  under 200 USD on 2024-02-29. A new position is 5 % of the account, so from there it is under Hyperliquid's 10 USD
  minimum: 15,586 of 15,645 wanted entries were not sent, the account held a median of one coin and stayed near
  157 USD (late Sharpe -0.95, turnover 0.008 a day). This is how the rule trades at that size, not an error of the run,
  and it is judged as registered. The overlap (ideal account) fails without it.
- **The 200 USD line is a risk of the book, not of the bag.** In six of the eight runs the account was under 200 USD at
  some time in early 2024 (1 to 24 days in the five that recovered). Seen after the result, so it is an observation, not
  a test; no rule is changed for it.
- **A single M4 backtest is one draw.** 0.1 % fewer training rows move m4_perps' late Sharpe between 0.54 and 1.21 and
  m4_hl_small's between 1.23 and 1.75. Neither clears the DSR (at most 0.003 over R5) or the PBO bar of 0.2.

## Against the first attempt, and a correction to the pre-registration

The pre-registration calls this run's seeds new. That holds only for the bag's training days. The single model's
numbers equal the first attempt's to every digit its report gave (range 0.66 and 0.52, mean 0.92 and 1.45, 0.54 to 1.21),
so the missing rows of panels 1 to 3 are evidently the same draw: its seeds were not known, the same ones must have been
chosen again. The two attempts are therefore not independent tests of the perturbation. What differs is the bag:

| | first attempt (its report) | this run |
|---|---|---|
| median overlap, single / bag | 16 / 17 | 16 / 17 |
| range of the late Sharpe, m4_perps, single / bag | 0.66 / 0.44 | 0.66 / 0.34 |
| range of the late Sharpe, m4_hl_small, single / bag | 0.52 / 0.43 | 0.52 / 2.60 |
| mean late Sharpe, m4_perps, single / bag | 0.92 / 0.94 | 0.92 / 0.96 |
| mean late Sharpe, m4_hl_small, single / bag | 1.45 / 1.47 | 1.45 / 0.93 |

So ten fits do not average the draw of the days away either.

The registry's two rows are the first attempt's and stay (in sample 0.68 and 0.71). This run's bag makes 1.12 on both
books in sample; whether the day draws or another in sample definition explain the gap cannot be told, its code is gone.
0 rows added, the two trials are counted once.

<!-- generated below by lab.experiments.m4_bagged; edit above this line only -->

Generated 2026-12-23T17:23:44+00:00. Judged days 2024-01-01 to 2026-06-28 (910), one close late. Clean panel 796dcc6ca1d8 of the frozen 36774aa37afa, last day 2026-06-30. Verdict: **fail**.

Step 1: the frozen panel's refit gives the four stored series back (largest daily difference 5.0e-11).
Time rule: one fit 8.6 s, all with ten a bag 0.88 h, so **10 fits a bag** (18 folds). Missing training rows on panels 1 to 3: 535, 535, 535 of 534,590.

## The rule

| book | condition | single | bag | holds |
|---|---|---|---|---|
| m4_perps | median overlap of the 20 names, 18 or more and above the single fit | 16 | 17 | no |
| m4_perps | range of the late Sharpe, at most half | 0.66 | 0.34 | no |
| m4_perps | mean late Sharpe, no more than 0.1 below | 0.92 | 0.96 | yes |
| m4_perps | yearly return at 20 bps, worst panel, above 0 | 10.5% | 20.7% | yes |
| m4_hl_small | median overlap of the 20 names, 18 or more and above the single fit | 16 | 17 | no |
| m4_hl_small | range of the late Sharpe, at most half | 0.52 | 2.60 | no |
| m4_hl_small | mean late Sharpe, no more than 0.1 below | 1.45 | 0.93 | no |
| m4_hl_small | yearly return at 20 bps, worst panel, above 0 | 31.9% | -12.9% | no |

## Per panel (0 the clean one)

| book | score | late Sharpe 0 / 1 / 2 / 3 | a year, era | at 10 bps | at 20 bps | turnover a day |
|---|---|---|---|---|---|---|
| m4_perps | single | 1.21 / 0.54 / 0.75 / 1.18 | 37.7% / 13.1% / 19.8% / 36.2% | 36.8% / 12.8% / 19.3% / 35.8% | 34.1% / 10.5% / 17.1% / 33.2% | 0.055 / 0.054 / 0.052 / 0.052 |
| m4_perps | bag | 1.16 / 0.82 / 0.90 / 0.97 | 35.6% / 23.5% / 25.3% / 27.8% | 35.3% / 23.0% / 25.0% / 27.5% | 32.8% / 20.7% / 22.6% / 25.2% | 0.049 / 0.052 / 0.053 / 0.050 |
| m4_hl_small | single | 1.75 / 1.27 / 1.23 / 1.56 | 56.5% / 41.1% / 35.5% / 50.4% | 55.5% / 39.6% / 34.3% / 49.6% | 52.2% / 37.5% / 31.9% / 47.0% | 0.053 / 0.051 / 0.053 / 0.054 |
| m4_hl_small | bag | 1.54 / 1.65 / -0.95 / 1.48 | 48.0% / 55.7% / -14.1% / 47.0% | 47.2% / 55.2% / -12.6% / 47.1% | 44.3% / 51.9% / -12.9% / 45.4% | 0.049 / 0.051 / 0.008 / 0.048 |

## Name overlap between two panels (same coin, same side, ideal account)

| book | score | median | mean | 10th percentile | days with 18 or more | names held |
|---|---|---|---|---|---|---|
| m4_perps | single | 16 | 15.9 | 14 | 11% | 20 |
| m4_perps | bag | 17 | 17.2 | 16 | 40% | 20 |
| m4_hl_small | single | 16 | 15.6 | 14 | 6% | 20 |
| m4_hl_small | bag | 17 | 17.4 | 16 | 49% | 20 |

## On the clean panel, as the ladder reads it

R5: 8,055 trials, noise bar 3.56 a year; 0 rows added by this run. PBO with the bagged book beside the family's.

| book | score | late Sharpe | max drawdown | DSR, all | DSR, family | PBO |
|---|---|---|---|---|---|---|
| m4_perps | single | 1.21 | 25.0% | 0.000 | 0.000 | 0.21 |
| m4_perps | bag | 1.16 | 26.0% | 0.000 | 0.000 | 0.21 |
| m4_hl_small | single | 1.75 | 21.3% | 0.003 | 0.284 | 0.58 |
| m4_hl_small | bag | 1.54 | 21.7% | 0.001 | 0.181 | 0.58 |

In sample (2022 to 2023, all coins, late): m4_perps bag 1.12, m4_hl_small bag 1.12. Late Sharpe of the single fit in `results/m4_step2.json` (the lost clean panel): m4_perps 0.64, m4_hl_small 1.32.
