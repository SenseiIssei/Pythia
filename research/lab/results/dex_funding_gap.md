# Funding gaps between Hyperliquid and two no-KYC perp DEXes (dYdX v4, Lighter)

Pre-registered in `results/dex_funding_gap_prereg.md` (committed first). Code: `lab.experiments.dex_funding_gap`,
data `lab.collect.dex_funding`, tests `tests/test_dex_funding_gap.py` and `tests/test_dex_funding.py`. The tables
below the marker are generated.

Run 2026-12-01 in the agent run on its own backfill of `lab.collect.dex_funding` (the coins whose base Hyperliquid
lists or listed: dYdX 155 markets, 3.1 M hours; Lighter 103 markets, 1.2 M hours; about 3,300 requests, no 429) and
Hyperliquid's T12b history, the lockbox not read. 8 trials in R5's registry (hand, counted only), written to the
run's copy; T14's merge appends them to the server's registry. No account, key, order or book anywhere; nothing a
live bot, a wallet or the engine reads changed.

## Reading

**Not worth it at 50 or 100 USD, on either venue.** No cell comes near the registered rule: the share of coin-hours
whose capture pays the round trip is 0.0 to 1.4 % (bar 20 %), and the visible pick (hours whose known gap would pay
the cost if it stayed) loses 70 to 202 bps of the notional per round trip on average, in both halves.

- **The gaps are large but short.** dYdX against Hyperliquid: mean |g| 27 % a year over 153 coins, 90th percentile
  54 %; Lighter: 17 % over 96 coins, 90th percentile 44 %. But the hourly half-life is 1.6 to 2 hours and the daily
  mean gap's about one day (rho 0.4 to 0.6): a gap seen now is mostly gone before a round trip is paid back.
- **The median |gap| is 11.0 % a year on dYdX in every half year**: that is Hyperliquid's fixed interest part
  (0.01 % per 8 hours); in most hours dYdX pays about 0 and Hyperliquid its base rate. Lighter's median gap fell from
  9.8 % (2025H1) to 1.9 % (2026H1): as with Binance in T11, it is closing. dYdX's mean |g| did not fall (28.6 % in
  2024H1, 28.7 % in 2026H1), but it sits in thin coins whose dYdX books are wide.
- **What decides it at this size is the fixed cost.** One collateral move of 1 USD is 100 bps of a 100 USD leg,
  more than the fees and spreads together (dYdX 19 bps of fees a round trip, Lighter 9). Without any move (collateral
  parked on both venues and never refilled), Lighter at H 168 would pay in 25 % of coin-hours (its fees are 0), dYdX
  in 4 %; that number is shown, not judged, and assumes no margin call on a leg in a week.
- dYdX's widest gaps are on coins dYdX no longer lists (OMNI, AXS, OM): 97 of 153 coins have no dYdX book today and
  carry the venue's 90th percentile half spread (114 bps), as registered.

## Deviations and limits

- The first run (same code, same spreads) read a cut dYdX history: the collector marked a market complete when a
  page of 1,000 settlements held two in one hour (BTC from 2025-10-10 instead of 2023-10-26). Fixed in the collector
  with a test, the dYdX backfill completed, the study run again; its verdict was the same (no cell passes). Only the
  second run is reported; no rule, window or cost changed.
- Spreads are three snapshots of 2026-12-01 standing for the whole history; the price gap between the two venues'
  perps at entry and exit is not in the capture (no hourly mark history), nor a liquidation of a leg.
- The 1 USD a move is an assumption (Hyperliquid's withdrawal fee, the other side's gas inside it).
- Not studied: Aevo (usable history but 50 rows a request), Paradex (no hourly history in a usable number of
  requests), Drift (unreachable). The server's hourly job collects every dYdX and Lighter perp from now on.

<!-- generated below by lab.experiments.dex_funding_gap; edit above this line only -->

Generated 2026-12-01T14:05:46+00:00. Lake `/out/free`; rows before 2026-07-01 00:00 only, the lockbox not read. Fees taker a side: Hyperliquid 4.5, dYdX 5.0, Lighter 0.0 bps; 1 USD per collateral move, one a round trip; N = C per leg. Spreads: 3 top-of-book snapshots 5 minutes apart (saved). Trials: hand:dexgap:dydx:c50:h24, hand:dexgap:dydx:c50:h168, hand:dexgap:dydx:c100:h24, hand:dexgap:dydx:c100:h168, hand:dexgap:lighter:c50:h24, hand:dexgap:lighter:c50:h168, hand:dexgap:lighter:c100:h24, hand:dexgap:lighter:c100:h168 (counted only); pool 7,503.

## The venues (2026-12-01)

