# cb_eurc_t2 (T2): EURC-USDC against Coinbase's own euro rate

Pre-registered in `results/cb_eurc_t2_prereg.md` (committed before the code). Code: `lab.experiments.cb_eurc_t2`,
tests `tests/test_cb_eurc_t2.py`. Paper only, history only, no order. The part below the marker is generated.

Run 2026-12-09 on the VPS, once, in the lab image under the heavy lock; the trial was written to the server's registry
before the first candle was fetched.

## Reading

**Fail: too few chances and not told apart from luck. The peg holds too tightly for a book to live on its slips.**

- EURC in euros by Coinbase's own rate sat within 2.9 bps of 1 in 99 % of the year's minutes (median 0.7 bps); only
  65 minutes reached 10 bps, and they made 20 round trips, not the 30 the test asked for.
- At 0 % fee the trips earned 5.3 bps each, nearly all from the deviation closing (6.5 bps; the euro's own move cost
  0.7), but t is 1.96 and the first half earned 1.2 bps a trip; a minute late 1.8 bps.
- Even if it passed, it is small: about 1 USD a year on a 100 USD book at 0 % fee. At the owner's maker 0.25 % every
  trip loses about 20 bps.
- Coinbase returned a candle for every minute of both pairs (525,600 each), so quiet minutes carry a close without a
  trade behind it; the rare 10 bps minutes may partly be such stale prints, which would make the true result worse.
- What follows: the idea ends; no paper book, no question about the pair's fee needed.

<!-- generated below by lab.experiments.cb_eurc_t2; edit above this line only -->

Coinbase Exchange's public 1 minute candles, fetched once: EURC-USDC 525,600 minutes (2025-12-01T00:00:00Z to 2026-11-30T23:59:00Z); USDC-EUR 525,600 minutes (2025-12-01T00:00:00Z to 2026-11-30T23:59:00Z); 525,600 minutes in both. dev = EURC-USDC x USDC-EUR - 1. One trial, `hand:cb_eurc_t2:rule`.

|dev| in bps: median 0.70, 1st percentile 0.01, 99th 2.89; mean dev -0.03 bps; 65 minutes at 10 bps or more.

**Verdict: FAIL** (at 0 % fee plus half a tick)

| rule | value | pass |
|---|---|---|
| at least 30 round trips | 20 | no |
| mean net gain per round trip above 2 bps | 5.27 | yes |
| both halves with a positive net gain sum | 2 | yes |
| t statistic above 2 | 1.96 | no |
| one minute late, mean net gain above 0 | 1.77 | yes |

## Fee 0.00 % plus half a tick

|  | round trips | mean bps | sum bps | t | hold mean (min) | hold max (min) | from the deviation (bps) | from the euro (bps) |
|---|---|---|---|---|---|---|---|---|
| all | 20 | 5.27 | 105.5 | 1.96 | 7 | 34 | 6.49 | -0.72 |
| one minute late | 20 | 1.77 | 35.3 | 1.12 | 7 | 34 | 2.38 | -0.11 |
| H1 2025-12 to 2026-05 | 9 | 1.24 | 11.1 | 0.45 | 9 | 34 | 3.15 | -1.41 |
| H2 2026-06 to 2026-11 | 11 | 8.58 | 94.4 | 2.04 | 6 | 21 | 9.23 | -0.16 |

On a 100 USD book: +1.05 USD a year.

## Fee 0.25 % plus half a tick

|  | round trips | mean bps | sum bps | t | hold mean (min) | hold max (min) | from the deviation (bps) | from the euro (bps) |
|---|---|---|---|---|---|---|---|---|
| all | 20 | -19.73 | -394.5 | -7.32 | 7 | 34 | 6.49 | -0.72 |
| one minute late | 20 | -23.23 | -464.7 | -14.70 | 7 | 34 | 2.38 | -0.11 |
| H1 2025-12 to 2026-05 | 9 | -23.76 | -213.9 | -8.68 | 9 | 34 | 3.15 | -1.41 |
| H2 2026-06 to 2026-11 | 11 | -16.42 | -180.6 | -3.90 | 6 | 21 | 9.23 | -0.16 |

On a 100 USD book: -3.95 USD a year.

## What follows

Fail: the idea ends here; no threshold, exit, pair, window or cost is tried after these numbers.
