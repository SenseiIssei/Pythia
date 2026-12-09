# Volume shock: S&P 500 stocks after a week of unusually high volume (result)

Pre-registered in `results/volume_shock_prereg.md`. Code: `python -m lab.experiments.volume_shock`. M9's point-in-time S&P 500 set (2006-01-03 to 2026-12-08). D: the tenth of the members with the largest weekly dollar volume against their 45 sessions before, equal weight, bought at the next session's close and held four weeks in four overlapping quarters; A: every member with a volume at equal weight; 5 bps a side in both.

Verdict: **FAIL**.

## The rules (2013 on)

| rule | value | pass |
|---|---|---|
| D minus A a month after costs above 0 with t at least 2.0 | -0.180%, t -2.32 over 167 months | no |
| above 0 in 2013 to 2019 and from 2020 | -0.117% and -0.244% | no |
| D's Sharpe at least SPY's | 0.66 against 0.89 | no |

## The premium, a month (the judged span is the second column; the first misses the volume of many names that later left the index)

| | 2008-01 to 2012-12 | 2013-01 to 2026-11 | 2013-01 to 2019-12 | 2020-01 to 2026-11 |
|---|---|---|---|---|
| D minus A, both after 5 bps a side | +0.018% (t +0.10) | -0.180% (t -2.32) | -0.117% (t -1.57) | -0.244% (t -1.78) |
| D minus A, before costs | +0.114% (t +0.62) | -0.082% (t -1.05) | -0.018% (t -0.24) | -0.147% (t -1.07) |
| D minus A, both after 10 bps a side | -0.079% (t -0.42) | -0.278% (t -3.58) | -0.215% (t -2.89) | -0.342% (t -2.49) |
| D a session late minus A, after 5 bps | +0.052% (t +0.29) | -0.173% (t -2.32) | -0.074% (t -1.07) | -0.274% (t -2.07) |
| highest minus lowest tenth, before costs | -0.169% (t -0.40) | -0.143% (t -1.09) | -0.081% (t -0.60) | -0.206% (t -0.91) |
| names bought a week / names with a volume | 47 / 471 | 50 / 500 | 50 / 499 | 50 / 502 |
| median volume shock of the names bought | 1.64x | 1.65x | 1.68x | 1.62x |
| turnover a year, D / A (both sides) | 23.8x / 0.9x | 24.1x / 0.8x | 24.1x / 0.7x | 24.1x / 0.8x |
| cost a year, D | 1.19% | 1.20% | 1.20% | 1.20% |

## The books after costs

| span | book | CAGR | vol | Sharpe | max DD |
|---|---|---|---|---|---|
| 2008-01 to 2012-12 | D | +5.46% | 30.0% | 0.33 | 53.4% |
| 2008-01 to 2012-12 | A | +5.17% | 30.1% | 0.32 | 56.1% |
| 2008-01 to 2012-12 | SPY | +1.66% | 26.2% | 0.19 | 52.3% |
| 2013-01 to 2026-11 | D | +10.51% | 17.4% | 0.66 | 40.5% |
| 2013-01 to 2026-11 | A | +12.88% | 17.4% | 0.78 | 39.7% |
| 2013-01 to 2026-11 | SPY | +14.43% | 16.8% | 0.89 | 33.7% |
| 2013-01 to 2019-12 | D | +12.50% | 12.9% | 0.98 | 17.6% |
| 2013-01 to 2019-12 | A | +14.02% | 13.1% | 1.07 | 19.9% |
| 2013-01 to 2019-12 | SPY | +14.61% | 12.8% | 1.13 | 19.3% |
| 2020-01 to 2026-11 | D | +8.52% | 21.0% | 0.50 | 40.5% |
| 2020-01 to 2026-11 | A | +11.74% | 20.8% | 0.64 | 39.7% |
| 2020-01 to 2026-11 | SPY | +14.26% | 20.1% | 0.76 | 33.7% |

After tax, roughly (26.375 %): D +7.79% a year taxed every year, SPY +12.34% taxed once at the end (a UCITS fund's 30 % exemption would add to that).

## Years

| year | D | A | SPY |
|---|---|---|---|
| 2013 | +32.8% | +36.1% | +32.3% |
| 2014 | +11.0% | +14.3% | +13.5% |
| 2015 | +0.4% | -2.2% | +1.3% |
| 2016 | +10.0% | +15.2% | +12.0% |
| 2017 | +15.1% | +18.6% | +21.7% |
| 2018 | -5.6% | -7.5% | -4.6% |
| 2019 | +29.0% | +30.2% | +31.2% |
| 2020 | +3.3% | +12.6% | +18.4% |
| 2021 | +21.9% | +30.3% | +28.7% |
| 2022 | -10.0% | -11.3% | -18.2% |
| 2023 | +14.8% | +14.5% | +26.2% |
| 2024 | +11.5% | +12.9% | +24.9% |
| 2025 | +6.4% | +11.7% | +17.7% |
| 2026 | +13.9% | +14.4% | +8.3% |

Largest four-week moves held in D from 2013, one a name (a look for bad prints): NCLH from 2020-05-11 +129%; APA from 2020-04-06 +106%; SBNY from 2023-03-13 -100%; INTC from 2026-04-13 +99%; GMCR-201603 from 2015-11-23 +94%; AMD from 2013-04-15 +74%.

One trial (`hand:volume_shock:D`) registered before the numbers.
