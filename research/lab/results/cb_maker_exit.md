# cb_maker_exit (T1): S1's stink bids at Coinbase's fees with a resting time exit

Pre-registered in `results/cb_maker_exit_prereg.md` (committed before the code). Code: `lab.experiments.cb_maker_exit`,
tests `tests/test_cb_maker_exit.py`. Paper only, history only: no book, job, executor or rule of C1 changed. The part
below the marker is generated.

Run 2026-12-09 on the VPS, once, in the lab image under the heavy lock, on the lake's Binance minutes cut at
2026-12-01; the trial was written to the server's registry before the first minute was loaded.

## Reading

**Fail, on the last block only, as the pre-registration said it probably would.** Resting the time exit helps a
little and does not save the rule at Coinbase's fees.

- The resting exit beats the market exit by 3.7 bps a fill (31.7 against 28.0 pooled; in every block). 83 % of the
  time exits fill resting; the 30 that do not lose 104 bps against the resting price while they wait, which takes
  back about half of the fee saved.
- The last block is -36.3 bps a fill (market exit -47.1): S1's gross there is 19 to 23 bps, under any Coinbase round
  trip. The pooled +31.7 comes from 2022 to 2024.
- On Pythia's mid schedule the rule is about flat (+2.1), on intro clearly negative (-41.4). The DSR per fill is 0.000
  over 7,729 trials: no edge left to deflate.
- C1's own Coinbase minutes since 2026-12-03 (13 fills, reported only): 83.3 bps a fill resting against 73.6 at
  market. One cascade, no evidence either way.
- What follows: C1 keeps its market time exit and runs on paper unchanged; no second paper book.

<!-- generated below by lab.experiments.cb_maker_exit; edit above this line only -->

Binance spot 1 minute candles of BTC, ETH and SOL, minutes open before 2026-12-01; judged fills 2022-12-01 to 2026-11-30. Costs judged at the owner's rates (maker 0.25 %, taker 0.50 %) plus 3 bps; the time exit rests 60 minutes at the 6 hour close, then goes at market. One trial, `hand:cb_maker_exit:rule`.

**Verdict: FAIL**

| rule | value | pass |
|---|---|---|
| at least 50 fills | 346 | yes |
| mean net per fill above 20 bps | 31.7 | yes |
| at least 3 of 4 blocks positive | 3 | yes |
| last block (Y4) mean net per fill above 0 bps | -36.3 | no |
| book drawdown below 15% | 4.1% | yes |
| mean net per fill above the market time exit's | 3.7 | yes |

Book drawdown 4.1% (deepest on 2026-02-05), equity at the end 100.95 USD of 90.

## Blocks (judged, the owner's rates)

|  | fills | net bps a fill | gross bps | P&L USD | take profit | worst bps | t |
|---|---|---|---|---|---|---|---|
| Y1 2022-12 to 2023-11 | 92 | 69.6 | 125.4 | 6.41 | 51% | -948 | 2.84 |
| Y2 2023-12 to 2024-11 | 111 | 35.8 | 91.5 | 3.98 | 54% | -1383 | 1.18 |
| Y3 2024-12 to 2025-11 | 101 | 20.7 | 74.7 | 2.09 | 49% | -1392 | 0.61 |
| Y4 2025-12 to 2026-11 | 42 | -36.3 | 19.1 | -1.52 | 31% | -823 | -0.84 |
| pooled | 346 | 31.7 | 86.8 | 10.95 | 49% | -1392 | 1.95 |

## Baseline: S1's market time exit at the same rates (C1's rule)

|  | fills | net bps a fill | gross bps | P&L USD | take profit | worst bps | t |
|---|---|---|---|---|---|---|---|
| Y1 2022-12 to 2023-11 | 92 | 68.4 | 133.7 | 6.30 | 51% | -973 | 2.80 |
| Y2 2023-12 to 2024-11 | 111 | 34.4 | 98.9 | 3.82 | 54% | -1425 | 1.07 |
| Y3 2024-12 to 2025-11 | 101 | 15.2 | 81.0 | 1.53 | 49% | -1417 | 0.44 |
| Y4 2025-12 to 2026-11 | 42 | -47.1 | 23.2 | -1.98 | 31% | -848 | -1.06 |
| pooled | 346 | 28.0 | 93.7 | 9.67 | 49% | -1425 | 1.67 |

## The time exits

177 time exits in the judged window: 147 filled resting (83%), 30 went at market after 60 minutes, on average -104.4 bps against the resting price. Exits by kind: tp 169, rest 147, fallback 30, end 0, time 0. Fills that differ between the two runs (a resting exit can delay a level's next bid): 2.

## Other fee schedules (reported, not judged; net bps a fill, judged window)

| schedule | maker / taker | resting | market | resting, fees only | market, fees only |
|---|---|---|---|---|---|
| owner | 0.25 / 0.50 % | 31.7 | 28.0 | 34.7 | 31.0 |
| mid | 0.40 / 0.60 % | 2.1 | 0.5 | 5.1 | 3.5 |
| intro | 0.60 / 1.20 % | -41.4 | -60.0 | -38.4 | -57.0 |

## Coins and levels (reported, not judged)

|  | fills | net bps a fill | gross bps | P&L USD | take profit | worst bps | t |
|---|---|---|---|---|---|---|---|
| BTC | 32 | 84.3 | 139.6 | 2.70 | 56% | -856 | 1.78 |
| ETH | 101 | -4.9 | 50.6 | -0.49 | 41% | -1135 | -0.16 |
| SOL | 213 | 41.1 | 96.1 | 8.75 | 52% | -1392 | 1.94 |
| 4% | 279 | -3.8 | 51.8 | -1.05 | 39% | -1392 | -0.20 |
| 7% | 47 | 151.3 | 204.8 | 7.11 | 85% | -1083 | 3.83 |
| 10% | 20 | 244.6 | 297.6 | 4.89 | 95% | 199 | 101.52 |

## Before the judged window (reported, not judged)

|  | fills | net bps a fill | gross bps | P&L USD | take profit | worst bps | t |
|---|---|---|---|---|---|---|---|
| before | 1002 | 20.7 | 74.7 | 20.70 | 66% | -2828 | 1.59 |

DSR per fill (step 2's way, daily clock; reported): 0.000 over 7,729 trials, 0.000 over the hand family (2,608); Sharpe per fill 0.105 against the bar 0.408.

C1's Coinbase minutes from 2026-12-03 (reported only): resting exit 13 fills, 83.3 bps net a fill (tp 8, rest 5); market exit 13 fills, 73.6 bps net a fill (tp 8, time 5).

## What follows

Fail: the idea ends here; C1 keeps its market time exit. No level, coin, wait, price or fee is tried after these numbers.
