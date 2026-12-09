# Split drift: S&P 500 stocks in the year after a stock split (result)

Pre-registered in `results/split_drift_prereg.md`. Code: `python -m lab.experiments.split_drift`. M9's point-in-time S&P 500 set (1996-06-03 to 2026-12-08). D: each member whose split took effect in the last 252 sessions at 10 % of the book (1/n above ten names), the rest in A, reset at each month's last close; A: every member at equal weight; 5 bps a side in both.

Verdict: **FAIL**.

## The rules (2003 on)

| rule | value | pass |
|---|---|---|
| D minus A a month after costs above 0 with t at least 2.0 | +0.019%, t +0.12 over 287 months | no |
| above 0 in 2003 to 2014 and from 2015 | +0.139% and -0.101% | no |
| D's Sharpe at least SPY's | 0.60 against 0.67 | no |

## The drift, a month (the judged span is the second column)

| | 1998-01 to 2002-12 | 2003-01 to 2026-11 | 2003-01 to 2014-12 | 2015-01 to 2026-11 | 2013-01 to 2026-11 |
|---|---|---|---|---|---|
| D minus A, both after 5 bps a side | -0.626% (t -1.08) | +0.019% (t +0.12) | +0.139% (t +0.71) | -0.101% (t -0.42) | -0.070% (t -0.32) |
| D minus A, before costs | -0.618% (t -1.07) | +0.028% (t +0.18) | +0.148% (t +0.76) | -0.093% (t -0.38) | -0.061% (t -0.28) |
| D minus A, both after 10 bps a side | -0.634% (t -1.10) | +0.010% (t +0.06) | +0.129% (t +0.66) | -0.110% (t -0.45) | -0.079% (t -0.37) |
| D a session late minus A, after 5 bps | -0.549% (t -0.77) | +0.060% (t +0.33) | +0.164% (t +0.69) | -0.044% (t -0.16) | -0.039% (t -0.16) |
| D without GILD (the name that helped most) minus A, after 5 bps | -0.626% (t -1.08) | -0.002% (t -0.01) | +0.098% (t +0.50) | -0.101% (t -0.42) | -0.095% (t -0.44) |
| split names minus their momentum twins, before costs | -0.975% (t -1.79) | +0.035% (t +0.17) | +0.284% (t +1.13) | -0.217% (t -0.67) | -0.165% (t -0.58) |
| split names a month, mean (least to most) | 68.3 (20 to 110) | 12.5 (1 to 40) | 17.5 (1 to 40) | 7.3 (1 to 17) | 8.1 (1 to 17) |
| different split names | 325 | 245 | 193 | 80 | 99 |
| share of D in split names | 100% | 77% | 85% | 69% | 73% |
| turnover a year, D / A (both sides) | 3.1x / 1.2x | 2.9x / 0.7x | 3.0x / 0.7x | 2.8x / 0.7x | 2.8x / 0.7x |
| cost a year, D | 0.16% | 0.15% | 0.15% | 0.14% | 0.14% |

## The books after costs

| span | book | CAGR | vol | Sharpe | max DD |
|---|---|---|---|---|---|
| 1998-01 to 2002-12 | D | -5.48% | 29.0% | -0.05 | 60.9% |
| 1998-01 to 2002-12 | A | +3.06% | 20.5% | 0.25 | 38.3% |
| 1998-01 to 2002-12 | SPY | -0.66% | 22.7% | 0.08 | 47.5% |
| 2003-01 to 2026-11 | D | +11.70% | 22.6% | 0.60 | 62.7% |
| 2003-01 to 2026-11 | A | +11.67% | 20.1% | 0.65 | 60.7% |
| 2003-01 to 2026-11 | SPY | +11.27% | 18.6% | 0.67 | 55.2% |
| 2003-01 to 2014-12 | D | +14.28% | 24.2% | 0.67 | 62.7% |
| 2003-01 to 2014-12 | A | +12.55% | 21.9% | 0.65 | 60.7% |
| 2003-01 to 2014-12 | SPY | +9.45% | 19.4% | 0.56 | 55.2% |
| 2015-01 to 2026-11 | D | +9.15% | 21.0% | 0.52 | 39.5% |
| 2015-01 to 2026-11 | A | +10.79% | 18.1% | 0.66 | 39.7% |
| 2015-01 to 2026-11 | SPY | +13.13% | 17.6% | 0.79 | 33.7% |
| 2013-01 to 2026-11 | D | +11.49% | 20.2% | 0.64 | 39.5% |
| 2013-01 to 2026-11 | A | +12.71% | 17.4% | 0.78 | 39.7% |
| 2013-01 to 2026-11 | SPY | +14.43% | 16.8% | 0.89 | 33.7% |

After tax, roughly (26.375 %): D +8.69% a year taxed every year, SPY +9.96% taxed once at the end (a UCITS fund's 30 % exemption would add to that).

## Years

| year | D | A | SPY |
|---|---|---|---|
| 2003 | +39.2% | +41.5% | +28.2% |
| 2004 | +25.8% | +17.5% | +10.7% |
| 2005 | +18.8% | +7.9% | +4.8% |
| 2006 | +3.5% | +15.9% | +15.8% |
| 2007 | +20.2% | +0.7% | +5.1% |
| 2008 | -51.7% | -40.2% | -36.8% |
| 2009 | +57.9% | +47.2% | +26.4% |
| 2010 | +19.8% | +22.3% | +15.1% |
| 2011 | +10.8% | +0.1% | +1.9% |
| 2012 | +18.2% | +17.5% | +16.0% |
| 2013 | +44.0% | +36.2% | +32.3% |
| 2014 | +10.9% | +14.3% | +13.5% |
| 2015 | +4.5% | -2.2% | +1.3% |
| 2016 | -13.2% | +15.1% | +12.0% |
| 2017 | +15.0% | +18.6% | +21.7% |
| 2018 | -1.4% | -7.7% | -4.6% |
| 2019 | +27.6% | +30.1% | +31.2% |
| 2020 | +12.4% | +11.8% | +18.4% |
| 2021 | +32.6% | +29.9% | +28.7% |
| 2022 | -25.9% | -11.6% | -18.2% |
| 2023 | +42.0% | +14.4% | +26.2% |
| 2024 | +17.8% | +12.6% | +24.9% |
| 2025 | +20.2% | +11.3% | +17.7% |
| 2026 | -2.7% | +14.5% | +8.3% |

What single names added to D over A from 2003 (sum of months, before costs): most GILD +7.3%; PCAR +6.9%; LRCX +6.6%; FAST +5.3%; AVGO +5.1%; least NFLX -8.3%; CF -7.4%; ROL -6.9%; KLAC -6.3%; UAA -5.1%.

Largest monthly moves of a split name from 2003 (a look for bad prints): TPL 2026-02 +51%; DXCM 2022-10 +50%; SMCI 2025-02 +45%; AVGO 2024-12 +43%; JCI-201609 2008-10 -42%; NOW 2026-05 +41%.

One trial (`hand:split_drift:D`) registered before the numbers.
