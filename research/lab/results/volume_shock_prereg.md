# Volume shock: S&P 500 stocks after a week of unusually high volume (pre-registration)

Pre-registered 2026-12-09, before the study's code and before any return of these books was computed. Idea 7, the
second of the second Alpaca round; the owner asked for it ("Idee 7 vorregistrieren und rechnen").

## Why

Gervais, Kaniel and Mingelgrin (2001, "The High-Volume Return Premium", Journal of Finance 56) report that stocks with
unusually high volume over a day or a week rise over the following month, and that this holds across firm sizes. Their
explanation is visibility: a burst of trading brings the stock to the attention of new buyers, and most investors can
only buy. The rule is long-only by nature, needs no fast fill and uses single US shares, which a German retail
investor may buy.

The lab has not tested it on its own. M9's model had a volume trend among its features, X16's breakouts needed volume
as a second condition, and `xs_factors` used a volume shock to filter coins. No published study of large US stocks after
2010 was found.

What was looked at before writing: the share of members with a usable dollar volume per year, and whether splits cause
jumps in it. In shares the volume is split-adjusted in some sources and not in others; in dollars the median change
around a split is a small fall, not a jump by the split's factor. So the signal uses dollars. Coverage among members is
66 % in 2001, 86 % in 2007, 95 % in 2010 and at least 99 % from 2013; the names without volume in the early years are
mostly those that later left the index. No return was computed.

## The data

M9's point-in-time S&P 500 set (`lab.experiments.equities_ranking`): adjusted closes, dollar volume, membership with
the dead names, SPY; from 2006-01-01, fetched fresh when the study runs. Names whose series ends keep their last price
(no delisting returns).

## The book (one trial, no choice to make)

Decided at the close of each calendar week's last session t, filled at the close of the next session. Among the S&P 500
members at t with a price on each of the last 252 days:

- **the shock S:** the mean daily dollar volume of the week's sessions over the mean of the 45 sessions before the week.
  A name counts when every session of the week and at least 40 of the 45 have a volume above 0.
- **the book D:** the tenth of the names with the highest S, at equal weight;
- **the benchmark A:** all names with an S, at equal weight.

Both are held in four overlapping quarters of the money: each week one quarter is sold and bought anew and then held
four weeks, as close as calendar weeks come to the paper's 20 sessions. The quarters are not evened out among each
other. Costs: 5 bps a side on every traded dollar (10 bps as stress), in D and in A.

The paper ranks each stock's volume only against its own past. The tenth across stocks is used here so that a week in
which the whole market trades more (an option expiry, a crash) does not make every stock a high-volume stock.

There is no selection window, because there is nothing to select. **Judged: 2013-01-01 to the last full month**, where
the volume data are complete. 2008 to 2012 is reported beside it, with the gaps named above.

## The pass (2013 on, 5 bps a side; all must hold)

1. the mean monthly return of D minus A, both after costs, **above 0 with a t statistic of at least 2.0** (one value a
   calendar month, from daily returns);
2. that mean **above 0 in both halves**: 2013 to 2019 and 2020 to the end;
3. D's **Sharpe after costs at least SPY's** (daily returns, cash at 0 %).

Rules 1 and 2 ask whether the effect exists after costs, rule 3 whether it is worth more than holding the index. If 1
and 2 hold and 3 does not, the verdict is still FAIL, and the result says that the effect is there.

Also reported, not judged: D minus A before costs, at 10 bps, and with D filled one session later; the paper's own
form, the highest tenth against the lowest tenth before costs; the median S of the names bought; names held, turnover
and cost a year; CAGR, volatility, Sharpe and maximum drawdown of D, A and SPY; each year; the largest moves held (a
look for bad prints); and a rough after-tax CAGR for a German private investor as in `dividend_month_prereg.md`.

## Why it could fail

- Published in 2001; visibility should matter least for the 500 largest companies, which everybody follows already.
- In large stocks a high-volume week is mostly an earnings week, and the drift after earnings failed here
  (`equities_training`, `pead_xbrl`).
- Each quarter changes almost completely every four weeks: about 1.2 % a year in costs at 5 bps a side.
- Volatile names have the larger shocks, so D may carry more risk than A without more return.
- Every gain is realised within weeks, so tax is paid every year and there is no partial exemption.

## What follows from it

Pass: a pre-registration for a paper book on Alpaca's paper account (an autopilot only with the owner's yes), still no
money. Fail: the record stays; no volume book.

## Trials

One trial, family hand, `hand:volume_shock:D`, registered in R5 before the numbers and declared in trial_audit. The
stress, late, gross, low-volume and after-tax figures are reruns, not trials.

No number.
