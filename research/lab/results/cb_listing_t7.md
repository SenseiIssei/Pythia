# cb_listing_t7 (T7): is a coin freshly listed on Coinbase one to leave alone for a month?

Pre-registered in `results/cb_listing_t7_prereg.md` (committed before the code). Code: `lab.experiments.cb_listing_t7`,
tests `tests/test_cb_listing_t7.py`. Paper only, history only, no order. The part below the marker is generated.

Run 2026-12-09 on the server in a throwaway folder, about 92 MiB of memory while fetching; the trial is in the server's
registry (20:09 UTC), registered by the run.

## Reading

PASS, as a filter. Over 406 listings from 2021 to May 2026 a coin fell 8.8 % behind Coinbase's older coins in the 30
days after its first full day (t -3.64, month bootstrap's 95th percentile -4.7 %); the median is -16.2 % and only one
coin in four did better than the older ones. This direction was expected from W6. What is new:

- **The coins W6 never saw behave the same**: 275 events, -8.4 %, t -2.66 (W6's kind: 131 events, -9.6 %).
- **It is mostly the first month, not just weak coins**: the same 382 coins lag by 8.8 % in the first month and by
  1.2 % (t -0.83) in the fourth. The difference is -7.5 %, t -2.53. The fourth month's median is still -7.3 %, so the
  typical coin goes on lagging, only less.
- Against BTC the lag is the same -8.8 %.

What weakens it:

1. **Not every year.** 2024 is +1.4 % on average (t 0.14), 2021 is -5.3 % with t -0.78, and 2023 has only 24 events.
   2022 and 2025 carry the result.
2. **The filter also leaves out the rare big winners.** JASMY gained 377 % in its 30 days, SHIB 273 %, AERO 291 %. The
   five largest winners alone move the mean from -12.1 % to -8.8 %. The filter is right on average and wrong on those.
3. **Not independent.** Listings come in clusters and share a market; the bootstrap by month allows for that, the t
   values do not. W6 and N3 had shown the direction before.
4. Products Coinbase took off its list altogether are missing, and prices are daily closes, not fills.

**What it changes today: nothing that was found.** No book trades picked coins on Coinbase; C1 holds only BTC, ETH and
SOL. Of the paper books looked at, tsmom asks for 120 days of Binance history and M2's picks for 60, and trend4h and
the memes books have fixed lists.

**Proposal to the owner, nothing switched**: if a book that picks coins on Coinbase is ever built, it leaves a coin out
until 31 days after its first day there. This is no case for a short: Coinbase spot cannot be sold short, and N3 found
squeezes eat that trade on Hyperliquid.

<!-- generated below by lab.experiments.cb_listing_t7; edit above this line only -->

Coinbase Exchange's public daily candles of 478 USD products, 2019-06-01 to 2026-06-30, fetched once; 0 did not answer. Left out: listed before 2021 36, never traded 17, new ticker 14, no 30 days by 2026-06-30 5, too few older coins 0. Older coins per event: 16 to 268. One trial, `hand:cb_listing_t7:rule`.

**Verdict: PASS** (30 days from the close of the first full day, against Coinbase's coins listed a year or more)

| rule | value | pass |
|---|---|---|
| at least 100 events, 40 unseen by W6 | 406, 275 | yes |
| mean excess below 0, t below -2, bootstrap 95th percentile below 0 | -8.8 %, t -3.64, -4.7 % | yes |
| below 0 in 4 of 6 years and from 2025 on | 5, -10.7 % | yes |
| below 0 for the events unseen by W6 | -8.4 % | yes |
| the first month worse than the same coin's fourth | -7.5 % | yes |

## Excess over the older coins, 30 days

|  | events | mean | median | above 0 | t |
|---|---|---|---|---|---|
| all | 406 | -8.8 % | -16.2 % | 25 % | -3.64 |
| 2021 | 94 | -5.3 % | -20.4 % | 27 % | -0.78 |
| 2022 | 98 | -11.5 % | -13.5 % | 22 % | -4.14 |
| 2023 | 24 | -17.4 % | -24.6 % | 21 % | -1.46 |
| 2024 | 42 | +1.4 % | -11.7 % | 43 % | 0.14 |
| 2025 | 100 | -11.9 % | -18.4 % | 19 % | -3.04 |
| 2026 | 48 | -8.2 % | -14.5 % | 29 % | -1.60 |
| from 2025 | 148 | -10.7 % | -16.1 % | 22 % | -3.43 |
| unseen by W6 | 275 | -8.4 % | -20.6 % | 25 % | -2.66 |
| W6 could see | 131 | -9.6 % | -13.3 % | 25 % | -2.73 |
| without the five largest winners | 401 | -12.1 % | -17.6 % | 24 % | -6.34 |

## The same coins three months later (events with both windows)

|  | events | mean | median | above 0 | t |
|---|---|---|---|---|---|
| first month | 382 | -8.8 % | -16.2 % | 25 % | -3.48 |
| fourth month | 382 | -1.2 % | -7.3 % | 36 % | -0.83 |
| difference | 382 | -7.5 % | -10.2 % | 36 % | -2.53 |

## Other views, not judged

|  | events | mean | median | above 0 | t |
|---|---|---|---|---|---|
| excess over 1 day | 406 | -1.3 % | -3.4 % | 27 % | -1.56 |
| excess over 7 days | 406 | -5.5 % | -9.5 % | 25 % | -3.41 |
| excess over BTC, 30 days | 406 | -8.8 % | -17.4 % | 26 % | -3.63 |
| the coins' own return, 30 days | 406 | -10.6 % | -21.7 % | 25 % | -4.06 |
| the older coins' return, 30 days | 406 | -1.8 % | -4.1 % | 41 % | -1.74 |
| a buyer's return after 0.50 % a side | 406 | -11.5 % | -22.5 % | 24 % | -4.44 |

3 events had a day without a trade inside the 30 days.

## What follows

Pass: a written proposal that books picking coins on Coinbase leave a coin out until 31 days after its first day there; nothing is switched.
