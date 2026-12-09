# Long-term reversal: the S&P 500's five-year losers (result)

Pre-registered in `results/long_reversal_prereg.md`. Code: `python -m lab.experiments.long_reversal`. M9's point-in-time S&P 500 set (1997-01-02 to 2026-12-08). D: the tenth of the members with the lowest return from 1,260 to 252 sessions ago, equal weight, reset at each month's last close; A: every member with five years of prices at equal weight; 5 bps a side in both. Failed companies are in to their last price; one under 5 USD loses another 30 %.

Verdict: **FAIL**.

## The rules (2003 on)

| rule | value | pass |
|---|---|---|
| D minus A a month after costs above 0 with t at least 2.0 | -0.038%, t -0.19 over 287 months | no |
| above 0 in 2003 to 2014 and from 2015 | +0.094% and -0.172% | no |
| D's Sharpe at least SPY's | 0.47 against 0.67 | no |

## The reversal, a month (the judged span is the second column)

| | 2002-02 to 2002-12 | 2003-01 to 2026-11 | 2003-01 to 2014-12 | 2015-01 to 2026-11 | 2013-01 to 2026-11 |
|---|---|---|---|---|---|
| D minus A, both after 5 bps a side | +1.148% (t +1.14) | -0.038% (t -0.19) | +0.094% (t +0.35) | -0.172% (t -0.58) | -0.131% (t -0.51) |
| D minus A, before costs | +1.162% (t +1.16) | -0.025% (t -0.13) | +0.108% (t +0.40) | -0.159% (t -0.54) | -0.118% (t -0.46) |
| D minus A, both after 10 bps a side | +1.134% (t +1.13) | -0.051% (t -0.26) | +0.081% (t +0.30) | -0.184% (t -0.63) | -0.145% (t -0.56) |
| D a session late minus A, after 5 bps | +1.597% (t +1.38) | -0.001% (t -0.00) | +0.147% (t +0.40) | -0.149% (t -0.46) | -0.130% (t -0.45) |
| D minus A, no loss after the last price | +1.148% (t +1.14) | -0.030% (t -0.15) | +0.110% (t +0.41) | -0.172% (t -0.58) | -0.131% (t -0.51) |
| D minus A, total loss after a last price under 5 USD | +1.148% (t +1.14) | -0.057% (t -0.28) | +0.057% (t +0.21) | -0.172% (t -0.58) | -0.131% (t -0.51) |
| D without MRNA (the name that helped most) minus A, after 5 bps | +1.148% (t +1.14) | -0.060% (t -0.30) | +0.094% (t +0.35) | -0.214% (t -0.74) | -0.168% (t -0.65) |
| lowest minus highest tenth, before costs | +3.429% (t +1.59) | -0.085% (t -0.29) | +0.039% (t +0.11) | -0.209% (t -0.46) | -0.171% (t -0.43) |
| D minus SPY, after 5 bps | +1.775% (t +1.22) | +0.013% (t +0.05) | +0.349% (t +1.00) | -0.326% (t -0.84) | -0.240% (t -0.71) |
| names in D / names with five years | 46 / 469 | 48 / 484 | 47 / 479 | 49 / 489 | 48 / 488 |
| held names that ended under 5 USD | 0 | 5 | 5 | 0 | 0 |
| turnover a year, D / A (both sides) | 5.3x / 2.1x | 3.8x / 0.7x | 3.9x / 0.7x | 3.7x / 0.7x | 3.9x / 0.7x |
| cost a year, D | 0.27% | 0.19% | 0.20% | 0.19% | 0.19% |

## The books after costs

