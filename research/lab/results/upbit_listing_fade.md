# Fading Upbit won listings: short the perp from the listing day's close, hedged with BTC

Pre-registered in `results/upbit_listing_fade_prereg.md` (committed first), the events in `results/upbit_listing_fade_events.csv` (committed before the run).
Code: `lab.experiments.upbit_listing_fade`, tests `tests/test_upbit_listing_fade.py`. The tables below the marker are generated.

## Reading (written after the run)

**Pass by the registered rule, all seven conditions.** A short from the close of the listing day against BTC made
+631 bps of N in 7 days on average, after 40 bps and funding. Per the registration this proposes a paper book with its
own registration, and nothing more. It is no proof of an edge:

- **The registry.** R5 holds 8,055 trials with this one. The best of that many tests of pure noise is expected about 3.8
  standard errors above zero; t here is 3.10. The sign was also chosen knowing W6.
- **No control was measured.** The study cannot say how much of the +631 bps is the listing and how much is small coins
  falling against BTC in any week. That comparison was not registered and is a number of its own.
- **The tail.** F (2025-10-21) tripled inside the hold and cost 95.9 % of N, more than half of it funding; SENT cost
  79.2 %, 57 points of it funding, with the coin itself a little lower. Without a stop the margin must survive a price
  three times the entry: a short at 1x would have been liquidated in F. Neither was live on Hyperliquid or Kraken then.
  The worst reachable event is BIGTIME at -38.2 %.
- **Funding eats a third** of the coin's fall (-294 of +933 bps): the short is crowded right after a listing.
- **The second half is weaker** by t (1.68, with F and SENT in it) at a similar mean (+577 against +687).
- **Reachable is about being listed, not about fills.** The 57 events were live on Hyperliquid or Kraken Futures, but
  prices and funding are Binance's.
- **The entry is ideal.** The rule trades at the close of d. The stored collector sees a new market about 40 minutes after
  it; that delay is not tested.
- **What the data cannot show.** Upbit removes markets from its list, so coins it dropped before 2026-10-21 are missing.
  The store holds won markets only: whether a coin had already traded in Upbit's BTC market cannot be flagged for
  any event. PUMPUSDT's first bars belong to an older coin (its ticker broke on 2025-07-10); it had 31 clean days.

A paper book's registration would have to settle: only perps on the venue it books, that venue's prices and funding, the
margin for a tripling, the late entry, a control, and whether the 53 later markets (unread) serve as R6's one look.

Checked after the run: a second program, sharing no code with the study, computes all 99 trades from the raw files and
gives the same returns (difference under 1e-9).

<!-- generated below by lab.experiments.upbit_listing_fade; edit above this line only -->

Generated 2026-12-23T15:20:01+00:00. Nothing from 2026-07-01 00:00 UTC on read. bps of N, the notional of one leg; 40 bps a round trip of the pair. Trials: hand:upbit_listing_fade:rule; pool 8,055.

## Verdict: pass

| rule | holds |
|---|---|
| at least 60 events | yes |
| mean net above 150 bps | yes |
| t above 2 | yes |
| month bootstrap 5 % bound above 0 | yes |
| both halves above 0 | yes |
| mean at 80 bps above 0 | yes |
| reachable subset above 0 | yes |

## Events

187 won markets opened from 2021-01-01 to 2026-06-23, 95 are events in 41 calendar months. Left out: 12 no perp, 6 pegged, 2 perp dead or reused, 69 perp under 30 days old, 3 renamed or migrated. 53 later markets are counted and unread.

## Result

| set | events | mean | median | won | t |
|---|---|---|---|---|---|
| all events | 95 | +631 | +826 | 73 % | 3.10 |
| at 80 bps | 95 | +591 | +786 | 73 % | 2.90 |
| first half (2021-02-24 to 2025-06-10) | 47 | +687 | +718 | 70 % | 3.12 |
| second half (2025-06-16 to 2026-06-16) | 48 | +577 | +914 | 75 % | 1.68 |
| without the best three | 92 | +533 | +737 | 72 % | 2.63 |
| reachable (Hyperliquid or Kraken) | 57 | +794 | +826 | 74 % | 4.14 |
| not reachable | 38 | +387 | +772 | 71 % | 0.92 |

