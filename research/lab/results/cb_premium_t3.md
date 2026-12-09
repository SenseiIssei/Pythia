# cb_premium_t3 (T3): BTC on Coinbase held only while the Coinbase premium is high

Pre-registered in `results/cb_premium_t3_prereg.md` (committed before the code). Code: `lab.experiments.cb_premium_t3`,
tests `tests/test_cb_premium_t3.py`. Paper only, history only. The part below the marker is generated.

Run 2026-12-09 on the VPS, once, in the lab image under the heavy lock; the trial was written to the server's registry
before the first hour was loaded.

## Reading

**Fail, on the one day late rule. Four of five rules pass, and the one that fails says the rest is timing.**

- On time, at taker cost, the rule beats BTC held and gated BTC in the judged window: Sharpe 0.67 against 0.50 and
  0.56, CAGR 16.9 %, drawdown 25.7 % against 53.2 %, in about half the time.
- One day later the same signal earns Sharpe 0.22 and 2.1 % a year. A daily signal whose value is gone a day later is
  mostly the same day's price move seen through Coinbase's book (US buying lifts the premium and the price at once),
  not a forecast; the rule cannot rely on being filled within the hour it decides.
- The band of its Sharpe less BTC held's runs from -0.64 to +1.02: even on time the advantage is not told apart from
  luck. In sample it barely beat BTC held (1.14 against 0.99) with nearly BTC's drawdown in 2022. DSR 0.000 over
  7,730 trials.
- It switches 16 times a year; at the owner's taker rate that costs 20 % of the book over the two and a half years.
- What follows: the idea ends; the premium stays a recorded feature (`flow-collect`), no paper book.

<!-- generated below by lab.experiments.cb_premium_t3; edit above this line only -->

Coinbase BTC-USD and Binance BTCUSDT 1 hour closes, 2019-01-01 to 2026-12-08; premium on 2,534 days, a z score from 2020-07-02 (2,351 days). Traded at Coinbase's 01:00 UTC close, judged at the owner's taker 0.50 % a switch. One trial, `hand:cb_premium_t3:rule`.

**Verdict: FAIL**

| rule | value | pass |
|---|---|---|
| Sharpe above BTC held's and gated BTC's | 0.67 against 0.50 and 0.56 | yes |
| CAGR above 0 | 16.9 % | yes |
| drawdown below BTC held's | 25.7 % against 53.2 % | yes |
| one day late, Sharpe above BTC held's | 0.22 against 0.50 | no |
| positive in at least 2 of 2024, 2025, 2026 to 06-30 | 2 | yes |

## Judged window, taker 0.50 % (2024-01-01 to 2026-06-30)

| book | Sharpe | CAGR | max DD | total | time in | switches a year |
|---|---|---|---|---|---|---|
| premium rule | 0.67 | 16.9 % | 25.7 % | 47.7 % | 47.7 % | 16.0 |
| one day late | 0.22 | 2.1 % | 27.5 % | 5.3 % | n/a | n/a |
| BTC held | 0.50 | 13.5 % | 53.2 % | 37.1 % | n/a | n/a |
| gated BTC | 0.56 | 14.5 % | 32.2 % | 40.3 % | 61.5 % | n/a |

Cost of the rule's switches: 20.0 % over the window. 90 % band of its Sharpe less BTC held's (7 day blocks): -0.64 to +1.02.

| year | premium rule | BTC held |
|---|---|---|
| 2024 | 39.8 % | 120.9 % |
| 2025 | -7.0 % | -7.0 % |
| 2026 to 06-30 | 13.6 % | -33.3 % |

## Judged window, maker 0.25 % (2024-01-01 to 2026-06-30)

| book | Sharpe | CAGR | max DD | total | time in | switches a year |
|---|---|---|---|---|---|---|
| premium rule | 0.81 | 21.7 % | 24.6 % | 63.2 % | 47.7 % | 16.0 |
| one day late | 0.35 | 6.3 % | 26.3 % | 16.4 % | n/a | n/a |
| BTC held | 0.50 | 13.6 % | 53.2 % | 37.4 % | n/a | n/a |
| gated BTC | 0.63 | 17.8 % | 30.7 % | 50.5 % | 61.5 % | n/a |

Cost of the rule's switches: 10.0 % over the window. 90 % band of its Sharpe less BTC held's (7 day blocks): -0.51 to +1.15.

| year | premium rule | BTC held |
|---|---|---|
| 2024 | 47.7 % | 121.4 % |
| 2025 | -3.7 % | -7.0 % |
| 2026 to 06-30 | 14.7 % | -33.3 % |

## In sample (reported, not judged), taker 0.50 % (2020-07-02 to 2023-12-31)

| book | Sharpe | CAGR | max DD | total | time in | switches a year |
|---|---|---|---|---|---|---|
| premium rule | 1.14 | 54.0 % | 45.9 % | 353.2 % | 46.4 % | 16.0 |
| one day late | 0.87 | 34.8 % | 51.6 % | 184.4 % | n/a | n/a |
| BTC held | 0.99 | 54.4 % | 76.6 % | 357.5 % | n/a | n/a |
| gated BTC | 1.06 | 49.7 % | 68.8 % | 310.6 % | 57.5 % | n/a |

Cost of the rule's switches: 28.0 % over the window. 90 % band of its Sharpe less BTC held's (7 day blocks): -0.59 to +0.89.

## In sample (reported, not judged), maker 0.25 % (2020-07-02 to 2023-12-31)

| book | Sharpe | CAGR | max DD | total | time in | switches a year |
|---|---|---|---|---|---|---|
| premium rule | 1.22 | 60.2 % | 45.5 % | 421.1 % | 46.4 % | 16.0 |
| one day late | 0.95 | 40.2 % | 48.1 % | 226.5 % | n/a | n/a |
| BTC held | 0.99 | 54.5 % | 76.6 % | 358.7 % | n/a | n/a |
| gated BTC | 1.10 | 52.4 % | 67.2 % | 337.3 % | 57.5 % | n/a |

Cost of the rule's switches: 14.0 % over the window. 90 % band of its Sharpe less BTC held's (7 day blocks): -0.51 to +0.97.

DSR of the judged daily returns (reported): 0.000 over 7,730 trials.

The z score on the last day: -1.08.

## What follows

Fail: the idea ends here; no threshold, window, sign, coin or cost is tried after these numbers.