| venue | kyc | history | from | overlap | fees | minimum | collateral | studied |
|---|---|---|---|---|---|---|---|---|
| Hyperliquid | no | yes, `fundingHistory` (POST /info), 500 a request | 2023-05-12 | (the reference) | taker 4.5, maker 1.5 (tier 0) | 10 USD | USDC on its own chain, bridged from Arbitrum (1 USDC a withdrawal) | reference (lab: free/perps_all) |
| dYdX v4 | no | yes, indexer `historicalFunding/<ticker>`, 1,000 a request | 2023-10-26 (rates 0 to about 2023-11-24) | 56 of 57 live perps (Hyperliquid lists 179) | taker 5.0, maker 1.0 (fee tier 1, chain's perpetual_fee_params) | one step (BTC 0.0001, about 6 USD) | USDC on the dYdX chain (Cosmos, via Noble) | yes |
| Lighter | no | yes, `fundings` at resolution 1h, at most 749 a request | 2025-01-17 | 99 of 210 live perps (Hyperliquid lists 179) | taker 0, maker 0 (standard account, `orderBooks`) | 10 USD (`min_quote_amount`) | USDC on its ZK rollup on Ethereum | yes |
| Aevo | no | yes, `funding-history`, 50 a request (about 550 requests a coin for 3 years) | 2023-11 or earlier (BTC answered at 2023-11-13) | 52 of 55 active crypto perps | not on a public endpoint (account fees need a key) | 10 USD (`min_order_value`) | USDC on its OP stack rollup | no: 50 rows a request and the thinnest books; a later collector could add it |
| Paradex | no | partly: `funding/data` samples an 8-hour rate every 5 s; an hourly series needs one request per coin and hour | 2023-11 or earlier | 43 of 66 perps | taker 0, maker 0 in the app; API taker 2 bps (`markets` fee_config) | 10 USD (`min_notional`) | USDC on its Starknet appchain | no: no hourly history in a usable number of requests |
| Drift | no | no answer: `data.api.drift.trade` does not resolve from the lab and the public archive bucket lists no key | n/a | n/a | n/a | n/a | USDC on Solana | no: unreachable |
| Kraken Futures | yes | yes (lab: free/perps_all, about the last year per answer) | 2025-10 (the endpoint's year, stored since) | (KYC venue, not a candidate) | taker 5.0, maker 2.0 | one contract | custodial | no: needs KYC |

Fees in bps of the notional a side. Overlap: bases listed live on both, Lighter's 1000PEPE is PEPE, Hyperliquid's kPEPE is PEPE.

## Checks

| pair | check | value | ok |
|---|---|---|---|
| dYdX v4 | sign BTC | 0.602 | yes |
| dYdX v4 | sign ETH | 0.563 | yes |
| dYdX v4 | units BTC median |f| bps an hour | 0.126 | yes |
| dYdX v4 | no row after 2026-06-30 23:00 | 1782860400000000 | yes |
| Lighter | sign BTC | 0.373 | yes |
| Lighter | sign ETH | 0.357 | yes |
| Lighter | units BTC median |f| bps an hour | 0.120 | yes |
| Lighter | no row after 2026-06-30 23:00 | 1782860400000000 | yes |

## dYdX v4 against Hyperliquid

Validation 2024-01-01 to 2026-07-01 (end exclusive), 153 coins with at least 720 common hours, 2,318,655 coin-hours. g = f_dydx - f_HL, % a year.

- Pooled gap: mean +5.8 %, mean |g| 26.8 %, median |g| 11.0 %, 90th percentile |g| 54.0 %, 29 % of hours with the dYdX v4 longs paying more.
- Persistence: hourly lag-1 rho 0.65 pooled (half-life 1.6 h; median over coins 2.3 h); daily mean gap rho 0.59 (half-life 1.3 days; median over coins 1.3 days).
- In sample 2023-10-26 to 2024-01-01 (shown, not judged): mean -41.6 %, mean |g| 51.4 %, 48,931 coin-hours.

By half year (all studied coins):

| half | coin-hours | mean | mean |g| | median |g| | p90 |g| |
|---|---|---|---|---|---|
| 2024H1 | 196887 | -15.3 | 28.6 | 11.0 | 71.2 |
| 2024H2 | 391863 | -4.4 | 28.1 | 11.0 | 56.6 |
| 2025H1 | 509127 | 6.6 | 22.2 | 11.0 | 41.0 |
| 2025H2 | 594059 | 10.7 | 27.4 | 11.0 | 55.8 |
| 2026H1 | 626719 | 13.4 | 28.7 | 11.0 | 54.8 |

Capture against the round trip (share: coin-hours with K_t(H) above the cost; pick: the hours whose known gap pays the cost over H if it stays, mean net bps of N with its day bootstrap 90 % interval; halves as registered):

| C | H | coin-hours | share | share, no move | picks | pick net [90 %] | half 1 share / pick | half 2 share / pick |
|---|---|---|---|---|---|---|---|---|
| 50 USD | 24 | 1940605 | 0.0 % | 0.2 % | 1512 | -201.6 [-224.9, -178.4] | 0.0 % / -219.6 | 0.0 % / -196.4 |
| 100 USD | 24 | 1940605 | 0.1 % | 0.2 % | 2744 | -121.1 [-138.4, -104.3] | 0.0 % / -132.6 | 0.1 % / -116.3 |
| 50 USD | 168 | 1924645 | 0.8 % | 4.1 % | 32184 | -135.5 [-148.5, -121.7] | 0.4 % / -183.2 | 1.2 % / -113.4 |
| 100 USD | 168 | 1924645 | 1.4 % | 4.1 % | 54208 | -76.2 [-85.3, -67.2] | 0.8 % / -105.1 | 1.8 % / -58.3 |

- **50 USD: not worth it at this size**: H 24: share 0.0 % under 20 %; H 24: the visible pick's 5th percentile -224.9 bps not above 0; H 24: the pick's mean not above 0 in both halves; H 168: share 0.8 % under 20 %; H 168: the visible pick's 5th percentile -148.5 bps not above 0; H 168: the pick's mean not above 0 in both halves.
- **100 USD: not worth it at this size**: H 24: share 0.1 % under 20 %; H 24: the visible pick's 5th percentile -138.4 bps not above 0; H 24: the pick's mean not above 0 in both halves; H 168: share 1.4 % under 20 %; H 168: the visible pick's 5th percentile -85.3 bps not above 0; H 168: the pick's mean not above 0 in both halves.

Per coin (validation; % a year; half spreads in bps, * the venue's 90th percentile filled in; shares at 100 USD):

| coin | hours | mean | mean |g| | p90 |g| | half-life h | half-life d | half spread HL / other | share H 24 | share H 168 |
|---|---|---|---|---|---|---|---|---|---|
| OMNI | 1393 | 234.1 | 249.8 | 515.2 | 5.9 | 0.9 | 6.02 / 113.86* | 2.2 % | 49.9 % |
| AXS | 3932 | 202.3 | 202.5 | 661.5 | 15.7 | 4.6 | 4.04 / 113.86* | 4.5 % | 26.0 % |
| OM | 8918 | 95.9 | 105.3 | 228.2 | 2.7 | 1.5 | 6.02 / 113.86* | 2.6 % | 25.3 % |
| AVNT | 6675 | 85.6 | 105.0 | 245.7 | 0.5 | 1.1 | 2.88 / 113.86* | 0.2 % | 16.9 % |
| BLAST | 16559 | 61.3 | 97.4 | 245.5 | 3.3 | 0.9 | 6.02 / 113.86* | 0.0 % | 4.3 % |
| ANIME | 4619 | 94.2 | 94.2 | 194.1 | 7.0 | 0.7 | 2.23 / 113.86* | 0.8 % | 21.1 % |
| BERA | 12217 | 61.8 | 84.0 | 146.3 | 1.0 | 2.4 | 5.44 / 113.86* | 0.4 % | 5.7 % |
| LAYER | 12095 | 77.9 | 83.5 | 139.9 | 3.6 | 1.1 | 5.98 / 113.86* | 0.9 % | 14.3 % |
| MOVE | 13543 | 67.5 | 83.0 | 164.8 | 1.0 | 0.7 | 4.37 / 113.86* | 0.3 % | 9.1 % |
| IP | 11993 | 69.4 | 80.0 | 192.2 | 3.7 | 1.8 | 6.02 / 113.86* | 0.1 % | 13.9 % |
| XMR | 3999 | 33.3 | 76.6 | 202.7 | 2.5 | 1.2 | 0.51 / 122.10 | 0.0 % | 4.5 % |
| ZORA | 8210 | 41.2 | 73.2 | 155.2 | 2.1 | 0.9 | 2.29 / 113.86* | 0.2 % | 6.7 % |
| SOPH | 9556 | 65.2 | 72.9 | 164.3 | 1.6 | 0.9 | 5.67 / 113.86* | 0.5 % | 9.8 % |
| ME | 12161 | 69.6 | 72.3 | 133.3 | 3.6 | 0.6 | 1.49 / 113.86* | 1.0 % | 9.5 % |
| REZ | 11545 | 68.1 | 71.0 | 166.0 | 2.0 | 1.4 | 3.80 / 113.86* | 0.1 % | 9.0 % |
| MAVIA | 15274 | -25.0 | 70.5 | 127.8 | 6.2 | 3.1 | 6.02 / 113.86* | 0.7 % | 13.7 % |
| PROVE | 7888 | 60.5 | 63.4 | 125.6 | 1.4 | 0.9 | 4.85 / 113.86* | 0.2 % | 9.1 % |
| KAITO | 11882 | 38.4 | 60.3 | 118.7 | 1.1 | 0.6 | 1.92 / 113.86* | 0.1 % | 3.1 % |
| GAS | 10744 | 51.5 | 55.4 | 81.9 | 6.0 | 1.1 | 3.55 / 113.86* | 1.5 % | 7.6 % |
| CAKE | 17505 | 40.6 | 52.9 | 140.0 | 3.0 | 1.7 | 2.54 / 113.86* | 0.0 % | 8.3 % |
| WCT | 10589 | 48.3 | 51.4 | 84.8 | 1.8 | 1.5 | 5.22 / 113.86* | 1.4 % | 8.5 % |
| USUAL | 13369 | 31.4 | 50.9 | 116.3 | 1.9 | 1.1 | 8.90 / 113.86* | 0.0 % | 2.9 % |
| TAO | 17507 | 18.8 | 49.0 | 103.6 | 1.5 | 1.7 | 0.27 / 31.04 | 0.3 % | 7.8 % |
| VVV | 12334 | 35.3 | 47.8 | 136.0 | 4.0 | 1.5 | 0.58 / 113.86* | 0.4 % | 4.1 % |
| 2Z | 6505 | 28.9 | 40.6 | 81.4 | 0.3 | 0.4 | 3.02 / 113.86* | 0.0 % | 0.0 % |
| ZEC | 6510 | 10.4 | 40.0 | 88.4 | 1.6 | 0.9 | 0.06 / 22.08 | 0.0 % | 2.7 % |
| ASTER | 6751 | 12.0 | 38.7 | 84.9 | 1.6 | 1.3 | 1.44 / 40.09 | 0.1 % | 5.3 % |
| BABY | 10673 | 35.2 | 38.5 | 72.4 | 1.7 | 0.5 | 3.48 / 113.86* | 0.3 % | 4.2 % |
| IO | 17513 | 30.4 | 38.3 | 91.2 | 2.1 | 1.6 | 4.09 / 113.86* | 0.0 % | 0.9 % |
| BANANA | 11425 | 32.5 | 38.2 | 84.5 | 2.0 | 0.9 | 8.85 / 113.86* | 0.4 % | 7.5 % |
| MOODENG | 14066 | 24.6 | 38.1 | 100.7 | 3.1 | 1.4 | 3.74 / 113.86* | 0.0 % | 4.4 % |
| DYM | 20558 | 12.4 | 37.0 | 75.6 | 1.6 | 1.8 | 9.17 / 113.86* | 0.0 % | 3.0 % |
| POPCAT | 17407 | 11.6 | 37.0 | 81.7 | 1.9 | 1.5 | 4.55 / 113.86* | 0.0 % | 3.9 % |
| ZETA | 11151 | 33.7 | 36.1 | 81.9 | 0.9 | 0.5 | 3.46 / 113.86* | 0.0 % | 5.8 % |
| WLFI | 7251 | 5.5 | 36.0 | 96.9 | 5.5 | 3.1 | 1.09 / 113.86* | 0.0 % | 0.0 % |
| XAI | 17407 | 25.0 | 35.3 | 76.7 | 4.1 | 1.2 | 9.29 / 113.86* | 0.2 % | 2.6 % |
| LUNC | 3892 | 35.2 | 35.2 | 84.7 | 2.3 | 0.8 | 2.85 / 113.86* | 0.0 % | 0.0 % |
| ZEREBRO | 11705 | -29.5 | 35.0 | 81.9 | 5.1 | 4.4 | 6.02 / 113.86* | 0.0 % | 6.9 % |
| ENA | 17513 | 12.1 | 34.6 | 75.4 | 3.5 | 1.4 | 0.91 / 113.86* | 0.1 % | 1.8 % |
| TURBO | 17406 | 25.1 | 33.9 | 62.9 | 4.9 | 1.1 | 8.51 / 113.86* | 0.2 % | 3.4 % |
| HYPE | 11740 | 10.5 | 33.5 | 75.5 | 1.4 | 1.0 | 0.07 / 45.07 | 0.0 % | 1.2 % |
| MNT | 17435 | -3.8 | 32.8 | 71.4 | 1.4 | 1.1 | 5.05 / 113.86* | 0.0 % | 1.1 % |
| TRUMP | 12658 | 11.8 | 32.3 | 67.7 | 0.6 | 0.5 | 0.63 / 113.86* | 0.0 % | 0.0 % |
| ONDO | 17520 | 19.5 | 31.7 | 65.3 | 2.9 | 1.7 | 0.86 / 113.86* | 0.0 % | 1.3 % |
| BLUR | 21874 | 1.0 | 30.8 | 52.6 | 0.7 | 0.6 | 5.12 / 113.86* | 0.1 % | 1.1 % |
| DASH | 3932 | 23.0 | 30.5 | 67.5 | 4.3 | 4.7 | 3.16 / 113.86* | 0.0 % | 1.5 % |
| ZK | 17574 | 3.6 | 29.7 | 55.8 | 5.0 | 0.6 | 2.41 / 113.86* | 0.1 % | 0.1 % |
| PEPE | 21874 | -17.2 | 29.6 | 69.1 | 1.9 | 1.2 | 1.37 / 922.08 | 0.0 % | 0.0 % |
| AERO | 5561 | 26.2 | 29.2 | 82.7 | 5.2 | 1.3 | 1.23 / 113.86* | 0.0 % | 2.8 % |
| SPX | 12254 | 13.0 | 29.1 | 57.7 | 3.5 | 3.4 | 2.77 / 113.86* | 0.0 % | 4.9 % |
| SKY | 6878 | 23.2 | 28.8 | 67.4 | 0.3 | 0.7 | 2.54 / 113.86* | 0.0 % | 2.9 % |
| KAS | 17513 | 9.8 | 28.6 | 55.1 | 1.5 | 1.2 | 2.99 / 113.86* | 0.0 % | 1.7 % |
| PUMP | 8425 | -16.7 | 28.2 | 59.7 | 2.7 | 0.7 | 1.68 / 199.66 | 0.0 % | 0.0 % |
| JTO | 20718 | -3.6 | 27.1 | 55.8 | 1.6 | 1.4 | 3.33 / 60.15 | 0.1 % | 1.5 % |
| FTM | 4676 | -21.1 | 27.0 | 66.2 | 1.1 | 2.4 | 6.02 / 113.86* | 0.0 % | 0.0 % |
| BONK | 20503 | -12.5 | 26.7 | 59.0 | 1.9 | 0.7 | 2.29 / 25.19 | 0.1 % | 2.1 % |
| ALT | 17406 | 18.0 | 26.5 | 57.1 | 2.4 | 1.0 | 3.40 / 113.86* | 0.0 % | 2.1 % |
| GMX | 17435 | 13.9 | 25.8 | 49.7 | 0.9 | 0.9 | 6.62 / 113.86* | 0.0 % | 1.0 % |
| POL | 14081 | 12.8 | 25.5 | 43.4 | 2.3 | 1.2 | 1.45 / 28.33 | 0.2 % | 2.8 % |
| ZRO | 17574 | -0.3 | 25.4 | 57.8 | 3.6 | 1.4 | 0.43 / 113.86* | 0.0 % | 0.0 % |
| FET | 20520 | -5.8 | 25.3 | 63.8 | 6.0 | 2.1 | 1.20 / 113.86* | 0.0 % | 0.0 % |
| MON | 5236 | -6.3 | 25.1 | 78.8 | 3.5 | 2.2 | 2.18 / 47.95 | 0.0 % | 0.0 % |
| PROMPT | 5640 | -4.1 | 25.0 | 64.0 | 0.2 | 0.4 | 6.02 / 113.86* | 0.0 % | 0.0 % |
| BRETT | 17505 | 2.8 | 23.8 | 61.3 | 0.8 | 0.9 | 4.50 / 113.86* | 0.0 % | 0.0 % |
| SEI | 21874 | -2.2 | 23.6 | 55.2 | 3.1 | 1.6 | 2.00 / 26.62 | 0.0 % | 0.1 % |
| IMX | 20301 | 2.2 | 22.9 | 45.8 | 1.4 | 1.7 | 3.71 / 37.15 | 0.0 % | 0.3 % |
| MKR | 14714 | -20.0 | 22.4 | 56.2 | 3.6 | 1.6 | 6.02 / 113.86* | 0.0 % | 0.0 % |
| COMP | 21874 | -1.7 | 22.4 | 43.8 | 3.3 | 0.9 | 4.66 / 21.93 | 0.0 % | 0.9 % |
| WLD | 21874 | -6.1 | 22.1 | 52.4 | 3.2 | 1.7 | 0.20 / 30.11 | 0.0 % | 0.0 % |
| MEW | 15614 | 9.8 | 22.1 | 62.7 | 0.7 | 1.1 | 6.02 / 113.86* | 0.0 % | 0.0 % |
| LDO | 21874 | -20.6 | 21.9 | 54.1 | 5.0 | 2.7 | 2.46 / 49.26 | 0.0 % | 0.7 % |
| XPL | 6675 | -4.0 | 21.8 | 34.5 | 0.8 | 0.8 | 0.74 / 113.86* | 0.0 % | 0.0 % |
| ICP | 5636 | 8.5 | 21.7 | 45.5 | 10.5 | 0.7 | 2.27 / 27.80 | 0.0 % | 2.5 % |
| TIA | 21874 | -2.4 | 21.6 | 50.8 | 2.0 | 1.4 | 2.92 / 34.99 | 0.0 % | 0.3 % |
| MELANIA | 10892 | 20.0 | 21.5 | 43.6 | 4.1 | 2.5 | 2.94 / 113.86* | 0.0 % | 13.2 % |
| APT | 21874 | -5.1 | 21.4 | 48.1 | 5.5 | 2.7 | 1.29 / 37.28 | 0.0 % | 0.9 % |
| LIT | 3892 | -0.4 | 21.0 | 34.2 | 1.5 | 1.2 | 0.51 / 113.86* | 0.0 % | 0.0 % |
| RUNE | 20054 | -10.4 | 20.7 | 44.0 | 0.7 | 1.2 | 6.55 / 37.81 | 0.0 % | 0.0 % |
| STRK | 20547 | -4.4 | 20.6 | 49.4 | 3.2 | 2.6 | 1.74 / 50.29 | 0.0 % | 0.0 % |
| SNX | 19932 | -5.6 | 20.6 | 40.0 | 4.2 | 4.0 | 4.71 / 113.86* | 0.0 % | 0.2 % |
| UMA | 17435 | 11.0 | 20.4 | 46.7 | 0.7 | 0.9 | 6.14 / 113.86* | 0.0 % | 0.0 % |
| FLOKI | 17507 | -0.4 | 20.1 | 38.3 | 7.5 | 0.8 | 3.30 / 113.86* | 0.0 % | 0.1 % |
| SUI | 21874 | -2.5 | 20.1 | 46.9 | 4.4 | 2.4 | 0.22 / 24.18 | 0.0 % | 2.4 % |
| MATIC | 6047 | -13.2 | 19.8 | 48.1 | 2.8 | 1.6 | 6.02 / 113.86* | 0.0 % | 0.0 % |
| STX | 20376 | -8.9 | 19.6 | 42.2 | 1.9 | 2.8 | 3.94 / 113.86* | 0.0 % | 0.0 % |
| NEIRO | 14767 | 6.1 | 19.5 | 56.7 | 2.9 | 1.2 | 5.05 / 113.86* | 0.0 % | 0.0 % |
| NEO | 17406 | 11.5 | 19.3 | 36.0 | 3.3 | 1.2 | 5.76 / 113.86* | 0.0 % | 1.0 % |
| SHIB | 21874 | -7.4 | 19.2 | 41.3 | 6.3 | 3.5 | 1.33 / 113.86* | 0.0 % | 0.0 % |
| PAXG | 10804 | -2.1 | 19.2 | 41.1 | 2.4 | 0.9 | 0.14 / 13.65 | 0.0 % | 0.6 % |
| WIF | 19007 | -10.3 | 19.1 | 39.2 | 0.6 | 0.8 | 0.36 / 113.86* | 0.0 % | 0.0 % |
| PENDLE | 17435 | -8.3 | 19.0 | 36.2 | 3.3 | 1.0 | 2.03 / 48.82 | 0.0 % | 0.0 % |
| GRASS | 13967 | 10.6 | 18.9 | 56.5 | 3.3 | 1.8 | 3.90 / 113.86* | 0.0 % | 0.0 % |
| AAVE | 20843 | -15.5 | 18.7 | 44.1 | 3.4 | 3.2 | 0.56 / 51.50 | 0.0 % | 0.0 % |
| VIRTUAL | 13084 | 6.7 | 18.7 | 46.6 | 0.4 | 0.6 | 0.55 / 113.86* | 0.0 % | 0.0 % |
| MORPHO | 12707 | -1.2 | 18.6 | 46.4 | 2.4 | 2.3 | 2.48 / 113.86* | 0.0 % | 0.0 % |
| APE | 21874 | -7.3 | 18.6 | 36.5 | 1.3 | 1.1 | 5.55 / 113.86* | 0.0 % | 0.0 % |
| AIXBT | 12637 | 13.3 | 18.5 | 48.8 | 0.4 | 0.7 | 4.79 / 113.86* | 0.0 % | 0.0 % |
| SOL | 21874 | -3.3 | 18.4 | 41.8 | 2.5 | 1.1 | 0.07 / 2.70 | 0.0 % | 0.0 % |
| PENGU | 12637 | 5.6 | 18.4 | 41.1 | 0.6 | 0.6 | 2.21 / 48.62 | 0.0 % | 0.0 % |
| ORDI | 20699 | -15.0 | 18.1 | 28.6 | 5.2 | 4.5 | 4.34 / 113.86* | 0.0 % | 0.8 % |
| EIGEN | 14254 | 1.6 | 18.0 | 47.1 | 1.6 | 1.9 | 4.61 / 47.03 | 0.0 % | 0.0 % |
| INJ | 20351 | -4.0 | 18.0 | 27.9 | 0.8 | 0.7 | 0.80 / 20.67 | 0.0 % | 1.0 % |
| TON | 18411 | -6.3 | 17.6 | 36.6 | 2.5 | 1.4 | 6.02 / 113.86* | 0.0 % | 0.0 % |
| NEAR | 21874 | -11.9 | 17.6 | 35.0 | 2.2 | 1.4 | 0.15 / 21.40 | 0.0 % | 0.7 % |
| JUP | 20973 | -6.3 | 17.6 | 36.8 | 3.2 | 2.5 | 1.01 / 34.43 | 0.0 % | 0.5 % |
| ATOM | 21874 | 1.2 | 17.6 | 38.6 | 3.7 | 1.7 | 1.67 / 71.28 | 0.0 % | 0.0 % |
| GOAT | 14131 | 0.1 | 17.3 | 60.2 | 3.4 | 2.8 | 5.04 / 113.86* | 0.0 % | 0.0 % |
| DOGE | 21874 | -7.9 | 17.3 | 36.9 | 2.4 | 1.0 | 0.08 / 20.13 | 0.0 % | 0.0 % |
| RENDER | 16784 | -9.0 | 17.3 | 32.3 | 0.6 | 0.9 | 1.51 / 26.47 | 0.0 % | 0.0 % |
| ETHFI | 18911 | -3.2 | 17.1 | 29.5 | 0.9 | 1.6 | 3.19 / 113.86* | 0.0 % | 0.0 % |
| XRP | 21874 | -3.8 | 17.1 | 38.4 | 3.9 | 1.1 | 0.05 / 14.13 | 0.0 % | 0.0 % |
| SYRUP | 8870 | -4.2 | 16.9 | 27.0 | 0.5 | 0.0 | 8.44 / 113.86* | 0.0 % | 0.0 % |
| ALGO | 13759 | 0.7 | 16.9 | 33.9 | 1.4 | 2.8 | 2.40 / 38.74 | 0.0 % | 0.0 % |
| W | 18229 | -1.1 | 16.9 | 34.9 | 2.3 | 1.8 | 5.43 / 113.86* | 0.0 % | 0.0 % |
| OP | 21874 | -5.7 | 16.9 | 35.4 | 4.1 | 2.2 | 1.37 / 443.92 | 0.0 % | 0.0 % |
| ENS | 17507 | -14.0 | 16.8 | 31.0 | 0.2 | 0.4 | 2.59 / 113.86* | 0.0 % | 0.0 % |
| UNI | 21874 | -12.1 | 16.6 | 34.3 | 4.2 | 2.2 | 0.30 / 13.01 | 0.0 % | 0.2 % |
| SUSHI | 17435 | 8.4 | 16.4 | 33.6 | 2.0 | 1.7 | 4.96 / 113.86* | 0.0 % | 0.1 % |
| ETC | 21609 | -9.7 | 16.4 | 32.3 | 4.5 | 3.1 | 2.06 / 113.96 | 0.0 % | 0.0 % |
| PIXEL | 6720 | -7.4 | 16.3 | 31.0 | 2.1 | 2.8 | 6.02 / 113.86* | 0.0 % | 0.0 % |
| BNB | 20843 | -5.4 | 16.2 | 35.8 | 4.4 | 1.4 | 0.27 / 23.01 | 0.0 % | 0.0 % |
| LTC | 21874 | -10.4 | 16.0 | 32.6 | 3.5 | 2.1 | 0.69 / 13.80 | 0.0 % | 0.0 % |
| HBAR | 19141 | -8.2 | 16.0 | 29.9 | 1.4 | 1.2 | 0.28 / 52.19 | 0.0 % | 0.0 % |
| CRV | 21874 | -8.5 | 15.9 | 28.2 | 1.9 | 1.5 | 0.29 / 22.95 | 0.0 % | 0.0 % |
| AVAX | 21874 | -3.0 | 15.8 | 33.5 | 3.9 | 1.4 | 0.75 / 30.89 | 0.0 % | 0.0 % |
| FIL | 21874 | -7.4 | 15.7 | 28.7 | 1.0 | 1.4 | 1.04 / 30.19 | 0.0 % | 0.0 % |
| PYTH | 20506 | -2.5 | 15.5 | 28.6 | 2.7 | 1.4 | 3.92 / 30.88 | 0.0 % | 0.0 % |
| DYDX | 19201 | -2.8 | 15.5 | 25.3 | 2.9 | 2.4 | 4.81 / 198.78 | 0.0 % | 0.0 % |
| ETH | 21874 | -0.3 | 15.3 | 34.2 | 2.6 | 1.3 | 0.29 / 1.46 | 0.0 % | 0.0 % |
| NIL | 11072 | 9.6 | 15.3 | 43.1 | 1.6 | 0.9 | 7.46 / 113.86* | 0.0 % | 0.0 % |
| DOT | 21874 | -3.1 | 15.3 | 29.6 | 4.4 | 2.1 | 0.81 / 96.37 | 0.0 % | 0.0 % |
| ARB | 21874 | -8.2 | 15.2 | 31.6 | 3.9 | 1.9 | 0.43 / 113.76 | 0.0 % | 0.0 % |
| BCH | 21874 | -2.4 | 15.0 | 30.5 | 4.9 | 1.6 | 0.23 / 62.26 | 0.0 % | 0.0 % |
| TRX | 21874 | -3.3 | 15.0 | 29.8 | 3.9 | 1.6 | 0.17 / 106.88 | 0.0 % | 0.0 % |
| NOT | 17513 | 4.8 | 14.9 | 24.4 | 0.9 | 0.7 | 17.21 / 113.86* | 0.0 % | 0.4 % |
| VINE | 12242 | -6.2 | 14.8 | 44.1 | 0.5 | 1.0 | 6.02 / 113.86* | 0.0 % | 0.0 % |
| ADA | 21874 | -1.5 | 14.6 | 30.2 | 3.6 | 2.0 | 0.33 / 39.60 | 0.0 % | 0.0 % |
| BTC | 21874 | -3.9 | 14.6 | 33.4 | 2.1 | 1.1 | 0.08 / 0.49 | 0.0 % | 0.0 % |
| GALA | 17407 | 6.3 | 14.5 | 16.7 | 1.2 | 1.2 | 3.57 / 113.86* | 0.0 % | 1.0 % |
| LINK | 21874 | -9.1 | 14.4 | 27.2 | 2.7 | 1.2 | 0.05 / 46.31 | 0.0 % | 0.0 % |
| AR | 17513 | 0.6 | 14.2 | 37.9 | 1.4 | 1.5 | 4.34 / 113.86* | 0.0 % | 0.0 % |
| XLM | 14033 | 1.3 | 14.2 | 29.7 | 2.9 | 2.3 | 0.79 / 31.65 | 0.0 % | 0.0 % |
| S | 11740 | 5.2 | 14.0 | 38.0 | 2.4 | 1.3 | 3.52 / 113.86* | 0.0 % | 0.0 % |
| BOME | 17406 | 6.1 | 14.0 | 11.6 | 2.1 | 1.6 | 10.03 / 113.86* | 0.0 % | 0.9 % |
| SAGA | 12683 | 7.9 | 13.8 | 35.5 | 2.1 | 1.0 | 3.57 / 113.86* | 0.0 % | 0.0 % |
| PNUT | 14067 | 4.3 | 13.8 | 35.3 | 0.3 | 0.6 | 1.79 / 113.86* | 0.0 % | 0.0 % |
| ZEN | 17406 | -5.9 | 13.5 | 20.6 | 1.7 | 0.2 | 3.77 / 113.86* | 0.2 % | 1.4 % |
| PEOPLE | 17435 | -11.4 | 12.6 | 11.0 | 0.2 | 0.2 | 1.98 / 113.86* | 0.0 % | 0.0 % |
| LINEA | 6997 | 6.4 | 12.4 | 33.7 | 0.5 | 0.7 | 5.75 / 113.86* | 0.0 % | 0.0 % |
| IOTA | 6865 | 11.1 | 11.6 | 46.4 | 2.2 | 2.0 | 3.94 / 113.86* | 0.0 % | 0.0 % |
| MET | 5417 | 0.1 | 11.4 | 29.5 | 0.9 | 0.5 | 2.85 / 113.86* | 0.0 % | 0.0 % |
| AI16Z | 6959 | -5.2 | 9.6 | 22.6 | 0.8 | 0.7 | 6.02 / 113.86* | 0.0 % | 0.0 % |
| TRB | 17406 | -3.1 | 7.2 | 11.0 | 0.6 | 1.0 | 2.28 / 113.86* | 0.0 % | 0.0 % |

## Lighter against Hyperliquid

Validation 2025-01-17 to 2026-07-01 (end exclusive), 96 coins with at least 720 common hours, 818,644 coin-hours. g = f_lighter - f_HL, % a year.

- Pooled gap: mean +0.6 %, mean |g| 17.4 %, median |g| 3.5 %, 90th percentile |g| 43.9 %, 31 % of hours with the Lighter longs paying more.
- Persistence: hourly lag-1 rho 0.71 pooled (half-life 2.0 h; median over coins 2.0 h); daily mean gap rho 0.37 (half-life 0.7 days; median over coins 1.3 days).

By half year (all studied coins):

| half | coin-hours | mean | mean |g| | median |g| | p90 |g| |
|---|---|---|---|---|---|
| 2025H1 | 121388 | 0.5 | 22.5 | 9.8 | 56.5 |
| 2025H2 | 303656 | -1.3 | 18.0 | 2.9 | 42.5 |
| 2026H1 | 393600 | 2.1 | 15.5 | 1.9 | 40.5 |

Capture against the round trip (share: coin-hours with K_t(H) above the cost; pick: the hours whose known gap pays the cost over H if it stays, mean net bps of N with its day bootstrap 90 % interval; halves as registered):

| C | H | coin-hours | share | share, no move | picks | pick net [90 %] | half 1 share / pick | half 2 share / pick |
|---|---|---|---|---|---|---|---|---|
| 50 USD | 24 | 816413 | 0.0 % | 2.1 % | 486 | -152.6 [-169.5, -134.0] | 0.0 % / -124.5 | 0.0 % / -164.6 |
| 100 USD | 24 | 816413 | 0.1 % | 2.1 % | 1286 | -70.5 [-81.2, -59.0] | 0.1 % / -40.8 | 0.0 % / -82.9 |
| 50 USD | 168 | 803038 | 0.4 % | 25.1 % | 12119 | -143.6 [-151.7, -136.0] | 0.4 % / -110.2 | 0.4 % / -161.8 |
| 100 USD | 168 | 803038 | 1.0 % | 25.1 % | 40957 | -77.0 [-80.7, -73.4] | 1.4 % / -58.5 | 0.9 % / -88.2 |

- **50 USD: not worth it at this size**: H 24: share 0.0 % under 20 %; H 24: the visible pick's 5th percentile -169.5 bps not above 0; H 24: the pick's mean not above 0 in both halves; H 168: share 0.4 % under 20 %; H 168: the visible pick's 5th percentile -151.7 bps not above 0; H 168: the pick's mean not above 0 in both halves.
- **100 USD: not worth it at this size**: H 24: share 0.1 % under 20 %; H 24: the visible pick's 5th percentile -81.2 bps not above 0; H 24: the pick's mean not above 0 in both halves; H 168: share 1.0 % under 20 %; H 168: the visible pick's 5th percentile -80.7 bps not above 0; H 168: the pick's mean not above 0 in both halves.

Per coin (validation; % a year; half spreads in bps, * the venue's 90th percentile filled in; shares at 100 USD):

| coin | hours | mean | mean |g| | p90 |g| | half-life h | half-life d | half spread HL / other | share H 24 | share H 168 |
|---|---|---|---|---|---|---|---|---|---|
| YZY | 6146 | -41.3 | 147.8 | 410.2 | 1.3 | 1.0 | 6.02 / 8.68* | 0.9 % | 26.0 % |
| LAUNCHCOIN | 2101 | -23.0 | 79.3 | 120.4 | 6.2 | 0.5 | 6.02 / 8.68* | 1.2 % | 7.5 % |
| MEGA | 6018 | -41.5 | 63.1 | 188.8 | 1.2 | 1.0 | 0.13 / 6.53 | 0.9 % | 30.0 % |
| AZTEC | 3323 | 9.4 | 51.8 | 84.5 | 6.5 | 0.0 | 8.48 / 10.17 | 0.8 % | 2.5 % |
| 0G | 6695 | 10.9 | 51.8 | 100.3 | 1.0 | 0.4 | 5.69 / 9.48 | 0.2 % | 2.5 % |
| STABLE | 4821 | -2.7 | 49.8 | 116.9 | 1.2 | 0.6 | 7.40 / 4.86 | 0.0 % | 0.0 % |
| SKR | 3793 | -6.3 | 48.0 | 102.5 | 3.5 | 0.0 | 2.06 / 6.69 | 0.3 % | 2.8 % |
| XPL | 7389 | 28.4 | 42.0 | 59.7 | 2.2 | 1.4 | 0.74 / 4.24 | 1.3 % | 7.4 % |
| AXS | 3793 | 10.2 | 40.4 | 100.3 | 1.4 | 1.3 | 4.04 / 6.11 | 0.0 % | 2.6 % |
| CHIP | 1675 | 8.5 | 35.4 | 82.9 | 2.5 | 1.6 | 4.38 / 4.81 | 0.0 % | 0.0 % |
| VVV | 7532 | 6.6 | 34.4 | 97.6 | 0.8 | 0.9 | 0.58 / 1.42 | 0.0 % | 1.7 % |
| ZORA | 8059 | -4.6 | 33.3 | 86.3 | 0.7 | 1.1 | 2.29 / 8.01 | 0.0 % | 1.4 % |
| BERA | 11990 | 5.5 | 31.9 | 71.7 | 0.8 | 1.8 | 5.44 / 7.87 | 0.0 % | 3.1 % |
| AVNT | 6775 | 6.5 | 29.3 | 73.5 | 0.7 | 0.6 | 2.88 / 4.80 | 0.0 % | 0.0 % |
| MON | 6365 | -0.2 | 28.0 | 54.8 | 0.9 | 0.8 | 2.18 / 5.53 | 0.3 % | 1.3 % |
| JTO | 3480 | 6.0 | 27.4 | 62.7 | 1.8 | 0.6 | 3.33 / 4.57 | 0.0 % | 0.5 % |
| POL | 12695 | -12.9 | 27.3 | 47.9 | 3.4 | 1.0 | 1.45 / 2.63 | 0.9 % | 3.9 % |
| TRUMP | 12373 | -1.2 | 25.4 | 58.3 | 2.8 | 1.8 | 0.63 / 5.56 | 0.0 % | 0.4 % |
| 2Z | 6502 | 4.9 | 24.5 | 57.4 | 2.0 | 1.9 | 3.02 / 12.03 | 0.0 % | 0.0 % |
| CC | 5737 | -14.5 | 22.7 | 71.4 | 2.9 | 0.7 | 2.37 / 5.11 | 0.0 % | 1.2 % |
| KAITO | 11007 | 4.7 | 22.5 | 54.7 | 2.3 | 1.1 | 1.92 / 6.08 | 0.0 % | 0.0 % |
| WLFI | 7389 | -2.8 | 22.4 | 53.9 | 1.5 | 1.1 | 1.09 / 3.65 | 0.0 % | 0.5 % |
| STBL | 6695 | -10.7 | 21.7 | 70.2 | 2.9 | 2.5 | 4.61 / 12.77 | 0.0 % | 5.4 % |
| AERO | 5553 | -6.9 | 20.3 | 59.5 | 2.4 | 1.3 | 1.23 / 4.19 | 0.0 % | 0.0 % |
| STRK | 5614 | 12.0 | 19.3 | 52.9 | 3.5 | 1.0 | 1.74 / 5.19 | 0.0 % | 0.0 % |
| SKY | 6844 | 4.4 | 18.7 | 52.1 | 3.1 | 1.6 | 2.54 / 4.07 | 0.0 % | 0.0 % |
| APEX | 6604 | 1.5 | 17.7 | 60.1 | 1.2 | 0.7 | 12.78 / 25.46 | 0.0 % | 0.0 % |
| WLD | 12695 | -3.0 | 17.2 | 48.5 | 3.6 | 2.0 | 0.20 / 2.20 | 0.0 % | 1.6 % |
| ICP | 5614 | 3.7 | 17.0 | 48.1 | 3.5 | 1.5 | 2.27 / 2.53 | 0.0 % | 0.0 % |
| HYPE | 11771 | 6.3 | 16.7 | 51.2 | 0.9 | 1.5 | 0.07 / 0.71 | 0.0 % | 2.5 % |
| APT | 11341 | 4.0 | 16.7 | 41.6 | 2.6 | 1.9 | 1.29 / 3.87 | 0.0 % | 0.0 % |
| EIGEN | 8085 | 8.0 | 16.6 | 49.1 | 2.2 | 1.5 | 4.61 / 7.35 | 0.0 % | 0.0 % |
| FLOKI | 12345 | 5.7 | 16.6 | 42.2 | 1.3 | 1.0 | 3.30 / 6.63 | 0.0 % | 1.1 % |
| BIO | 1202 | 13.3 | 16.6 | 57.8 | 2.8 | 1.0 | 4.90 / 7.20 | 0.0 % | 0.0 % |
| DOT | 12695 | 1.0 | 16.4 | 42.5 | 4.2 | 2.7 | 0.81 / 2.22 | 0.0 % | 1.3 % |
| SHIB | 12345 | 3.0 | 16.2 | 40.6 | 0.9 | 2.0 | 1.33 / 2.67 | 0.0 % | 0.0 % |
| FARTCOIN | 11990 | 4.2 | 15.9 | 46.9 | 1.0 | 1.0 | 1.74 / 6.95 | 0.0 % | 0.9 % |
| XLM | 4821 | 5.2 | 15.7 | 40.6 | 4.8 | 1.4 | 0.79 / 2.37 | 0.0 % | 0.0 % |
| ZK | 8059 | 7.2 | 15.7 | 38.7 | 1.6 | 0.4 | 2.41 / 4.80 | 0.1 % | 0.2 % |
| ZEC | 6484 | -0.8 | 15.6 | 41.8 | 1.8 | 0.8 | 0.06 / 0.76 | 0.0 % | 0.0 % |
| LINEA | 7250 | -3.3 | 15.4 | 41.0 | 0.8 | 0.2 | 5.75 / 40.37 | 0.0 % | 0.0 % |
| ENA | 11559 | -0.8 | 15.1 | 43.3 | 2.6 | 1.5 | 0.91 / 0.90 | 0.0 % | 0.0 % |
| MORPHO | 7532 | -0.5 | 15.0 | 45.0 | 1.1 | 1.3 | 2.48 / 4.37 | 0.0 % | 0.0 % |
| XRP | 12695 | -1.5 | 15.0 | 37.9 | 2.1 | 1.7 | 0.05 / 0.45 | 0.0 % | 0.7 % |
| SEI | 11341 | 1.9 | 14.7 | 36.9 | 2.2 | 1.1 | 2.00 / 4.00 | 0.0 % | 0.0 % |
| PYTH | 7081 | 0.0 | 14.7 | 37.0 | 2.3 | 2.5 | 3.92 / 6.18 | 0.0 % | 0.0 % |
| ZRO | 7822 | 0.7 | 14.7 | 41.8 | 1.0 | 0.9 | 0.43 / 2.52 | 0.0 % | 0.0 % |
| LIT | 4297 | 5.8 | 14.7 | 50.4 | 1.3 | 1.0 | 0.51 / 0.84 | 0.0 % | 0.0 % |
| AVAX | 12695 | -2.0 | 14.5 | 38.1 | 3.2 | 1.8 | 0.75 / 2.41 | 0.0 % | 0.9 % |
| PEPE | 12695 | 6.7 | 14.3 | 39.8 | 2.7 | 1.4 | 1.37 / 2.74 | 0.0 % | 0.0 % |
| TAO | 12695 | 0.1 | 14.2 | 40.7 | 3.1 | 1.0 | 0.27 / 2.16 | 0.0 % | 0.3 % |
| XMR | 3994 | -1.4 | 14.2 | 45.1 | 1.6 | 0.7 | 0.51 / 1.89 | 0.0 % | 0.0 % |
| AI16Z | 6282 | -1.2 | 14.2 | 37.3 | 2.8 | 0.3 | 6.02 / 8.68* | 0.0 % | 0.0 % |
| S | 9858 | 7.0 | 14.2 | 41.3 | 2.2 | 1.5 | 3.52 / 5.28 | 0.0 % | 0.2 % |
| BONK | 12345 | 3.1 | 14.1 | 39.5 | 0.8 | 1.0 | 2.29 / 4.58 | 0.0 % | 0.3 % |
| OP | 8059 | 5.4 | 14.0 | 38.1 | 2.5 | 1.4 | 1.37 / 3.41 | 0.0 % | 0.0 % |
| FIL | 5614 | 0.4 | 13.9 | 38.1 | 4.0 | 1.5 | 1.04 / 3.58 | 0.0 % | 0.0 % |
| WIF | 12695 | -0.8 | 13.5 | 39.8 | 2.4 | 2.2 | 0.36 / 2.52 | 0.0 % | 1.2 % |
| SUI | 12345 | -0.4 | 13.4 | 35.9 | 2.0 | 1.7 | 0.22 / 0.95 | 0.0 % | 0.5 % |
| DOGE | 12695 | 2.8 | 13.4 | 32.9 | 1.3 | 0.8 | 0.08 / 1.01 | 0.0 % | 1.0 % |
| ASTER | 6820 | 0.5 | 13.0 | 30.9 | 1.3 | 1.0 | 1.44 / 3.92 | 0.0 % | 0.0 % |
| JUP | 11771 | 3.6 | 12.7 | 36.2 | 2.7 | 2.4 | 1.01 / 2.22 | 0.0 % | 0.6 % |
| NOT | 1202 | 12.2 | 12.7 | 41.6 | 1.3 | 0.6 | 17.21 / 9.65 | 0.0 % | 0.0 % |
| DASH | 3819 | 5.5 | 12.7 | 38.3 | 2.7 | 1.0 | 3.16 / 6.31 | 0.0 % | 0.0 % |
| GMX | 7677 | 2.9 | 12.7 | 37.4 | 1.6 | 1.6 | 6.62 / 8.38 | 0.0 % | 0.0 % |
| DYDX | 7677 | -10.2 | 12.4 | 43.4 | 1.0 | 2.3 | 4.81 / 7.57 | 0.0 % | 0.7 % |
| MNT | 7677 | 2.2 | 12.3 | 37.7 | 1.0 | 0.6 | 5.05 / 6.34 | 0.0 % | 0.0 % |
| BNB | 11771 | 3.7 | 11.8 | 28.8 | 2.9 | 2.2 | 0.27 / 0.72 | 0.0 % | 0.9 % |
| BCH | 7822 | 1.1 | 11.7 | 29.5 | 3.6 | 1.9 | 0.23 / 2.48 | 0.0 % | 0.0 % |
| SOL | 12695 | -1.6 | 11.6 | 28.4 | 0.7 | 1.6 | 0.07 / 0.34 | 0.0 % | 0.0 % |
| NEAR | 12695 | -2.1 | 11.5 | 35.6 | 2.9 | 2.3 | 0.15 / 0.93 | 0.0 % | 1.3 % |
| ADA | 9858 | 1.4 | 11.5 | 29.4 | 1.3 | 1.3 | 0.33 / 2.32 | 0.0 % | 0.9 % |
| TIA | 7532 | 4.8 | 11.4 | 31.6 | 3.3 | 1.1 | 2.92 / 2.49 | 0.0 % | 0.0 % |
| PENGU | 8210 | 4.6 | 11.2 | 29.2 | 1.4 | 1.0 | 2.21 / 4.42 | 0.0 % | 0.0 % |
| PUMP | 8419 | 4.0 | 11.1 | 35.8 | 0.3 | 0.8 | 1.68 / 3.34 | 0.0 % | 0.0 % |
| GRASS | 8059 | 4.1 | 11.1 | 39.3 | 2.2 | 1.7 | 3.90 / 9.86 | 0.0 % | 0.0 % |
| ARB | 8085 | -1.1 | 11.1 | 28.5 | 3.0 | 1.9 | 0.43 / 1.71 | 0.0 % | 0.0 % |
| POPCAT | 11990 | 1.4 | 11.0 | 35.4 | 0.9 | 1.2 | 4.55 / 8.75 | 0.0 % | 0.0 % |
| HBAR | 7822 | -5.4 | 10.9 | 29.7 | 1.8 | 1.6 | 0.28 / 2.86 | 0.0 % | 1.8 % |
| TRX | 8731 | 0.6 | 10.6 | 29.4 | 2.5 | 1.9 | 0.17 / 0.86 | 0.0 % | 0.0 % |
| ONDO | 10380 | -2.7 | 10.3 | 29.2 | 1.0 | 1.9 | 0.86 / 2.25 | 0.0 % | 0.0 % |
| SPX | 9160 | -0.7 | 10.0 | 33.0 | 0.4 | 0.9 | 2.77 / 2.42 | 0.0 % | 0.0 % |
| VIRTUAL | 9160 | -1.9 | 9.8 | 30.2 | 2.8 | 1.6 | 0.55 / 3.85 | 0.0 % | 0.0 % |
| MET | 5975 | 3.3 | 9.7 | 34.4 | 2.2 | 0.8 | 2.85 / 9.36 | 0.0 % | 0.0 % |
| LINK | 12695 | -1.2 | 9.0 | 26.7 | 1.2 | 2.2 | 0.05 / 2.81 | 0.0 % | 0.5 % |
| LTC | 11007 | -3.7 | 8.7 | 25.8 | 1.6 | 1.6 | 0.69 / 1.73 | 0.0 % | 0.0 % |
| ETH | 12695 | -0.4 | 8.5 | 21.5 | 2.2 | 1.3 | 0.29 / 0.26 | 0.0 % | 0.0 % |
| UNI | 11559 | -0.3 | 8.5 | 28.3 | 2.3 | 1.8 | 0.30 / 1.91 | 0.0 % | 0.0 % |
| SYRUP | 8731 | 0.4 | 8.4 | 29.1 | 1.9 | 0.8 | 8.44 / 3.93 | 0.0 % | 0.0 % |
| CRV | 10380 | -0.9 | 7.7 | 25.8 | 2.3 | 1.0 | 0.29 / 2.01 | 0.0 % | 0.0 % |
| PAXG | 8085 | 2.1 | 7.6 | 23.2 | 0.9 | 0.9 | 0.14 / 1.45 | 0.0 % | 0.0 % |
| ETHFI | 7677 | 1.5 | 7.4 | 25.8 | 0.0 | 1.4 | 3.19 / 2.19 | 0.0 % | 0.0 % |
| BTC | 12695 | -1.0 | 7.3 | 18.8 | 2.2 | 1.3 | 0.08 / 0.31 | 0.0 % | 0.0 % |
| AAVE | 11559 | 2.6 | 6.9 | 21.3 | 1.1 | 0.9 | 0.56 / 1.28 | 0.0 % | 0.0 % |
| PENDLE | 10380 | -1.1 | 6.9 | 25.0 | 2.1 | 1.3 | 2.03 / 5.29 | 0.0 % | 0.0 % |
| LDO | 8210 | 0.3 | 4.8 | 15.1 | 1.7 | 1.1 | 2.46 / 4.11 | 0.0 % | 0.0 % |