Month bootstrap, 5 % bound of the mean: +308 bps. Best three: KRW-XPL 2025-09-25 (+3718), KRW-AGLD 2024-11-13 (+3623), KRW-VIRTUAL 2025-01-31 (+3572).

The mean split: coin +933, BTC +47, the coin's funding -294, BTC's -15, costs -40.

Worst event: KRW-F 2025-10-21, -9591 bps. Highest price against a short inside the hold: KRW-F 2025-10-21, +202 % (closed at -9591 bps). 0 perps stopped trading inside.

## Beside, judging nothing

| set | events | mean | median | won | t |
|---|---|---|---|---|---|
| 2021 | 7 | +556 | +718 | 71 % | 0.84 |
| 2022 | 3 | +886 | +42 | 67 % | 0.72 |
| 2023 | 8 | +833 | +830 | 75 % | 2.64 |
| 2024 | 18 | +455 | +668 | 67 % | 1.10 |
| 2025 | 40 | +692 | +1011 | 72 % | 2.01 |
| 2026 | 19 | +574 | +642 | 79 % | 1.06 |
| in sample (to 2023) | 18 | +734 | +772 | 72 % | 2.22 |
| validation (from 2024) | 77 | +607 | +826 | 73 % | 2.53 |
| with 2020's events | 99 | +557 | +718 | 72 % | 2.77 |

## Every event

The markets of 2020 are not judged. Peak: the highest price inside the hold over the entry.

