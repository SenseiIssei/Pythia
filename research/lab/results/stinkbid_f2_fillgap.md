# F2's fill gap: replay and explanation

Pre-registered in `stinkbid_f2_fillgap_prereg.md`. Window 2026-12-07 to 2026-12-21 UTC (F2's start 2026-12-07, recomputed by the prereg's rule: 2026-12-07). S1's rule unchanged, X17's arguments, on the stored minutes; no download, no trial.

**Cause: (a) a quiet market.**

- Replay on the stored Hyperliquid minutes against F2's fills.csv: match yes (2 replayed, 2 in the book; only in the replay [], only in the book [], another exit []); 1 in the first 12 days.
- Binance spot minutes of the same coins and hours: 2 fills against Hyperliquid's 2; the median coin's deepest drop below the last hour's close -3.0 % on Hyperliquid, -3.1 % on Binance.
- X17's history (2.92 fills a day): 12-day windows with at most 1 fill 5.24% rolling (1450 windows), 3.08% by 7-day block bootstrap; 14-day windows with at most 2 fills 6.01% rolling, 3.30% bootstrap (bootstrap 5th / 50th / 95th percentile 3 / 29 / 119 fills).
- F1 (BTC, ETH, SOL on Hyperliquid) by day: 2026-12-03 1, 2026-12-04 9, 2026-12-05 5; inside F2's window 0. Binance replay of the 17 coins over 2026-12-01 to 2026-12-07 (before F2's start and its recording): 78 fills (2026-12-03 12, 2026-12-04 48, 2026-12-05 18).

## Per coin (window)

| coin | hours HL / BN | deepest drop HL | deepest drop BN | hours reaching 4 / 7 / 10 % HL | BN | fills 4 / 7 / 10 % HL | BN | close HL / BN | missing minutes HL |
|---|---|---|---|---|---|---|---|---|---|
| AAVE | 336 / 336 | -3.0 % | -3.3 % | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0.9993 | 0 |
| ADA | 336 / 336 | -2.7 % | -2.8 % | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0.9993 | 0 |
| ATOM | 336 / 336 | -2.0 % | -2.1 % | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0.9985 | 0 |
| AVAX | 336 / 336 | -3.0 % | -3.1 % | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0.9994 | 0 |
| BCH | 336 / 336 | -2.5 % | -2.7 % | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0.9991 | 0 |
| DOGE | 336 / 336 | -4.4 % | -4.4 % | 1 / 0 / 0 | 1 / 0 / 0 | 1 / 0 / 0 | 1 / 0 / 0 | 0.9995 | 0 |
| DOT | 336 / 336 | -2.7 % | -2.6 % | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0.9990 | 0 |
| FIL | 336 / 336 | -4.1 % | -4.2 % | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0.9991 | 0 |
| LINK | 336 / 336 | -3.4 % | -3.6 % | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0.9996 | 0 |
| LTC | 336 / 336 | -3.2 % | -3.3 % | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0.9994 | 0 |
| NEAR | 336 / 336 | -4.3 % | -4.2 % | 1 / 0 / 0 | 1 / 0 / 0 | 1 / 0 / 0 | 1 / 0 / 0 | 0.9995 | 0 |
| SUI | 336 / 336 | -3.0 % | -3.0 % | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0.9994 | 0 |
| TRX | 336 / 336 | -0.6 % | -0.6 % | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0.9995 | 0 |
| UNI | 336 / 336 | -3.2 % | -3.4 % | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0.9995 | 0 |
| XLM | 336 / 336 | -3.2 % | -3.3 % | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0.9992 | 0 |
| XRP | 336 / 336 | -2.9 % | -2.9 % | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0.9995 | 0 |
| kPEPE | 336 / 336 | -3.4 % | -3.1 % | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0.9992 | 0 |

## What follows

No fault and no venue difference: the book replays to the same fills and Binance's minutes give the same wicks, so these coins were calm. F2's rule, start and record stay as registered; nothing is fixed or replayed.

## Fills (window)

- Hyperliquid: NEAR 4% 2026-12-09 19:36 tp +291 bps; DOGE 4% 2026-12-20 14:52 time +110 bps
- Binance: NEAR 4% 2026-12-09 19:36 tp +291 bps; DOGE 4% 2026-12-20 14:52 time +118 bps
