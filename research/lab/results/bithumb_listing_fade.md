# Fading Bithumb won listings: the Upbit rule on independent events

Pre-registered in `results/bithumb_listing_fade_prereg.md` (committed first), the events in `results/bithumb_listing_fade_events.csv` (committed before the run).
Code: `lab.experiments.bithumb_listing_fade`, tests `tests/test_bithumb_listing_fade.py`. The tables below the marker are generated.

## Reading (written after the run)

**Fail by the registered rule: six of the seven conditions do not hold, the idea ends.** 109 events lost 57 bps of N on average after
40 bps and funding, with a clustered t of -0.26. Only the number of events was enough. Perps of the same size gave a
short -29 bps in the same weeks: after a Bithumb listing away from Upbit's the coins did not fall more than others.

- **Before funding and costs nothing is left either.** The coins ended the week 8 bps higher on average, BTC 24 bps:
  the price leg made +16 bps, funding cost 33, costs 40. (Funding's 204 % share is of those 16 bps.) On Upbit the coins
  fell 933 bps.
- **The median is no trade.** It is +378 bps and 62 % won, as on Coinbase: many small falls, a few squeezes. BIGTIME
  (2023-11-30) rose to 4.6 times the entry and cost 171 % of N, RLC 77 % (at its high 3.8 times), BIO 52 % (2.6 times),
  BONK 44 %, PARTI 34 %. The five cost 346 bps of the mean. Without BIGTIME alone it would be +101 bps, still under
  the bar. There is no stop in the rule, and none is tried.
- **How sure.** One standard error is about 215 bps. A mean of 400 bps or more would lie over two of them above what was
  seen, so an effect of Upbit's size (+631) is very unlikely here. A small one, 100 or 200 bps, is not ruled out.
- **What it says about the Upbit result.** The mechanism in its general form, won access brings buyers and they pay, did
  not repeat on Korea's second exchange. The coins had risen only 3.0 % against BTC on their listing day, on Upbit
  23.5 %: Upbit's listings move the price and most of Bithumb's do not. That is an observation after the verdict, not a
  tested reason. The Upbit events and their returns are as they were, but the hoped-for independent support is missing,
  and Coinbase had failed before. Upbit's edge now rests on Upbit alone.
- **What looks good is not a result.** The 23 coins that had been on Upbit for over 30 days made +476 bps (t 2.73). It is
  one of about a dozen views seen after the verdict, and the mechanism would predict the opposite: the 86 coins new to
  won buyers lost 199. The 39 events live on Hyperliquid, 13.7 a year since 2024, lost 281 bps with BIGTIME among them.
- **Events.** The collector's 116 less MET (Upbit's MET2, the same day) plus RON (its perp is RONIN), less seven the
  price checks removed: OGN, CVC, SC, STRAX and AI with a dead or broken perp, BTT and BOB as ticker clashes. OGN is out only
  because the store lacks two days of April 2022. Without RON the mean is -60.
- **Limits.** Coins Bithumb removed before 2026-12-24 are missing. Prices and funding are Binance's.

No other holding time, subset or variant follows. The paper book `lab.paper.upbit_fade` stays unchanged, and no extension
to Bithumb is proposed.

**Checked after the run.** `lab.experiments.bithumb_listing_fade_check` recomputes the 109 events and the 545 control
trades from the raw files without importing the study: no difference in any trade, the same two means and clustered t, and
each event is Bithumb's first day and more than 30 days from Upbit's. The choice of the controls is not computed a
second time; it is `upbit_fade_control`'s code, checked in that study.

<!-- generated below by lab.experiments.bithumb_listing_fade; edit above this line only -->

Generated 2026-12-26T06:17:33+00:00. Nothing from 2026-07-01 00:00 UTC on read. Every price and return is Binance's; bps of N, the notional of one leg; 40 bps a round trip of the pair; every t with the events of one day as one cluster. Trials: hand:bithumb_listing_fade:rule; pool 8,090.

## Verdict: fail

