# Direct index: the S&P 500 from a few dozen fractional shares (pre-registration)

Pre-registered 2026-12-09, before the study's code and before any return was computed. Idea 1 of the Alpaca round
of 2026-12-09 (the owner chose it with idea 2, `mixed_btc_prereg.md`).

## Why

Holding the S&P 500 has beaten every equity rule the lab tried (M9, EQ1, EQ2, the six survey studies, overnight,
turn of the month). A German retail investor cannot buy SPY or any other US ETF (PRIIPs; Alpaca lists no UCITS fund),
but may buy single US shares, and Alpaca sells them commission free in fractions from 1 USD per order. The question is
practical, not alpha: can a small Alpaca account hold the index itself, built from its largest members, close enough
to SPY that it is a fair substitute? The result also says what a German saver loses against a UCITS S&P fund held
through a savings plan (SXR8, the EQ1 benchmark), which stays the answer when this fails.

What was looked at before writing: the layout of the data only. `equities/prices.parquet` (date, ticker, close,
volume, adj_close; the M9 dataset, point in time, dead names included, volume missing for about 30 % of member rows
before 2006 and none from 2017) and `equities/membership_intervals.parquet` (ticker, start, end) as
`lab.experiments.equities_ranking` loads them; `etf/daily/SPY.csv` (Date, Close: Yahoo's close adjusted for splits
and dividends) from 2000-01-03 to 2026-12-08, its first and last date only. SEC shares outstanding cover only 300 to
450 members a month with units errors (`quality_issuance.md`), so no book uses a market value. No price was read.

## The data

Daily adjusted closes of every S&P 500 member and of SPY, both with dividends reinvested, so the comparison is total
return against total return. A name is eligible on a decision day when it is a member that day and has 252 trading
days of adjusted closes before it. Dollar volume is close times volume.

- **Before (picks the book, reported):** 2008-01-01 to 2015-12-31.
- **Validation (judged):** 2016-01-01 to the data's last day; every book starts fresh on 2016-01-01.

## The books

Decisions on the last trading day of each month, filled at the next day's close (M9's timing), weights drifting in
between. A held name that leaves the data earns its last price and sits in cash until the next decision; a name that
leaves the index is sold at the next decision.

- **Candidates:** the N eligible members with the highest average dollar volume over the last 63 trading days,
  N = 20, 50 and 100.
- **Weights `dv`:** proportional to that average dollar volume (a stand-in for market value, which the data lack).
- **Weights `te`:** the tracking weights: nonnegative, summing to 1, minimizing the sum of squared differences between
  the book's and SPY's daily returns over the last 252 trading days (nonnegative least squares with the sum held at 1
  by an added row of weight 1,000, then scaled to sum 1). Fixed, nothing tuned.

Six trials: {dv, te} x {20, 50, 100}. **The judged book** is the trial with the lowest annualized tracking error in
the before window (ties: the smaller N). The other five are reported in both windows.

Costs: 5 bps a side on the traded notional (EQ2's half spread, the lab's equity rate); 10 bps reported as stress.
Alpaca charges no commission; SEC and FINRA fees on sells are left out (a fraction of a basis point). A rebalance one day later is
reported. SPY's expense ratio (0.0945 % a year) is inside its adjusted close and counts against SPY.

**Small account:** the judged book is also run at a start of 100 USD and 500 USD with Alpaca's 1 USD minimum a
fractional order: a trade below 1 USD is not made and the name keeps its drifted weight. Reported: names held, the
share of skipped legs, and the tracking error at each start.

## The pass (validation, judged book, 5 bps, frictionless size; all must hold)

1. annualized tracking error against SPY (standard deviation of the daily return difference times the root of 252)
   **at most 3.0 %**;
2. the book's CAGR minus SPY's **at least -1.0 point a year**;
3. the book's maximum drawdown **at most 3 points deeper** than SPY's;
4. at the 100 USD start, **at most 10 %** of the rebalance legs skipped for the 1 USD minimum.

Also reported, not judged: each trial in both windows (CAGR, volatility, Sharpe, maximum drawdown, tracking error,
correlation with SPY, turnover a year, cost drag), each validation year's difference against SPY, and the five worst
months of the difference.

## Why it could fail

- A few dozen of the largest names drift away from 500 when small and mid caps lead (as in 2016 or 2021) or when the
  largest names crash together; dollar volume is a poor proxy for market value in some names.
- For a German holder single shares lose the 30 % partial exemption equity funds get (Teilfreistellung) and every
  dividend is taxed in full; the US withholds 15 % on dividends either way. This is not in the numbers above and is
  written beside them for the 50 EUR, 500 EUR and 5,000 EUR cases.
- Alpaca's paper account is all the lab has; whether Alpaca opens live accounts to German residents, and what the
  EUR to USD transfer costs, is open and is written beside the result, not assumed.

## What follows from it

Pass: a pre-registration for a paper book of the judged rule on Alpaca's paper account (an autopilot only with the
owner's yes), and a short German memo against SXR8 through a savings plan after tax. Fail: the record stays, SXR8
through a savings plan stays the lab's answer for the S&P 500, and no Alpaca equity book is proposed for real money.

## Trials

Six trials, family hand, `hand:direct_index:<dv|te>:<20|50|100>`, registered in R5 before the numbers (the run's
registry copy) and declared in trial_audit. The small account and stress runs are reruns of the judged book, not
trials.

No number.
