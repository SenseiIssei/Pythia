# Lightly shorted stocks: S&P 500 members few bet against (result)

Pre-registered in `results/light_shorts_prereg.md`. Code: `python -m lab.experiments.light_shorts`. FINRA's daily short sale volume (FNSQ and FNYX) on M9's point-in-time S&P 500 set (2009-08-03 to 2026-12-08). D: the tenth of the members with the lowest share of volume sold short over five sessions, equal weight, reset at each month's last close; A: every member found at equal weight; 5 bps a side in both.

Verdict: **PASS**.

## The rules

| rule | value | pass |
|---|---|---|
| D minus A a month after costs above 0 with t at least 2.0 | +0.190%, t +2.27 over 203 months | yes |
| above 0 in 2010 to 2017 and from 2018 | +0.238% and +0.147% | yes |
| D's Sharpe at least SPY's | 0.93 against 0.84 | yes |

## The premium, a month (the judged span is the first column)

| | 2010-01 to 2026-11 | 2010-01 to 2017-12 | 2018-01 to 2026-11 |
|---|---|---|---|
| D minus A, both after 5 bps a side | +0.190% (t +2.27) | +0.238% (t +2.49) | +0.147% (t +1.10) |
| D minus A, before costs | +0.263% (t +3.14) | +0.314% (t +3.28) | +0.218% (t +1.63) |
| D minus A, both after 10 bps a side | +0.117% (t +1.39) | +0.162% (t +1.69) | +0.076% (t +0.57) |
| D a session late minus A, after 5 bps | +0.204% (t +1.69) | +0.241% (t +1.51) | +0.171% (t +0.95) |
| D without SPGI (the name that helped most) minus A, after 5 bps | +0.180% (t +2.14) | +0.217% (t +2.24) | +0.147% (t +1.09) |
| highest tenth minus A, before costs | -0.157% (t -1.78) | -0.242% (t -2.16) | -0.082% (t -0.61) |
| lowest minus highest tenth, before costs | +0.421% (t +2.97) | +0.555% (t +3.47) | +0.300% (t +1.32) |
| D minus SPY, after 5 bps | +0.134% (t +1.08) | +0.314% (t +2.65) | -0.027% (t -0.13) |
| names in D / found / members | 50 / 502 / 503 | 50 / 501 / 502 | 50 / 504 / 504 |
| fewest found in a month | 495 | 495 | 502 |
| share sold short, median of D / all / highest tenth | 26% / 45% / 64% | 25% / 42% / 61% | 28% / 47% / 66% |
| turnover a year, D / A (both sides) | 18.1x / 0.7x | 18.6x / 0.7x | 17.6x / 0.8x |
| cost a year, D | 0.90% | 0.93% | 0.88% |

## The books after costs

| span | book | CAGR | vol | Sharpe | max DD |
|---|---|---|---|---|---|
| 2010-01 to 2026-11 | D | +15.47% | 17.0% | 0.93 | 33.6% |
| 2010-01 to 2026-11 | A | +12.77% | 18.0% | 0.76 | 39.7% |
| 2010-01 to 2026-11 | SPY | +13.78% | 17.1% | 0.84 | 33.7% |
| 2010-01 to 2017-12 | D | +18.00% | 15.2% | 1.17 | 20.5% |
| 2010-01 to 2017-12 | A | +14.70% | 16.1% | 0.93 | 22.6% |
| 2010-01 to 2017-12 | SPY | +13.84% | 14.6% | 0.96 | 18.6% |
| 2018-01 to 2026-11 | D | +13.25% | 18.6% | 0.76 | 33.6% |
| 2018-01 to 2026-11 | A | +11.07% | 19.5% | 0.64 | 39.7% |
| 2018-01 to 2026-11 | SPY | +13.73% | 19.1% | 0.77 | 33.7% |

After tax, roughly (26.375 %): D +11.43% a year taxed every year, SPY +11.97% taxed once at the end (a UCITS fund's 30 % exemption would add to that).

## Years

| year | D | A | SPY |
|---|---|---|---|
| 2010 | +22.4% | +22.3% | +15.1% |
| 2011 | +11.6% | +0.2% | +1.9% |
| 2012 | +25.6% | +17.6% | +16.0% |
| 2013 | +32.9% | +36.1% | +32.3% |
| 2014 | +17.4% | +14.4% | +13.5% |
| 2015 | -1.3% | -2.4% | +1.3% |
| 2016 | +18.0% | +15.2% | +12.0% |
| 2017 | +20.2% | +18.5% | +21.7% |
| 2018 | -6.1% | -7.7% | -4.6% |
| 2019 | +33.1% | +30.1% | +31.2% |
| 2020 | +16.8% | +11.8% | +18.4% |
| 2021 | +26.1% | +29.8% | +28.7% |
| 2022 | -6.8% | -11.4% | -18.2% |
| 2023 | +20.6% | +14.4% | +26.2% |
| 2024 | +14.1% | +12.7% | +24.9% |
| 2025 | +14.0% | +11.3% | +17.7% |
| 2026 | +12.3% | +14.8% | +8.3% |

What single names added to D over A (sum of months, before costs): most SPGI +2.2%; SNDK +1.9%; TPR +1.8%; TER +1.7%; APH +1.6%; least LW -1.5%; NWL -1.5%; META -1.5%; GILD -1.5%; NRG -1.4%.

Largest monthly moves held in D (a look for bad prints): SNDK 2026-04 +73%; EPAM 2022-02 -56%; CNC 2025-07 -52%; HAR-201703 2011-10 +51%; SLB 2020-03 -50%; WDC 2025-09 +50%.

One trial (`hand:light_shorts:D`) registered before the numbers.

## Checked after the numbers (written by hand, no new trial)

- **Computed again** without the panel and the book code, from the price file and the membership list alone: D minus A
  before costs +0.2635 % a month, t +3.14 over 203 months, the same as above.
- **Shuffled:** 2,000 times a tenth drawn at random from the names found each month. The t statistics have mean -0.02 and
  deviation 1.01; one in a thousand reaches the real +3.14.
- **Not market risk:** D on A has a beta of 0.93 and an alpha after costs of +0.26 % a month (t +3.17). Against SPY the
  alpha is +0.16 % a month and not proven (t +1.28).
- **The list is new each month:** a quarter of the names stays.

What speaks against it:

- It is the first pass among eleven Alpaca ideas. If none of them worked, one with a t of 2.27 or more would still turn
  up about one time in eight. Against the whole register it would not pass.
- It fades: from 2018 +0.15 % a month (t +1.10), and D is then behind SPY (13.3 % a year against 13.7 %).
- It hangs on cheap trading: at 10 bps a side the t is 1.39. The book turns over 18 times a year.
- After German tax a book taxed every year is behind SPY held (11.4 % a year against 12.0 %).
- The benchmark it beats is the equal weight, which lagged SPY since 2015.
- The first fetch was refused by FINRA's server (urllib's default name) and one file has no header. Both were repaired
  before the trial was registered and before any return was computed; the book and the rules were not touched.
