# cb_slow_t8 (T8): the slow books on Coinbase's own coins, prices and fees

Pre-registered in `results/cb_slow_t8_prereg.md` (committed before the code). Code: `lab.experiments.cb_slow_t8`, tests
`tests/test_cb_slow_t8.py`. Paper only, history only, no order. The part below the marker is generated.

Run 2026-12-09 on the server in a throwaway folder, at most about 80 MiB of memory seen while fetching; the trial is
in the server's registry (21:00 UTC), registered by the run before the first request.

## Reading

**FAIL on one rule of five: only 2024 made money.** The book lost 2.5 % in 2025 and 11.4 % in the first half of 2026;
two positive years of three were asked for. By the pre-registration no paper book is prepared.

- **Against simply holding BTC** the two and a half years end close together: +43.3 % against +38.4 %, 15.5 % against
  13.9 % a year, at the owner's 0.50 % and 5 bps. On 100 USD that is about 5 USD more over the whole time. What differs
  is the way there: the largest drawdown was 25.7 % against 53.1 %.
- **Much of that calm is cash.** On average only 20 % of the money was invested. BTC held with 45 % of the money swung as
  much as the book, had a drawdown of 27.4 % and made 9.1 % a year. The book's lead over that is the only sign of an
  edge, and it is not told apart from luck: the 90 % band of the Sharpe difference runs from -0.82 to +1.27, the DSR is
  0.000.
- **Two coins made most of it.** XRP and DOGE brought 39 of the 54 points before costs. All of the window's gain came in
  2024.
- **The years before say the opposite.** From 2020-08 to 2023 the same book on Coinbase had a Sharpe of 0.84 against BTC
  held's 0.92, and the 43 % BTC holding that swung as much made more (24.0 % against 21.4 % a year).
- **The transfer from Binance costs what was expected**: Sharpe 0.77 here against 1.17 on every Binance coin at 35 bps,
  and near the 0.64 of the coins liquid at the time. Costs take 4.7 % a year; a day late the Sharpe falls to 0.59.
- **Gated BTC**, the other slow book, did worse than in T3 (Sharpe 0.51 against 0.56, 12.6 % a year, drawdown 34.4 %):
  T3 traded an hour after the close and started fresh in 2024. It ties with BTC held on Sharpe and lost 22.5 % in 2025;
  what it offers is the smaller drawdown.

Limits: one rising market and one falling one are not many; trades are booked at the close that decides them; the half
spread is a fixed guess, not a measured history; products Coinbase took off its list are missing; whether the owner's
account may trade every coin picked is not known.

<!-- generated below by lab.experiments.cb_slow_t8; edit above this line only -->

Coinbase Exchange's public daily candles of 478 USD products, 2019-06-01 to 2026-06-30, fetched once; 0 did not answer; 460 coins with 30 traded days or more, 414 of them ever near the rule's volume. One trial, `hand:cb_slow_t8:breakout_top10`.

**Verdict: FAIL** (breakout_top10, taker 0.50 % + 5 bps, 2024-01-01 to 2026-06-30)

| rule | value | pass |
|---|---|---|
| Sharpe above BTC held's and gated BTC's | 0.77 against 0.51 and 0.51 | yes |
| yearly return above 0 | 15.5 % | yes |
| drawdown below BTC held's | 25.7 % against 53.1 % | yes |
| a day late, Sharpe above BTC held's | 0.59 against 0.51 | yes |
| positive in at least 2 of 2024, 2025, 2026 to 06-30 | 1 | no |

## Judged window, 2024-01-01 to 2026-06-30

| book | Sharpe | a year | max DD | total |
|---|---|---|---|---|
| breakout_top10, taker 0.50 % + 5 bps | 0.77 | 15.5 % | 25.7 % | 43.3 % |
| the same, a day late | 0.59 | 11.2 % | 29.7 % | 30.3 % |
| breakout_top10, maker 0.25 % + 5 bps | 0.87 | 18.0 % | 24.2 % | 51.1 % |
| the same, a day late | 0.69 | 13.6 % | 27.5 % | 37.4 % |
| breakout_top10, taker 0.50 % + 20 bps | 0.71 | 14.0 % | 26.6 % | 38.8 % |
| the same, a day late | 0.53 | 9.8 % | 31.0 % | 26.2 % |
| BTC held | 0.51 | 13.9 % | 53.1 % | 38.4 % |
| BTC held with 45 % of the money | 0.51 | 9.1 % | 27.4 % | 24.3 % |
| gated BTC, 0.50 % a switch | 0.51 | 12.6 % | 34.4 % | 34.6 % |

Turnover 8.5 times the book a year, cost 4.7 % a year. Something held on 73 % of the days, 20 % of the money invested on average, 3.5 coins. 90 % band of the Sharpe difference: -0.82 to +1.27 against BTC held, -0.71 to +1.31 against gated BTC. 404 trades, 1.2 % of them under 1 USD at 100 USD.

| year | breakout_top10 | gated BTC | BTC held |
|---|---|---|---|
| 2024 | 65.8 % | 73.8 % | 120.8 % |
| 2025 | -2.5 % | -22.5 % | -6.3 % |
| 2026 | -11.4 % | 0.0 % | -33.1 % |

Coins (32 held), summed contribution before costs: XRP +24.7, DOGE +14.6, BTC +7.9, SUI +5.3, SOL +4.9, BONK +2.4 ... XLM -0.8, PENGU -0.9, ADA -1.4, LINK -2.2 points.

## The years before (reported, not judged), 2020-08-01 to 2023-12-31

| book | Sharpe | a year | max DD | total |
|---|---|---|---|---|
| breakout_top10, taker 0.50 % + 5 bps | 0.84 | 21.4 % | 36.0 % | 94.3 % |
| the same, a day late | 0.84 | 21.8 % | 40.8 % | 96.1 % |
| breakout_top10, maker 0.25 % + 5 bps | 0.92 | 24.0 % | 34.6 % | 108.7 % |
| the same, a day late | 0.91 | 24.3 % | 39.7 % | 110.4 % |
| breakout_top10, taker 0.50 % + 20 bps | 0.80 | 19.9 % | 37.5 % | 86.2 % |
| the same, a day late | 0.79 | 20.3 % | 41.5 % | 87.9 % |
| BTC held | 0.92 | 46.9 % | 76.7 % | 272.5 % |
| BTC held with 43 % of the money | 0.92 | 24.0 % | 43.3 % | 108.7 % |
| gated BTC, 0.50 % a switch | 1.02 | 44.8 % | 66.7 % | 254.8 % |

Turnover 8.3 times the book a year, cost 4.6 % a year. Something held on 75 % of the days, 23 % of the money invested on average, 3.9 coins. 90 % band of the Sharpe difference: -1.02 to +0.73 against BTC held, -1.19 to +0.79 against gated BTC. 564 trades, 0.4 % of them under 1 USD at 100 USD.

| year | breakout_top10 | gated BTC | BTC held |
|---|---|---|---|
| 2020 | 21.3 % | 155.4 % | 155.4 % |
| 2021 | 43.7 % | -27.0 % | 59.4 % |
| 2022 | -25.0 % | 0.0 % | -64.2 % |
| 2023 | 48.6 % | 90.3 % | 155.8 % |

Coins (42 held), summed contribution before costs: SOL +19.4, ETH +16.5, UNI +14.0, BTC +12.5, AVAX +9.6, XRP +9.4 ... MANA -0.8, DOT -1.0, LTC -1.6, ATOM -4.2 points.

DSR 0.000 over 7,761 trials.

## What follows

Fail: no paper book is prepared; no coin list, cost, window, size or variant is tried after these numbers.
