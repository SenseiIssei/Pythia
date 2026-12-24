# Upbit listing fade: matched control group and a late entry

Pre-registered in `results/upbit_fade_control_prereg.md` (committed first), the events in `results/upbit_listing_fade_events.csv`. Code:
`lab.experiments.upbit_fade_control`, tests `tests/test_upbit_fade_control.py`. The tables below the marker are generated.

## Reading (written after the run)

**Pass by the registered rule, all four conditions.** In the week after its won listing a coin fell 712 bps of N more
than the five perps of its size did (t 3.40, month bootstrap's 5 % bound +402, halves +666 and +758). The controls
themselves gave a short -81 bps on average: coins of this size did not fall against BTC anyway, so the fade's +631 bps
is not a small-coin effect. It stays a backtest, and these points belong to it:

- **The registry.** The pool holds 8,056 trials with this one; the best of that many tests of pure noise is expected
  about 3.8 standard errors above zero. t is 3.40, on the same 95 events that had already passed. A control removes one
  explanation, it adds no new events.
- **Rising controls carry part of it.** The three best differences (PYTH, ZORA, 1INCH) owe much to controls that ran away
  (H lost a short 232 % of N, WIF 133 %). The controls' median is +168 bps against their mean of -81. Without those three
  events the difference is +559, t 2.85.
- **Listing or jump (control B, not judged).** Against coins that also rose on day d the difference is +776 bps, t 3.38:
  a jump alone was not followed by such a fall. But the events rose 23.5 % on average on their day and B's controls only
  10.0 %: in 23 events no candidate had jumped as far, in 43 fewer than five had. For the largest jumps B cannot tell the
  listing from the jump. B's second half has t 1.70.
- **Funding is the listing's own cost.** The events paid 294 bps, the controls received 6. Before funding the difference
  is +1,012 bps, so shorts take about 30 % less home than the price suggests. F and SENT lost mostly through it.
- **One hour later costs 122 bps** (t -2.34) on the 73 events with spot bars: +685 instead of +807. The fade survives it.
  F, the worst event, had no spot market yet and is not in these numbers, so their level is too friendly; the late entry
  was not compared with controls.
- **Weak parts.** 2024 +321 (t 0.66), 2022 three events at +9, the 38 events not live on Hyperliquid or Kraken t 1.35.
- **Limits.** Upbit removes markets from its list, so a control may have had a won listing nobody can see here. Later
  listing days kept coins out of the controls, a look-ahead in the sample choice only. Prices and funding are Binance's.

**What a paper book's own registration must fix, if the owner says yes** (no book is built here):
1. **The venue.** One venue, only perps live there on the day (57 of 95 were on Hyperliquid or Kraken Futures), its own
   prices and funding, and its measured costs in such coins against the 40 bps assumed here.
2. **The margin for a tripling.** F rose to three times the entry and paid 56 % of N in funding: about 2.6 N of
   collateral for the short leg plus maintenance, or a stop, which would be a new rule and a new trial. Also the size per
   event, and the number held at once: up to 4 here, up to 3 among the reachable.
3. **The entry time.** A fixed clock time after 00:00 UTC, how the listing is seen by then (the collector sees a market
   about 40 minutes after it opens), and from when on an event is skipped.
4. **The judgement.** How many events and what bar decide (40 events in 2025, 19 in the first half of 2026), controls
   chosen the same way recorded beside it, and whether the 53 later markets, still unread, serve as R6's one look.

Checked after the run: a second program, sharing only the hand list with the study, chooses the same controls A and B for
all 95 events from the raw files and gives the same returns for every trade and for both spot entries (difference under
1e-9).

<!-- generated below by lab.experiments.upbit_fade_control; edit above this line only -->

Generated 2026-12-24T05:38:17+00:00. Nothing from 2026-07-01 00:00 UTC on read. bps of N, the notional of one leg; won is the share above 0. Trials: hand:upbit_fade_control:diff; pool 8,056. The 95 events give the stored returns (largest difference 0).

## Verdict: pass

| rule | holds |
|---|---|
| mean difference above 150 bps | yes |
| t above 2 | yes |
| month bootstrap 5 % bound above 0 | yes |
| both halves above 0 | yes |

## Event minus control A (judged)

| set | events | mean | median | won | t |
|---|---|---|---|---|---|
| all events | 95 | +712 | +723 | 71 % | 3.40 |
| first half (2021-02-24 to 2025-06-10) | 47 | +666 | +686 | 68 % | 2.79 |
| second half (2025-06-16 to 2026-06-16) | 48 | +758 | +734 | 73 % | 2.20 |
| reachable (Hyperliquid or Kraken) | 57 | +835 | +535 | 70 % | 3.57 |
| not reachable | 38 | +528 | +1155 | 71 % | 1.35 |
| without the best three | 92 | +559 | +692 | 70 % | 2.85 |
| without funding | 95 | +1012 | +879 | 76 % | 5.66 |
| without controls that broke | 95 | +712 | +723 | 71 % | 3.40 |

Month bootstrap, 5 % bound of the mean: +402 bps. Best three: KRW-PYTH 2024-02-27 (+6212), KRW-ZORA 2025-10-17 (+5653), KRW-1INCH 2021-10-27 (+4390). 80 to 527 candidates an event. 475 control trades in 284 perps; 0 stopped trading inside, 0 opened more than 1.5 times away from the close before, 0 days held without a stored settlement. Distance to the event, median: volume a factor of 1.02, day d's return 12.8 points.

## Where it comes from

|  | net | coin | BTC | coin's funding | BTC's funding | costs |
|---|---|---|---|---|---|---|
| events | +631 | +933 | +47 | -294 | -15 | -40 |
| control A | -81 | -79 | +47 | +6 | -15 | -40 |
| event minus A | +712 | +1012 | +0 | -300 | -0 | +0 |
| control B | -145 | -113 | +50 | -27 | -15 | -40 |
| event minus B | +776 | +1045 | -3 | -267 | -0 | +0 |

## Event minus control B, matched on day d's return too (judging nothing)

| set | events | mean | median | won | t |
|---|---|---|---|---|---|
| all events | 95 | +776 | +584 | 64 % | 3.38 |
| first half (2021-02-24 to 2025-06-10) | 47 | +950 | +584 | 68 % | 3.30 |
| second half (2025-06-16 to 2026-06-16) | 48 | +606 | +538 | 60 % | 1.70 |
| reachable (Hyperliquid or Kraken) | 57 | +677 | +205 | 58 % | 2.73 |
| not reachable | 38 | +924 | +869 | 74 % | 2.10 |
| without the best three | 92 | +568 | +527 | 63 % | 2.81 |
| without funding | 95 | +1043 | +734 | 69 % | 5.14 |
| without controls that broke | 95 | +776 | +584 | 64 % | 3.38 |

Month bootstrap, 5 % bound of the mean: +422 bps. Mean return of day d against BTC: events +23.5 %, control A -0.6 %, control B +10.0 %. 475 control trades in 285 perps; 5 stopped trading inside, 0 opened more than 1.5 times away from the close before, 0 days held without a stored settlement. Distance to the event, median: volume a factor of 1.89, day d's return 2.4 points.

## The controls themselves

| set | events | mean | median | won | t |
|---|---|---|---|---|---|
| events | 95 | +631 | +826 | 73 % | 3.10 |
| control A | 95 | -81 | +168 | 56 % | -0.64 |
| control B | 95 | -145 | +161 | 55 % | -0.89 |

## Late entry, on spot prices (judging nothing)

73 of 95 events have the spot bars. Left out: 1 no spot bar at the entry (F); 21 no spot bars (BLUR, ZETA, ONDO, JUP, BIGTIME, MEW, VIRTUAL, MOODENG, SYRUP, AERO, DOOD, IN, ZORA, MON, SKR, CC, SOON, PIEVERSE, VVV, IRYS, SPX).

| set | events | mean | median | won | t |
|---|---|---|---|---|---|
| daily close of d, spot | 73 | +807 | +832 | 79 % | 4.05 |
| one hour later, spot | 73 | +685 | +726 | 71 % | 3.88 |
| later minus daily close | 73 | -122 | -170 | 32 % | -2.34 |
| the same events on the perp | 73 | +779 | +834 | 78 % | 3.88 |

## Beside, judging nothing: event minus control A

| set | events | mean | median | won | t |
|---|---|---|---|---|---|
| 2021 | 7 | +1586 | +2134 | 71 % | 2.22 |
| 2022 | 3 | +9 | +342 | 67 % | 0.01 |
| 2023 | 8 | +1091 | +1155 | 88 % | 3.37 |
| 2024 | 18 | +321 | +182 | 56 % | 0.66 |
| 2025 | 40 | +673 | +713 | 72 % | 1.90 |
| 2026 | 19 | +796 | +723 | 74 % | 1.62 |
| in sample (to 2023) | 18 | +1103 | +1155 | 78 % | 3.27 |
| validation (from 2024) | 77 | +621 | +686 | 69 % | 2.53 |

## Every event

Day d: the coin's return on the listing day minus BTC's.

| market | day | event | A | minus A | minus B | day d | controls A |
|---|---|---|---|---|---|---|---|
| KRW-DOGE | 2021-02-24 | +1158 | -178 | +1335 | +1902 | +17 % | DOT LINK LTC BNB BCH |
| KRW-AXS | 2021-04-05 | +1931 | -204 | +2134 | +2726 | +57 % | STORJ QTUM DASH AKRO ZEC |
| KRW-SOL | 2021-10-15 | -2238 | -1199 | -1039 | -1812 | +1 % | XRP FTM ETH AVAX DOT |
| KRW-1INCH | 2021-10-27 | +2944 | -1446 | +4390 | +3642 | +48 % | C98 CRV SUSHI SRM GALA |
| KRW-AAVE | 2021-10-27 | +718 | -1718 | +2436 | +7659 | +2 % | ALICE THETA TRX SUSHI XLM |
| KRW-ALGO | 2021-11-18 | +483 | -1974 | +2457 | +3966 | +17 % | OMG CRV ETC ENJ ONE |
| KRW-NEAR | 2021-12-15 | -1101 | -487 | -614 | +8 | +4 % | CHZ XTZ ETC ONE TRX |
| KRW-AVAX | 2022-02-08 | -696 | +505 | -1200 | -1297 | +3 % | GALA 1000SHIB MANA LINK DOT |
| KRW-CELO | 2022-03-17 | +42 | -842 | +884 | +765 | +15 % | ARPA KAVA COMP SNX COTI |
| KRW-GMT | 2022-05-04 | +3311 | +2969 | +342 | +857 | -2 % | ETH LUNA NEAR APE SOL |
| KRW-SHIB | 2023-01-18 | +706 | -1004 | +1710 | +3481 | +8 % | AVAX EOS 1000LUNC OP NEAR |
| KRW-MASK | 2023-03-07 | +1918 | +768 | +1150 | +1059 | +5 % | HOOK FET NEAR EOS APE |
| KRW-EGLD | 2023-04-27 | +834 | +299 | +535 | +448 | +2 % | LRC PEOPLE HOT STMX RSR |
| KRW-GRT | 2023-06-01 | +983 | +765 | +218 | -72 | -3 % | UNI STMX NEO ALPHA ACH |
| KRW-BLUR | 2023-06-27 | +826 | -334 | +1160 | +1979 | +12 % | IMX HOOK AAVE XMR WAVES |
| KRW-IMX | 2023-07-28 | -63 | +188 | -251 | -388 | +2 % | QTUM LIT ROSE PEOPLE STG |
| KRW-MINA | 2023-10-24 | +2066 | -573 | +2639 | +2295 | +57 % | JASMY ONT YFI PENDLE TRU |
| KRW-ASTR | 2023-12-18 | -603 | -2173 | +1571 | +881 | +26 % | ONE DAR RSR DUSK BAT |
| KRW-ID | 2024-02-07 | +239 | +578 | -338 | +389 | +84 % | C98 UNFI LPT AGIX PERP |
| KRW-PYTH | 2024-02-27 | +3029 | -3184 | +6212 | +6510 | +19 % | ONDO ENS BCH ATOM WIF |
| KRW-ZETA | 2024-05-03 | -951 | +434 | -1385 | -719 | +14 % | MAVIA COTI ENJ DUSK ASTR |
| KRW-AUCTION | 2024-05-29 | +1414 | +242 | +1172 | +564 | +36 % | AXL EGLD ANKR CHR COMP |
| KRW-BEAM | 2024-05-31 | +1807 | +882 | +924 | +1393 | +9 % | EGLD ID XVG BEL ANKR |
| KRW-ONDO | 2024-06-14 | -401 | +558 | -960 | -869 | -1 % | AVAX FIL NEAR JASMY UNI |
| KRW-JUP | 2024-07-04 | -102 | -1489 | +1387 | +489 | -1 % | LPT AAVE OM DYDX REZ |
| KRW-ENS | 2024-07-09 | +1349 | -467 | +1816 | +1535 | +0 % | 1000SHIB 1000FLOKI 1000BONK CRV BOME |
| KRW-PENDLE | 2024-08-06 | +136 | +162 | -26 | -359 | +21 % | AAVE AEVO SEI JTO OM |
| KRW-BIGTIME | 2024-09-05 | -3820 | -662 | -3157 | -2047 | +19 % | AXS RSR HIGH MANTA KAS |
| KRW-CKB | 2024-09-13 | -2573 | -45 | -2527 | -73 | +46 % | ALICE UNFI ZEN AMB MINA |
| KRW-W | 2024-10-02 | +1155 | +307 | +848 | +601 | +13 % | PYTH VOXEL KAS MASK HBAR |
| KRW-INJ | 2024-10-17 | +511 | +315 | +195 | +479 | +2 % | TON FIL UXLINK ZRO 1000RATS |
| KRW-MEW | 2024-10-21 | -170 | +944 | -1114 | -1613 | +6 % | AAVE 1000FLOKI NEAR NOT BOME |
| KRW-UNI | 2024-10-22 | +826 | +1179 | -353 | -121 | +3 % | ONDO DOT ETHFI CRV DYDX |
| KRW-AGLD | 2024-11-13 | +3623 | +1064 | +2560 | +1689 | +48 % | OMNI AI REZ ROSE UMA |
| KRW-PEPE | 2024-11-14 | +1209 | +1040 | +169 | +584 | +3 % | SUI NEIRO WIF DOGE APE |
| KRW-RENDER | 2024-12-05 | +904 | +556 | +347 | -645 | +18 % | STX ATOM ALGO TROY NEIROETH |
| KRW-VIRTUAL | 2025-01-31 | +3572 | +2810 | +762 | +1595 | +0 % | PENGU AVAX USUAL NEIRO AAVE |
| KRW-JTO | 2025-02-21 | +63 | -635 | +699 | +2097 | +9 % | ENS BOME SEI QTUM ZEN |
| KRW-COW | 2025-02-25 | +2581 | +1313 | +1268 | +4346 | +46 % | POL DEXE ZRO SAGA BAKE |
| KRW-ARKM | 2025-03-11 | -546 | -707 | +161 | +452 | +7 % | VVV APE 1000SATS ALCH ZEN |
| KRW-ORCA | 2025-03-21 | -79 | +616 | -695 | -1342 | +102 % | T STEEM SYN KMNO DUSK |
| KRW-COMP | 2025-04-01 | +455 | +1271 | -816 | -1045 | +8 % | CATI HEI EGLD CKB ID |
| KRW-FIL | 2025-04-04 | +1038 | +351 | +686 | +1326 | +0 % | CRV BERA NEAR 1000SHIB TRX |
| KRW-TIA | 2025-05-08 | -37 | -1994 | +1957 | +205 | +6 % | HBAR AI16Z MUBARAK UNI PNUT |
| KRW-PENGU | 2025-05-09 | +984 | +528 | +455 | +629 | +2 % | FET 1000SHIB 1000BONK MOVE WLD |
| KRW-LPT | 2025-05-30 | +2340 | +419 | +1921 | +1241 | +115 % | SUPER CGPT RED UXLINK AKT |
| KRW-AXL | 2025-06-10 | +528 | +1275 | -747 | -763 | +51 % | RDNT CELR STG TRU VELODROME |
| KRW-ALT | 2025-06-16 | +834 | +273 | +561 | +2691 | +35 % | ONE ZIL BLUR IOTX 1000RATS |
| KRW-RAY | 2025-06-19 | +1516 | +774 | +741 | +2769 | +8 % | LISTA RUNE SUSHI ARC NEIROETH |
| KRW-MOODENG | 2025-07-03 | -837 | -857 | +19 | +644 | +6 % | SPX WLD LTC NEIRO TAO |
| KRW-HYPER | 2025-07-10 | +2523 | -442 | +2965 | +90 | +382 % | 1000LUNC ONE ZIL BIGTIME BLUR |
| KRW-ENA | 2025-07-11 | -1552 | -781 | -770 | -1100 | +5 % | AVAX TRUMP BNB LINK VIRTUAL |
| KRW-SYRUP | 2025-07-25 | +2204 | +932 | +1272 | +431 | +20 % | MKR RESOLV MOVE AI16Z JUP |
| KRW-OP | 2025-07-28 | +398 | +578 | -180 | -218 | +3 % | NEAR WLD 1000SHIB NEIRO VIRTUAL |
| KRW-CYBER | 2025-08-12 | +1712 | +427 | +1285 | +1047 | +60 % | HMSTR MOCA GLM VANRY SYN |
| KRW-API3 | 2025-08-19 | -900 | -1456 | +557 | -357 | +60 % | BID QNT SWELL FIS 1000000BOB |
| KRW-AERO | 2025-08-22 | +1762 | -1104 | +2866 | +843 | +13 % | ZRO PYTH BRETT NOT EPIC |
| KRW-TREE | 2025-08-28 | +1347 | +620 | +727 | -205 | +26 % | VIRTUAL TON TAO PENDLE INJ |
| KRW-RED | 2025-09-05 | -158 | -133 | -25 | +3506 | +63 % | ONE SXT QNT NTRN TUT |
| KRW-WLD | 2025-09-09 | +2584 | +334 | +2251 | +835 | +23 % | CRV XLM FIL LDO OP |
| KRW-PUMP | 2025-09-11 | -3134 | -475 | -2658 | -2734 | +3 % | HYPE ARB LTC WIF BIO |
| KRW-LA | 2025-09-18 | +269 | +160 | +109 | -1921 | +5 % | ACH ALPINE A2Z ALT IDOL |
| KRW-SUN | 2025-09-22 | +2265 | -51 | +2316 | +2016 | +19 % | TLM 1000CHEEMS HIPPO ARPA SYN |
| KRW-XPL | 2025-09-25 | +3718 | -338 | +4056 | +4951 | +66 % | EIGEN TIA ETC LDO NMR |
| KRW-SUPER | 2025-09-29 | +1478 | +129 | +1350 | +1937 | +26 % | RVN ZKJ FLM DYM MEW |
| KRW-SOMI | 2025-10-01 | +185 | +1340 | -1155 | +729 | +18 % | MYX FARTCOIN HYPE ADA LTC |
| KRW-DOOD | 2025-10-07 | +1588 | +2018 | -430 | +53 | +63 % | AGT MASK DOGS CUDIS GMT |
| KRW-IN | 2025-10-10 | +1491 | -301 | +1792 | +3148 | +69 % | STX RAYSOL C AR SUSHI |
| KRW-YGG | 2025-10-15 | +1647 | +640 | +1007 | +1897 | +18 % | DEXE STX AXS RAYSOL SYRUP |
| KRW-ZORA | 2025-10-17 | -102 | -5755 | +5653 | -342 | +5 % | ENS 1000SATS H UB CFX |
| KRW-BIO | 2025-10-20 | +50 | +218 | -168 | -953 | +19 % | OPEN FET INJ SPX USELESS |
| KRW-F | 2025-10-21 | -9591 | -136 | -9455 | -6175 | +23 % | PORT3 NEWT ARC A MINA |
| KRW-KERNEL | 2025-10-28 | +2903 | -76 | +2979 | +2629 | +4 % | BRETT 1MBABYDOGE SAHARA AUCTION LPT |
| KRW-MET2 | 2025-11-18 | +1152 | -110 | +1262 | +1216 | +3 % | AR RENDER PENDLE XPIN ZORA |
| KRW-MON | 2025-11-24 | -318 | -442 | +124 | -580 | -14 % | GLM CHZ DUSK IN MANTA |
| KRW-PLUME | 2025-11-26 | +1733 | -484 | +2217 | +2104 | -1 % | JASMY ZEREBRO KAS GRT ALICE |
| KRW-ZK | 2026-01-06 | +163 | +118 | +45 | -39 | +7 % | AIXBT LINEA LAB SAND KITE |
| KRW-SENT | 2026-01-29 | -7920 | -2474 | -5446 | -8081 | +33 % | SCRT SSV HANA ZORA PARTI |
| KRW-TAO | 2026-02-16 | +755 | +450 | +305 | +734 | +8 % | WLFI BERA FARTCOIN WIF AAVE |
| KRW-SKR | 2026-02-24 | +995 | +170 | +826 | -498 | +38 % | BEAT SEI ZEN POL CHZ |
| KRW-ICP | 2026-03-11 | +428 | +506 | -78 | -472 | +12 % | ZAMA GALA H 币安人生 TON |
| KRW-ETHFI | 2026-03-19 | +177 | +697 | -520 | +133 | -0 % | GWEI 我踏马来了 NEIRO RESOLV PENDLE |
| KRW-SKY | 2026-03-31 | -32 | -4150 | +4117 | -620 | -1 % | BULLA ANKR LA AIXBT BAN |
| KRW-ZAMA | 2026-04-14 | +1335 | +168 | +1167 | +708 | +24 % | COLLECT AIA THE ZK CFX |
| KRW-CC | 2026-04-15 | +306 | -416 | +723 | +186 | -1 % | 龙虾 VET GUN GUA CAKE |
| KRW-SOON | 2026-04-17 | +1146 | +121 | +1025 | -967 | +36 % | ZRX CHILLGUY ACE BIGTIME ASTR |
| KRW-PIEVERSE | 2026-04-20 | +2674 | +292 | +2382 | +2477 | -22 % | WET PROM 1MBABYDOGE 1INCH XAI |
| KRW-SPK | 2026-04-23 | +2550 | -1138 | +3687 | +2946 | +35 % | PORTAL AIN ACE WOO RECALL |
| KRW-MEGA | 2026-04-30 | +3148 | -940 | +4089 | +4230 | -11 % | CVC MTL CTK TAIKO 1000000BOB |
| KRW-WIF | 2026-05-06 | -62 | +430 | -491 | -597 | +10 % | DASH M FET TRADOOR ARB |
| KRW-VVV | 2026-05-12 | -650 | +393 | -1043 | -1051 | -4 % | PIPPIN EDGE HBAR LDO TIA |
| KRW-IRYS | 2026-05-15 | +2843 | +1020 | +1823 | +1851 | +16 % | CLO CHILLGUY SUSHI 龙虾 ATH |
| KRW-IO | 2026-05-29 | +71 | -127 | +198 | +2169 | +6 % | CC ONT ENSO NIGHT EDU |
| KRW-BABY | 2026-06-05 | +2337 | +486 | +1851 | +7286 | +41 % | RONIN DUSK TURBO AVNT CC |
| KRW-SPX | 2026-06-16 | +642 | +186 | +455 | -260 | +16 % | NEIRO RONIN PROVE PORTAL CC |
