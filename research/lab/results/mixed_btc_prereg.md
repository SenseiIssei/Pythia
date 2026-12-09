# Mixed books with bands: 60/40 and three pots, with and without 5 % bitcoin (pre-registration)

Pre-registered 2026-12-09, before the study's code and before any return was computed. Idea 2 of the Alpaca round of
2026-12-09 (the owner chose it with idea 1, `direct_index_prereg.md`).

## Why

The ETF trend books lost to 60/40 (`etf_trend.md`), and a fixed 60/40 on Alpaca's paper account is an open offer to
the owner. Crypto on Alpaca pays off only when held for long (`fast_strategies.md`: under about two days the fees take
everything). A small bitcoin share inside a fixed mix, rebalanced only when it strays far, is the slowest way to hold
crypto there: a few trades a year. R8 (`rebalance_r8.md`) asked whether bands earn a rebalancing premium among BTC,
ETH and gold and failed; this study asks something else: does 5 % bitcoin make a plain stock and bond mix better per
unit of risk, after Alpaca's costs, in the last five years? A benchmark question, not alpha.

What was looked at before writing: the layout of the data only. `etf/daily/<SYM>.csv` (Date, Close: Yahoo's close
adjusted for splits and dividends) for SPY from 2000-01-03, IEF and TLT from 2002-07-30 and GLD from 2004-11-18, all to
2026-12-08 (first and last date only); Binance spot daily candles
`hist/binance_spot/klines_1d/symbol=BTCUSDT/YYYY-MM.parquet` from 2017-08 to 2026-11 (file names only). No price was
read.

## The data

US trading days (SPY's dates). ETFs at their adjusted close; bitcoin at the close of the Binance BTCUSDT daily candle of
the same UTC date (00:00 UTC of the next day, four to five hours after the US close). A rerun with bitcoin's close of
the day before is reported, so the mismatch cannot carry the result. A day is used from the first day every leg has a
value.

- **Before (reported, not judged):** 2017-09-01 to 2021-11-30.
- **Validation (judged):** 2021-12-01 to 2026-11-30, the last five full years of bitcoin data; every book starts fresh
  at its target weights on 2021-12-01.

## The books (fixed, nothing fitted)

| book | SPY | IEF | GLD | BTC |
|---|---|---|---|---|
| A0 | 60 % | 40 % | | |
| A5 | 57 % | 38 % | | 5 % |
| B0 | 50 % | 30 % | 20 % | |
| B5 | 47.5 % | 28.5 % | 19 % | 5 % |

Two rules for each, checked at each close and traded at that close:
- **band:** when any leg is more than 20 % of its own target away from it (bitcoin at 5 %: below 4 % or above 6 %;
  SPY at 60 %: below 48 % or above 72 %), every leg goes back to target;
- **monthly:** every leg back to target at the close of each month's first trading day.

SPY bought and held is reported beside them as the plain benchmark (not a trial).

Costs on the traded notional of each leg: **5 bps a side for the ETFs** (EQ2's half spread) and **35 bps a side for
bitcoin** (Alpaca's taker fee with spread, as `alpaca_universe` and `book_portfolio` charge it); stress at 10 and
70 bps reported. Small account: at a start of 500 USD, the share of legs below Alpaca's 1 USD minimum (the share rule;
the crypto minimum is checked against Alpaca's page when the code is written and stated in the result), reported, not
judged.

## The pass (validation, A5 band against A0 band, base costs; all must hold)

1. Sharpe of A5 band (daily returns, no risk-free rate, times the root of 252) minus Sharpe of A0 band **at least 0.10**;
2. a moving block bootstrap of the four assets' joint daily returns (blocks of 20 days, 2,000 draws, seed 1), both
   books rerun on each draw: the 5th percentile of that Sharpe difference **above 0**;
3. A5 band's maximum drawdown **at most 3 points deeper** than A0 band's.

Also reported, not judged: all eight trials and SPY in both windows and at both cost levels (CAGR, volatility,
Sharpe, maximum drawdown, longest time under water), rebalances a year, bitcoin trades a year, turnover and cost drag,
each validation year's A5 minus A0, the same pair for B5 against B0, and the bitcoin lag rerun. The B pair, the monthly
rule and the before window decide nothing; a better looking B5 or monthly book is no finding.

## Why it could fail

- 5 % is small: in a 60/40 its effect on Sharpe can sit inside the noise of five years, and the bootstrap rule is
  strict on purpose.
- Bitcoin's 2022 fall (about three quarters from its peak) is inside the validation window, and IEF's worst year in
  decades with it; the before window holds bitcoin's large gains and is reported only.
- For a German saver US ETFs are not buyable (PRIIPs); a real version would use UCITS funds and a bitcoin ETN
  elsewhere, at other costs. That route is not part of this study.

## What follows from it

Pass: a pre-registration for a paper book A5 band on Alpaca's paper account (an autopilot only with the owner's yes);
still no money. Fail: A5 stays a record; the plain 60/40 (A0 band) stays the lab's paper benchmark offer, without
bitcoin.

## Trials

Eight trials, family hand, `hand:mixed_btc:<A0|A5|B0|B5>:<band|monthly>`, registered in R5 before the numbers (the
run's registry copy) and declared in trial_audit. The stress, lag and small account runs are reruns, not trials.

No number.