| rule | holds |
|---|---|
| at least 60 events | yes |
| mean net above 150 bps | no |
| t with days clustered above 2 | no |
| month bootstrap 5 % bound above 0 | no |
| both halves above 0 | no |
| mean at 80 bps above 0 | no |
| mean above the controls' mean | no |

## Events

371 won listings on Bithumb from 2021-01-01 to 2026-06-23, 109 are events on 100 days in 48 calendar months. Left out: 91 near an Upbit listing, 69 no perp, 3 pegged, 6 perp dead or reused, 90 perp under 30 days old, 1 renamed or migrated, 2 ticker clash. 64 later listings are counted and unread.

## Result

| set | events | mean | median | won | t |
|---|---|---|---|---|---|
| all events | 109 | -57 | +378 | 62 % | -0.26 |
| at 80 bps | 109 | -97 | +338 | 62 % | -0.45 |
| first half (2021-01-28 to 2024-02-07) | 54 | -346 | +304 | 57 % | -0.92 |
| second half (2024-04-23 to 2026-06-23) | 55 | +227 | +616 | 67 % | 1.07 |
| without the best three | 106 | -120 | +329 | 61 % | -0.55 |
| without funding | 109 | -24 | +390 | 62 % | -0.11 |
| live on Hyperliquid | 39 | -281 | +292 | 62 % | -0.56 |
| not on Hyperliquid | 70 | +68 | +398 | 63 % | 0.36 |
| not on Upbit before | 86 | -199 | +384 | 62 % | -0.75 |
| on Upbit for over 30 days | 23 | +476 | +331 | 65 % | 2.73 |

Month bootstrap, 5 % bound of the mean: -450 bps. Best three: AGLD 2025-01-16 (+2228), IOTX 2023-12-04 (+2137), PROMPT 2025-05-20 (+2129).

The mean split: coin -8, BTC +24, the coin's funding -14, BTC's -18, costs -40. Both legs' funding: -33 bps, 204 % of the price gain.

Worst event: BIGTIME 2023-11-30, -17055 bps. Highest price against a short inside the hold: BIGTIME 2023-11-30, +363 % (closed at -17055 bps). 0 perps stopped trading inside, 0 days held without a stored settlement.

Live on Hyperliquid at the entry: 0 in 2021, 0 in 2022, 5 in 2023, 18 in 2024, 13 in 2025, 3 in 2026; 13.7 a year from 2024-01-01 to 2026-06-23.

## Beside, judging nothing: years and windows

| set | events | mean | median | won | t |
|---|---|---|---|---|---|
| 2021 | 16 | -457 | -307 | 44 % | -0.78 |
| 2022 | 4 | -198 | -167 | 50 % | -0.44 |
| 2023 | 26 | -386 | +362 | 65 % | -0.55 |
| 2024 | 30 | -133 | +181 | 53 % | -0.53 |
| 2025 | 25 | +530 | +1021 | 80 % | 1.57 |
| 2026 | 8 | +335 | +577 | 75 % | 0.79 |
| in sample (to 2023) | 46 | -394 | +282 | 57 % | -0.90 |
| validation (from 2024) | 63 | +190 | +432 | 67 % | 1.00 |

## Matched controls (their mean is judged by the seventh rule)

|  | net | coin | BTC | coin's funding | BTC's funding | costs |
|---|---|---|---|---|---|---|
| events | -57 | -8 | +24 | -14 | -18 | -40 |
| control A (volume) | -29 | -0 | +24 | +5 | -18 | -40 |
| event minus A | -27 | -8 | -1 | -19 | -0 | +0 |

Event minus control A, judging nothing:

