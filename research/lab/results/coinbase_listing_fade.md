# Fading Coinbase listings: short the existing perp for a week, hedged with BTC

Pre-registered in `results/coinbase_listing_fade_prereg.md` (committed first), the events in `results/coinbase_listing_fade_events.csv` (committed before the run).
Code: `lab.experiments.coinbase_listing_fade`, tests `tests/test_coinbase_listing_fade.py`. The tables below the marker are generated.

## Reading (written after the run)

**Fail by the registered rule, the idea ends.** 104 events make +187 bps of N on average after 40 bps, but with a
clustered t of 0.59 where more than 3 was needed. The month bootstrap's 5 % bound is -361 bps and the first half loses
219 bps. Four of the seven conditions hold (count, mean above 150 bps, 80 bps, the 98 events apart from Upbit at +144
bps, t 0.44), three do not.

- **The coins do fall, the trade does not pay reliably.** The median is +810 bps and 68 % of the events win: the
  direction T7 and W6 had already shown. The mean is what a short earns, and rare rallies eat it.
- **The tail is the result.** GALA (2021-11-16) rose to 4.3 times the entry and closed 233 % of N down, STORJ lost 94 %,
  RLC 77 % (at its high 3.8 times the entry), BIO 48 %, KMNO 31 %. These five cost 465 bps of the mean. Without GALA
  alone the mean would be +415 at t 1.85, still under the bar. There is no stop in the rule, and none is tried.
- **Controls.** Perps of the same size gave a short -131 bps, so events minus control A is +318 bps, but at t 0.99 and
  with a bootstrap bound of -228 bps. Against B, matched on the day's return too, it is +337, t 1.04. Unlike on Upbit
  the coins had barely moved on their day (+2.2 % against BTC, there +23.5 %), and their funding was about zero (there
  -294 bps).
- **What looks good is not a result.** The 47 coins live on Hyperliquid or Kraken Futures made +852 bps (t 3.67) and the
  events from 2024 on +678 (t 2.90). Neither judges anything by the pre-registration. They are the best of about ten
  views seen after the verdict, all 47 lie from 2022-09 on and so miss 2021's rallies, and 2026 is at -216. Judging
  them now would be the second variant the registration rules out.
- **What it does not say.** One standard error was about 316 bps, more than Upbit's 200, so t above 3 would have needed
  about +950 bps. An effect of W6's size (200 to 300 bps) could not have passed here. The trade is not shown to pay; it
  is not shown that Coinbase listings do nothing. Nor is it a test of the Upbit fade: only 6 events lie near an Upbit
  listing, and its paper book stays as it is.
- **Limits.** Products Coinbase dropped from its list are missing. ROSE and GMT are left out only because the store lacks
  two days of April 2022. Prices and funding are Binance's.

**Checked after the run.** `lab.experiments.coinbase_listing_fade_check` recomputes the 104 events and the 1,040 control
trades from the raw files without importing the study: no difference in any trade, the same mean and clustered t. Its
first version differed by up to 1.2 % of N, in the funding alone: it put a settlement at exactly 24:00 on the close of
the day before instead of the close of that moment. The error was the check's, the study was not changed. The perps are
the right coins: over the 30 days from the close of L + 1 all 104 moved as the coin did on Coinbase, 103 within 5
points; LINEA is 5.4 points off, from the close of the crash day 2025-10-10. It is the same coin and stays in (without
it +173 bps, t 0.54).

<!-- generated below by lab.experiments.coinbase_listing_fade; edit above this line only -->

Generated 2026-12-25T08:14:12+00:00. Nothing from 2026-07-01 00:00 UTC on read. bps of N, the notional of one leg; 40 bps a round trip of the pair; every t with the events of one day as one cluster. Trials: hand:coinbase_listing_fade:rule; pool 8,086.

## Verdict: fail

| rule | holds |
|---|---|
| at least 60 events | yes |
| mean net above 150 bps | yes |
| t with days clustered above 3 | no |
| month bootstrap 5 % bound above 0 | no |
| both halves above 0 | no |
| mean at 80 bps above 0 | yes |
| the 98 events apart from Upbit above 0 | yes |

## Events

