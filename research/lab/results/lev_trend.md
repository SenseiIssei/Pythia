# Leverage above the 200-day average: the S&P 500 twice, or cash (result)

Pre-registered in `results/lev_trend_prereg.md`. Code: `python -m lab.experiments.lev_trend`. SPY 1993-01-29 to 2026-11-30. D: a 2x daily reset fund made from SPY while ^GSPC is above its 200-day average, cash below, filled a session after the signal, 10 bps a switch. Sharpe and alpha are over the federal funds rate.

Verdict: **FAIL**.

## The rules

| rule | value | pass |
|---|---|---|
| alpha over SPY a month above 0 with t at least 2.0 | +0.28%, t +1.21 over 395 months | no |
| CAGR above SPY's, 1994 to 2015 and from 2016 | 11.1% against 8.9%; 16.1% against 14.3% | yes |
| Sharpe at least SPY's, judged span and from 2016 | 0.51 against 0.49; 0.65 against 0.71 | no |
| maximum drawdown at most SPY's | 45.3% against 55.2% | yes |

## The books

| book | CAGR | vol | Sharpe | max DD | worst day | worst month | alpha a month |
|---|---|---|---|---|---|---|---|
| D, 1994-01 to 2026-11 | +12.72% | 23.8% | 0.51 | 45.3% | -14.5% | -16.4% | +0.28% (t +1.21) |
| SPY, 1994-01 to 2026-11 | +10.67% | 18.8% | 0.49 | 55.2% | -10.9% | -16.5% |  |
| D, 1994-01 to 2015-12 | +11.06% | 24.0% | 0.44 | 45.3% | -14.5% | -16.4% | +0.31% (t +1.08) |
| SPY, 1994-01 to 2015-12 | +8.93% | 19.2% | 0.39 | 55.2% | -9.8% | -16.5% |  |
| D, 2016-01 to 2026-11 | +16.13% | 23.6% | 0.65 | 41.2% | -11.5% | -15.8% | +0.17% (t +0.43) |
| SPY, 2016-01 to 2026-11 | +14.28% | 17.8% | 0.71 | 33.7% | -10.9% | -12.5% |  |

D switched 6.9 times a year and was in the fund 75% of the time (5.8 and 82% from 2016); beta to SPY 0.95.

## Reruns, 1994-01 to 2026-11 (not judged)

| book | CAGR | vol | Sharpe | max DD | worst day | worst month | alpha a month |
|---|---|---|---|---|---|---|---|
| 20 bps a switch | +11.94% | 23.8% | 0.48 | 46.9% | -14.5% | -16.5% | +0.22% (t +0.95) |
| filled at the signal's close | +11.53% | 23.8% | 0.47 | 49.9% | -14.5% | -18.7% | +0.17% (t +0.72) |
| cash at 0 % | +12.07% | 23.8% | 0.49 | 49.2% | -14.5% | -16.4% | +0.23% (t +0.99) |
| 2x fund always held | +13.84% | 37.5% | 0.46 | 88.4% | -21.9% | -35.0% | -0.20% (t -10.76) |
| SPY above the average, cash below | +8.43% | 11.9% | 0.51 | 23.1% | -7.2% | -8.3% | +0.16% (t +1.36) |
| 2x fund always held, from 2016 | +22.16% | 35.6% | 0.68 | 58.9% | -21.9% | -28.8% | -0.19% (t -5.19) |
| SPY above the average, cash below, from 2016 | +9.98% | 11.8% | 0.67 | 22.6% | -5.8% | -7.9% | +0.11% (t +0.53) |

## The real fund, 2007-01 to 2026-11

| book | CAGR | vol | Sharpe | max DD | worst day | worst month | alpha a month |
|---|---|---|---|---|---|---|---|
| D with SSO | +11.99% | 23.2% | 0.53 | 42.7% | -11.6% | -16.4% | +0.26% (t +0.86) |
| D with the made fund | +12.22% | 23.2% | 0.54 | 41.8% | -11.5% | -16.4% | +0.28% (t +0.91) |
| SPY | +10.61% | 19.6% | 0.53 | 55.2% | -10.9% | -16.5% |  |

Held all the time SSO made +14.07% a year and the made fund +14.45% (daily correlation 0.9958).

## Before SPY, 1971-01 to 1993-12 (^GSPC without dividends)

| book | CAGR | vol | Sharpe | max DD | worst day | worst month | alpha a month |
|---|---|---|---|---|---|---|---|
| D | +8.56% | 21.0% | 0.11 | 37.5% | -12.3% | -23.5% | +0.20% (t +0.83) |
| ^GSPC | +7.28% | 15.0% | 0.01 | 48.2% | -20.5% | -21.8% |  |

After tax, roughly (26.375 %): D +9.73% a year taxed at every switch, SPY +9.69% taxed once at the end (no partial exemption for either).

## Years

| year | D | SPY | in the fund |
|---|---|---|---|
| 1994 | -17.0% | +0.4% | 52% |
| 1995 | +76.4% | +38.0% | 100% |
| 1996 | +28.2% | +22.5% | 98% |
| 1997 | +60.0% | +33.5% | 100% |
| 1998 | +35.1% | +28.7% | 84% |
| 1999 | +9.3% | +20.4% | 92% |
| 2000 | -35.3% | -9.7% | 68% |
| 2001 | +4.0% | -11.8% | 0% |
| 2002 | -3.4% | -21.6% | 7% |
| 2003 | +55.4% | +28.2% | 71% |
| 2004 | +4.4% | +10.7% | 80% |
| 2005 | +1.1% | +4.8% | 90% |
| 2006 | +9.6% | +15.8% | 88% |
| 2007 | -18.0% | +5.1% | 84% |
| 2008 | +1.9% | -36.8% | 0% |
| 2009 | +28.8% | +26.4% | 57% |
| 2010 | +5.5% | +15.1% | 74% |
| 2011 | -9.0% | +1.9% | 61% |
| 2012 | +20.2% | +16.0% | 96% |
| 2013 | +70.8% | +32.3% | 100% |
| 2014 | +19.1% | +13.5% | 98% |
| 2015 | -23.1% | +1.2% | 75% |
| 2016 | +14.9% | +12.0% | 80% |
| 2017 | +44.4% | +21.7% | 100% |
| 2018 | -3.6% | -4.6% | 82% |
| 2019 | +23.8% | +31.2% | 87% |
| 2020 | +26.5% | +18.3% | 75% |
| 2021 | +61.0% | +28.7% | 100% |
| 2022 | -30.8% | -18.2% | 16% |
| 2023 | +11.1% | +26.2% | 90% |
| 2024 | +44.0% | +24.9% | 100% |
| 2025 | +13.8% | +17.7% | 83% |
| 2026 | +0.3% | +8.3% | 91% |

One trial (`hand:lev_trend:D`) registered before the numbers.