| set | events | mean | median | won | t |
|---|---|---|---|---|---|
| all events | 109 | -27 | +252 | 63 % | -0.13 |
| first half (2021-01-28 to 2024-02-07) | 54 | -184 | +151 | 57 % | -0.47 |
| second half (2024-04-23 to 2026-06-23) | 55 | +127 | +422 | 69 % | 0.64 |
| without the best three | 106 | -105 | +222 | 62 % | -0.48 |
| without funding | 109 | -8 | +243 | 63 % | -0.04 |
| live on Hyperliquid | 39 | -464 | +162 | 56 % | -0.94 |
| not on Hyperliquid | 70 | +216 | +420 | 67 % | 1.15 |
| not on Upbit before | 86 | -163 | +261 | 60 % | -0.61 |
| on Upbit for over 30 days | 23 | +479 | +252 | 74 % | 2.08 |

Month bootstrap, 5 % bound of the difference: -434 bps. 75 to 521 candidates an event. 545 control trades in 267 perps; 2 stopped trading inside, 0 opened more than 1.5 times away from the close before, 0 days held without a stored settlement. Mean return of day D against BTC on the perp: events +3.0 %, control A -0.1 %.

## Every event

Peak: the highest price inside the hold over the entry. Upbit: the coin's first won day there.

