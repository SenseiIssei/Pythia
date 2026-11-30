# The perps long/short paper records split into market exposure and residual

Pre-registered in `results/perps_forward_beta_prereg.md` (committed first). Code: `lab.experiments.perps_forward_beta`,
tests `tests/test_perps_forward_beta.py`. Run 2026-11-30 on the journals' rows to 2026-11-30, the daily panel to
2026-11-29 and M4L's frozen panel. The tables below the marker are generated.

## What it says

Over the weeks BTC fell 28.5 % (2026-10-21 to 11-29; 30.7 % from 10-07), the five records split like this (fit c:
BTC, the book's universe less BTC and its low-vol minus high-vol book; bands 5 % to 95 %):

- **m4_perps +19.6 %: leans short, the rest is not exposure.** Beta to BTC -0.16 (-0.29 to -0.07), to its universe
  -0.12. At zero beta the record would have been +13.5 % (BTC alone) or +11.9 % (fit c): about 7.7 points of the
  19.6 are the market. The residual +8.5 % (+4.5 to +20.0) is above 0: **not explained by exposure**.
- **perps_neutral +12.2 %: not explained by exposure.** No lean to BTC (-0.05, -0.12 to +0.03), slightly short its
  universe (-0.05, -0.08 to -0.02); zero beta +9.7 %, residual +8.0 % (+4.0 to +14.6).
- **funding_carry +10.4 %: not explained by exposure.** No lean (-0.02); short the low-vol book (-0.36, -0.59 to
  -0.11); its exposures together cost it about 1 point (zero beta +11.4 %), residual +11.7 % (+4.9 to +20.0).
- **m4_hl_small +7.4 %: explained by exposure.** No BTC lean, but its low-vol beta is +0.85 (+0.62 to +1.22, R
  squared 0.64): long calm coins, short wild ones. At zero beta it would be at -1.3 %: the exposures made 8.7
  points, most of it the low-vol book; residual -4.8 % (-12.0 to +5.9).
- **picks_ls_v2 +17.1 %: leans short, explained by exposure.** Beta to BTC -0.15 (-0.26 to -0.08), to its universe
  -0.15 (-0.23 to -0.10); zero beta +5.4 %, residual +5.6 % (-4.1 to +16.0), 11.7 of the 17.1 points exposure.

**The backtests lean the other way.** On M4L's frozen panel (2024-01 to 2026-06) the M4 books' BTC beta is about 0
in fit c, but their low-vol beta is +0.72 (m4_perps) and +0.64 (m4_hl_small), and once it is taken out the
residual is below 0 for m4_perps (-25.8 % a year, "worse than its exposure") and for m4_hl_small at the point
(-19.0 % a year, band just across 0): in the backtest M4 earned what the low-vol book of its universe earned. perps_neutral's tested series has a low-vol beta of
+0.39, its residual about 0 (-2.2 % a year). funding_carry rebuilt on the frozen panel explains almost nothing by the
factors (R squared 0.02, BTC beta -0.06) and its residual band is across 0. Forward, m4_perps' low-vol beta fell to +0.19, perps_neutral's to -0.02 and
funding_carry's to -0.36 ("differs" in the table): the forward residuals of those three are not what their
backtests had, so they are not a confirmation of the backtests either. picks_ls_v2 has no daily backtest series on
disk and is left out of the comparison.

What tempers all of it: 28 to 54 rows, R squared 0.11 to 0.64; a residual band above 0 over five weeks is no edge
shown (T8: years at the validated Sharpes) and is not deflated; the bands are a 5 % one-sided reading, 9 trials more
in the pool.

## Deviations and checks

- The daily panel has no perp row for any coin on 2026-10-28 and 10-31 (perp, perp_adv28 and so the eligible scores
  null): those closes take the day before's liquidity and 28-day volatility (`fill_day`, up to 3 days). Without it
  the universe and low-vol regressors of 10-29 and 11-01 are missing and no fit can be made.
- Kraken Futures' listing from each perp's opening date (as M4S2 and DT1 read it), not T12b's first funding record,
  which starts 2025-10-15 for the older perps and would leave the backtests without a Kraken universe.
- The forward alignment (row d against the UTC days from the previous row's date to d-1) was checked on btc_gated,
  a book that holds BTC or nothing: correlation 0.83 and slope 0.93 on that alignment, -0.01 a day earlier and
  -0.26 a day later. A code check, not a trial, and not one of the five books.

## Proposal for the owner (not applied)

The weekly capital line counts the record as it is. For the two books whose record is explained by exposure the
line would count market exposure as earning:

- **picks_ls_v2** (now 32,136 EUR for 180 EUR a month): its residual band starts at -4.1 %, so a capital line from
  the residual would say "keins".
- **m4_hl_small** (under 30 days on the page today): its residual band starts at -12.0 %, "keins" as well when it
  reaches 30 days.

Proposal: W2's capital line computed on each perps book's zero-beta rows (the record less its fitted exposure, fit c)
instead of the record, so a book that leans short or long low vol in a fall is not paid for it. For m4_perps it
would lower the monthly lower end (the residual's lower end is +4.5 % in 40 days, about +3.4 % a month, against the
page's +6.0 %), roughly 5,300 EUR instead of 2,983 EUR. The rule, the weekly page and every book are unchanged here;
this needs the owner's word and its own pre-registration.

<!-- generated below by lab.experiments.perps_forward_beta; edit above this line only -->

Generated 2026-11-30T07:08:09+00:00. Forward rows to 2026-11-30 (the panel's last day 2026-11-29); bands 5 % to 95 %, circular block bootstrap of the rows (5 forward, 20 backtest), 2,000 draws, seed 20261130.

## Forward: record, betas, residual

| book | window | days | record | BTC | beta_btc (a) | beta_u (b) | residual (c) | zero beta (a) | zero beta (c) | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| m4_perps | 2026-10-21 to 2026-11-30 | 40 | +19.57 % | -28.5 % | -0.16 (-0.29 to -0.07) | -0.12 (-0.19 to -0.06) | +8.54 % (+4.51 % to +19.95 %) | +13.50 % | +11.86 % | not explained by exposure; leans short |
| m4_hl_small | 2026-10-30 to 2026-11-30 | 31 | +7.40 % | -23.8 % | +0.10 (-0.16 to +0.31) | +0.02 (-0.20 to +0.16) | -4.79 % (-11.98 % to +5.87 %) | +10.35 % | -1.34 % | explained by exposure; no lean shown |
| perps_neutral | 2026-10-21 to 2026-11-30 | 40 | +12.18 % | -28.5 % | -0.05 (-0.12 to +0.03) | -0.05 (-0.08 to -0.02) | +8.02 % (+3.99 % to +14.64 %) | +10.56 % | +9.65 % | not explained by exposure; no lean shown |
| funding_carry | 2026-10-21 to 2026-11-30 | 40 | +10.39 % | -28.5 % | -0.02 (-0.09 to +0.06) | +0.01 (-0.06 to +0.10) | +11.70 % (+4.88 % to +20.01 %) | +9.77 % | +11.41 % | not explained by exposure; no lean shown |
| picks_ls_v2 | 2026-10-07 to 2026-11-30 | 54 | +17.11 % | -30.7 % | -0.15 (-0.26 to -0.08) | -0.15 (-0.23 to -0.10) | +5.56 % (-4.05 % to +16.00 %) | +10.90 % | +5.37 % | explained by exposure; leans short |

(a) y on BTC, (b) y on the universe U, (c) y on BTC, U - BTC and LV; the residual is (c)'s intercept per day times the days. Zero beta: the record with the fitted exposure taken out of every row.

## Fit (c) in full

| book | series | window | rows | record | btc | u_less_btc | lv | r2 | residual | residual_a_year |
|---|---|---|---|---|---|---|---|---|---|---|
| m4_perps | forward | 2026-10-21 to 2026-11-30 | 35 | +19.57 % | -0.11 (-0.27 to +0.00) | -0.03 (-0.15 to +0.08) | +0.19 (-0.30 to +0.55) | 0.17 | +8.54 % (+4.51 % to +19.95 %) | +78.0 % |
| m4_perps | backtest (M4L frozen panel) | 2024-01-02 to 2026-06-29 | 910 | +55.09 % | +0.02 (-0.02 to +0.06) | -0.02 (-0.09 to +0.05) | +0.72 (+0.58 to +0.87) | 0.50 | -64.39 % (-114.24 % to -10.71 %) | -25.8 % |
| m4_hl_small | forward | 2026-10-30 to 2026-11-30 | 28 | +7.40 % | -0.06 (-0.28 to +0.08) | +0.21 (+0.06 to +0.35) | +0.85 (+0.62 to +1.22) | 0.64 | -4.79 % (-11.98 % to +5.87 %) | -56.4 % |
| m4_hl_small | backtest (M4L frozen panel) | 2024-01-02 to 2026-06-29 | 910 | +120.90 % | +0.04 (+0.00 to +0.08) | -0.04 (-0.09 to +0.01) | +0.64 (+0.51 to +0.78) | 0.47 | -47.42 % (-104.35 % to +5.61 %) | -19.0 % |
| perps_neutral | forward | 2026-10-21 to 2026-11-30 | 36 | +12.18 % | -0.03 (-0.14 to +0.05) | -0.10 (-0.19 to +0.03) | -0.02 (-0.29 to +0.22) | 0.11 | +8.02 % (+3.99 % to +14.64 %) | +73.1 % |
| perps_neutral | backtest (M4S2 tested (one close late)) | 2024-01-02 to 2026-06-29 | 910 | +68.14 % | +0.03 (-0.01 to +0.06) | +0.01 (-0.03 to +0.05) | +0.39 (+0.29 to +0.47) | 0.39 | -5.37 % (-39.99 % to +29.27 %) | -2.2 % |
| funding_carry | forward | 2026-10-21 to 2026-11-30 | 35 | +10.39 % | -0.06 (-0.18 to +0.02) | -0.10 (-0.27 to +0.11) | -0.36 (-0.59 to -0.11) | 0.31 | +11.70 % (+4.88 % to +20.01 %) | +106.8 % |
| funding_carry | backtest (rebuilt on M4L's panel) | 2024-01-02 to 2026-06-29 | 910 | +32.33 % | -0.06 (-0.10 to -0.01) | -0.03 (-0.10 to +0.03) | -0.02 (-0.16 to +0.10) | 0.02 | +32.12 % (-35.48 % to +92.83 %) | +12.9 % |
| picks_ls_v2 | forward | 2026-10-07 to 2026-11-30 | 54 | +17.11 % | -0.10 (-0.20 to -0.01) | -0.20 (-0.38 to -0.06) | +0.01 (-0.21 to +0.20) | 0.24 | +5.56 % (-4.05 % to +16.00 %) | +37.6 % |

## Backtest against forward

| book | backtest | beta_btc (a) | beta_u (b) | btc (c) | lv (c) | backtest verdict |
|---|---|---|---|---|---|---|
| m4_perps | M4L frozen panel | -0.16 vs -0.16: matches | -0.16 vs -0.12: matches | +0.02 vs -0.11: differs | +0.72 vs +0.19: differs | worse than its exposure |
| m4_hl_small | M4L frozen panel | -0.12 vs +0.10: matches | -0.15 vs +0.02: matches | +0.04 vs -0.06: matches | +0.64 vs +0.85: matches | explained by exposure |
| perps_neutral | M4S2 tested (one close late) | -0.06 vs -0.05: matches | -0.07 vs -0.05: matches | +0.03 vs -0.03: matches | +0.39 vs -0.02: differs | explained by exposure |
| funding_carry | rebuilt on M4L's panel | -0.06 vs -0.02: matches | -0.04 vs +0.01: matches | -0.06 vs -0.06: matches | -0.02 vs -0.36: differs | too short to tell |
| picks_ls_v2 | none on disk, left out |  |  |  |  |  |

Backtest point against the forward point; "matches" when the backtest's point is inside the forward band.

Regressors left out: none.