406 Coinbase listings, 104 are events on 84 days in 40 calendar months. Left out: 142 no perp, 4 perp dead or reused, 154 perp under 30 days old, 2 ticker clash. 0 unread.

## Result

| set | events | mean | median | won | t |
|---|---|---|---|---|---|
| all events | 104 | +187 | +810 | 68 % | 0.59 |
| at 80 bps | 104 | +147 | +770 | 67 % | 0.46 |
| first half (2021-03-11 to 2024-11-13) | 53 | -219 | +683 | 70 % | -0.39 |
| second half (2024-11-21 to 2026-04-30) | 51 | +609 | +951 | 67 % | 2.44 |
| without the best three | 101 | +72 | +808 | 67 % | 0.23 |
| without funding | 104 | +209 | +826 | 67 % | 0.66 |
| reachable (Hyperliquid or Kraken) | 47 | +852 | +951 | 77 % | 3.67 |
| not reachable | 57 | -361 | +666 | 61 % | -0.69 |
| apart from Upbit (no won listing within 30 days) | 98 | +144 | +808 | 68 % | 0.44 |
| near an Upbit listing | 6 | +886 | +1480 | 67 % | 1.15 |

Month bootstrap, 5 % bound of the mean: -361 bps. Best three: PNUT 2025-01-14 (+4947), MORPHO 2025-02-27 (+4045), TURBO 2024-12-11 (+3218).

Worst event: GALA 2021-11-16, -23300 bps. Highest price against a short inside the hold: GALA 2021-11-16, +326 % (closed at -23300 bps). 0 perps stopped trading inside, 0 days held without a stored settlement.

## Beside, judging nothing: years and windows

| set | events | mean | median | won | t |
|---|---|---|---|---|---|
| 2021 | 26 | -1040 | +720 | 62 % | -0.94 |
| 2022 | 18 | +359 | +721 | 72 % | 1.60 |
| 2023 | 3 | +462 | +683 | 67 % | 1.03 |
| 2024 | 9 | +1504 | +1384 | 100 % | 3.83 |
| 2025 | 37 | +742 | +1081 | 73 % | 2.66 |
| 2026 | 11 | -216 | -450 | 36 % | -0.42 |
| in sample (to 2023) | 47 | -408 | +683 | 66 % | -0.65 |
| validation (from 2024) | 57 | +678 | +951 | 70 % | 2.90 |

## Beside, judging nothing: matched controls

|  | net | coin | BTC | coin's funding | BTC's funding | costs |
|---|---|---|---|---|---|---|
| events | +187 | +249 | -0 | +0 | -22 | -40 |
| control A (volume) | -131 | -82 | -0 | +13 | -22 | -40 |
| event minus A | +318 | +331 | +0 | -12 | +0 | +0 |
| control B (volume, day d) | -150 | -90 | -0 | +3 | -22 | -40 |
| event minus B | +337 | +340 | +0 | -3 | +0 | +0 |

Event minus control A:

| set | events | mean | median | won | t |
|---|---|---|---|---|---|
| all events | 104 | +318 | +721 | 73 % | 0.99 |
| first half (2021-03-11 to 2024-11-13) | 53 | +149 | +773 | 74 % | 0.26 |
| second half (2024-11-21 to 2026-04-30) | 51 | +494 | +694 | 73 % | 1.89 |
| without the best three | 101 | +138 | +588 | 72 % | 0.47 |
| without funding | 104 | +331 | +691 | 72 % | 1.02 |
| reachable (Hyperliquid or Kraken) | 47 | +715 | +749 | 79 % | 2.95 |
| not reachable | 57 | -9 | +382 | 68 % | -0.02 |
| apart from Upbit (no won listing within 30 days) | 98 | +317 | +757 | 73 % | 0.94 |
| near an Upbit listing | 6 | +338 | +172 | 67 % | 0.36 |

Event minus control B:

