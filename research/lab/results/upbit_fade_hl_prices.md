# The Upbit fade's Hyperliquid events at the venue's own prices and funding

Pre-registered in `results/upbit_fade_hl_prices_prereg.md` (committed first). Code: `lab.experiments.upbit_fade_hl_prices`, a second program
`lab.experiments.upbit_fade_hl_prices_check`, tests `tests/test_upbit_fade_hl_prices.py`. The tables below the marker are generated.

## Reading (written after the run)

**Carries over, by the registered reading.** On Hyperliquid's own prices and hourly funding the same 47 events make +607 bps of N
at 40 bps, on Binance's +597. At the book's measured 26 bps it is +621. This is a measurement of known returns and no
new evidence for the rule: the t of 2.88 is a description, and the best of more than 8,000 noise trials is expected near 3.8.

- **Two of the 49 events drop out, and they were good ones.** Hyperliquid's first traded day of MINA is the listing day
  itself, SYRUP's is 29 days before it, one short of the rule. The book would not have taken either. On Binance they made
  +2,066 and +2,204 bps, so without them the Binance mean falls from +660 to +597. This, not the venue's prices, is the
  whole loss: the total difference is -53 bps, of which -63 are the missing events.
- **Prices are nearly the same**: -3 bps from the coin, +0.5 from BTC. The exception is HYPER: at the entry Hyperliquid stood
  436 bps under Binance, which cost the short 280 bps.
- **Funding is cheaper for the short, dearer for BTC's long**: the coins' cost 71 bps instead of 98, BTC's 25
  instead of 11. PYTH (2024-02) is the largest case of the second, 254 bps against 127.
- **Five largest differences**: ZORA +170 (coin funding), PYTH -162 (BTC funding), HYPER -148 (coin price at the
  entry, half made good by funding), MON +102 (coin price), SKR +100 (coin funding).
- **The margin of 3.2 N was never near its end.** MON needed most, 0.87 N, on 2025-11-26. F, the tripling the margin was
  built for, was not on Hyperliquid and is not in this set, so this is no test of the margin.
