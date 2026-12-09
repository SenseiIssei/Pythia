# P3: resting bids on stablecoins below the peg

Pre-registration: `research/lab/results/depeg_bids_p3_prereg.md`. One trial, `hand:depeg_bids_p3:rule`. Binance spot 1 minute archives, quote USDT.

**Verdict: fail**

| rule | value | pass |
|---|---|---|
| at least 8 fills from at least 5 events | 105 / 51 | yes |
| net P&L incl. UST above 0 | +18.86 USD | yes |
| above 0 without the best event | +17.57 USD | yes |
| above 5% a year on 30 USD a coin tied | +1.2% | no |

105 fills, net +18.86 USD at 20 bps a round trip over 51.1 coin years of 30 USD tied: +1.2% a year. At 2 bps a side (Hyperliquid spot): +20.54 USD, +1.3% a year. Sold at 0.997: 100%. HLP for comparison (H1, a year's total): 2023 +100.6%, 2024 +52.0%, 2025 +18.7%, 2026 +9.8% (H1's totals for the span of each year).

| event | fills | levels | net USD (20 bps) | net USD (4 bps) | worst exit | days held (max) |
|---|---|---|---|---|---|---|
| BUSD 2021-04-18 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.0 |
| FDUSD 2025-04-02 | 3 | 0.985, 0.970, 0.950 | +0.83 | +0.88 | 0.9970 | 4.5 |
| FDUSD 2025-09-24 | 2 | 0.985, 0.970 | +0.36 | +0.39 | 0.9970 | 0.2 |
| FDUSD 2025-10-10 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 10.7 |
| SUSD 2020-12-11 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.0 |
| SUSD 2021-01-04 | 7 | 0.985, 0.970, 0.950 | +1.24 | +1.35 | 0.9970 | 0.3 |
| SUSD 2021-11-07 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 2.2 |
| SUSD 2021-11-17 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.0 |
| TUSD 2018-06-25 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.0 |
| TUSD 2019-04-02 | 2 | 0.985, 0.970 | +0.36 | +0.39 | 0.9970 | 0.3 |
| TUSD 2019-09-24 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.0 |
| TUSD 2020-03-12 | 2 | 0.985, 0.970 | +0.36 | +0.39 | 0.9970 | 0.0 |
| TUSD 2020-07-28 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.0 |
| TUSD 2021-01-29 | 5 | 0.985, 0.970, 0.950 | +1.20 | +1.28 | 0.9970 | 0.0 |
| TUSD 2021-02-12 | 5 | 0.985, 0.970 | +0.82 | +0.90 | 0.9970 | 0.0 |
| TUSD 2021-02-20 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.0 |
| TUSD 2021-02-28 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.0 |
| TUSD 2021-04-18 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.0 |
| TUSD 2023-03-11 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 1.1 |
| USD1 2025-12-15 | 3 | 0.985, 0.970, 0.950 | +0.83 | +0.88 | 0.9970 | 0.0 |
| USD1 2026-02-23 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.0 |
| USDC 2019-04-02 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.0 |
| USDC 2020-03-13 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.0 |
| USDC 2020-07-27 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.0 |
| USDC 2021-01-29 | 3 | 0.985, 0.970, 0.950 | +0.83 | +0.88 | 0.9970 | 0.0 |
| USDC 2021-04-18 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.0 |
| USDC 2021-12-04 | 3 | 0.985, 0.970, 0.950 | +0.83 | +0.88 | 0.9970 | 0.0 |
| USDC 2024-01-03 | 3 | 0.985, 0.970, 0.950 | +0.83 | +0.88 | 0.9970 | 0.0 |
| USDE 2025-10-10 | 3 | 0.985, 0.970, 0.950 | +0.83 | +0.88 | 0.9970 | 0.0 |
| USDE 2026-07-11 | 2 | 0.985, 0.970 | +0.36 | +0.39 | 0.9970 | 0.0 |
| USDE 2026-08-19 | 2 | 0.985, 0.970 | +0.36 | +0.39 | 0.9970 | 0.0 |
| USDE 2026-09-22 | 4 | 0.985, 0.970, 0.950 | +0.94 | +1.00 | 0.9970 | 0.0 |
| USDE 2026-10-30 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.0 |
| USDP 2019-04-02 | 2 | 0.985, 0.970 | +0.36 | +0.39 | 0.9970 | 0.5 |
| USDP 2020-03-12 | 3 | 0.985, 0.970 | +0.46 | +0.51 | 0.9970 | 0.0 |
| USDP 2021-01-30 | 5 | 0.985, 0.970, 0.950 | +1.04 | +1.12 | 0.9970 | 0.0 |
| USDP 2023-11-06 | 6 | 0.985, 0.970, 0.950 | +1.30 | +1.39 | 0.9970 | 0.0 |
| USDP 2024-01-03 | 2 | 0.985, 0.970 | +0.36 | +0.39 | 0.9970 | 0.0 |
| USDP 2025-11-14 | 2 | 0.985 | +0.20 | +0.24 | 0.9970 | 0.0 |
| USDP 2026-08-19 | 3 | 0.985, 0.970 | +0.46 | +0.51 | 0.9970 | 0.0 |
| USDP 2026-09-23 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.1 |
| USDS 2019-04-02 | 2 | 0.985, 0.970 | +0.36 | +0.39 | 0.9970 | 0.0 |
| USDS 2019-05-12 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.0 |
| USDS 2019-07-18 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.1 |
| USDS 2019-09-24 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.7 |
| USDS 2019-10-25 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 0.0 |
| USDS 2020-02-26 | 2 | 0.985 | +0.20 | +0.24 | 0.9970 | 1.9 |
| USDS 2020-03-20 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 1.5 |
| USDS 2020-04-05 | 1 | 0.985 | +0.10 | +0.12 | 0.9970 | 16.0 |
| USDS 2026-04-14 | 2 | 0.985, 0.970 | +0.36 | +0.39 | 0.9970 | 0.0 |
| USDS 2026-09-02 | 2 | 0.985 | +0.20 | +0.24 | 0.9970 | 0.0 |