| set | events | mean | median | won | t |
|---|---|---|---|---|---|
| all events | 104 | +337 | +621 | 68 % | 1.04 |
| first half (2021-03-11 to 2024-11-13) | 53 | +13 | +552 | 60 % | 0.02 |
| second half (2024-11-21 to 2026-04-30) | 51 | +673 | +671 | 76 % | 3.05 |
| without the best three | 101 | +125 | +552 | 67 % | 0.42 |
| without funding | 104 | +340 | +572 | 68 % | 1.04 |
| reachable (Hyperliquid or Kraken) | 47 | +723 | +693 | 77 % | 3.11 |
| not reachable | 57 | +18 | +526 | 61 % | 0.03 |
| apart from Upbit (no won listing within 30 days) | 98 | +334 | +631 | 69 % | 0.98 |
| near an Upbit listing | 6 | +386 | -0 | 50 % | 0.45 |

73 to 515 candidates an event. Mean return of day d against BTC: events +2.2 %, control A +0.0 %, control B +1.0 %. A: 520 control trades in 261 perps; 0 stopped trading inside, 0 opened more than 1.5 times away from the close before, 0 days held without a stored settlement. Month bootstrap, 5 % bound of the difference: -228 bps. B: 520 control trades in 280 perps; 0 stopped trading inside, 0 opened more than 1.5 times away from the close before, 0 days held without a stored settlement. Month bootstrap, 5 % bound of the difference: -223 bps.

## Every event

Peak: the highest price inside the hold over the entry. Upbit: the coin's first won day there.