- **What the forward report can expect**, if the past events are typical: a mean of 5 events between -268 and +1,501 bps,
  of 10 between -4 and +1,219, of 40 between +318 and +922 (5 to 95 %, at the book's costs). A negative mean after five events
  would be nothing unusual. The range comes from the same events that made the rule look good, so it is
  rather too kind.

**Limits.** Candles are trade prices, not the marks and oracle prices on which Hyperliquid liquidates and settles funding. The
book trades at 00:30 UTC, this measurement at 00:00; what that half hour is worth is not measured. On quiet days a close can be hours old. The 26 bps were measured in December 2026 on ordinary days, not after a
listing. The funding's notional moves once a day here, hourly in the book: at most 46 bps in one event, 2 in the mean.

**Checked**: all 49 Binance returns came back as stored before a Hyperliquid price was read. The second program, which
shares no code with the study, gives the same two dropped events, 47 returns and margins (largest difference 2e-16).
Nothing changes for the paper book, its judging rule or any job.

<!-- generated below by lab.experiments.upbit_fade_hl_prices; edit above this line only -->

Generated 2026-12-26T06:51:36+00:00. Nothing from 2026-07-01 00:00 UTC on read. bps of N, the notional of one leg. 0 trials.

## Reading: carries over

| condition | holds |
|---|---|
| mean above 150 bps | yes |
| within 200 bps of Binance on the same events | yes |

## Result

| set | events | mean | median | won | t |
|---|---|---|---|---|---|
| Hyperliquid, 40 bps | 47 | +607 | +439 | 72 % | 2.88 |
| Hyperliquid, 26 bps | 47 | +621 | +453 | 74 % | 2.94 |
| Binance, the same events, 40 bps | 47 | +597 | +455 | 70 % | 2.82 |
| Binance, all of them, 40 bps | 49 | +660 | +511 | 71 % | 3.17 |

## Events that drop out

| market | day | reason | Binance |
|---|---|---|---|
| KRW-MINA | 2023-10-24 | 30 of 31 days without a bar or volume | +2066 |
| KRW-SYRUP | 2025-07-25 | 1 of 31 days without a bar or volume | +2204 |

## The difference to Binance

Means; the parts add up to the total, Hyperliquid's mean less Binance's of all events.

| part | Hyperliquid | Binance | difference |
|---|---|---|---|
| coin price | +652 | +655 | -3.4 |
| BTC price | +92 | +91 | +0.5 |
| coin funding | -71 | -98 | +27.0 |
| BTC funding | -25 | -11 | -14.1 |
| missing events |  |  | -62.8 |
| total |  |  | -52.8 |

Median absolute difference of an event 19 bps. The five largest:

| market | day | difference | largest part | coin price | BTC price | coin funding | BTC funding |
|---|---|---|---|---|---|---|---|
| KRW-ZORA | 2025-10-17 | +170 | coin funding | +20 | +7 | +157 | -14 |
| KRW-PYTH | 2024-02-27 | -162 | BTC funding | -9 | +21 | -48 | -127 |
| KRW-HYPER | 2025-07-10 | -148 | coin price | -280 | +2 | +172 | -43 |
| KRW-MON | 2025-11-24 | +102 | coin price | +89 | -1 | +20 | -6 |
| KRW-SKR | 2026-02-24 | +100 | coin funding | +3 | +3 | +97 | -3 |

Funding: 0 hours of the coins and 0 of BTC are missing and filled with the mean. On the close of the settlement's own day instead of the one before, the mean moves by +2.3 bps, one event by at most 46.

## The short's margin of 3.2 N

A liquidation was possible at a daily high in 0 events. The five that needed most:

| market | day | on | high | funding paid | needed |
|---|---|---|---|---|---|
| KRW-MON | 2025-11-24 | 2025-11-26 | +60 % | 0.0 % | 0.87 N |
| KRW-PUMP | 2025-09-11 | 2025-09-14 | +52 % | 0.0 % | 0.77 N |
| KRW-BIGTIME | 2024-09-05 | 2024-09-12 | +42 % | 0.0 % | 0.66 N |
| KRW-XPL | 2025-09-25 | 2025-09-28 | +32 % | 0.0 % | 0.54 N |
| KRW-SPX | 2026-06-16 | 2026-06-17 | +27 % | 0.0 % | 0.49 N |

## Reference for the forward report

The 5 to 95 % range of the mean of so many events, bootstrap over months (`forward_reference` in the json). It decides nothing.

| cost | mean | sd | 5 events | 10 events | 20 events | 40 events |
|---|---|---|---|---|---|---|
| at 26 bps (the book's net) | +621 | 1446 | -268 to +1501 | -4 to +1219 | +187 to +1039 | +318 to +922 |
| at 40 bps (the book's net_flat) | +607 | 1446 | -282 to +1487 | -18 to +1205 | +173 to +1025 | +304 to +908 |

## Every event used

Net at 40 bps; the parts are Hyperliquid less Binance.

| market | day | Hyperliquid | Binance | difference | coin price | BTC price | coin funding | BTC funding | peak | margin needed |
|---|---|---|---|---|---|---|---|---|---|---|
| KRW-PYTH | 2024-02-27 | +2866 | +3029 | -162 | -9 | +21 | -48 | -127 | -0 % | 0.16 N |
| KRW-ZETA | 2024-05-03 | -959 | -951 | -8 | -5 | +8 | +5 | -16 | +19 % | 0.39 N |
| KRW-ONDO | 2024-06-14 | -473 | -401 | -71 | +2 | +3 | -61 | -16 | +8 % | 0.27 N |
| KRW-JUP | 2024-07-04 | -81 | -102 | +20 | +4 | +2 | +3 | +11 | +12 % | 0.30 N |
| KRW-ENS | 2024-07-09 | +1354 | +1349 | +5 | +10 | -6 | +8 | -6 | +4 % | 0.22 N |
| KRW-PENDLE | 2024-08-06 | +139 | +136 | +4 | -5 | +0 | +23 | -14 | +7 % | 0.25 N |
| KRW-BIGTIME | 2024-09-05 | -3837 | -3820 | -17 | -0 | +4 | -0 | -20 | +42 % | 0.66 N |
| KRW-W | 2024-10-02 | +1142 | +1155 | -13 | -4 | -4 | +8 | -14 | +9 % | 0.28 N |
| KRW-INJ | 2024-10-17 | +511 | +511 | +1 | +0 | +2 | +3 | -5 | +5 % | 0.23 N |
| KRW-MEW | 2024-10-21 | -181 | -170 | -12 | -4 | +6 | -9 | -4 | +27 % | 0.48 N |
| KRW-UNI | 2024-10-22 | +839 | +826 | +13 | +9 | +8 | +3 | -6 | +3 % | 0.20 N |
| KRW-PEPE | 2024-11-14 | +1291 | +1209 | +82 | +11 | +10 | +108 | -48 | +17 % | 0.36 N |
| KRW-RENDER | 2024-12-05 | +934 | +904 | +30 | +2 | -1 | +70 | -41 | +9 % | 0.27 N |
| KRW-VIRTUAL | 2025-01-31 | +3555 | +3572 | -17 | -0 | -6 | +3 | -13 | +6 % | 0.24 N |
| KRW-JTO | 2025-02-21 | +59 | +63 | -5 | -8 | -16 | +27 | -9 | +2 % | 0.19 N |
| KRW-COMP | 2025-04-01 | +412 | +455 | -43 | +9 | -1 | -46 | -4 | +10 % | 0.29 N |
| KRW-FIL | 2025-04-04 | +1011 | +1038 | -27 | -21 | +1 | +5 | -12 | +0 % | 0.17 N |
| KRW-TIA | 2025-05-08 | -23 | -37 | +14 | +22 | -8 | +29 | -28 | +24 % | 0.45 N |
| KRW-PENGU | 2025-05-09 | +1033 | +984 | +50 | +12 | +1 | +63 | -27 | +22 % | 0.43 N |
| KRW-ALT | 2025-06-16 | +887 | +834 | +53 | +3 | -5 | +62 | -7 | +17 % | 0.39 N |
| KRW-MOODENG | 2025-07-03 | -842 | -837 | -5 | -12 | +7 | +12 | -12 | +15 % | 0.36 N |
| KRW-HYPER | 2025-07-10 | +2375 | +2523 | -148 | -280 | +2 | +172 | -43 | +18 % | 0.45 N |
| KRW-ENA | 2025-07-11 | -1533 | -1552 | +19 | +2 | -4 | +62 | -41 | +23 % | 0.44 N |
| KRW-OP | 2025-07-28 | +401 | +398 | +4 | -5 | -4 | +18 | -5 | +4 % | 0.21 N |
| KRW-WLD | 2025-09-09 | +2570 | +2584 | -14 | -8 | -5 | +10 | -10 | +8 % | 0.26 N |
| KRW-PUMP | 2025-09-11 | -3122 | -3134 | +12 | +7 | +3 | +12 | -10 | +52 % | 0.77 N |
| KRW-XPL | 2025-09-25 | +3798 | +3718 | +80 | +23 | +0 | +62 | -6 | +32 % | 0.54 N |
| KRW-SUPER | 2025-09-29 | +1513 | +1478 | +34 | -8 | +6 | +45 | -9 | +6 % | 0.25 N |
| KRW-DOOD | 2025-10-07 | +1593 | +1588 | +5 | -8 | -6 | +33 | -14 | +16 % | 0.36 N |
| KRW-YGG | 2025-10-15 | +1604 | +1647 | -43 | -13 | -3 | -10 | -16 | +2 % | 0.19 N |
| KRW-ZORA | 2025-10-17 | +69 | -102 | +170 | +20 | +7 | +157 | -14 | +20 % | 0.43 N |
| KRW-BIO | 2025-10-20 | +94 | +50 | +44 | +23 | +3 | +28 | -11 | -0 % | 0.21 N |
| KRW-MET2 | 2025-11-18 | +1159 | +1152 | +7 | -5 | -5 | +24 | -8 | -0 % | 0.17 N |
| KRW-MON | 2025-11-24 | -216 | -318 | +102 | +89 | -1 | +20 | -6 | +60 % | 0.87 N |
| KRW-ZK | 2026-01-06 | +195 | +163 | +32 | +6 | -10 | +47 | -10 | +3 % | 0.20 N |
| KRW-TAO | 2026-02-16 | +783 | +755 | +28 | -1 | -0 | +34 | -5 | +1 % | 0.17 N |
| KRW-SKR | 2026-02-24 | +1095 | +995 | +100 | +3 | +3 | +97 | -3 | +4 % | 0.25 N |
| KRW-ICP | 2026-03-11 | +439 | +428 | +11 | -21 | +4 | +31 | -4 | +5 % | 0.23 N |
| KRW-ETHFI | 2026-03-19 | +181 | +177 | +4 | +3 | -2 | +7 | -5 | +19 % | 0.39 N |
| KRW-SKY | 2026-03-31 | -13 | -32 | +20 | +3 | +4 | -2 | +14 | +7 % | 0.24 N |
| KRW-CC | 2026-04-15 | +304 | +306 | -2 | -3 | -0 | +3 | -2 | +7 % | 0.24 N |
| KRW-MEGA | 2026-04-30 | +3213 | +3148 | +65 | +17 | +4 | +56 | -11 | +4 % | 0.21 N |
| KRW-WIF | 2026-05-06 | -68 | -62 | -6 | -12 | -2 | +15 | -7 | +10 % | 0.29 N |
| KRW-VVV | 2026-05-12 | -555 | -650 | +94 | +2 | +1 | +90 | +1 | +8 % | 0.26 N |
| KRW-IO | 2026-05-29 | +58 | +71 | -13 | +2 | +1 | -10 | -5 | +16 % | 0.36 N |
| KRW-BABY | 2026-06-05 | +2304 | +2337 | -33 | -20 | +0 | -2 | -12 | +2 % | 0.21 N |
| KRW-SPX | 2026-06-16 | +648 | +642 | +6 | +8 | +2 | +2 | -5 | +27 % | 0.49 N |