| coin | data | fills | net USD |
|---|---|---|---|
| USDC | 2018-12-15 to 2026-10-31 | 13 | +2.91 |
| FDUSD | 2023-07-26 to 2026-10-31 | 6 | +1.30 |
| TUSD | 2018-05-31 to 2026-10-31 | 21 | +3.45 |
| USDP | 2018-10-04 to 2026-09-24 | 24 | +4.29 |
| BUSD | 2019-09-20 to 2023-12-15 | 1 | +0.10 |
| USDE | 2025-09-09 to 2026-10-31 | 12 | +2.59 |
| USD1 | 2025-05-22 to 2026-10-31 | 4 | +0.94 |
| XUSD | 2025-03-19 to 2026-10-31 | 0 | +0.00 |
| SUSD | 2020-12-04 to 2022-04-11 | 10 | +1.55 |
| USDS | 2019-02-14 to 2026-10-31 | 14 | +1.74 |
| BFUSD | 2025-08-13 to 2026-10-31 | 0 | +0.00 |
| UST | 2021-12-24 to 2026-10-31 | 0 | +0.00 |

| level | fills | net USD |
|---|---|---|
| 0.985 | 68 | +6.92 |
| 0.970 | 26 | +6.72 |
| 0.950 | 11 | +5.22 |

The quote is USDT: a USDT premium shows as a discount of the other coin. Fills assume the whole 10 USD at the bid once the low is 0.1 % through. Binance is data only: a live version would run where the owner can trade from Germany (Hyperliquid spot USDT0/USDC, Kraken's stablecoin pairs against USD and EUR).
## Notes after the run (no rule changed)

- UST has no fill, by the peg rule: on 2022-05-07 its low reached 0.9857 at 22:00 UTC (the 0.985 bid needed 0.98402)
  and it never closed an hour at 0.995 again before the collapse from 2022-05-09, so no bid stood in the default. A
  slightly deeper wick on 05-07 would have filled up to three levels and lost about 30 USD, more than the whole
  record's gain. The rule's protection here was narrow.
- Several coins fill in the same hours (2019-04-02, 2020-03-12/13, 2021-01-29, 2021-04-18, 2024-01-03): those look
  like moves of the USDT quote (a USDT premium), not depegs of the coins; the record mixes both.
- Every fill was sold at 0.997, most within the same day: the gain per fill is fixed by the levels (+1.0 % to +4.7 %
  gross), the yield on tied capital stays small because fills are rare (105 in 51 coin years).
