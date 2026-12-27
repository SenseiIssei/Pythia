# Young against old perps of equal volatility: result

Pre-registered in `results/perp_age_prereg.md` (committed first). Code: `lab.experiments.perp_age`, the second program
`lab.experiments.perp_age_check`, tests `tests/test_perp_age.py`. The tables below the marker are generated.

## Reading

**Fail on all seven bars, the idea ends.** Short young against long old perps lost 272 bps of one leg's notional a month at 40 bps a pair
(t -0.89, 40 months from 2023-02 to 2026-05, 387 pairs). Before costs it already loses 232.

- **The typical pair is right, the average is not.** 55 % of the pairs win and the median pair makes +193 bps net, but 7 of 387 shorts lost
  more than their whole notional. A short in a young coin gains at most 100 % and has no floor; the registration named this as the risk.
- **One pair decides the size, not the sign.** LAB rose from 1.99 to 15.43 USD in the last month (2026-05), and its short also paid 137 % of
  the entry in funding: -84,610 bps for the pair, -9,352 for the month, which takes the equity from 0.63 to 0.04. The bars and settlements were
  looked at again and are as stored. Without that pair the mean is still -63 bps, without that month -40.
- **Matching did what it should.** The young coin's volatility is 1.06 times the old one's in the median, and the book leans neither on the
  low-volatility book (beta -0.16) nor much on BTC (+0.25). What is left after both is -299 bps (t -0.82), so nothing was hidden behind them.
- **It is not stable.** 2023 made +348 bps a month, 2024 -34, 2025 -289, 2026 -2,169. By the end of 2025 the equity stood at 0.77 of its
  start, before LAB. 19 of 40 months won.
- **Funding does not pay for the risk**: both legs together cost 30 bps a month.
- **Limits.** The archive starts in 2020, so 2022 could not trade and the judged span is 40 months. The monthly spread is wide (1,926 bps), so the
  mean's standard error is about 305 bps: this does not prove that age has no small effect, only that this rule does not earn it. The perp's age
  is not the token's; 14 pairs hold a ticker that was halted, reissued or relisted (BNX, ICP, PUMP). Fills at the daily close at 10 bps a side are generous for a
  coin that multiplies in a month, and a real account would have been liquidated on the way.

**Checked after the run.** The second program reads the raw files on its own and gives all 387 pairs with their net again, none differs, and the
same mean. The low-volatility book equals `m4_residual`'s construction on today's panel exactly; its Sharpe at 41 bps is as published for 2024 and 2025
(0.97 and 2.28 against 0.95 and 2.30), but 1.14 and -0.15 against 0.69 and -0.51 for 2022 and 2023, because the stored panel has been rebuilt since.
The medians, the counts of winners and the means without a pair or a month are read from the stored results after the run and decide nothing.
No other age, distance, hold or stop was computed.

<!-- generated below by lab.experiments.perp_age; edit above this line only -->

Generated 2026-12-27T10:17:54+00:00. Binance USDT perps, daily bars and funding before 2026-07-01; decisions 2022-01 to 2026-05.

One trial, `hand:perp_age:rule`; R5's pool 8,095.

