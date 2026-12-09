# cb_stinkbid_t6 (T6): S1's stink bids on Coinbase's own minutes

Pre-registered in `results/cb_stinkbid_t6_prereg.md` (committed before the code). Code: `lab.experiments.cb_stinkbid_t6`,
tests `tests/test_cb_stinkbid_t6.py`. Paper only, history only, no order. The part below the marker is generated.

## Reading

FAIL on one gate: the last year. Four of the five gates pass (333 fills, +33.6 bps net a fill at the owner's eu_entry fees with t 2.02, 3 of 4 years positive, drawdown 4.5 %), but 2025-12 to 2026-11 loses 45.8 bps a fill over 42 fills, with only 31 % reaching the take profit. The t of 2.02 sits right on the line, and the yearly means fall from +75.7 to +33.8, +28.1 and then below zero.

Coinbase's own minutes tell the same story as Binance's: 314 of Coinbase's 333 fills happen on Binance in the same coin, level and hour, and the net per fill is +33.6 bps on Coinbase against +31.0 on Binance. So the earlier Binance based S1 numbers were not an artifact of the venue; the fees are what decide. At S1's 9 bps the rule earns +87.4 bps a fill, at eu_entry +33.6, at mid +6.1 (t 0.37) and at intro it loses 54.4 bps.

In money the 90 USD book ends at 101.18 USD after four years, +2.79 USD a year. Most of the gross comes from the 7 % and 10 % levels (52 fills); the 4 % level carries 281 fills and is near zero after fees. That is an observation, not a variant: the pre-registration rules out trying another level, coin, fee or window after these numbers.

<!-- generated below by lab.experiments.cb_stinkbid_t6; edit above this line only -->

Coinbase Exchange's public 1 minute candles of BTC, ETH and SOL-USD, 2022-12-01 to 2026-11-30, fetched once: BTC 2,103,840 minutes (1 hours without a bid); ETH 2,103,840 minutes (1 hours without a bid); SOL 2,103,840 minutes (1 hours without a bid). The twin: Binance spot's minutes from the lake. S1's rule unchanged. One trial, `hand:cb_stinkbid_t6:rule`.

**Verdict: FAIL** (Coinbase's minutes, eu_entry (0.25 % maker, 0.50 % taker))

| rule | value | pass |
|---|---|---|
| at least 50 fills | 333 | yes |
| mean net per fill above 0 with t above 2 | 33.57 | yes |
| at least 3 of 4 years positive | 3 | yes |
| the last year's mean net per fill above 0 | -45.82 | no |
| book drawdown below 15% | 0.04 | yes |

90 USD book: drawdown 4.5 % (deepest on 2025-04-07), equity at the end 101.18 USD, +2.79 USD a year.

Fill match (coin, level, hour): 314 on both venues, 19 only on Coinbase, 32 only on Binance; gross per matched fill +89.2 bps on Coinbase against +76.9 on Binance.

| fees | Coinbase fills | Coinbase net bps | t | years positive | last year bps | Binance fills | Binance net bps |
|---|---|---|---|---|---|---|---|
| eu_entry (0.25 % maker, 0.50 % taker) | 333 | +33.6 | 2.02 | 3 | -45.8 | 346 | +31.0 |
| mid (0.40 / 0.60 %) | 333 | +6.1 | 0.37 | 3 | -72.4 | 346 | +3.5 |
| intro (0.60 / 1.20 %) | 333 | -54.4 | -3.15 | 0 | -140.0 | 346 | -57.0 |
| S1's 9 bps a round trip | 333 | +87.4 | 5.42 | 4 | +12.4 | 346 | +84.7 |

## Coinbase's minutes, eu_entry (0.25 % maker, 0.50 % taker)

|  | fills | net bps | gross bps | t | take profit | net USD |
|---|---|---|---|---|---|---|
| all | 333 | +33.6 | +96.4 | 2.02 | 49 % | +11.18 |
| Y1 2022-12 to 2023-11 | 91 | +75.7 | +137.5 | 3.06 | 53 % | +6.89 |
| Y2 2023-12 to 2024-11 | 104 | +33.8 | +95.6 | 1.01 | 53 % | +3.52 |
| Y3 2024-12 to 2025-11 | 96 | +28.1 | +91.1 | 0.88 | 48 % | +2.70 |
| Y4 2025-12 to 2026-11 | 42 | -45.8 | +21.4 | -1.01 | 31 % | -1.92 |
| BTC | 29 | +70.5 | +134.3 | 1.41 | 45 % | +2.04 |
| ETH | 97 | -25.0 | +40.5 | -0.76 | 38 % | -2.42 |
| SOL | 207 | +55.8 | +117.3 | 2.72 | 54 % | +11.56 |
| 4% | 281 | +4.5 | +69.2 | 0.24 | 41 % | +1.26 |
| 7% | 39 | +171.0 | +224.2 | 4.20 | 87 % | +6.67 |
| 10% | 13 | +250.0 | +300.0 | n/a | 100 % | +3.25 |

## Binance's minutes, eu_entry (0.25 % maker, 0.50 % taker)

|  | fills | net bps | gross bps | t | take profit | net USD |
|---|---|---|---|---|---|---|
| all | 346 | +31.0 | +93.7 | 1.85 | 49 % | +10.71 |
| Y1 2022-12 to 2023-11 | 92 | +71.4 | +133.7 | 2.93 | 51 % | +6.57 |
| Y2 2023-12 to 2024-11 | 111 | +37.4 | +98.9 | 1.17 | 54 % | +4.15 |
| Y3 2024-12 to 2025-11 | 101 | +18.2 | +81.0 | 0.52 | 49 % | +1.83 |
| Y4 2025-12 to 2026-11 | 42 | -44.1 | +23.2 | -0.99 | 31 % | -1.85 |
| BTC | 32 | +86.4 | +147.3 | 1.84 | 56 % | +2.76 |
| ETH | 101 | -12.7 | +52.1 | -0.39 | 41 % | -1.29 |
| SOL | 213 | +43.3 | +105.4 | 2.04 | 52 % | +9.23 |
| 4% | 279 | -5.7 | +59.4 | -0.30 | 39 % | -1.60 |
| 7% | 47 | +157.1 | +210.8 | 3.99 | 85 % | +7.38 |
| 10% | 20 | +246.3 | +297.6 | 67.32 | 95 % | +4.93 |

## What follows

Fail: C1 keeps recording as a measurement; the rule did not earn after the owner's fees on Coinbase's history, which weighs against arming `cb_live`. No level, coin, fee, window or variant is tried after these numbers.