| coin | day | net | price | BTC | funding | peak | minus A | Upbit | Hyperliquid | controls A |
|---|---|---|---|---|---|---|---|---|---|---|
| BEL | 2021-01-28 | -2787 | -4092 | +1071 | +274 | +59 % | -2548 | no | no | MATIC AXS BLZ FTM STORJ |
| GRT | 2021-02-25 | -745 | -781 | +275 | -199 | +21 % | -781 | 2023-06-01 | no | 1INCH MKR AVAX SXP ETC |
| AAVE | 2021-03-04 | +1122 | -849 | +1955 | +56 | +23 % | +575 | 2021-10-27 | no | SXP AVAX TRX XLM ETC |
| COMP | 2021-03-11 | +677 | +785 | -25 | -43 | +1 % | +2103 | 2025-04-01 | no | QTUM CHZ RUNE OCEAN ICX |
| SUSHI | 2021-03-22 | +1516 | +859 | +655 | +42 | +3 % | +1280 | no | no | EOS BCH ENJ AVAX SXP |
| CHZ | 2021-04-29 | +1610 | +1041 | +537 | +72 | +3 % | +3390 | 2020-04-17 | no | VET BCH SXP UNI LINK |
| RLC | 2021-05-06 | -7691 | -6365 | -1192 | -94 | +277 % | -7830 | no | no | AKRO NEAR LIT OGN KNC |
| DOGE | 2021-05-14 | +996 | +3611 | -2539 | -36 | +1 % | +130 | 2021-02-24 | no | XRP ETH LTC ETC ADA |
| KSM | 2021-05-25 | -1883 | -1417 | -426 | +1 | +18 % | -1044 | no | no | REEF OMG ENJ IOTA COMP |
| BNB | 2021-05-27 | -1495 | -1588 | +187 | -54 | +17 % | -1518 | 2026-12-15 | no | ADA ETC XRP EOS LTC |
| CELR | 2021-06-03 | +1969 | +2663 | -657 | +3 | +0 % | +543 | no | no | LIT UNFI RVN BAL SFP |
| RSR | 2021-06-22 | -503 | -1454 | +1051 | -59 | +21 % | +1255 | 2026-10-12 | no | ICX CHR COTI STORJ EGLD |
| CTK | 2021-07-01 | +895 | +1260 | -190 | -134 | +9 % | +916 | no | no | NKN LIT RVN XEM STMX |
| AXS | 2021-08-12 | -342 | -906 | +538 | +66 | +24 % | +1217 | 2021-04-05 | no | BNB DOGE XRP ADA ETC |
| SOL | 2021-08-19 | -272 | -275 | +17 | +25 | +13 % | -601 | 2021-10-15 | no | FIL RUNE THETA BCH UNI |
| COTI | 2021-12-23 | -373 | +397 | -733 | +2 | +13 % | +25 | no | no | LINA REEF C98 WAVES HBAR |
| 1INCH | 2022-01-13 | +838 | +1330 | -440 | -12 | +5 % | +103 | 2021-10-27 | no | CHZ TRX AR BAT RUNE |
| C98 | 2022-01-26 | +74 | +77 | +28 | +8 | +9 % | +417 | no | no | CELO HBAR ICX LINA ENS |
| EGLD | 2022-02-10 | -408 | +330 | -685 | -13 | +36 % | -580 | 2023-04-27 | no | ANT DUSK CELR KNC BCH |
| AVAX | 2022-03-11 | -1297 | -2043 | +785 | +0 | +22 % | -1462 | 2022-02-08 | no | 1000SHIB ADA GALA BNB ATOM |
| SFP | 2023-02-01 | +864 | +1214 | -326 | +17 | +5 % | +2200 | no | no | RSR LINA NEO MKR REEF |
| SHIB | 2023-02-23 | +577 | +812 | -197 | +2 | +1 % | +209 | 2023-01-18 | no | ADA ETC LINK GALA LTC |
| APT | 2023-03-02 | -44 | +1347 | -1325 | -26 | +0 % | -831 | 2022-10-19 | no | SOL MATIC OP DOGE DYDX |
| INJ | 2023-04-04 | -1692 | -2127 | +721 | -246 | +27 % | -2155 | 2024-10-17 | no | MKR IMX BCH FET GRT |
| OP | 2023-04-10 | -1113 | -1030 | -69 | +25 | +20 % | -133 | 2025-07-28 | no | SOL BNB MATIC APT FTM |
| GMX | 2023-04-26 | +643 | +453 | +219 | +11 | +4 % | +161 | no | no | KLAY ANT MTL PEOPLE LRC |
| DYDX | 2023-05-03 | +920 | +1451 | -495 | +4 | +1 % | +193 | no | no | ETC CTSI LINK AVAX RNDR |
| LDO | 2023-05-09 | -2224 | -1976 | -212 | +4 | +25 % | -1940 | no | no | LINA SXP DOT ATOM EOS |
| CFX | 2023-05-16 | -29 | -61 | +68 | +3 | +11 % | +334 | 2026-07-31 | no | INJ MATIC LTC BNB DOGE |
| STX | 2023-05-23 | +292 | +162 | +173 | -3 | +3 % | +2436 | 2021-04-05 | yes | ATOM COCOS LINA EOS DOT |
| CRV | 2023-06-15 | +598 | -1023 | +1676 | -15 | +17 % | -187 | 2026-08-21 | yes | NEAR GMT AXS ALPHA TRX |
| APE | 2023-07-18 | -34 | +235 | -211 | -18 | +8 % | -86 | no | yes | LINK INJ EOS ETC CFX |
| MASK | 2023-07-27 | +407 | +454 | -10 | +3 | +1 % | +252 | 2023-03-07 | no | CFX DOT APT AVAX ETC |
| CELO | 2023-08-03 | -51 | -99 | +90 | -3 | +2 % | -401 | 2022-03-17 | no | MTL STORJ FLOW OCEAN STX |
| HFT | 2023-08-10 | +317 | +1324 | -963 | -4 | +10 % | +1956 | no | no | PERP BLZ IOTX RVN SPELL |
| JOE | 2023-08-31 | +1338 | +1443 | +121 | -185 | +8 % | +1795 | no | no | NKN COMBO TLM ENS SKL |
| HBAR | 2023-09-14 | +234 | +253 | +16 | +5 | +1 % | +1324 | 2019-09-17 | no | LEVER YGG BAKE FTM FET |
| ID | 2023-09-15 | +961 | +994 | -9 | +16 | +2 % | +962 | 2024-02-07 | no | XMR ALGO STX GTC OGN |
| ASTR | 2023-09-21 | +835 | +710 | +173 | -8 | +1 % | +1355 | 2023-12-18 | no | KAVA GTC KNC C98 LIT |
| EDU | 2023-09-26 | +272 | -167 | +459 | +20 | +16 % | -279 | no | no | OCEAN GAL MAGIC GRT SUSHI |
| ARKM | 2023-10-05 | +620 | +901 | -239 | -2 | +5 % | -42 | 2025-03-11 | no | IMX BEL HOOK XVS AMB |
| API3 | 2023-11-07 | +565 | +526 | +43 | +36 | +6 % | +1086 | 2025-08-19 | no | MAV ZIL ALICE XVS GMX |
| PENDLE | 2023-11-17 | -298 | -541 | +296 | -13 | +9 % | -180 | 2024-08-06 | yes | LRC BNX RSR ANKR CHR |
| BIGTIME | 2023-11-30 | -17055 | -18751 | +1479 | +256 | +363 % | -17118 | 2024-09-05 | yes | MASK AXS STORJ CFX SAND |
| AUDIO | 2023-12-04 | +921 | +1133 | -172 | +0 | +4 % | +966 | no | no | DASH SFP WAXP SPELL KEY |
| IOTX | 2023-12-04 | +2137 | +2407 | -172 | -58 | +18 % | +2286 | 2026-12-09 | no | ONE OMG BAT NKN DASH |
| YGG | 2024-01-08 | -1850 | -861 | -949 | +0 | +11 % | -311 | 2025-10-15 | yes | RDNT CAKE KSM CYBER HBAR |
| MAGIC | 2024-01-15 | +432 | +1165 | -693 | +0 | +17 % | +651 | no | no | MAV COMP CAKE HBAR XLM |
| RAD | 2024-01-15 | -931 | -154 | -693 | -43 | +43 % | -884 | no | no | ICX ORBS DENT SLP NMR |
| KAVA | 2024-01-23 | +331 | -385 | +759 | -3 | +7 % | +141 | 2020-07-23 | no | CHR BAND YFI BOND QTUM |
| ARK | 2024-01-25 | +934 | +294 | +781 | -100 | +11 % | +1362 | 2019-01-01 | yes | DUSK AGLD FLM API3 BAT |
| GAS | 2024-01-31 | +518 | +142 | +415 | +2 | +0 % | +254 | 2019-01-01 | yes | STORJ AAVE SSV BSV MAV |
| NEO | 2024-01-31 | -300 | -629 | +415 | -47 | +7 % | -758 | 2019-01-01 | yes | SUSHI SNX COMP XTZ XMR |
| GTC | 2024-02-07 | +327 | -1354 | +1691 | +29 | +15 % | -157 | 2026-10-12 | no | KAS LIT GMX LQTY IOTX |
| ONDO | 2024-04-23 | -192 | +695 | -864 | +16 | +16 % | -262 | 2024-06-14 | yes | FTM WLD ETHFI FIL ADA |
| NEAR | 2024-05-07 | -19 | +138 | -120 | +3 | +7 % | -497 | 2021-12-15 | yes | 1000SHIB BOME WLD ORDI XRP |
| BONK | 2024-05-16 | -4363 | -4755 | +427 | +5 | +57 % | -4162 | no | yes | BOME AVAX ORDI 1000SHIB FIL |
| AR | 2024-05-28 | -1872 | -2153 | +313 | +8 | +23 % | -1874 | no | yes | W DOT AEVO GALA 1000FLOKI |
| ENS | 2024-05-28 | +646 | +371 | +313 | +2 | +15 % | +194 | 2024-07-09 | yes | RSR ALGO AAVE 1000LUNC ONT |
| XAI | 2024-06-05 | +1995 | +2507 | -402 | -69 | +2 % | +867 | no | yes | NFP MINA GLM SUSHI OM |
| ICP | 2024-06-12 | +1483 | +2017 | -489 | -5 | +0 % | +422 | 2026-03-11 | no | SAND TRX GMT PIXEL AGIX |
| POLYX | 2024-07-11 | -158 | -1183 | +1159 | -95 | +21 % | +1067 | 2019-01-01 | yes | MEME APE TAO TNSR 1000LUNC |
| IO | 2024-08-07 | +118 | -500 | +643 | +15 | +24 % | +447 | 2026-05-29 | yes | LINK ENA BOME ADA FIL |
| ETHFI | 2024-09-05 | -320 | -646 | +348 | +18 | +8 % | +287 | 2026-03-19 | yes | JASMY ATOM ETC RUNE SEI |
| JTO | 2024-09-05 | +243 | -83 | +348 | +18 | +7 % | +990 | 2025-02-21 | yes | BAKE RUNE TAO ETC JUP |
| AUCTION | 2024-10-24 | +1030 | +755 | +315 | -0 | +5 % | +64 | 2024-05-29 | no | MBOX BLZ ONG LQTY EGLD |
| BEAM | 2024-10-24 | +1856 | +1586 | +315 | -5 | +1 % | +818 | 2024-05-31 | no | PYTH LUNA2 ORBS AI FIO |
| TURBO | 2024-11-12 | +1040 | +568 | +496 | +16 | +19 % | -246 | no | yes | APT ENA 1000SHIB ORDI BIGTIME |
| ALT | 2024-11-14 | +295 | -938 | +1257 | +15 | +14 % | +162 | 2025-06-16 | yes | SUPER IMX ENS FIDA BLUR |
| METIS | 2024-11-21 | -2279 | -1999 | -272 | +31 | +27 % | +134 | no | no | CYBER MTL TRU RSR GHST |
| BICO | 2024-11-25 | -1080 | -1361 | +304 | +17 | +27 % | +1319 | no | no | OGN SUSHI ALPHA 1INCH SSV |
| BB | 2024-11-27 | -799 | -1089 | +288 | +42 | +18 % | +1647 | no | no | SUSHI EGLD XTZ API3 ID |
| SKL | 2024-11-27 | -1739 | -1960 | +288 | -27 | +30 % | +681 | no | no | IOTX HOOK BLZ KDA MAV |
| RON | 2024-12-13 | +259 | +654 | -356 | +0 | +16 % | -1850 | no | no | VIDT ILV TLM DIA ARPA |
| SCR | 2024-12-13 | -364 | +38 | -356 | -6 | +13 % | -2512 | no | yes | BLUR ZRX 1000LUNC FLOW SUSHI |
| MOODENG | 2024-12-16 | +783 | +1873 | -1053 | +3 | +3 % | +235 | 2025-07-03 | yes | 1000BONK DOT ETC ACT ENA |
| FIL | 2025-01-06 | +986 | +1780 | -753 | -1 | +2 % | -156 | 2025-04-04 | yes | 1000BONK APT FTM ACT UNI |
| SAFE | 2025-01-10 | +1198 | +248 | +989 | +1 | +2 % | +843 | 2024-10-24 | no | ANKR UMA TLM SWELL DUSK |
| IOTA | 2025-01-11 | +124 | -896 | +1053 | +6 | +26 % | -645 | 2019-01-01 | yes | VET PEOPLE DOGS RUNE OM |
| AGLD | 2025-01-16 | +2228 | +1930 | +393 | -54 | +11 % | +1396 | 2024-11-13 | no | LTC ACT 1000SHIB WLD ONDO |
| AERO | 2025-01-24 | -1281 | -1010 | -232 | +1 | +15 % | -1611 | 2025-08-22 | no | CATI MAGIC BANANA GAS BEAMX |
| COOKIE | 2025-02-10 | +976 | +1632 | -168 | -448 | +13 % | +909 | no | no | HIVE VET CGPT NOT RAYSOL |
| THE | 2025-02-14 | +378 | +550 | -135 | +3 | +16 % | +846 | no | no | ZRO MKR RSR CGPT STX |
| ENA | 2025-02-25 | +267 | +588 | -157 | -123 | +18 % | +834 | 2025-07-11 | yes | FARTCOIN LINK ADA WIF LTC |
| REZ | 2025-04-01 | +1021 | +2422 | -1037 | -324 | +14 % | +86 | no | yes | AR W NEIROETH VET STX |
| GRASS | 2025-04-25 | +1422 | +1200 | +237 | +25 | +8 % | +1811 | no | yes | BROCCOLI714 UXLINK ENS VANA NOT |
| PARTI | 2025-05-08 | -3377 | -3321 | +47 | -63 | +77 % | -365 | no | no | GALA NEIRO ARC PENDLE KAITO |
| PROMPT | 2025-05-20 | +2129 | +1976 | +196 | -2 | +4 % | +2110 | no | yes | USUAL BMT BOME POL AVAAI |
| B3 | 2025-05-28 | +2016 | +2595 | -286 | -253 | +0 % | +2095 | 2026-05-07 | no | STG HOT BAN METIS RPL |
| INIT | 2025-05-30 | +784 | +801 | +28 | -5 | +19 % | +581 | no | yes | UNI OP ETHFI WLD TAO |
| WIF | 2025-06-10 | +1923 | +2503 | -520 | -20 | +2 % | +937 | 2026-05-06 | yes | ENA TRUMP ADA FARTCOIN BNB |
| LISTA | 2025-07-24 | -294 | +29 | -220 | -64 | +31 % | -970 | no | no | AGT BR SSV ZRX MANTA |
| MERL | 2025-07-24 | +1104 | +1372 | -220 | -8 | +16 % | +561 | no | yes | PHB SONIC TRU DASH AWE |
| BIO | 2025-08-19 | -5248 | -4500 | -99 | -609 | +163 % | -5088 | 2025-10-20 | yes | SOPH BANANAS31 ALT COMP KERNEL |
| TAO | 2025-09-18 | +1034 | +1766 | -691 | -1 | +1 % | -104 | 2026-02-16 | yes | NMR APT PYTH TIA INJ |
| KMNO | 2025-09-19 | +1454 | +2024 | -518 | -13 | +11 % | +692 | 2026-08-07 | no | CHILLGUY MORPHO KERNEL SAGA WCT |
| POPCAT | 2025-09-25 | -442 | -1468 | +1060 | +6 | +16 % | -411 | no | yes | PROVE AERO S JTO ATH |
| SAPIEN | 2025-12-05 | +1164 | +1404 | +105 | -305 | +3 % | +772 | no | no | LINEA 1000FLOKI NEIRO PNUT IP |
| STABLE | 2025-12-11 | +1634 | +2447 | -758 | -16 | +13 % | +2 | 2026-12-04 | yes | BDXN RAYSOL XVG AXS NXPC |
| EDEN | 2025-12-16 | +1072 | +1201 | -41 | -48 | +0 % | +958 | no | no | IOTA TAKE HUMA YGG XAI |
| DEXE | 2025-12-19 | +987 | +1132 | -89 | -17 | +2 % | +1594 | no | no | IOTX GUN CETUS PLAY ASTR |
| LIT | 2026-02-16 | +1153 | +1787 | -615 | +21 | +0 % | +300 | 2026-08-24 | yes | VIRTUAL 1000BONK HBAR OP ZRO |
| GPS | 2026-02-24 | +922 | +757 | +666 | -461 | +9 % | +645 | no | no | JUP SOMI BTR JTO PENDLE |
| CYS | 2026-03-12 | -2409 | -2345 | -84 | +61 | +26 % | -2870 | no | no | AVNT APE AR ZKP BAS |
| PHA | 2026-03-20 | +390 | +1160 | -583 | -146 | +15 % | -42 | no | no | AGLD STEEM USELESS LINEA ZK |
| VVV | 2026-04-01 | +539 | +166 | +434 | -21 | +12 % | +364 | 2026-05-12 | yes | GALA ZRO VIRTUAL SAHARA HBAR |
| OPG | 2026-05-22 | +1478 | +1937 | -276 | -143 | +11 % | +1452 | 2026-07-07 | no | CRV ETC HBAR MON OP |
| SPACE | 2026-06-16 | +616 | +1219 | -449 | -114 | +6 % | +904 | no | no | HMSTR W VIC PIEVERSE KAITO |
| CC | 2026-06-23 | -12 | +686 | -653 | -6 | +3 % | +597 | 2026-04-15 | yes | GUN SOON NOT PIEVERSE APR |
