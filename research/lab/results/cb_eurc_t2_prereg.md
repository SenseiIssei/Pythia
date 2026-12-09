# cb_eurc_t2: EURC-USDC against Coinbase's own euro rate, a mean reversion test (pre-registration)

Pre-registered on 2026-12-09, before the study's code and before any EURC-USDC or USDC-EUR candle was read. The owner
chose this study on 2026-12-09 (idea T2 of the Coinbase ideas). EURC is a euro token; Coinbase quotes it against USDC
(EURC-USDC) and quotes USDC against the euro (USDC-EUR). Their product is the price of EURC in euros and should stay
near 1. The question: does the product's deviation from 1 come back fast and far enough that an account which moves
between USDC and EURC on Coinbase, by resting orders, earns more than holding the two half and half? Paper only,
history only: nothing a live bot, an executor, a key or the engine reads changes; no order, no preview of an order.

What was seen before writing: both products are online on Coinbase (USDC-EUR through the read-only connector:
price increment 0.0001, about 1.1 bps; EURC-USDC's best bid and ask at 06:53 UTC on 2026-12-09, one tick apart, about
0.9 bps); EURC-EUR is not offered. The owner's spot rates (maker 0.25 %, taker 0.50 %) are known; what the account pays
on EURC-USDC is not: Coinbase has charged stablecoin pairs less, possibly nothing, and only the owner can see the
pair's fee in the app. No candle, deviation or fill.

## Data

Coinbase Exchange's public 1 minute candles (`GET /products/<id>/candles`, granularity 60, no key) of EURC-USDC and
USDC-EUR from 2025-12-01 00:00 to 2026-12-01 00:00 UTC, or from the first minute either offers if later, fetched once
by the run (300 a request, paced) and kept in memory; the run writes no candle to the lake. A minute without trades is
absent on Coinbase; only minutes present in both count.

## The signal

dev(t) = close of EURC-USDC x close of USDC-EUR - 1, per common minute: EURC's price in euros less 1, Coinbase's own
rate, no outside source.

## The book (relative to holding half and half)

- A share w of the book is in EURC, the rest in USDC; at rest w = 0.5.
- When dev(t) <= -10 bps (EURC cheap): w goes to 1. When dev(t) >= +10 bps (EURC dear): w goes to 0.
- Back to 0.5 at the first minute whose dev has crossed 0 from the side it entered (dev >= 0 after cheap, dev <= 0
  after dear); a new entry only after that.
- Each change is traded at the close of the next common minute after the signal minute, as a resting order, at that
  minute's price; its cost: the fee on the traded share plus half a tick (0.5 bps) on it.
- Gain of minute t over half and half: (w - 0.5) x the EURC-USDC return from t to the next common minute, less the
  costs of the trades in that minute. A round trip is an entry and its return to 0.5; its gain is the sum over its
  minutes, in bps of the book.

## Costs

Judged at 0 % fee (the best case) plus the half tick: a fail there ends the idea whatever Coinbase charges. Reported
beside it: the owner's spot maker 0.25 % on every trade. A pass at 0 % is a pass only once the owner has seen in the
app that the account pays 0 % on EURC-USDC.

## Periods

All 12 months judged, in two halves: H1 2025-12-01 to 2026-05-31, H2 2026-06-01 to 2026-11-30 (a round trip belongs to
the half of its entry minute). Nothing is fitted: the threshold (10 bps), the exit (dev crossing 0) and the timing are
fixed here.

## The pass (all must hold; at 0 % fee plus the half tick)

1. at least 30 round trips;
2. mean net gain per round trip above 2 bps of the book;
3. both halves with a positive net gain sum;
4. the t statistic of the net gain per round trip above 2;
5. one minute late (every trade at the close of the second common minute after the signal), the mean net gain per
   round trip still above 0.

Also reported, not judged: the same at 0.25 %; the deviation's distribution (median, 1st and 99th percentile of
|dev|), the minutes in common, the mean hold of a round trip and its longest; how much of the gain is the deviation
closing and how much the euro's move against the dollar while the book is off half and half; the gain in USD a year on
a 100 USD book.

## What could fool us

Stale prints: a minute's close is its last trade, and a thin minute in one pair can make a deviation the book could not
have traded on; the one minute late rule and the half tick are the guard. EURC's own peg could break; a break is in the
data if it happened.

## What follows

Pass, and the owner has seen a 0 % fee: a pre-registration for a forward paper book on Coinbase's live minutes of both
pairs; no money. Fail: the idea ends; the result stays as a record. No threshold, exit, pair, window or cost is tried
after a number is seen.

## Trials

One trial, `hand:cb_eurc_t2:rule`, family hand, registered in R5 before the run fetches the first candle and declared
in trial_audit.

## Output

`lab.experiments.cb_eurc_t2`, `results/cb_eurc_t2.md` and `.json`, `tests/test_cb_eurc_t2.py` on synthetic minutes
without network.

No number.