| span | book | CAGR | vol | Sharpe | max DD |
|---|---|---|---|---|---|
| 2002-02 to 2002-12 | D | -6.77% | 30.2% | -0.08 | 41.4% |
| 2002-02 to 2002-12 | A | -16.97% | 27.3% | -0.54 | 35.7% |
| 2002-02 to 2002-12 | SPY | -22.47% | 27.1% | -0.80 | 33.0% |
| 2003-01 to 2026-11 | D | +9.13% | 26.1% | 0.47 | 70.0% |
| 2003-01 to 2026-11 | A | +11.57% | 20.1% | 0.65 | 60.5% |
| 2003-01 to 2026-11 | SPY | +11.27% | 18.6% | 0.67 | 55.2% |
| 2003-01 to 2014-12 | D | +11.65% | 27.8% | 0.54 | 70.0% |
| 2003-01 to 2014-12 | A | +12.32% | 21.8% | 0.64 | 60.5% |
| 2003-01 to 2014-12 | SPY | +9.45% | 19.4% | 0.56 | 55.2% |
| 2015-01 to 2026-11 | D | +6.64% | 24.3% | 0.39 | 58.5% |
| 2015-01 to 2026-11 | A | +10.82% | 18.1% | 0.66 | 39.7% |
| 2015-01 to 2026-11 | SPY | +13.13% | 17.6% | 0.79 | 33.7% |
| 2013-01 to 2026-11 | D | +9.22% | 23.1% | 0.50 | 58.5% |
| 2013-01 to 2026-11 | A | +12.74% | 17.3% | 0.78 | 39.7% |
| 2013-01 to 2026-11 | SPY | +14.43% | 16.8% | 0.89 | 33.7% |

After tax, roughly (26.375 %): D +6.84% a year taxed every year, SPY +9.96% taxed once at the end (a UCITS fund's 30 % exemption would add to that).

## Years

| year | D | A | SPY |
|---|---|---|---|
| 2003 | +49.3% | +40.4% | +28.2% |
| 2004 | +16.8% | +17.1% | +10.7% |
| 2005 | -2.4% | +7.6% | +4.8% |
| 2006 | +16.4% | +15.7% | +15.8% |
| 2007 | -8.8% | +0.6% | +5.1% |
| 2008 | -45.7% | -39.8% | -36.8% |
| 2009 | +80.2% | +45.4% | +26.4% |
| 2010 | +19.9% | +22.2% | +15.1% |
| 2011 | -18.1% | +0.2% | +1.9% |
| 2012 | +36.1% | +17.2% | +16.0% |
| 2013 | +51.3% | +36.0% | +32.3% |
| 2014 | +4.7% | +14.5% | +13.5% |
| 2015 | -19.3% | -2.3% | +1.3% |
| 2016 | +27.6% | +15.3% | +12.0% |
| 2017 | +5.0% | +18.7% | +21.7% |
| 2018 | -14.6% | -7.6% | -4.6% |
| 2019 | +14.5% | +30.0% | +31.2% |
| 2020 | -8.7% | +11.8% | +18.4% |
| 2021 | +32.8% | +30.1% | +28.7% |
| 2022 | +2.0% | -11.5% | -18.2% |
| 2023 | +16.1% | +14.8% | +26.2% |
| 2024 | +12.1% | +12.2% | +24.9% |
| 2025 | +0.9% | +11.0% | +17.7% |
| 2026 | +25.2% | +14.7% | +8.3% |

What single names added to D over A from 2003 (sum of months, before costs): most MRNA +6.2%; INTC +4.4%; AIG +4.2%; HAL +3.1%; F +3.0%; least MTLQQ-201103 -4.7%; DALRQ-200704 -4.2%; LUMN -3.6%; UIS -3.4%; RIG -3.3%.

Held when their series ended under 5 USD, from 2003: CPNLQ-200802, LU-200611, SOV-200901, NCC-200812, MTLQQ-201103.

Largest monthly moves held in D from 2003 (a look for bad prints): AIG 2009-08 +245%; APA 2020-04 +214%; MRNA 2026-08 +156%; F 2009-04 +127%; INTC 2026-04 +114%; EHC 2003-03 -97%.

One trial (`hand:long_reversal:D`) registered before the numbers.
