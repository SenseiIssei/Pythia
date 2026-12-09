# Leverage above the 200-day average: the S&P 500 twice, or cash (pre-registration)

Pre-registered 2026-12-09, before the study's code and before any return of this book was computed. Idea 10, the first
of the third Alpaca round; the owner picked it ("Idee 10 rechnen").

## Why

Gayed and Bilello (2016, "Leverage for the Long Run") hold the S&P 500 with leverage while it is above its 200-day
average and Treasury bills while it is below: volatility is lower above the average, and a daily reset fund loses to
volatility. CXO Advisory's summary gives 2x leverage a Sharpe of 0.51 against 0.30 for the index held, 1928-10 to
2015-10, before trading costs. Of all ideas so far it is the only one that aims at more return than the S&P 500, and a
German retail investor may be able to buy the fund it needs (Xtrackers S&P 500 2x Leveraged Daily Swap UCITS ETF,
LU0411078552, 0.60 % a year). The lab has tested trend rules on ETFs without leverage (`etf_trend`: behind SPY) and the
decay of 3x funds sold short (`letf_decay_l1`), not this rule.

What was looked at before writing: the literature's figures above, and the first and last day of each series. No return
of this rule was computed. That the years to 2015 were good to it is known from the paper; only 2016 on is new.

## The data

Daily, fetched fresh when the study runs, no key: SPY adjusted for dividends from 1993-01-29, the index ^GSPC from 1970,
SSO (ProShares' real 2x fund) from 2006-06-21, all from Yahoo; the effective federal funds rate (DFF) from FRED.

- **the 2x fund:** made from SPY, because no real one is older than 2006. Each session: twice SPY's return, less one
  times (DFF + 0.50 %) for the calendar days since the last session over 360, less 0.60 % a year over 252. It is checked
  against SSO, and the rule is rerun with SSO itself.
- **cash:** DFF less 0.10 % a year, as a money market fund.

## The book (one trial, no choice to make)

- **signal:** ^GSPC's close above the mean of its last 200 closes (today's included), read at the close of day t.
- **the book D:** filled at the close of t+1, a full session late: the 2x fund when the signal is on, cash when it is
  off, always the whole book.
- **cost:** 10 bps of the book at each switch, for both orders together (20 bps as stress).
- **the benchmark:** SPY bought and held, no cost.

**Judged: 1994-01-01 to the last full month.** Sharpe ratios here are over DFF for both, because a levered book must
earn its interest first (the other Alpaca studies used 0 %).

## The pass (after costs; all must hold)

1. **More than leverage:** the intercept of D's monthly return over DFF on SPY's is above 0 with a t statistic of at
   least 2.0;
2. **More return:** D's CAGR is above SPY's in both parts, 1994 to 2015 (the paper knew it) and 2016 to the end (new);
3. **Better paid risk:** D's Sharpe is at least SPY's over the judged span and from 2016;
4. **No deeper fall:** D's maximum drawdown over the judged span is at most SPY's (daily closes).

Also reported, not judged: 20 bps a switch; filled at the signal's own close; cash at 0 %; the 2x fund always held; SPY
itself above the average and cash below (no leverage); the rule with SSO from 2007 and the made fund's yearly gap to
SSO; the rule on ^GSPC without dividends from 1971, for the years before 1994 with the crash of October 1987; switches
a year, time invested, worst day and month; each year; and a rough after-tax CAGR for a German private investor (every
switch taxed at 26.375 % with losses carried forward, SPY taxed once at the end, no partial exemption for either).

## Why it could fail

- A fast crash comes before the average turns; a session late, the book takes it twice (1987, March 2020).
- Sideways markets around the average cost a round trip each time, with the daily reset's loss on top.
- Since 2016 falls were short and recoveries fast; trend rules without leverage lagged there.
- Interest: at 4 to 5 % the borrowed half costs as much as a good part of its expected return.
- More return with the same Sharpe is only leverage, which rule 1 asks about. With one path of 33 years a t of 2 needs
  about 5 points of alpha a year at this book's volatility, so a FAIL on rule 1 alone is weak evidence against a small
  one.

## What follows from it

Pass: a pre-registration for a paper book with SSO on Alpaca's paper account (an autopilot only with the owner's yes),
still no money. Fail: the record stays; no levered book, and no search for another average or leverage.

## Trials

One trial, family hand, `hand:lev_trend:D`, registered in R5 before the numbers and declared in trial_audit. The stress,
same-close, zero-cash, always-levered, unlevered, SSO, pre-1994 and after-tax figures are reruns, not trials.

No number.
