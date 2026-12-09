# cb_premium_t3: BTC on Coinbase held only while the Coinbase premium is high (pre-registration)

Pre-registered on 2026-12-09, before the study's code and before any return of this rule was computed. The owner
chose this study on 2026-12-09 (idea T3 of the Coinbase ideas). The question: does BTC held on Coinbase spot only
while Coinbase's price runs above Binance's (US demand) beat BTC held throughout and BTC gated by its 200-day average,
after Coinbase's fees? Long or flat, never short: Coinbase spot cannot short. Paper only, history only: nothing a live
bot, an executor, a key or the engine reads changes.

## What the lab already knows (read before writing)

The premium is not new to the lab, and this study is written knowing:
- X6 (`results/flow_overlays.md`, 2026-10-15): `cb_prem` (below) as a 100 / 50 / 0 % exposure overlay on three daily
  books, both signs and two thresholds; none passed (counted in X6's 198 trials). Its pre-registered sign was the
  one used here (risk-off when the premium is low); some opposite-sign overlays did about as well, so the sign is
  not settled.
- D3 (`results/feature_store_d3.md`, 2026-10-27): `coinbase_prem_bps` against the market's next hour, rank IC +0.028
  (passes Bonferroni), against the next day +0.040, t 1.86, p 0.06 (does not).
- The next hour is no trade at Coinbase's cost (a round trip 50 to 100 bps against an IC of 0.03 on hourly moves of
  about 50 bps). This study therefore asks the slow question, a daily decision, which D3 did not find significant.
  A fail is the expected outcome; the study closes the question for trading on Coinbase.

Also seen: the layout of `<data>/flow/coinbase_btcusd_1h.parquet` (2020-01 on, updated nightly by `flow-collect`)
and of the Binance hourly archive. No return, Sharpe or drawdown of the rule below.

## Data

- Coinbase Exchange BTC-USD 1 hour candles, `<data>/flow/coinbase_btcusd_1h.parquet` (`lab.collect.flow`).
- Binance spot BTCUSDT 1 hour candles, `<data>/hist/binance_spot/klines_1h`.
- Hours present in both, keyed by the hour's open.

## The signal (X6's `cb_prem`, then a z score as X6 did)

1. Hourly premium: Coinbase close / Binance close - 1.
2. Daily premium of UTC day d: the mean over its hours, only when at least 12 hours are present (else the day has
   none).
3. The 7 day mean of the daily premium up to and including d (at least 4 days present).
4. z(d): that 7 day mean less its mean over the 365 days before d, over its standard deviation there (at least 180
   values; else no z).

Known confound, not corrected: Binance quotes in USDT, so the premium also moves with USDT's price in USD.

## The rule

- At the end of day d: in when z(d) > 0, else out; no z, out.
- Traded at the close of the first hour of day d + 1 (01:00 UTC), on Coinbase's BTC-USD close of that hour; the
  book's day runs from that close to the next day's 01:00 close.
- In: the whole book in BTC; out: all of it in cash (USDC, no yield). A switch trades the whole book.

## Costs

Judged: the owner's taker rate 0.50 % on every switch's traded value (BTC's half spread on Coinbase is under 0.1 bps,
left out). Reported beside it: the maker rate 0.25 %.

## The comparisons (the same days, the same costs and timing)

- BTC bought on the first day and held (one entry).
- Gated BTC (`lab.paper.btc_gated`'s rule): in while BTC's daily close on Coinbase is above its 200 day average of
  daily closes, decided at d's close and traded at d + 1's 01:00 close.

## Windows (R6)

In sample (reported, not judged): from the first day with a z to 2023-12-31. Judged: 2024-01-01 to 2026-06-30. The
lockbox from 2026-07-01 stays shut.

## The pass (all must hold; judged window, at taker cost)

1. the daily Sharpe (x sqrt 365) above BTC held's and above gated BTC's;
2. the CAGR above 0;
3. the maximum drawdown below BTC held's;
4. one day late (traded at d + 2's 01:00 close), the Sharpe still above BTC held's;
5. a positive return in at least 2 of 2024, 2025 and 2026 to 2026-06-30.

Also reported, not judged: the same at maker cost; switches a year and the cost they took; the time in; the in-sample
window; the DSR of the daily returns over R5's pool; the 90 % band of the Sharpe difference against BTC held from a
bootstrap of 7 day blocks.

## What follows

Pass: a pre-registration for a forward paper book on Coinbase's own BTC-USD hours; no money. Fail: the idea ends; the
result stays as a record. No threshold, window, sign, coin or cost is tried after a number is seen.

## Trials

One trial, `hand:cb_premium_t3:rule`, family hand, registered in R5 before the numbers and declared in trial_audit.
X6's 198 trials already count the premium's earlier tries.

## Output

`lab.experiments.cb_premium_t3`, `results/cb_premium_t3.md` and `.json`, `tests/test_cb_premium_t3.py` on a
fixture.

No number.
