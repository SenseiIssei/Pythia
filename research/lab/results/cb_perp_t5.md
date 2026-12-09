# cb_perp_t5 (T5): S1's stink bids on Coinbase's US perp-style futures, paper only

Pre-registered in `results/cb_perp_t5_prereg.md` (committed before the code). Code: `lab.experiments.cb_perp_t5`,
tests `tests/test_cb_perp_t5.py`. Paper only, history only, no order. Whether the owner may trade these futures from
Germany is not settled; nothing here answers that. The part below the marker is generated.

## Reading

PASS on the arithmetic, and only on the arithmetic. At 10 bps a round trip the perps give 78 fills at +95.1 bps net a fill (t 2.98), both halves positive and a drawdown of 1.6 %; at 20 bps still +85.1 (t 2.67). Whether the owner may trade these futures from Germany is as open as before; this result does not touch it.

Four things make it weaker than the verdict line reads:

1. The window is short (2025-07-18 to 2026-11-30, the perps' first minute to the end), and the second half carries little: 17 fills, +24.8 bps, t 0.52, 24 % take profit. The first half, with 61 fills, makes almost all of it.
2. The edge over spot comes from the perps' own minutes. On the 54 fills both venues share, the gross is +23.9 bps on the perps against +4.0 on Binance, and 24 fills happen only on the perps. The perps trade thinly (SOL has a candle in 442,926 of the window's minutes, about 60 %), so a low or a high in a thin minute can be a single small trade. The 0.2 % through rule and the 3 bps adverse selection allowance may not be enough for such minutes; a real resting order might not have been filled there, or the take profit not reached.
3. The sizes do not exist at S1's scale. One contract a level for all three coins is 2,815 USD notional and 748 USD overnight margin; the +7.42 USD on the unlevered 90 USD book is a rate, not something an account of that size could earn.
4. Funding is not modelled. At the rates seen (a few millionths an hour) and holds of at most 6 hours it is small, but it is not zero.

At spot's eu_entry fees the same fills give +42.6 bps with t 1.29 and only one positive half, so the pass rests on the promotional 0.02 % futures fee staying.

Added 2026-12-09: T12 (`results/cb_tape_t12.md`) looked the 78 fills up in the venue's own trades. 76 are confirmed with
10 contracts or more, +87.6 bps at 10 bps a round trip; point 2's doubt about single prints is answered. 91 % of the
sum comes from 22 fills only the perps had, 21 of them before 2026-02-04.

<!-- generated below by lab.experiments.cb_perp_t5; edit above this line only -->

Coinbase Derivatives' public 1 minute candles, fetched once, 2025-07-18T22:00:00Z to 2026-11-30T23:59:00Z (halves split at 2026-03-25T22:59:00Z): BIP-20DEC30-CDE 625,647 minutes; ETP-20DEC30-CDE 594,434 minutes; SLP-20DEC30-CDE 442,926 minutes. The twin: Binance spot's minutes of the same coins and window. S1's rule unchanged. One trial, `hand:cb_perp_t5:rule`.

**Verdict: PASS** (the perps' minutes, 10 bps a round trip)

| rule | value | pass |
|---|---|---|
| at least 30 fills | 78 | yes |
| mean net per fill above 0 with t above 2 | 95.09 | yes |
| both halves with a positive net P&L sum | 2 | yes |
| book drawdown below 15% | 0.02 | yes |

90 USD book (unlevered): drawdown 1.6 % (deepest on 2025-12-18), equity at the end 97.42 USD, +5.41 USD a year.

Fill match (coin, level, hour): 54 on both, 24 only on the perps, 11 only on Binance; gross per matched fill +23.9 bps on the perps against +4.0 on Binance.

| costs | perp fills | perp net bps | t | halves positive | Binance fills | Binance net bps |
|---|---|---|---|---|---|---|
| 10 bps a round trip | 78 | +95.1 | 2.98 | 2 | 65 | +37.9 |
| 20 bps a round trip | 78 | +85.1 | 2.67 | 2 | 65 | +27.9 |
| spot eu_entry (0.25 % maker, 0.50 % taker) | 78 | +42.6 | 1.29 | 1 | 65 | -17.1 |

## What one contract a level would tie up (prices seen 2026-12-09)

| coin | contract | notional USD | overnight margin USD | funding an hour |
|---|---|---|---|---|
| BTC | 0.01 | 488 | 103 | +0.0003 % |
| ETH | 0.1 | 145 | 35 | +0.0004 % |
| SOL | 5 | 305 | 112 | -0.0002 % |

All three levels of all three coins at once: 2,815 USD notional, 748 USD overnight margin; S1's 10 USD orders do not exist here.

## The perps' minutes, 10 bps a round trip

|  | fills | net bps | gross bps | t | take profit | net USD |
|---|---|---|---|---|---|---|
| all | 78 | +95.1 | +105.1 | 2.98 | 50 % | +7.42 |
| first half | 61 | +114.7 | +124.7 | 2.99 | 57 % | +7.00 |
| second half | 17 | +24.8 | +34.8 | 0.52 | 24 % | +0.42 |
| BTC | 5 | +222.6 | +232.6 | 5.21 | 60 % | +1.11 |
| ETH | 28 | +51.6 | +61.6 | 1.02 | 39 % | +1.44 |
| SOL | 45 | +108.0 | +118.0 | 2.40 | 56 % | +4.86 |
| 4% | 67 | +63.1 | +73.1 | 1.77 | 42 % | +4.23 |
| 7% | 9 | +290.0 | +300.0 | n/a | 100 % | +2.61 |
| 10% | 2 | +290.0 | +300.0 | n/a | 100 % | +0.58 |

## Binance's minutes, 10 bps a round trip

|  | fills | net bps | gross bps | t | take profit | net USD |
|---|---|---|---|---|---|---|
| all | 65 | +37.9 | +47.9 | 0.89 | 40 % | +2.46 |
| first half | 48 | +41.7 | +51.7 | 0.75 | 46 % | +2.00 |
| second half | 17 | +27.0 | +37.0 | 0.57 | 24 % | +0.46 |
| BTC | 6 | +255.7 | +265.7 | 7.45 | 83 % | +1.53 |
| ETH | 25 | -0.4 | +9.6 | -0.01 | 32 % | -0.01 |
| SOL | 34 | +27.5 | +37.5 | 0.44 | 38 % | +0.94 |
| 4% | 54 | -13.5 | -3.5 | -0.28 | 28 % | -0.73 |
| 7% | 6 | +290.0 | +300.0 | n/a | 100 % | +1.74 |
| 10% | 5 | +290.0 | +300.0 | n/a | 100 % | +1.45 |

## What follows

Pass: a note to the owner that the arithmetic works at the promotional rate, with the open permission question and the contract sizes said plainly; nothing more until that is settled.
