# Dividend month premium: S&P 500 stocks in the months their dividend is due (pre-registration)

Pre-registered 2026-12-09, before the study's code and before any return of these books was computed. Idea 6, the
first of a second Alpaca round (the first five failed). The owner asked for the next idea to be built and run; that
the list was new and that this one comes first is the lab's choice.

## Why

Hartzmark and Solomon (2013, "The dividend month premium", Journal of Financial Economics 109) report that companies
earn abnormal returns in the months in which a dividend is predicted from their own past payments, which they explain
by price pressure from investors who buy for the dividend. Summaries give 53 bps a month against all other companies
and 37 bps against dividend payers without a predicted dividend, on US data that end before publication. A German
study reports the premium after 2013 as well; no replication on large US stocks after publication was found. The
signal is known months ahead, needs no fast fill and uses single US shares, which a German retail investor may buy.

The lab has not tested it. Nearest are `earnings_premium` (an event premium, real before costs and killed by them) and
`seasonality` (the average return of the same calendar month, failed). This signal uses no past return.

What was looked at before writing: the columns of M9's price file (it has a `dividends` column), the ex-dividend
dates of a few large names, and the share of members with a dividend per year (72 to 86 % from 1997, lower for names
that later left the index). No return was computed.

## The data

M9's point-in-time S&P 500 set (`lab.experiments.equities_ranking`): split and dividend adjusted closes, membership
with the dead names, SPY, and the ex-dividend days from the `dividends` column; from 1997-01-01, fetched fresh when
the study runs. Names whose series ends keep their last price (no delisting returns).

## The book (one trial, no choice to make)

Decided on the trading day before each month's last one (t-1), filled at the month's last close (t), held to the next
month's last close. Among the S&P 500 members at t-1 with a price on each of the last 252 days:

- **payer:** at least one and at most six distinct calendar months with an ex-dividend day in the twelve months that
  end with month m-1, where m is the month to be held. (More than six is a monthly payer, for which every month is a
  dividend month.) For month m-1 only ex-days up to t-1 are used.
- **predicted for month m:** with three or more such months, an ex-day in month m-3, m-6, m-9 or m-12; with two, in
  m-6 or m-12; with one, in m-12.
- **the book D:** all predicted names at equal weight, fully invested, reset monthly;
- **the benchmark A:** all payers at equal weight, reset monthly, at the same costs.

Costs: 5 bps a side on every traded dollar (10 bps as stress), in D and in A.

There is no selection window, because there is nothing to select. **Judged: 2013-01-01 to the last full month**, the
years after the paper's data. 1998 to 2012 is reported beside it.

## The pass (2013 on, 5 bps a side; all must hold)

1. the mean monthly return of D minus A, both after costs, **above 0 with a t statistic of at least 2.0** (one value a
   month);
2. that mean **above 0 in both halves**: 2013 to 2019 and 2020 to the end;
3. D's **Sharpe after costs at least SPY's** (daily returns, cash at 0 %).

Rules 1 and 2 ask whether the effect exists after costs, rule 3 whether it is worth more than holding the index. If 1
and 2 hold and 3 does not, the verdict is still FAIL, and the result says that the effect is there.

Also reported, not judged: D minus A before costs and at 10 bps; D filled one day late (the first close of the new
month); predicted payers against payers not predicted, before costs; the share of predictions with an ex-day in month
m; names held, turnover and cost a year; CAGR, volatility, Sharpe and maximum drawdown of D, A and SPY; each year; and
a rough after-tax CAGR for a German private investor (26.375 % on each year's net gain of D with losses carried
forward, against SPY's return taxed once at the end; no allowance, no advance lump sum, and SPY stands in for a UCITS
fund, whose gain is 30 % exempt).

## Why it could fail

- Published in 2013 and simple to trade; large liquid stocks are where such pressure should be weakest.
- The book changes almost completely every month. At 5 bps a side that costs about 1 % a year against a premium over
  A of perhaps 2 to 3 % a year if the published size still held.
- An equal-weight book of payers holds little of the non-paying growth names that carried the index since 2013. That
  speaks against rule 3 whatever the effect does.
- Every gain is realised within months, so tax is paid every year and there is no partial exemption.
- About 165 months: a premium a third of the published one would not reach t 2.

## What follows from it

Pass: a pre-registration for a paper book on Alpaca's paper account (an autopilot only with the owner's yes), still no
money. Fail: the record stays; no dividend book.

## Trials

One trial, family hand, `hand:dividend_month:D`, registered in R5 before the numbers (the run's registry copy) and
declared in trial_audit. The stress, late, gross and after-tax figures are reruns, not trials.

No number.