| coin | day | net | price | BTC | funding | peak | minus A | minus B | Upbit | apart | reachable |
|---|---|---|---|---|---|---|---|---|---|---|---|
| MATIC | 2021-03-11 | +537 | +482 | -25 | +120 | +24 % | +323 | +2179 | 2021-10-15 | yes | no |
| SKL | 2021-03-11 | +1212 | +1159 | -25 | +119 | +60 % | +3271 | +2729 | no | yes | no |
| SUSHI | 2021-03-11 | -712 | -587 | -25 | -59 | +26 % | -787 | -762 | no | yes | no |
| ADA | 2021-03-18 | +17 | +1087 | -1105 | +75 | +9 % | +214 | -196 | 2019-01-01 | yes | no |
| ANKR | 2021-03-25 | -2093 | -3749 | +1455 | +240 | +84 % | -1409 | -274 | 2019-04-01 | yes | no |
| CRV | 2021-03-25 | -2486 | -3975 | +1455 | +73 | +51 % | -1977 | -409 | 2026-08-21 | yes | no |
| STORJ | 2021-03-25 | -9363 | -11081 | +1455 | +303 | +168 % | -7316 | -7031 | no | yes | no |
| 1INCH | 2021-04-09 | +1053 | +484 | +558 | +51 | +5 % | +10864 | +11532 | 2021-10-27 | yes | no |
| ENJ | 2021-04-09 | +1900 | +1214 | +558 | +167 | +4 % | +4078 | +3519 | no | yes | no |
| BAT | 2021-04-20 | -30 | +268 | -249 | -10 | +4 % | +1595 | -775 | 2019-01-01 | yes | no |
| MANA | 2021-04-20 | +347 | +647 | -249 | -11 | +4 % | +1138 | +1007 | 2019-03-28 | yes | no |
| RLC | 2021-05-06 | -7691 | -6365 | -1192 | -94 | +277 % | -7974 | -8139 | no | yes | no |
| TRB | 2021-05-06 | -473 | +768 | -1192 | -8 | +51 % | +110 | -609 | no | yes | no |
| DOGE | 2021-06-03 | +1168 | +1862 | -657 | +2 | +0 % | +62 | -14 | 2021-02-24 | yes | no |
| DOT | 2021-06-16 | +1893 | +3143 | -1225 | +14 | +4 % | +965 | +965 | 2020-10-05 | yes | no |
| CHZ | 2021-06-17 | +1357 | +2307 | -898 | -13 | +0 % | +8 | +160 | 2020-04-17 | yes | no |
| SOL | 2021-06-17 | +1125 | +2067 | -898 | -5 | +1 % | +87 | +123 | 2021-10-15 | yes | no |
| AXS | 2021-08-12 | -342 | -906 | +538 | +66 | +24 % | +1217 | +1217 | 2021-04-05 | yes | no |
| COTI | 2021-08-26 | +1289 | +790 | +522 | +17 | +14 % | +2195 | +3947 | no | yes | no |
| YFII | 2021-09-01 | +1420 | +2014 | -569 | +16 | +3 % | +832 | +619 | no | yes | no |
| SHIB | 2021-09-09 | -1469 | -1684 | +287 | -32 | +21 % | -331 | -2625 | 2023-01-18 | yes | no |
| ZEN | 2021-09-16 | +1742 | +2391 | -611 | +2 | +0 % | +896 | +813 | no | yes | no |
| AVAX | 2021-09-30 | +3018 | +760 | +2287 | +11 | +10 % | +3187 | +3279 | 2022-02-08 | yes | no |
| CVC | 2021-11-03 | +902 | +612 | +314 | +17 | +10 % | +1351 | -60 | 2019-01-01 | yes | no |
| GALA | 2021-11-16 | -23300 | -22875 | -421 | +37 | +326 % | -21513 | -23473 | no | yes | no |
| BLZ | 2021-12-09 | +1950 | +1976 | +18 | -5 | +4 % | +1434 | +1200 | no | yes | no |
| UNFI | 2022-01-25 | +1172 | +733 | +473 | +7 | +2 % | +2240 | +1762 | no | yes | no |
| ALICE | 2022-02-24 | +499 | -494 | +1079 | -46 | +16 % | +773 | +1075 | no | yes | no |
| FLOW | 2022-05-19 | +1095 | +1559 | -371 | -52 | +2 % | +852 | +552 | no | yes | no |
| SAND | 2022-05-26 | +311 | -42 | +426 | -33 | +12 % | +2713 | +526 | 2021-01-21 | yes | no |
| KSM | 2022-06-02 | +776 | +935 | -113 | -6 | +0 % | +916 | +702 | no | yes | no |
| C98 | 2022-06-07 | -156 | +2824 | -2891 | -50 | +15 % | -286 | -251 | no | yes | no |
| ATA | 2022-06-16 | -1489 | -1779 | +348 | -17 | +29 % | -335 | -446 | no | yes | no |
| DAR | 2022-06-16 | -64 | -386 | +348 | +14 | +8 % | +916 | +929 | no | yes | no |
| MTL | 2022-07-21 | +881 | +678 | +299 | -56 | +1 % | +916 | +1085 | 2019-01-01 | yes | no |
| CELR | 2022-08-16 | +1137 | +2145 | -975 | +7 | +2 % | +925 | +674 | no | yes | no |
| NEAR | 2022-09-01 | -1219 | -785 | -404 | +10 | +9 % | -907 | -991 | 2021-12-15 | yes | yes |
| OCEAN | 2022-09-08 | +1099 | +970 | +198 | -28 | +13 % | +216 | -11 | no | yes | no |
| INJ | 2022-09-20 | -1354 | -1369 | +108 | -53 | +27 % | -1184 | -760 | 2024-10-17 | yes | no |
| HBAR | 2022-10-13 | +808 | +1015 | -171 | +3 | +1 % | +951 | +788 | 2019-09-17 | yes | no |
| LDO | 2022-11-17 | +666 | +747 | -54 | +14 | +5 % | +911 | +892 | no | yes | no |
| LIT | 2022-12-06 | +1349 | +984 | +409 | -4 | +28 % | +382 | +450 | 2026-08-24 | yes | no |
| EGLD | 2022-12-07 | +857 | +308 | +580 | +10 | +5 % | +420 | +622 | 2023-04-27 | yes | yes |
| ANT | 2022-12-08 | +87 | +46 | +79 | +2 | +13 % | -413 | -530 | no | yes | no |
| KAVA | 2023-01-19 | +683 | -193 | +918 | -2 | +13 % | +804 | +859 | 2020-07-23 | yes | yes |
| AUDIO | 2023-01-26 | +1100 | +924 | +214 | +3 | +4 % | +1071 | +640 | no | yes | no |
| VET | 2023-09-13 | -398 | -701 | +343 | -0 | +12 % | -248 | -191 | 2020-04-07 | yes | no |
| ARKM | 2024-04-02 | +2409 | +1888 | +562 | -2 | +2 % | +1805 | +1863 | 2025-03-11 | yes | no |
| ZETACHAIN | 2024-09-23 | +129 | +191 | +1 | -23 | +20 % | +146 | +261 | 2024-05-03 | yes | yes |
| ZK | 2024-09-25 | +146 | +576 | -395 | +5 | +17 % | -816 | -961 | 2026-01-06 | yes | yes |
| IO | 2024-10-09 | +418 | -701 | +1153 | +6 | +24 % | +421 | +1294 | 2026-05-29 | yes | yes |
| PEPE | 2024-11-13 | +1384 | +988 | +429 | +8 | +25 % | +219 | -377 | 2024-11-14 | no | yes |
| WIF | 2024-11-13 | +3089 | +2680 | +429 | +20 | +5 % | +1985 | +1328 | 2026-05-06 | yes | yes |
| FLOKI | 2024-11-21 | +1179 | +1492 | -272 | -1 | +2 % | +2778 | +1664 | no | yes | yes |
| MOODENG | 2024-12-04 | +1563 | +1278 | +248 | +77 | +21 % | +694 | +419 | 2025-07-03 | yes | yes |
| TURBO | 2024-12-11 | +3218 | +3353 | -92 | -3 | +1 % | +2116 | +1638 | no | yes | yes |
| PNUT | 2025-01-14 | +4947 | +3993 | +995 | -0 | +10 % | +4225 | +3916 | no | yes | yes |
| ETHFI | 2025-02-06 | -809 | -766 | +5 | -8 | +13 % | +48 | +694 | 2026-03-19 | yes | yes |
| PENGU | 2025-02-13 | +1571 | +1440 | +175 | -5 | +14 % | +1523 | +1217 | 2025-05-09 | yes | yes |
| POPCAT | 2025-02-13 | +2092 | +1958 | +175 | -0 | +22 % | +1524 | +1130 | no | yes | yes |
| PYTH | 2025-02-20 | -95 | +1337 | -1383 | -10 | +5 % | +581 | +693 | 2024-02-27 | yes | yes |
| TAO | 2025-02-20 | +1481 | +2917 | -1383 | -13 | +6 % | +3259 | +2362 | 2026-02-16 | yes | yes |
| MORPHO | 2025-02-27 | +4045 | +3472 | +616 | -4 | +0 % | +1713 | +1765 | 2026-07-25 | yes | yes |
| REZ | 2025-03-06 | +812 | +2630 | -979 | -799 | +10 % | +918 | +3038 | no | yes | yes |
| COOKIE | 2025-03-11 | +2779 | +2892 | -28 | -44 | +2 % | +3316 | +2815 | no | yes | yes |
| ALT | 2025-03-27 | +2321 | +2837 | -460 | -17 | +0 % | +1485 | +831 | 2025-06-16 | yes | yes |
| PENDLE | 2025-03-27 | -1590 | -1080 | -460 | -10 | +16 % | -3557 | -3171 | 2024-08-06 | yes | yes |
| RSR | 2025-04-22 | +85 | +22 | +85 | +17 | +7 % | +798 | +542 | 2026-10-12 | yes | yes |
| WLD | 2025-04-30 | +2022 | +1761 | +304 | -3 | +3 % | +1240 | +716 | 2025-09-09 | yes | yes |
| ENA | 2025-06-05 | -581 | -958 | +409 | +9 | +33 % | -363 | -178 | 2025-07-11 | yes | yes |
| CAKE | 2025-06-12 | +1144 | +1286 | -95 | -7 | +0 % | +468 | +504 | no | yes | yes |
| FARTCOIN | 2025-06-12 | +1405 | +1528 | -95 | +13 | +8 % | +749 | +712 | no | yes | yes |
| S | 2025-06-24 | +1394 | +1480 | -37 | -8 | +1 % | +1027 | +358 | no | yes | yes |
| W | 2025-07-02 | +951 | +771 | +221 | -1 | +3 % | +942 | +959 | 2024-10-02 | yes | yes |
| BIO | 2025-07-31 | -4844 | -4844 | +149 | -108 | +74 % | -5739 | -4322 | 2025-10-20 | yes | yes |
| COSMOSDYDX | 2025-08-07 | -816 | -850 | +70 | +4 | +24 % | -975 | -1566 | no | yes | yes |
| WCT | 2025-08-14 | +238 | +760 | -489 | +6 | +4 % | -201 | -58 | 2025-04-16 | yes | yes |
| AWE | 2025-09-04 | -210 | -606 | +429 | +8 | +13 % | +71 | +257 | 2020-03-24 | yes | no |
| SPX | 2025-09-09 | +1081 | +649 | +471 | +2 | +8 % | +588 | +1164 | 2026-06-16 | yes | yes |
| DOLO | 2025-09-11 | +1214 | +1204 | +138 | -88 | +14 % | +1676 | +1141 | no | yes | no |
| KMNO | 2025-09-11 | -3135 | -3237 | +138 | +4 | +47 % | -3098 | +64 | 2026-08-07 | yes | no |
| LAYER | 2025-09-11 | +88 | -20 | +138 | +10 | +3 % | +113 | +131 | 2025-02-12 | yes | yes |
| LINEA | 2025-10-09 | +1575 | +2741 | -1106 | -19 | +1 % | -28 | +377 | 2025-09-10 | no | yes |
| BNB | 2025-10-22 | -175 | -339 | +228 | -24 | +10 % | +88 | +644 | 2026-12-15 | yes | yes |
| TON | 2025-11-18 | +647 | +1309 | -602 | -20 | +0 % | -27 | +309 | no | yes | yes |
| ASTER | 2025-11-20 | +1388 | +872 | +542 | +14 | +5 % | +1025 | +1127 | no | yes | yes |
| MON | 2025-11-24 | -318 | -72 | -227 | +21 | +62 % | +124 | -580 | 2025-11-24 | no | yes |
| FLUID | 2025-11-25 | +1136 | +1058 | +449 | -331 | +7 % | +130 | +468 | 2025-09-24 | yes | no |
| XPL | 2025-12-02 | +570 | +451 | +152 | +6 | +13 % | +948 | +440 | 2025-09-25 | yes | yes |
| JUPITER | 2025-12-09 | +1105 | +1691 | -519 | -27 | +3 % | +3478 | +1301 | 2024-07-04 | yes | yes |
| HYPER | 2025-12-10 | +1171 | +1924 | -628 | -85 | +10 % | +765 | +1699 | 2025-07-10 | yes | yes |
| PLUME | 2025-12-10 | +1765 | +2641 | -628 | -208 | +0 % | +786 | +671 | 2025-11-26 | no | no |
| BEAM | 2025-12-16 | +1015 | +1091 | -41 | +6 | +1 % | +1345 | +1120 | 2024-05-31 | yes | no |
| RAY | 2026-01-14 | +809 | +1616 | -774 | +6 | +0 % | +884 | +468 | 2025-06-19 | yes | yes |
| SENT | 2026-01-22 | -2239 | -611 | -549 | -1039 | +19 % | -3162 | -2003 | 2026-01-29 | no | no |
| DOOD | 2026-02-05 | -246 | -750 | +537 | +7 | +19 % | +438 | -1143 | 2025-10-07 | yes | yes |
| HYPE | 2026-02-05 | +1114 | +604 | +537 | +14 | +11 % | +1619 | +6580 | 2026-11-10 | yes | yes |
| DEEP | 2026-02-11 | -2114 | -1813 | -94 | -167 | +36 % | -2231 | -2051 | 2025-04-22 | yes | no |
| RAVE | 2026-02-11 | -570 | -511 | -94 | +75 | +15 % | -98 | -418 | no | yes | no |
| WAL | 2026-02-11 | -450 | -256 | -94 | -60 | +14 % | -1156 | +2517 | 2025-03-28 | yes | no |
| ICNT | 2026-03-25 | -732 | -233 | -450 | -9 | +20 % | -781 | -279 | no | yes | no |
| SIGN | 2026-04-21 | +818 | +1117 | +1 | -260 | +2 % | +364 | +852 | 2025-04-29 | yes | no |
| VIRTUAL | 2026-04-29 | -1916 | -2645 | +745 | +25 | +30 % | -1328 | -1461 | 2025-01-31 | yes | yes |
| MEGA | 2026-04-30 | +3148 | +2774 | +480 | -66 | +4 % | +4089 | +4230 | 2026-04-30 | no | yes |