**Verdict: FAIL** (40 bps a pair and month, bps of one leg's notional, 40 months, 387 pairs).

| bar | value | holds |
|---|---|---|
| (a) mean net above 100 bps a month | -272 bps | no |
| (b) t over the months above 2.5 | -0.89 | no |
| (c) both halves above 0 | -37 bps / -508 bps | no |
| (d) mean above 0 at 80 bps | -312 bps | no |
| (e) left after BTC and low volatility above 0, t above 1.5 | -299 bps, t -0.82 | no |
| (f) largest fall under 25 % | 97.8% | no |
| (g) mean above 0 without the three best months | -489 bps | no |

`lab.leak` on the choice of pairs: clean, 40 runs at 10 cuts. The equity ends at 0.041 of its start. With the cash months as 0 the mean is -206 bps. DSR of the daily series over the pool 0.000 (higher is better, pass at 0.95).

## What it is made of (not judged, means a month in bps)

| short leg, price | long leg, price | short leg, funding | long leg, funding | costs | net |
|---|---|---|---|---|---|
| +14 | -216 | -8 | -23 | -40 | -272 |

## BTC and the low-volatility book (monthly OLS)

| on | left, bps a month | beta BTC | beta low vol | R2 |
|---|---|---|---|---|
| both (judged) | -299 (t -0.82) | +0.25 (se 0.23) | -0.16 (se 0.44) | 0.04 |
| BTC alone | -363 | +0.26 |  | 0.03 |
| low volatility alone | -188 |  | -0.22 | 0.01 |

## Years

| year | months | won | mean net bps | sum, bps |
|---|---|---|---|---|
| 2023 | 11 | 6 | +348 | +3,830 |
| 2024 | 12 | 5 | -34 | -412 |
| 2025 | 12 | 6 | -289 | -3,469 |
| 2026 | 5 | 2 | -2,169 | -10,846 |

## The pairs

Median distance 0.47; the young coin's volatility over the old one's: median 1.060, from 0.77 to 1.33. Hyperliquid listed 78% of the chosen legs on the decision day (young 83%, old 73%) and both legs of 69% of the pairs.

14 pairs hold a restarted ticker (BNX, ICP, PUMP), 4 ended early, 0 were not opened; 0 held leg days have no stored settlement.

|  | month | short | long | short leg | long leg | funding | net bps | closed |
|---|---|---|---|---|---|---|---|---|
| worst | 2026-05 | LAB (196 d) | ENJ (2,040 d) | -673.9% | -35.2% | -136.5% | -84,610 | 2026-06-02 |
| worst | 2024-02 | 1000PEPE (272 d) | CRV (1,248 d) | -371.0% | +49.9% | +7.3% | -31,419 | 2024-03-02 |
| worst | 2026-02 | PIPPIN (373 d) | AXS (1,899 d) | -216.3% | -26.0% | +38.7% | -20,395 | 2026-03-02 |
| worst | 2023-12 | SEI (106 d) | RUNE (1,183 d) | -163.4% | -19.4% | +3.3% | -17,988 | 2024-01-02 |
| worst | 2025-04 | FARTCOIN (102 d) | API3 (1,134 d) | -172.3% | -9.6% | +8.8% | -17,347 | 2025-05-02 |
| best | 2023-06 | STX (100 d) | BCH (1,247 d) | -13.8% | +160.4% | +3.9% | +15,005 | 2023-07-02 |
| best | 2023-12 | WLD (130 d) | TRB (1,184 d) | -40.0% | +109.2% | +57.1% | +12,588 | 2024-01-02 |
| best | 2026-04 | SIGN (338 d) | FLOW (1,511 d) | +54.9% | +42.6% | -8.6% | +8,847 | 2026-05-02 |

## Months

| month | pairs | short leg | long leg | funding | net bps | BTC | low vol |
|---|---|---|---|---|---|---|---|
| 2023-02 | 6 | +5.6% | +6.2% | -0.90% | +1,047 | -0.2% | -0.5% |
| 2023-03 | 5 | +18.9% | -11.4% | -0.72% | +637 | +20.1% | +4.7% |
| 2023-04 | 10 | +2.2% | -7.0% | +0.03% | -508 | +1.8% | +5.0% |
| 2023-05 | 8 | +15.6% | -6.1% | -0.37% | +875 | -5.0% | +2.7% |
| 2023-06 | 8 | +9.2% | +16.4% | +0.17% | +2,540 | +12.4% | +11.0% |
| 2023-07 | 10 | +5.1% | -8.9% | +0.20% | -394 | -4.7% | +5.3% |
| 2023-08 | 10 | +21.9% | -17.0% | +0.10% | +464 | -11.4% | +5.0% |
| 2023-09 | 10 | -0.7% | +11.1% | +0.25% | +1,032 | +6.3% | -12.5% |
| 2023-10 | 10 | -17.4% | +11.2% | -0.16% | -679 | +27.2% | -7.5% |
| 2023-11 | 10 | -24.7% | +22.0% | -0.02% | -310 | +12.9% | +7.7% |
| 2023-12 | 10 | -54.8% | +39.6% | +6.90% | -874 | +14.1% | -13.6% |
| 2024-01 | 10 | +0.5% | -23.1% | +0.22% | -2,283 | -4.0% | +8.6% |
| 2024-02 | 10 | -60.8% | +37.8% | +0.75% | -2,262 | +43.7% | +8.6% |
| 2024-03 | 10 | +1.4% | -0.8% | +1.41% | +166 | +5.6% | -3.4% |
| 2024-04 | 10 | +23.1% | -23.6% | -0.18% | -108 | -9.9% | -0.1% |
| 2024-05 | 10 | -10.4% | +3.9% | +0.14% | -686 | +14.9% | -11.6% |
| 2024-06 | 10 | +27.3% | -19.7% | -0.15% | +707 | -8.4% | +14.1% |
| 2024-07 | 10 | +16.4% | -21.2% | -0.99% | -622 | -1.0% | +5.6% |
| 2024-08 | 10 | +19.1% | -9.9% | -1.76% | +709 | -3.9% | +3.7% |
| 2024-09 | 10 | -4.9% | +4.3% | -0.87% | -187 | +2.6% | -5.5% |
| 2024-10 | 10 | +1.2% | -5.7% | -0.24% | -510 | +14.4% | +4.1% |
| 2024-11 | 10 | -50.7% | +80.3% | +0.94% | +3,014 | +38.2% | +12.3% |
| 2024-12 | 10 | +22.4% | -5.2% | -0.23% | +1,650 | +1.1% | +0.8% |
| 2025-01 | 10 | +38.1% | -26.8% | -1.13% | +979 | +0.7% | +10.7% |
| 2025-02 | 10 | +3.6% | -1.2% | -0.48% | +160 | -3.5% | +7.7% |
| 2025-03 | 10 | +41.3% | -29.1% | -0.86% | +1,092 | -12.5% | -4.0% |
| 2025-04 | 10 | -39.6% | +15.1% | +0.57% | -2,436 | +17.4% | +0.7% |
| 2025-05 | 10 | -13.1% | +7.9% | -1.38% | -704 | +9.3% | +5.0% |
| 2025-06 | 10 | +10.6% | -14.0% | +0.51% | -330 | +2.8% | +9.6% |
| 2025-07 | 10 | -2.7% | +7.5% | +0.54% | +487 | +3.4% | +5.1% |
| 2025-08 | 10 | +0.9% | +4.6% | -0.27% | +489 | -1.2% | +6.6% |
| 2025-09 | 10 | -14.8% | -0.8% | +0.55% | -1,538 | +8.4% | +12.5% |
| 2025-10 | 10 | +11.7% | -29.4% | -0.60% | -1,874 | -8.3% | +9.3% |
| 2025-11 | 10 | +29.9% | -33.5% | +0.34% | -363 | -17.4% | +9.2% |
| 2025-12 | 10 | +13.5% | -5.8% | -1.60% | +569 | -1.4% | -0.6% |
| 2026-01 | 10 | +24.1% | -24.4% | +0.44% | -23 | -12.5% | +11.3% |
| 2026-02 | 10 | -13.0% | -17.5% | +3.62% | -2,726 | -12.6% | -1.1% |
| 2026-03 | 10 | +9.1% | -6.0% | -1.06% | +160 | -2.8% | +11.3% |
| 2026-04 | 10 | +2.6% | +11.2% | -2.41% | +1,094 | +17.6% | +4.0% |
| 2026-05 | 10 | -61.9% | -17.6% | -13.60% | -9,352 | -15.2% | +11.2% |

## The count

40 of 53 decision months have at least 5 pairs (36 needed).

| month | eligible | young | old | pairs |
|---|---|---|---|---|
| 2022-01 | 100 | 72 | 0 | 0 |
| 2022-02 | 100 | 64 | 0 | 0 |
| 2022-03 | 84 | 51 | 0 | 0 |
| 2022-04 | 85 | 45 | 0 | 0 |
| 2022-05 | 100 | 36 | 0 | 0 |
| 2022-06 | 100 | 37 | 0 | 0 |
| 2022-07 | 100 | 32 | 0 | 0 |
| 2022-08 | 100 | 32 | 0 | 0 |
| 2022-09 | 100 | 27 | 0 | 0 |
| 2022-10 | 100 | 18 | 0 | 0 |
| 2022-11 | 100 | 20 | 0 | 0 |
| 2022-12 | 100 | 22 | 0 | 0 |
| 2023-01 | 100 | 24 | 7 | 2 |
| 2023-02 | 100 | 25 | 18 | 6 |
| 2023-03 | 100 | 23 | 17 | 5 |
| 2023-04 | 100 | 16 | 18 | 10 |
| 2023-05 | 100 | 18 | 18 | 8 |
| 2023-06 | 100 | 27 | 19 | 8 |
| 2023-07 | 100 | 27 | 22 | 10 |
| 2023-08 | 100 | 28 | 30 | 10 |
| 2023-09 | 100 | 28 | 29 | 10 |
| 2023-10 | 100 | 26 | 38 | 10 |
| 2023-11 | 100 | 24 | 43 | 10 |
| 2023-12 | 100 | 28 | 41 | 10 |
| 2024-01 | 100 | 28 | 41 | 10 |
| 2024-02 | 100 | 33 | 41 | 10 |
| 2024-03 | 100 | 32 | 36 | 10 |
| 2024-04 | 100 | 33 | 37 | 10 |
| 2024-05 | 100 | 37 | 39 | 10 |
| 2024-06 | 100 | 41 | 33 | 10 |
| 2024-07 | 100 | 42 | 33 | 10 |
| 2024-08 | 100 | 44 | 33 | 10 |
| 2024-09 | 100 | 43 | 34 | 10 |
| 2024-10 | 100 | 42 | 32 | 10 |
| 2024-11 | 100 | 39 | 32 | 10 |
| 2024-12 | 100 | 34 | 39 | 10 |
| 2025-01 | 100 | 30 | 43 | 10 |
| 2025-02 | 100 | 27 | 34 | 10 |
| 2025-03 | 100 | 28 | 35 | 10 |
| 2025-04 | 100 | 38 | 33 | 10 |
| 2025-05 | 100 | 38 | 32 | 10 |
| 2025-06 | 100 | 43 | 32 | 10 |
| 2025-07 | 100 | 37 | 36 | 10 |
| 2025-08 | 100 | 32 | 35 | 10 |
| 2025-09 | 100 | 34 | 34 | 10 |
| 2025-10 | 100 | 28 | 31 | 10 |
| 2025-11 | 100 | 21 | 34 | 10 |
| 2025-12 | 100 | 28 | 38 | 10 |
| 2026-01 | 100 | 29 | 37 | 10 |
| 2026-02 | 100 | 34 | 41 | 10 |
| 2026-03 | 100 | 33 | 41 | 10 |
| 2026-04 | 100 | 41 | 37 | 10 |
| 2026-05 | 100 | 40 | 41 | 10 |

## What follows

A bar fails: the idea ends here. No second age limit, distance or hold is tried.
