# The light_shorts book on Alpaca's paper account (pre-registration)

Pre-registered 2026-12-09, before the book's code and before any order. The step `light_shorts_prereg.md` named for a
pass; the owner asked for this file ("Ja, vorregistrieren"). **It switches nothing on.** The code and the first order
each wait for the owner's yes. Paper only: no money, no live endpoint, no change to a running autopilot.

## What it can answer, and what not

`light_shorts` passed its three rules on 2010 to 2026 (+0.19 % a month over the equal weight after 5 bps a side, t
+2.27). Two doubts are left, and they are not alike:

- **Can it be traded at that cost?** At 10 bps a side the t is 1.39; it reaches 2.0 at about 6.5 bps. Some 75 orders a
  month answer this within half a year.
- **Does the premium go on?** The monthly difference swings by 1.2 %. New months alone would need about 13 years for a t
  of 2. Two years can only show that it is not broken. This file says so now, so that nobody reads more into them.

## The book

`light_shorts` unchanged: the same signal, tenth, ticker list, volume check and data (`lab.experiments.light_shorts`),
and no other parameter.

- **Decision:** for each month's last session t, from the files up to t-1. FINRA posts a day's file at about 17:18 New
  York time, the price set is renewed at night. If either lacks t-1 when the orders are due, nothing is sent, the book
  keeps what it holds and the month counts as missed.
- **Orders:** on session t between 15:45 and 15:55 New York time, only when Alpaca's clock says the market closes at
  16:00. Sells first, then buys, market orders, time in force day, in fractions. Under 1 USD nothing is sent. Each name
  goes to 1/n of the wallet. (The study fills at the close itself; Alpaca takes no fractions in the closing auction.)
- **Wallet:** 500 USD, virtual, in the book's own ledger, as EQ3 does it. The paper account is the one EQ3 uses; its
  books hold only SPY and GLD, which this book never trades. The engine touches only orders whose id starts with
  `pythia-` and counts only coins there; this book's ids start with `ls11-`.
- **Sent once:** the id is in the ledger before the order goes out; a known id is never sent again.
- **Beside it, calculated and not traded:** D, A and SPY at the official closes by the study's own code, 5 bps a side.

The sums read from FINRA at each decision are kept, and compared with the same files a month later.

## What is measured

- **Cost a side:** side x (fill / middle of the quote at send - 1), weighted by notional over all filled orders, plus
  the SEC fee and TAF on sells, which the paper account does not charge. The quotes are IEX's, the only free ones. No
  order is left out for a wide quote; the median and the orders with a quote wider than 1 % are shown beside it.
- **The wait:** the fill against the official close, shown apart. It is luck in both directions, not cost.
- **The gap:** the wallet's monthly return less calculated D's.

## The rules

**After 6 rebalances, can it be traded?** All must hold, or the book stops:

1. cost a side **at most 6.5 bps**;
2. **at least 98 %** of the orders of 1 USD or more filled the same day;
3. the gap **not below -0.10 % a month** on average (half of the premium);
4. at most one month missed.

A stop by rule 1 is final. A stop by 2, 3 or 4 may be repaired once, and the six start again.

**After 12 months, is it broken?** The book stops for good when calculated D minus A over the forward months has a t of
-1.5 or less. That would stop a book with the old premium in 2 % of cases and one with none in 7 %.

**After 24 months, the verdict.** PASS when all hold, with the measured cost where it is above 5 bps:

1. D minus A over the forward months is **above 0**;
2. D minus A over all months, 2010-01 to then, has **a t of at least 2.0**;
3. D is **ahead of SPY** over the forward months.

Otherwise FAIL. The odds, if the past went on unchanged: rule 1 holds in 78 % of cases and rule 3 in 64 %; without any
premium rule 1 still holds in half. So a PASS is weak evidence, and it is written here before the first order.

Nothing is changed on the way: no other window, tenth, day or hour, no name left out by hand. A fault in the code is
repaired and noted with its date; a repair that would change a past decision restarts the book.

## What follows from it

**A PASS is not a go for real money.** After German tax the book lagged SPY held in the past (11.4 % a year against
12.0 %), and paper fills have no market impact. Real money would need its own pre-registration, with tax and the
account in it, and the owner's yes. A FAIL or a stop ends the book; the record stays.

## Before it may start

- Tests: no order to anything but the paper endpoint, none without t-1's data, none twice, none above the wallet, and
  the decision equal to the study's for past months.
- One dry run on a past month, with no order sent.
- It sleeps between rebalances: one scheduled job, no daemon, only the last weeks of prices in memory, under 1 GB at its
  peak, measured and reported.
- The owner's yes to switch it on. The first rebalance is the first month's end after that.

The keys stay where EQ3's job has them, in the job's environment; they are never read by hand, logged or printed.

## Trials

One trial, family hand, `hand:light_shorts_paper:book`, counted only, registered in R5 before the first order and
declared in trial_audit. Until then the audit shows it as missing, and nobody should add it by hand.

No order, no number.
