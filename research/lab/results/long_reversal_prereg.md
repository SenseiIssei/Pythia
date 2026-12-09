# Long-term reversal: the S&P 500's five-year losers (pre-registration)

Pre-registered 2026-12-09, before the study's code and before any return of these books was computed. Idea 9, the last
of the second Alpaca round; the owner agreed to it ("ja, nächste Alpaca-Idee 9 bauen und rechnen"). Idea 8
(`split_drift`) was registered and still waiting for its run when this file was committed: no number of it was known.

## Why

De Bondt and Thaler (1985, "Does the Stock Market Overreact?", Journal of Finance 40) report that the stocks that lost
most over three to five years beat the former winners over the next years, and explain it by overreaction. Fama and
French (1996) describe the same pattern with the return from 60 to 13 months ago and tie it to value. The rule is
long-only, trades little and uses single US shares, which a German retail investor may buy. The lab has not tested it:
its reversal tests looked back a week or a month.

## The data

M9's point-in-time S&P 500 set (`lab.experiments.equities_ranking`): adjusted closes, membership with the dead names,
SPY; from 1997-01-01, fetched fresh when the study runs. Five years of history make 2002 the first full year.

**Failed companies.** A loser book looks too good when bankrupt names are missing or stop before the fall, so this was
checked first (last dates and last prices only). Of 1,232 names that were members since 1996 one has no price at all
(it left in 1995). The collapses are in the file to within cents: Enron ends at 0.63 USD, WorldCom 0.25, Delphi 0.33,
Lehman 0.13, Washington Mutual 0.16, the old General Motors 0.75, First Republic and SVB trade on over the counter to
under 0.01. A name that leaves the index is sold at the next month's last close at its price there.

**What is missing** is the loss after a series' last price. Assumed here, as in the lab's `index_deletions`: when a
name's series ends before the data does and its last unadjusted close is under 5 USD, it loses another 30 % on the
session after. That also hits a few takeovers at low prices, which errs against the book. A rough bound: about a dozen
members ended that way since 2003; were all of them in a book of some 45 names, 30 % each would cost about 0.3 % a
year and a total loss about 1 % a year. Both ends are reported (no further loss, total loss).

Looked at before writing: the above, and how many names end at which last price. No return was computed.

## The book (one trial, no choice to make)

Decided on the session before each month's last one (t-1), filled at the month's last close (t), held to the next
month's last close. Among the S&P 500 members at t-1 with a price on each of the last 1,260 sessions:

- **signal:** the adjusted close 252 sessions before t-1 over the one 1,260 sessions before t-1, minus 1: the return
  of the last five years without the last one, so that the momentum of the last year stays out;
- **the book D:** the tenth of the names with the lowest signal, at equal weight, reset monthly;
- **the benchmark A:** all names with a signal, at equal weight, reset monthly.

Costs: 5 bps a side on every traded dollar (10 bps as stress), in D and in A.

There is no selection window, because there is nothing to select. **Judged: 2003-01-01 to the last full month**, the
span and the halves of idea 8. 2002 is reported beside it.

## The pass (2003 on, 5 bps a side; all must hold)

1. the mean monthly return of D minus A, both after costs, **above 0 with a t statistic of at least 2.0** (one value a
   month);
2. that mean **above 0 in both halves**: 2003 to 2014 and 2015 to the end;
3. D's **Sharpe after costs at least SPY's** (daily returns, cash at 0 %).

If 1 and 2 hold and 3 does not, the verdict is still FAIL, and the result says that the effect is there.

Also reported, not judged: D minus A before costs, at 10 bps, with D filled one session later, with no loss and with a
total loss after a last price under 5 USD; D minus SPY; the paper's own form, the lowest tenth against the highest
tenth before costs; rule 1 without the one name that helped most; the same from 2013 on; how many held names ended
under 5 USD; names held, turnover and cost a year; CAGR, volatility, Sharpe and maximum drawdown of D, A and SPY; each
year; the largest moves held; and a rough after-tax CAGR for a German private investor as in
`dividend_month_prereg.md`.

## Why it could fail

- Known since 1985 and tied to value, which had a long bad stretch after 2007.
- The effect was strongest in small stocks; these are the 500 largest.
- Losers are volatile and fall hardest in a crisis (banks in 2008, energy in 2020). Even a higher return may come with a
  lower Sharpe than SPY's, which rule 3 asks about, and with a deeper drawdown.
- D minus A swings widely, so a t of 2 needs a premium of several percent a year. A FAIL on rule 1 alone is weak
  evidence against a small effect.
- A rebound in one year (2003, 2009) can carry the whole result; the halves and the years show it.

## What follows from it

Pass: a pre-registration for a paper book on Alpaca's paper account (an autopilot only with the owner's yes), still no
money. Fail: the record stays; no loser book. Either way the second round ends here.

## Trials

One trial, family hand, `hand:long_reversal:D`, registered in R5 before the numbers and declared in trial_audit. The
stress, late, gross, delisting, high-low, leave-one-out, from-2013 and after-tax figures are reruns, not trials.

No number.
