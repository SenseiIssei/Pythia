# cb_tape_t12 (T12): were T5's fills real? Its 78 fills against the perps' own trades

Pre-registered in `results/cb_tape_t12_prereg.md` (committed before the code). Code: `lab.experiments.cb_tape_t12`,
tests `tests/test_cb_tape_t12.py`. Paper only, history only, no order. Whether the owner may trade these futures is not
settled; nothing here answers that. The part below the marker is generated.

Run 2026-12-09 on the server in a throwaway folder: candles and trades without the heavy lock, only the judging under
it; at most about 140 MiB of memory seen. Nothing was written to the registry.

## Reading

**T5 stands: its fills were real trades.** 76 of 78 fills have at least 10 contracts through the bid, the median 408
contracts in 49 trades. With every stricter rule the mean falls from +95.1 to +87.6 bps a fill (t 2.66), both halves stay
positive, the drawdown stays at 1.6 %. The doubt that T5 rested on single small prints is answered: two fills go, and
all other changes together cost 2.4 bps.

**That says the fills could be had, not that the money is still there.** The trades show where the gain comes from, and
this was looked at after the result, so it is a description and not a test:

- **22 of the 76 fills make 91 % of the sum**, those the perps alone had: +276.6 bps a fill, 20 of 22 at the take
  profit. The 54 fills that Binance's candles had in the same hour make +10.6 bps. The perps fell further than spot for
  a moment and came back. Part of this gap is the sorting itself: a fall that goes on reaches Binance too within the
  hour and then counts as shared, so what is left over is by its making the falls that turned.
- **These moments have all but ended.** 21 of the 22 lie between 2025-07-21 and 2026-02-03, a single one (2026-10-13,
  one trade of 28 contracts) after that. Why is not known; a market that has become deeper would look like this.
- **Since 2026-03 the rule has earned little:** 17 fills, +22.5 bps, t 0.47.
- **The fills are not 76 separate bets.** They fall on 37 days; over day sums t is 1.97 (T5: 2.16), and the best day
  made 22 % of the sum.

So the arithmetic of T5 holds for its window, and its last nine months do not show that it goes on. The pre-registration
lets T13 (more perps) be proposed again; after these numbers the first thing to ask there is whether the thinner perps
still fall below spot today, not whether they did in 2025.

Limits: one minute of 130 differs from its candle (BTC 2026-06-25 13:55); the trades carry no bid or ask and block
trades are not marked; one contract is the size meant, not the 10 USD of the book; the fee a contract and the funding
are still an assumption of 3 bps and zero; only T5's own fills were replayed.

<!-- generated below by lab.experiments.cb_tape_t12; edit above this line only -->

54,220 trades of 130 minutes read. No trial.

**Verdict: T5 STANDS on the tape** (T5's four rules on the strict fills, 10 bps a round trip)

| rule | value | pass |
|---|---|---|
| T5's own fills again: 78 at +95.1 bps | 78 at +95.09 bps | yes |
| trades give the candle's low and high in 95% of the minutes fetched | 99.2% of 130 | yes |

| rule | value | pass |
|---|---|---|
| at least 30 fills | 76 | yes |
| mean net per fill above 0 with t above 2 | 87.580 | yes |
| both halves with a positive net P&L sum | 2 | yes |
| book drawdown below 15% | 0.016 | yes |

same minute: 75; later in the hour: 1; not filled: 2; place still taken: 0.

## What each change costs

|  | fills | net bps | t | take profit | worst bps |
|---|---|---|---|---|---|
| T5 as it was | 78 | +95.1 | 2.98 | 50 % | -871 |
| only fills with 10 contracts through | 76 | +90.0 | 2.76 | 49 % | -871 |
| and the take profit the same | 76 | +90.0 | 2.77 | 49 % | -871 |
| and the time exit at the next minute's lowest trade | 76 | +87.6 | 2.66 | 49 % | -871 |
| and one position per place (judged) | 76 | +87.6 | 2.66 | 49 % | -871 |

## The strict fills

|  | fills | net bps | t | take profit | worst bps |
|---|---|---|---|---|---|
| all | 76 | +87.6 | 2.66 | 49 % | -871 |
| first half | 59 | +106.3 | 2.66 | 56 % | -871 |
| second half | 17 | +22.5 | 0.47 | 24 % | -407 |
| BTC | 5 | +222.1 | 5.15 | 60 % | 84 |
| ETH | 28 | +46.3 | 0.88 | 39 % | -611 |
| SOL | 43 | +98.8 | 2.12 | 53 % | -871 |
| 4% | 66 | +56.9 | 1.56 | 41 % | -871 |
| 7% | 9 | +290.0 | n/a | 100 % | 290 |
| 10% | 1 | +290.0 | n/a | 100 % | 290 |
| all, 20 bps a round trip | 76 | +77.6 | 2.35 | 49 % | -881 |
| all, 1 contract through | 78 | +92.6 | 2.86 | 50 % | -871 |
| all, 50 contracts through | 71 | +72.1 | 2.08 | 45 % | -871 |

Separate days with a fill: 37 (T5: 37); t over the day sums 1.97 (T5: 2.16); the best day's share of the sum 22 %.

Through the bid in T5's fill minute: median 408 contracts in 49 trades, smallest 4 in 1; under 10 contracts in 3 of 78. The reference close was more than a minute old at 3 bids, at most 11 minutes.

|  | T5 fills | T5 net bps | strict fills | strict net bps |
|---|---|---|---|---|
| both venues | 54 | +13.9 | 54 | +10.6 |
| the perps only | 24 | +277.8 | 22 | +276.6 |

## What follows

Stands: the rule on more of these perps (T13) may be proposed again; still no order, and the open permission question first.