| market | day | net | coin | BTC | funding | peak | reachable |
|---|---|---|---|---|---|---|---|
| KRW-VET | 2020-04-07 | +61 | +524 | -457 | +34 | +4 % | no |
| KRW-LINK | 2020-08-04 | -3167 | -3226 | +172 | -73 | +49 % | no |
| KRW-XTZ | 2020-08-04 | -2042 | -2369 | +172 | +195 | +37 % | no |
| KRW-DOT | 2020-10-05 | +268 | -363 | +691 | -20 | +8 % | no |
| KRW-DOGE | 2021-02-24 | +1158 | +1112 | +135 | -49 | +2 % | no |
| KRW-AXS | 2021-04-05 | +1931 | +1808 | +113 | +50 | +0 % | no |
| KRW-SOL | 2021-10-15 | -2238 | -2034 | -157 | -7 | +32 % | no |
| KRW-1INCH | 2021-10-27 | +2944 | +2254 | +769 | -39 | +1 % | no |
| KRW-AAVE | 2021-10-27 | +718 | -24 | +769 | +12 | +8 % | no |
| KRW-ALGO | 2021-11-18 | +483 | +142 | +363 | +18 | +3 % | no |
| KRW-NEAR | 2021-12-15 | -1101 | -1000 | -62 | +0 | +20 % | no |
| KRW-AVAX | 2022-02-08 | -696 | -770 | +115 | -0 | +10 % | no |
| KRW-CELO | 2022-03-17 | +42 | -676 | +752 | +6 | +10 % | no |
| KRW-GMT | 2022-05-04 | +3311 | +6066 | -2673 | -42 | +2 % | no |
| KRW-SHIB | 2023-01-18 | +706 | -421 | +1151 | +15 | +12 % | no |
| KRW-MASK | 2023-03-07 | +1918 | +854 | +1125 | -21 | +2 % | no |
| KRW-EGLD | 2023-04-27 | +834 | +1085 | -215 | +4 | +5 % | yes |
| KRW-GRT | 2023-06-01 | +983 | +1143 | -119 | -0 | +4 % | yes |
| KRW-BLUR | 2023-06-27 | +826 | +843 | +24 | -1 | +1 % | no |
| KRW-IMX | 2023-07-28 | -63 | +82 | -68 | -37 | +8 % | yes |
| KRW-MINA | 2023-10-24 | +2066 | +2015 | +217 | -125 | +2 % | yes |
| KRW-ASTR | 2023-12-18 | -603 | -706 | +220 | -77 | +11 % | no |
| KRW-ID | 2024-02-07 | +239 | -1255 | +1691 | -157 | +27 % | no |
| KRW-PYTH | 2024-02-27 | +3029 | +1835 | +1169 | +65 | +0 % | yes |
| KRW-ZETA | 2024-05-03 | -951 | -584 | -330 | +3 | +19 % | yes |
| KRW-AUCTION | 2024-05-29 | +1414 | +1151 | +509 | -206 | +17 % | no |
| KRW-BEAM | 2024-05-31 | +1807 | +1636 | +266 | -55 | +7 % | no |
| KRW-ONDO | 2024-06-14 | -401 | -51 | -290 | -20 | +8 % | yes |
| KRW-JUP | 2024-07-04 | -102 | -92 | +47 | -17 | +12 % | yes |
| KRW-ENS | 2024-07-09 | +1349 | +181 | +1204 | +3 | +4 % | yes |
| KRW-PENDLE | 2024-08-06 | +136 | -615 | +814 | -24 | +7 % | yes |
| KRW-BIGTIME | 2024-09-05 | -3820 | -4156 | +348 | +29 | +43 % | yes |
| KRW-CKB | 2024-09-13 | -2573 | -2392 | +450 | -590 | +48 % | no |
| KRW-W | 2024-10-02 | +1155 | +1198 | -3 | +1 | +7 % | yes |
| KRW-INJ | 2024-10-17 | +511 | +439 | +115 | -3 | +6 % | yes |
| KRW-MEW | 2024-10-21 | -170 | -524 | +382 | +13 | +27 % | yes |
| KRW-UNI | 2024-10-22 | +826 | +75 | +791 | -0 | +3 % | yes |
| KRW-AGLD | 2024-11-13 | +3623 | +3242 | +429 | -7 | +2 % | yes |
| KRW-PEPE | 2024-11-14 | +1209 | -15 | +1257 | +7 | +16 % | yes |
| KRW-RENDER | 2024-12-05 | +904 | +598 | +307 | +38 | +9 % | yes |
| KRW-VIRTUAL | 2025-01-31 | +3572 | +4178 | -579 | +13 | +6 % | yes |
| KRW-JTO | 2025-02-21 | +63 | +1371 | -1230 | -37 | +2 % | yes |
| KRW-COW | 2025-02-25 | +2581 | +2935 | -157 | -158 | +1 % | no |
| KRW-ARKM | 2025-03-11 | -546 | -453 | -28 | -26 | +11 % | no |
| KRW-ORCA | 2025-03-21 | -79 | +1580 | +39 | -1658 | +15 % | no |
| KRW-COMP | 2025-04-01 | +455 | +1628 | -1037 | -97 | +10 % | yes |
| KRW-FIL | 2025-04-04 | +1038 | +1132 | -58 | +3 | +0 % | yes |
| KRW-TIA | 2025-05-08 | -37 | -50 | +47 | +6 | +24 % | yes |
| KRW-PENGU | 2025-05-09 | +984 | +1007 | +46 | -29 | +22 % | yes |
| KRW-LPT | 2025-05-30 | +2340 | +3838 | +28 | -1486 | +11 % | yes |
| KRW-AXL | 2025-06-10 | +528 | +2435 | -520 | -1347 | +2 % | no |
| KRW-ALT | 2025-06-16 | +834 | +1361 | -137 | -350 | +18 % | yes |
| KRW-RAY | 2025-06-19 | +1516 | +1374 | +221 | -39 | +0 % | yes |
| KRW-MOODENG | 2025-07-03 | -837 | -1265 | +587 | -120 | +15 % | yes |
| KRW-HYPER | 2025-07-10 | +2523 | +3533 | +276 | -1246 | +18 % | yes |
| KRW-ENA | 2025-07-11 | -1552 | -1545 | +34 | +0 | +23 % | yes |
| KRW-SYRUP | 2025-07-25 | +2204 | +2621 | -369 | -8 | +0 % | yes |
| KRW-OP | 2025-07-28 | +398 | +711 | -257 | -16 | +4 % | yes |
| KRW-CYBER | 2025-08-12 | +1712 | +2507 | -604 | -150 | +4 % | no |
| KRW-API3 | 2025-08-19 | -900 | +876 | -99 | -1637 | +22 % | no |
| KRW-AERO | 2025-08-22 | +1762 | +2525 | -733 | +10 | +0 % | no |
| KRW-TREE | 2025-08-28 | +1347 | +1727 | -162 | -178 | +5 % | no |
| KRW-RED | 2025-09-05 | -158 | +595 | +485 | -1199 | +23 % | no |
| KRW-WLD | 2025-09-09 | +2584 | +2150 | +471 | +3 | +9 % | yes |
| KRW-PUMP | 2025-09-11 | -3134 | -3265 | +138 | +34 | +53 % | yes |
| KRW-LA | 2025-09-18 | +269 | +1216 | -691 | -216 | +23 % | no |
| KRW-SUN | 2025-09-22 | +2265 | +2200 | +147 | -42 | +8 % | no |
| KRW-XPL | 2025-09-25 | +3718 | +2692 | +1060 | +6 | +32 % | yes |
| KRW-SUPER | 2025-09-29 | +1478 | +834 | +908 | -223 | +6 % | yes |
| KRW-SOMI | 2025-10-01 | +185 | +595 | +395 | -764 | +24 % | no |
| KRW-DOOD | 2025-10-07 | +1588 | +2566 | -685 | -254 | +16 % | yes |
| KRW-IN | 2025-10-10 | +1491 | +2303 | -562 | -209 | +20 % | no |
| KRW-YGG | 2025-10-15 | +1647 | +2028 | -286 | -55 | +2 % | yes |
| KRW-ZORA | 2025-10-17 | -102 | +145 | +431 | -638 | +20 % | yes |
| KRW-BIO | 2025-10-20 | +50 | +874 | +325 | -1109 | +0 % | yes |
| KRW-F | 2025-10-21 | -9591 | -4366 | +423 | -5608 | +202 % | no |
| KRW-KERNEL | 2025-10-28 | +2903 | +4156 | -1009 | -204 | +3 % | no |
| KRW-MET2 | 2025-11-18 | +1152 | +1805 | -602 | -11 | +0 % | yes |
| KRW-MON | 2025-11-24 | -318 | -72 | -227 | +21 | +62 % | yes |
| KRW-PLUME | 2025-11-26 | +1733 | +1756 | +325 | -308 | +1 % | no |
| KRW-ZK | 2026-01-06 | +163 | +109 | +178 | -84 | +3 % | yes |
| KRW-SENT | 2026-01-29 | -7920 | +358 | -2569 | -5668 | +50 % | no |
| KRW-TAO | 2026-02-16 | +755 | +1448 | -615 | -37 | +1 % | yes |
| KRW-SKR | 2026-02-24 | +995 | +1008 | +666 | -638 | +5 % | yes |
| KRW-ICP | 2026-03-11 | +428 | +404 | +150 | -86 | +5 % | yes |
| KRW-ETHFI | 2026-03-19 | +177 | +362 | -157 | +12 | +19 % | yes |
| KRW-SKY | 2026-03-31 | -32 | -531 | +535 | +4 | +7 % | yes |
| KRW-ZAMA | 2026-04-14 | +1335 | +1166 | +294 | -86 | +6 % | no |
| KRW-CC | 2026-04-15 | +306 | -127 | +450 | +23 | +6 % | yes |
| KRW-SOON | 2026-04-17 | +1146 | +1851 | +47 | -712 | +1 % | yes |
| KRW-PIEVERSE | 2026-04-20 | +2674 | +2492 | +203 | +19 | +18 % | no |
| KRW-SPK | 2026-04-23 | +2550 | +3102 | -244 | -268 | +2 % | yes |
| KRW-MEGA | 2026-04-30 | +3148 | +2774 | +480 | -66 | +4 % | yes |
| KRW-WIF | 2026-05-06 | -62 | +235 | -258 | +1 | +10 % | yes |
| KRW-VVV | 2026-05-12 | -650 | -102 | -455 | -53 | +8 % | yes |
| KRW-IRYS | 2026-05-15 | +2843 | +4290 | -450 | -957 | +1 % | no |
| KRW-IO | 2026-05-29 | +71 | +1876 | -1690 | -75 | +16 % | yes |
| KRW-BABY | 2026-06-05 | +2337 | +2118 | +414 | -155 | +3 % | yes |
| KRW-SPX | 2026-06-16 | +642 | +1115 | -449 | +16 | +28 % | yes |
