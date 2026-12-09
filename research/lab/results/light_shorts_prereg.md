# Lightly shorted stocks: S&P 500 members few bet against (pre-registration)

Pre-registered 2026-12-09, before the study's code and before any return of these books was computed. Idea 11, the
second of the third Alpaca round; the owner asked for it ("Idee 11 vorregistrieren und rechnen").

## Why

Boehmer, Jones and Zhang (2008, "Which Shorts Are Informed?", Journal of Finance 63) sort NYSE stocks by the share of
the last five days' volume that was sold short: over the next 20 trading days the heavily shorted ones do worse than
the lightly shorted ones by a risk-adjusted 1.16 %. Short sellers know something, and the price is slow to take it up.
A small account cannot use the short side; the long side is to hold what they leave alone. The lab has not tested short
selling data: `equities_training` named it as one of the things its price rules did not have.

## The data

- **Short volume:** FINRA's daily short sale volume files, free and without a key, for the trades reported to its
  Nasdaq (FNSQ) and NYSE (FNYX) facilities. The first file found is 2009-08-03. Only the five sessions each decision
  needs are fetched. FINRA puts a day's file up that evening.
- **Prices and members:** M9's point-in-time S&P 500 set (`lab.experiments.equities_ranking`) as in ideas 6 to 9. A name
  whose series ends under 5 USD loses another 30 %, as in `long_reversal`.

Looked at before writing, on 20 sample days from 2009 to 2026, without any return: the file's layout, how many members
are found, and the share sold short (median 37 to 54 %, middle 80 % about 21 to 71 %). Two things follow.

- **Old tickers.** The set carries today's tickers, the files those of the day (FB, not META). Without a list 452 of 500
  members are found in 2009, 484 of 505 in 2020, all in 2026. The code has a fixed list of about 60 renamed companies.
- **A check on each match.** A ticker can have belonged to another company. A match counts only when the files' volume
  over the five days is 5 to 100 % of the name's whole volume (the median is about a quarter); names without volume
  data are matched by their own ticker alone.

## The book (one trial, no choice to make)

Decided on the session before each month's last one (t-1), filled at the month's last close (t), held to the next
month's last close. Among the S&P 500 members at t-1 with a price and a match on the last five sessions:

- **signal:** shares sold short over all shares in the two files, summed over the five sessions up to t-1;
- **the book D:** the tenth of the names with the lowest signal, at equal weight, reset monthly;
- **the benchmark A:** all names with a signal, at equal weight, reset monthly.

Costs: 5 bps a side on every traded dollar (10 bps as stress), in D and in A.

There is no selection window, because there is nothing to select. **Judged: 2010-01-01 to the last full month**, all of
it after the paper.

## The pass (5 bps a side; all must hold)

1. the mean monthly return of D minus A, both after costs, **above 0 with a t statistic of at least 2.0** (one value a
   month);
2. that mean **above 0 in both halves**: 2010 to 2017 and 2018 to the end;
3. D's **Sharpe after costs at least SPY's** (daily returns, cash at 0 %).

If 1 and 2 hold and 3 does not, the verdict is still FAIL, and the result says that the effect is there.

Also reported, not judged: D minus A before costs, at 10 bps, and with D filled one session later; the highest tenth
minus A and the lowest minus the highest tenth before costs (the paper's own form); rule 1 without the one name that
helped most; D minus SPY; names held, members found, turnover and cost a year; CAGR, volatility, Sharpe and maximum
drawdown of D, A and SPY; each year; the largest moves held; and a rough after-tax CAGR for a German private investor
as in `dividend_month_prereg.md`.

## Why it could fail

- The paper used the NYSE's own orders; these files hold only trades off the exchanges, about a quarter of the volume,
  where market makers sell short to fill their customers' buys. There a high share can mean buyers, not bad news.
- The effect sits more in what is heavily shorted than in what is not, and a long-only book gets the weaker side.
- Five days of flow change fast: most of the book may turn over each month, and the costs with it.
- The data have been free since 2009 and the paper known since 2008.
- With 203 months a t of 2 needs roughly 3 % a year over the benchmark; a FAIL on rule 1 alone is weak evidence against
  a small effect.

## What follows from it

Pass: a pre-registration for a paper book on Alpaca's paper account (an autopilot only with the owner's yes), still no
money. Fail: the record stays; no book on short volume, and no search for another window or measure.

## Trials

One trial, family hand, `hand:light_shorts:D`, registered in R5 before the numbers and declared in trial_audit. The
stress, late, gross, highest-tenth, leave-one-out and after-tax figures are reruns, not trials.

No number.
