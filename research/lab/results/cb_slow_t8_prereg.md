# cb_slow_t8 (T8): the slow books on Coinbase's own coins, prices and fees (pre-registration)

Pre-registered on 2026-12-09, before the study's code and before any return of it was computed. The owner released it
the same day (idea T8 of the Coinbase ideas: run `btc_gated` and `breakout_top10`, the two slow books that fit a
Coinbase account from 50 USD, as a Coinbase paper book). This study asks the history first: does the breakout book
earn more than simply holding BTC when it may pick only from what Coinbase lists, at Coinbase's prices and the owner's
fees? Paper only, history only: no order, no key, no account; no running book, job or rule changes.

## What was known before writing

- **btc_gated is already answered.** T3 (`cb_premium_t3.md`) ran it on Coinbase's BTC-USD hours at the owner's
  0.50 %: 2024-01-01 to 2026-06-30 Sharpe 0.56, 14.5 % a year, drawdown 32.2 %, against BTC held 0.50, 13.5 % and
  53.2 %. Judging it again would be a test with a known answer. It is a yardstick here, not a trial.
- **breakout_top10 is known on Binance**, in the same years: Sharpe 1.17 at 35 bps a side when it may pick every
  Binance coin (`gated_btc.md`), 0.64 when it may pick only from the 20 coins that were liquid at the time
  (`pit_universe_t5.md`), never past deflation, not shown to beat gated BTC (band of the difference -0.52 to 1.57),
  and worse than it in 2026. It was chosen there out of 12 variants. A large part of its positions was in BNB and TRX,
  which Coinbase did not list for most of the time. Its paper record since 2026-10-07 is about -2 %
  (`cb_small_capital.md`: -11.6 % annualised).
- T7 read Coinbase's daily closes of every USD product up to 2026-06-30, for the 30 days after a listing. Its numbers
  say nothing about a trend rule, but the same candles are used here. No breakout, no book return and no ranking by
  Coinbase's volume was computed.

So this is a transfer test of a rule already chosen, not a new idea. Expected: less than Binance's 1.17, since the coin
list is smaller and the fee is higher; whether it stays above BTC is open.

## Data

- Coinbase Exchange's public daily candles of every USD product, delisted ones included, 2019-06-01 to 2026-06-30,
  fetched once by the run (no key, paced, kept in memory), T7's product list (stablecoins, gold and wrapped or staked
  duplicates left out by name). Nothing from 2026-07-01 on is asked for (R6's lockbox stays shut).
- A day counts when its volume is above 0; volume in USD = the candle's volume x its close. More than 3 days in a row
  without a trade ends a coin; what comes after is a new one with its own age (the lab's rule). A coin with under 30
  traded days is left out.
- If more than 5 % of the products do not answer, nothing is judged.

## The rule, unchanged

`lab.paper.families.breakout_targets`: buy a coin when its close is above the highest close of the 20 days before,
while it is among the 10 coins with the highest 28 day volume of that day (60 days old or more, 1 million USD a day or
more); sell when its close is below the lowest close of the 10 days before. Each entry is sized to 40 % yearly
volatility over 10 slots, at most a tenth of the book, and then left alone. No regime filter. Two things differ from
the paper book because the data differ: the coins and their volume are Coinbase's, and volatility is taken from the last
30 daily returns instead of hourly ones (W7's panel builder, `memecoins.build_panel`).

## Costs and comparisons

- Judged: every trade pays the owner's taker rate 0.50 % plus a half spread of 5 bps (T4 measured 1.7 bps on the coins
  the book held this autumn; older and smaller coins are dearer). Reported: maker 0.25 % with the same half spread, and
  a stress of 0.50 % plus 20 bps. Trades are booked at the daily close that decides them, as in all of the book's
  earlier tests.
- **BTC held**: Coinbase's BTC-USD, no cost at all. **Gated BTC**: BTC while its close is above its 200 day average,
  else cash, 0.50 % a switch.

## Windows (R6)

Judged: 2024-01-01 to 2026-06-30. Reported: 2020-08-01 to 2023-12-31, the years the rule was once picked in. All three
run through from 2019 and are only cut, so no one pays for a fresh start.

## The pass (all must hold; judged window, judged cost; T3's rules)

1. the daily Sharpe (x sqrt 365) above BTC held's and above gated BTC's;
2. the yearly return above 0;
3. the largest drawdown below BTC held's;
4. traded a day late (at the next close), the Sharpe still above BTC held's;
5. a positive return in at least 2 of 2024, 2025 and 2026 to 06-30.

Reported, not judged: the same for gated BTC; maker and stress; the window before; each year; turnover and cost a year;
share of the time and of the money invested; BTC held with only so much money in it that it swings as much as the book;
the 90 % band of the Sharpe difference against BTC held and against gated BTC (T3's bootstrap); the DSR over R5's pool;
the coins that carried the result; the share of trades under 1 USD for a 100 USD account.

## What follows

Pass: a Coinbase paper book (breakout, with gated BTC and BTC held written beside it at the same prices) is written with
its own pre-registration and a job that is **switched off**; the owner decides on rolling it out and switching it on.
Fail: no paper book is prepared and the result stays as a record. Either way no money. No coin list, cost, window,
size or variant is tried after a number is seen.

## Trials

One trial, `hand:cb_slow_t8:breakout_top10`, family hand, registered in R5 by the run before it fetches the first
candle, and declared in trial_audit. Gated BTC and BTC held are yardsticks; costs and windows are views of one rule.

## Output

`lab.experiments.cb_slow_t8`, `results/cb_slow_t8.md` and `.json`, `tests/test_cb_slow_t8.py` on synthetic candles
without network.

No number.
