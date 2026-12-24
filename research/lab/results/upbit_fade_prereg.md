# The Upbit listing fade forward on Hyperliquid, paper (pre-registration)

Registered 2026-12-24 and committed alone, before the book's code and before any event it could take. The owner said
"Ja, bauen" to building and testing it; switching it on is a separate yes, and no real money is part of it. Follows
`results/upbit_listing_fade.md` (passed all seven rules: 95 events, +631 bps of N in 7 days after 40 bps and funding,
t 3.10) and `results/upbit_fade_control.md` (passed all four: 712 bps more than five perps of the same size, t 3.40),
which names four points a paper book's own registration must fix; this file fixes them. Data of the forward events:
the collector `lab.collect.upbit_quotes` (`results/upbit_quotes_prereg.md`). Book and code, written after this file:
`lab.paper.upbit_fade`, job `paper-upbit-fade`, folder `<data>/paper/upbit_fade/`. Nothing here may change once the
book has taken an event; a change is a new registration. Paper only: no account, key or order.

**What it is not.** A t of 3.10 and 3.40 over a registry of more than 8,000 trials is no proof: the best of that many
tests of pure noise is expected about 3.8 standard errors above zero. The related `results/korea_volume_fade.md` failed
today on its t (2.63 against its bar of 3). This book watches the rule on events nobody has seen yet.

**What was looked at before writing.** The study's event table and published returns (95 events), Hyperliquid's
public `meta` of 2026-12-24 (its leverage limits), seven days of the recorded Hyperliquid order books of
`perps_books` (2026-12-18 to 12-24) for the cost of 50 USD, and the formats of `upbit_quotes`' state and the lake's
Binance daily bars. Not looked at: the 53 won markets after the study's window (status `unread` in
`results/upbit_listing_fade_events.csv`); no price, return or book of them was read.

## 1. The venue: Hyperliquid

Of the study's 95 events, 49 were live on Hyperliquid at the close of the listing day and 39 on Kraken Futures (31 on
both). By year Hyperliquid had 13, 22 and 13 (2024, 2025, the first half of 2026), Kraken Futures 12, 16 and 8.
Hyperliquid's 49 made +660 bps on average with t 3.17 in the study (Binance prices), its worst -38.2 % (BIGTIME), the
highest price against a short +62 % (MON); Kraken's 39 +788 with t 3.76. Hyperliquid has more of the events and more
of the recent ones (about 26 a year since 2025), public books, marks, hourly funding and candles without a key, and
the lab already reads it. So: **Hyperliquid only**, its own prices, funding and books.

**An event needs a Hyperliquid perp that is live at the entry** (in `metaAndAssetCtxs`, not delisted) **and is one
living contract for the 31 days d - 30 to d by its own daily candles**: a candle with volume above 0 on each of the 31
days, and no open more than 1.5 times above or below the close before it (the study's rules 4 and 5 on the venue's own
bars). The study's other rules stay: not pegged (USDT, USDC, USD1, USDE, USDS, XAUT), not renamed or migrated
(Upbit's English name naming another ticker's coin, by hand as POL, G, MANTRA), a USDT perp of the coin on Binance at
least 30 days old (the study's population; read from the lake's daily bars, `upbit_listing_fade.MULTIPLIERS` and
`ALIAS`), and no ticker clash: Upbit's price in won over Upbit's KRW-USDT price at the entry, against Hyperliquid's mark,
more than 1.5 times apart leaves it out. The coin's ticker maps to Hyperliquid as `upbit_quotes` does (kPEPE for
PEPE).

**Costs, measured.** Every fill walks Hyperliquid's live `l2Book` at the run's moment (the coin sold into the bids at
the entry and bought from the asks at the exit, BTC the other way), plus Hyperliquid's base taker fee of 4.5 bps a
fill. The recorded books of 71 Hyperliquid perps over seven days put 50 USD at a median of 1.0 bps of half spread and
impact (90th percentile 3.4, the worst 18.4) and BTC at 0.1, so a round trip of the pair is about 22 to 26 bps against
the study's 40. Right after a listing the books may be thinner; the walk at the moment counts whatever they are. If
the 20 levels do not hold the order, the rest is priced at the last level and the fill is marked.

**Funding**: Hyperliquid's hourly settlements (`fundingHistory`) of both legs after the entry up to the exit, each
rate times the leg's notional at that hour (N times the hour's close over the entry price, from the 1-hour candles).
Positive rates pay the short. A missing settlement is filled with the mean of the ones there and counted.

## 2. The margin for a tripling, the size and how many at once

F (2025-10-21) rose to 3.02 times the entry inside the hold and paid 56 % of N in funding. No stop: a stop would be a
new rule and a new trial.

- **N = 50 USD a leg**, fixed, on a paper account of **1,000 USD**. The coin's short is held in isolated margin of
  **3.2 N** (160 USD), BTC's long in isolated margin of **1.0 N** (50 USD): 4.2 N bound by an event.
