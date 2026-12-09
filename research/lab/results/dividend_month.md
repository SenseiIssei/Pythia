# Dividend month premium: S&P 500 stocks in the months their dividend is due (result)

Pre-registered in `results/dividend_month_prereg.md`. Code: `python -m lab.experiments.dividend_month`. M9's point-in-time S&P 500 set (1997-01-02 to 2026-12-08). D: the members whose own last twelve months predict an ex-dividend day in the month to come, equal weight, reset at each month's last close; A: every payer at equal weight; 5 bps a side in both.

Verdict: **FAIL**.

## The rules (2013 on)

| rule | value | pass |
|---|---|---|
| D minus A a month after costs above 0 with t at least 2.0 | -0.052%, t -1.59 over 167 months | no |
| above 0 in 2013 to 2019 and from 2020 | -0.058% and -0.046% | no |
| D's Sharpe at least SPY's | 0.76 against 0.89 | no |

## The premium, a month (the judged span is the second column)

| | 1998-02 to 2012-12 | 2013-01 to 2026-11 | 2013-01 to 2019-12 | 2020-01 to 2026-11 |
|---|---|---|---|---|
| D minus A, both after 5 bps a side | -0.076% (t -1.54) | -0.052% (t -1.59) | -0.058% (t -1.45) | -0.046% (t -0.88) |
| D minus A, before costs | +0.008% (t +0.16) | +0.032% (t +0.98) | +0.026% (t +0.65) | +0.038% (t +0.73) |
| D minus A, both after 10 bps a side | -0.160% (t -3.24) | -0.136% (t -4.15) | -0.142% (t -3.53) | -0.129% (t -2.49) |
| D a day late minus A, after 5 bps | -0.020% (t -0.11) | -0.063% (t -0.56) | -0.073% (t -0.55) | -0.052% (t -0.29) |
| predicted minus not predicted payers, before costs | +0.016% (t +0.21) | +0.071% (t +1.36) | +0.062% (t +0.99) | +0.081% (t +0.95) |
| predictions with an ex-day in the month | 81% | 79% | 80% | 79% |
| names in D / payers | 146 / 385 | 163 / 410 | 165 / 418 | 160 / 402 |
| turnover a year, D / A (both sides) | 20.9x / 0.9x | 20.5x / 0.7x | 20.5x / 0.6x | 20.5x / 0.7x |
| cost a year, D | 1.05% | 1.03% | 1.03% | 1.03% |

## The books after costs

| span | book | CAGR | vol | Sharpe | max DD |
|---|---|---|---|---|---|
| 1998-02 to 2012-12 | D | +7.19% | 21.8% | 0.43 | 59.8% |
| 1998-02 to 2012-12 | A | +8.09% | 21.9% | 0.47 | 61.7% |
| 1998-02 to 2012-12 | SPY | +4.33% | 21.4% | 0.30 | 55.2% |
| 2013-01 to 2026-11 | D | +12.29% | 17.1% | 0.76 | 41.1% |
| 2013-01 to 2026-11 | A | +12.98% | 17.1% | 0.80 | 40.8% |
| 2013-01 to 2026-11 | SPY | +14.43% | 16.8% | 0.89 | 33.7% |
| 2013-01 to 2019-12 | D | +13.00% | 12.7% | 1.02 | 18.2% |
| 2013-01 to 2019-12 | A | +13.73% | 12.8% | 1.07 | 19.5% |
| 2013-01 to 2019-12 | SPY | +14.61% | 12.8% | 1.13 | 19.3% |
| 2020-01 to 2026-11 | D | +11.57% | 20.6% | 0.64 | 41.1% |
| 2020-01 to 2026-11 | A | +12.22% | 20.5% | 0.66 | 40.8% |
| 2020-01 to 2026-11 | SPY | +14.26% | 20.1% | 0.76 | 33.7% |

After tax, roughly (26.375 %): D +9.11% a year taxed every year, SPY +12.34% taxed once at the end (a UCITS fund's 30 % exemption would add to that).

## Years

| year | D | A | SPY |
|---|---|---|---|
| 2013 | +35.3% | +35.2% | +32.3% |
| 2014 | +11.8% | +13.8% | +13.5% |
| 2015 | -2.0% | -3.0% | +1.3% |
| 2016 | +16.0% | +17.3% | +12.0% |
| 2017 | +18.2% | +19.0% | +21.7% |
| 2018 | -7.2% | -8.7% | -4.6% |
| 2019 | +24.7% | +29.3% | +31.2% |
| 2020 | +10.6% | +8.6% | +18.4% |
| 2021 | +34.1% | +32.6% | +28.7% |
| 2022 | -7.1% | -7.4% | -18.2% |
| 2023 | +10.3% | +11.6% | +26.2% |
| 2024 | +13.2% | +13.0% | +24.9% |
| 2025 | +10.3% | +13.1% | +17.7% |
| 2026 | +12.2% | +16.3% | +8.3% |

Largest monthly moves held in D from 2013 (a look for bad prints): APA 2020-04 +214%; FRC 2023-04 -75%; GMCR-201603 2015-12 +72%; CHK 2016-04 +67%; OXY 2020-03 -62%; KSS 2020-03 -61%.

One trial (`hand:dividend_month:D`) registered before the numbers.
