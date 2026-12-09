# FOMC drift: SPY around scheduled Fed announcements (result)

Pre-registered in `results/fomc_drift_prereg.md`. Code: `python -m lab.experiments.fomc_drift`. SPY's daily open and close from Yahoo (1993-01-29 to 2026-12-08), adjusted by AdjClose / Close; 257 scheduled FOMC days from 1994-09-27 (`lab/collect/fomc_history.json` to 2016, `macro_calendar.json` from 2017). Costs 10 bps a round trip per event.

Pick (highest Welch t 1994-09-27 to 2015): **W2**. Verdict: **FAIL**.

## The rules (out of sample from 2016, the pick)

| rule | value | pass |
|---|---|---|
| mean event return after 10 bps above 0 with t at least 2.0 | +0.026%, t +0.17 | no |
| Welch t of events against other days at least 2.0 | +0.03 | no |
| mean event return after 10 bps above 0 in 2016 to 2020 and from 2021 | +0.154% and -0.081% | no |

## Selection window 1994-09-27 to 2015 (picks the window)

| window | events | mean | median | share up | mean net | t net | other days | their mean | Welch t |
|---|---|---|---|---|---|---|---|---|---|
| W1 close t-1 to close t | 171 | +0.345% | +0.300% | 60% | +0.245% | +2.71 | 5184 | +0.032% | +3.39 |
| W2 close t-2 to close t (pick) | 171 | +0.508% | +0.442% | 65% | +0.408% | +3.20 | 5013 | +0.061% | +3.45 |
| W3 close t-1 to open t | 171 | +0.124% | +0.106% | 65% | +0.024% | +0.46 | 5184 | +0.039% | +1.64 |
| W4 open t to close t | 171 | +0.222% | +0.129% | 57% | +0.122% | +1.50 | 5184 | -0.006% | +2.76 |

## Out of sample from 2016

| window | events | mean | median | share up | mean net | t net | other days | their mean | Welch t |
|---|---|---|---|---|---|---|---|---|---|
| W1 close t-1 to close t | 86 | +0.034% | -0.015% | 47% | -0.066% | -0.56 | 2663 | +0.060% | -0.21 |
| W2 close t-2 to close t (pick) | 86 | +0.126% | +0.151% | 55% | +0.026% | +0.17 | 2577 | +0.120% | +0.03 |
| W3 close t-1 to open t | 86 | +0.165% | +0.087% | 70% | +0.065% | +1.37 | 2663 | +0.036% | +2.61 |
| W4 open t to close t | 86 | -0.131% | -0.134% | 42% | -0.231% | -2.33 | 2663 | +0.024% | -1.55 |

## Out of sample from 2016, 20 bps

| window | events | mean | median | share up | mean net | t net | other days | their mean | Welch t |
|---|---|---|---|---|---|---|---|---|---|
| W1 close t-1 to close t | 86 | +0.034% | -0.015% | 47% | -0.166% | -1.41 | 2663 | +0.060% | -0.21 |
| W2 close t-2 to close t (pick) | 86 | +0.126% | +0.151% | 55% | -0.074% | -0.49 | 2577 | +0.120% | +0.03 |
| W3 close t-1 to open t | 86 | +0.165% | +0.087% | 70% | -0.035% | -0.74 | 2663 | +0.036% | +2.61 |
| W4 open t to close t | 86 | -0.131% | -0.134% | 42% | -0.331% | -3.34 | 2663 | +0.024% | -1.55 |

## Out of sample halves (the pick)

| half | events | mean | mean net | t net | Welch t |
|---|---|---|---|---|---|
| 2016 to 2020 | 39 | +0.254% | +0.154% | +0.90 | +0.72 |
| 2021 on | 47 | +0.019% | -0.081% | -0.33 | -0.39 |

Meetings with projections: 42 events, mean +0.033%; without: 44, mean +0.214% (the pick, before costs).

## Out of sample years (the pick)

| year | events | mean | mean net |
|---|---|---|---|
| 2016 | 8 | +0.035% | -0.065% |
| 2017 | 8 | +0.203% | +0.103% |
| 2018 | 8 | -0.175% | -0.275% |
| 2019 | 8 | +0.146% | +0.046% |
| 2020 | 7 | +1.178% | +1.078% |
| 2021 | 8 | -0.114% | -0.214% |
| 2022 | 8 | +0.415% | +0.315% |
| 2023 | 8 | +0.477% | +0.377% |
| 2024 | 8 | -0.038% | -0.138% |
| 2025 | 8 | -0.081% | -0.181% |
| 2026 | 7 | -0.626% | -0.726% |

## Sleeve: SPY only in the pick's window, cash at 0 % otherwise

| period | sleeve CAGR | vol | Sharpe | max DD | days invested | SPY CAGR | SPY Sharpe | SPY max DD |
|---|---|---|---|---|---|---|---|---|
| 1994-09-27 to 2015 | +3.19% | 5.4% | 0.61 | 13.2% | 6.4% | +9.21% | 0.55 | 55.2% |
| from 2016 | +0.12% | 3.7% | 0.05 | 11.1% | 6.3% | +14.12% | 0.83 | 33.7% |

Unscheduled meetings and calls from 2016 (reported, not judged): 2020-03-03 (unscheduled, session 2020-03-03) W1 -2.86%; 2020-03-15 (unscheduled, session 2020-03-16) W1 -10.94%.

Event days out of sample whose open equals the day before's close (a stale open): 0%.

For a German retail investor SPY is not buyable; a UCITS S&P fund on Xetra closes at 17:30 CET, before the 14:00 New York statement, so a real version would hold a different window.

Four trials (`hand:fomc_drift:*`) registered before the numbers.