- **At most 4 events at once** (4.2 N x 4 = 840 USD). The study had at most 4 open on one day, at most 3 among those
  live on Hyperliquid. A fifth is skipped and counted; so is any event while the free equity is under 4.2 N.
- **Liquidation, booked as Hyperliquid would.** Hyperliquid's maintenance margin is half the initial margin at the
  coin's largest leverage (`meta`'s maxLeverage, 3 to 50 on 2026-12-24, 87 perps at 3). The short is liquidated at the
  first hour whose high h gives N (h / entry - 1) + the funding paid so far + N (h / entry) / (2 maxLeverage) at or
  above 3.2 N; the leg then loses its 3.2 N, BTC is closed at that hour's close and the event ends there, counted.
  F at maxLeverage 3 would have needed 2.02 + 0.56 + 0.50 = 3.08 N and survives. BTC's long at 1x is not liquidated
  short of a fall to almost nothing.

## 3. The entry time and how the listing is seen

- **Listing day d** is the UTC day of the market's first daily candle on Upbit (`GET api.upbit.com/v1/candles/days`,
  Upbit's day runs 00:00 to 24:00 UTC, as in the study).
- **Seen by** the collector `upbit-quotes` (every 5 minutes; a new won market enters its `state.json` with the time
  first seen, its seed of 2026-12-24 counts as old). The book reads that file; it asks Upbit itself only for the new
  market's day candles and the two prices of the ticker check, once an event.
- **Entry at 00:30 UTC on d + 1**, by the first run from 00:30 to 03:30 UTC that has every input; a market whose first
  candle is not d (seen too late, or the listing day already past) is not entered, and an event that has no entry by
  03:30 is **missed** and counted. The study entered at 00:00 (the close of d); the half hour lets the day's data
  arrive. Entry prices are the walk of that run's books.
- **Exit at 00:30 UTC on d + 8**, by the first run at or after it that settles both legs, both legs through the books
  of that run. A run that cannot settle tries again at the next; the delay is recorded.
- The job runs at 00:30, 01:30, 02:30 and 03:30 UTC. Runs outside the window take nothing.

## 4. The judgement

Once, at the **40th entered event** (about 18 months at about 26 a year). If 40 are not reached by 2029-06-30 the
book ends without a verdict. **Pass** when all hold:
1. at least 40 events entered, and at most 20 % of the eligible events missed;
2. the mean net return per event above 150 bps of N (measured costs, Hyperliquid funding, liquidations at their loss);
3. t above 2 (mean over sd / sqrt(n));
4. the 5 % bound of a bootstrap over calendar months of the entries (10,000 draws, seed 0) above 0;
5. both halves' means above 0 (events in order of entry, cut at half their number);
6. the mean above the mean of the matched controls (below).

Rules 2 to 5 are the study's. With Hyperliquid's study mean (+660 bps) and spread (sd 1,456) 40 events would give a t
near 2.9; at the study's whole spread (sd 1,988) near 2.0.

**Controls, the same method, recorded beside.** For every entered event, the 5 perps closest in size by the study's
control rule (`upbit_fade_control`: median daily quote volume of the Binance perp from d - 30 to d - 1, ties by name),
among Binance USDT perps that are live on Hyperliquid and pass the event rules of point 1, without a won Upbit listing
from d - 30 to d (the collector's markets and the lake's `flow/upbit_krw_1d`), not BTC, not the event's coin and not a
perp following a price outside crypto (`upbit_fade_control.NEVER`). Each control is a paper short against BTC at the
same entry and exit, walked through its own book and with its own funding, at N, outside the account. A control that
gets a won listing inside the hold is marked, not replaced.

**Ended early, not passed**: the account below 500 USD, or a second liquidated short (each one is booked at its
loss; two say the margin rule does not hold).

**Reported, not judged**: per event the coin, BTC, funding and cost parts, the worst price against the short, the
liquidation distance; the net at the study's flat 40 bps; the costs measured against 40 bps; the controls' net and
the difference; events seen, eligible, entered, skipped (with the reason) and missed.

**The 53 later markets.** The book does not read them, and neither does this registration: they stay unread for a
registration of their own (R6's one look), whose rule would have to be the study's, unchanged.

A pass is a proposal to the owner for a small live test under its own registration, nothing more. A fail ends the
idea; no second variant.

## Health (feed `upbit-fade`)

`<data>/paper/upbit_fade/health.json`: red when the last run is more than 26 hours old, when `upbit-quotes`' list is
more than 2 hours old at a run, when an open event is past its exit by more than a day, or for the day on which an
eligible event was missed. Green with nothing open: "no event".

## Trials

1 trial, family hand: `hand:upbit_fade:forward`, registered when judged, declared now in `lab.ops.trial_audit`.
