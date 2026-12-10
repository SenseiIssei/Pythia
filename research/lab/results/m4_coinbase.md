# m4_coinbase: M4's ranking on Coinbase spot, long only and once a month

Pre-registered in `results/m4_coinbase_prereg.md` (committed before the code). Code: `lab.experiments.m4_coinbase`, tests
`tests/test_m4_coinbase.py`. History only, no order, nothing registered by the run. The part below the marker is generated.

Run 2026-12-10 on the server in a throwaway folder. Refit of the second build 1.8 GB and 2 minutes at two cores under the
heavy lock, Coinbase's candles 85 MB and 10 minutes, the run itself 464 MB and 5 s.

## Reading

**FAILED on all three rules.** M4's ranking, long only and changed once a month, turned 100 USDC into 74.9 from January 2024 to
June 2026. BTC held became 140.1, BTC and ETH held 104.6. Both halves lost money (-20.3 % and -6.0 %). By the pre-registration the
idea ends here.

- **The ranking does add something, and it is not enough.** The same list without M4, with the same switch and costs, became 25.0.
  Not one of 1,000 books of ten coins drawn at random from the same lists did better than the rule before costs, and the scores
  ranked the next month's returns the right way round in 28 of 30 months (mean rank correlation +0.245, both measured over every
  month, those in USDC included). So the score still works at a month's distance. But it says which coins fall **less**:
  its ten fell too, by 42.6 % in 2025. Without a short side against the rest, falling less earns nothing.
- **What it picked** looks like the low volatility factor `m4_residual.md` found in M4: the old, large coins (BTC, ETH, LTC, ETC, DOT,
  XRP, SOL, BCH). That is read from the list of holdings, not measured here.
- **Fees are not the reason.** Changing once a month cost 3.2 % a year (turnover 4.7 times the account, buys and sells), against the third to
  a half M4 as it stands would pay (an estimate from its paper books' turnover). Before any cost the rule still ended at 80.7.
- **The switch helps and does not save it.** The money was in USDC in 10 of 30 months. BTC alone with the same switch became 145.7, with a largest
  fall of 32.2 % instead of 52.2 %: simpler, and better than anything with M4 in it. It is a comparison, not a finding (the lab has tested
  it often, `gated_btc.md`). Twice the switch hung on a hair: on 2024-09-30 BTC closed 0.6 % under its average, on 2025-10-31 0.1 % above it.
- **The years before say something else.** From February 2022 to December 2023 the rule made 24.8 % against BTC's 10.2 %, with the money
  in USDC for 14 of 23 months; the lead over the list without M4 is not told apart from luck there (band -0.31 to +0.81).
- **Five coins** (the second trial) ended at 95.4, also under both held books. It made 71.2 % in the years before and nothing after
  them; picking it for that would have been the usual mistake.
- **Both builds agree.** On the panel of 2026-12-10 the rule became 73.1, the same three rules fail. The scores of the two builds correlate by
  0.987, the books share 86 % of their coins. The five coins move more: 95.4 on one build, 77.4 on the other.

**Checks after the run** (nothing was changed): a separate loop over the prices gives the rule the same 80.7 before costs, the held books to
the last digit, and 74.3 after costs (it trades the orders under 1 USDC the rule leaves out). On Coinbase's own daily closes, an hour
earlier than the fill used, the rule ends at 78.5 after costs: the same verdict. No mistake in the code was found or corrected.

**Limits**
- The owner's list of 144 pairs is not in the repository; the public list of 405 was used. 62 of 94 buys were in coins the Coinbase
  round names and so known to be in the account; of the others ETC, DOT, BCH, ATOM, AXS and MKR were held most and were not checked.
- The list is today's. With the delisted products Coinbase still names, the rule ends at 71.6 and the list without M4 at 24.4,
  so the survivors flatter both a little. Products deleted altogether are missing even there.
- reg7n is trained on 7 days and was held for a month. A monthly label was not tried and is no longer open under this registration.
- The window is the one reg7n was picked on, 30 decisions of which 20 bought anything, in a market where most coins lost. Prices are
  Binance's against USDT, slippage is a fixed guess. The second build was fitted with two threads, the stored one by code that asks for eight; how much of the
  small difference comes from that was not measured.

<!-- generated below by lab.experiments.m4_coinbase; edit above this line only -->

Run 2026-12-10T11:11:21+00:00. Coinbase's public list: 405 USDC pairs, 232 of them usable coins of the panel with a USD history; 0 products did not answer. Pool of 7,768 trials. Peak memory 464 MB, 5 s.

**Verdict: FAILED** (10 coins, build of 2026-11-02, taker 0.50 % and slippage, fills from 2024-01-01, returns to 2026-06-30)

| rule | value | pass |
|---|---|---|
| ends above all three | 74.9 against 140.1, 104.6, 25.0 | no |
| Sharpe above all three | 0.10 against 0.52, 0.29, -0.45 | no |
| makes money in both halves | -20.3 % and -6.0 % | no |

## The judged build, panel of 2026-11-02: 2024-01-01 to 2026-06-30

| book | 100 USDC became | a year | Sharpe | largest fall | 2024 | 2025 | 2026 | turnover a year | costs a year | trades | days in USDC |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **M4 rule, 10 coins** | 74.9 | -10.9 % | 0.10 | 56.3 % | +30.4 % | -42.6 % | +0.0 % | 4.7 | 3.2 % | 173 | 33 % |
| 1. BTC held | 140.1 | +14.5 % | 0.52 | 52.2 % | +121.0 % | -7.0 % | -31.9 % | 0.4 | 0.2 % | 1 | 0 % |
| 2. BTC and ETH held | 104.6 | +1.8 % | 0.29 | 58.1 % | +83.4 % | -8.7 % | -37.5 % | 0.4 | 0.2 % | 2 | 0 % |
| 3. the same list without M4 | 25.0 | -42.6 % | -0.45 | 83.4 % | -5.1 % | -73.7 % | +0.0 % | 5.3 | 3.7 % | 1607 | 33 % |
| variant, 5 coins | 95.4 | -1.9 % | 0.24 | 54.1 % | +33.1 % | -28.3 % | +0.0 % | 4.4 | 2.9 % | 103 | 33 % |
| M4 rule, maker 0.25 % | 78.7 | -9.1 % | 0.13 | 56.1 % | +34.7 % | -41.6 % | +0.0 % | 4.7 | 1.2 % | 175 | 33 % |
| list without M4, maker 0.25 % | 26.5 | -41.3 % | -0.42 | 82.5 % | -2.3 % | -72.9 % | +0.0 % | 5.3 | 1.3 % | 1607 | 33 % |
| M4 rule, a day late | 69.0 | -13.8 % | 0.04 | 57.1 % | +24.3 % | -44.5 % | +0.0 % | 4.7 | 3.2 % | 167 | 33 % |
| M4 rule before costs | 80.7 | -8.2 % | 0.15 | 56.1 % | +37.0 % | -41.1 % | +0.0 % | 4.8 | 0.0 % | 253 | 33 % |
| list without M4 before costs | 27.4 | -40.5 % | -0.40 | 82.1 % | -0.7 % | -72.4 % | +0.0 % | 5.3 | 0.0 % | 1607 | 33 % |
| BTC alone with the switch | 145.7 | +16.3 % | 0.58 | 32.2 % | +83.6 % | -20.6 % | +0.0 % | 2.4 | 1.3 % | 6 | 33 % |

Turnover counts buys and sells. The list had 50 to 79 coins (mean 64); invested in 20 of 30 months. 90 % band of the Sharpe difference: -1.21 to +0.40 against BTC held, -0.89 to +0.51 against BTC and ETH held, +0.29 to +0.80 against the same list without M4.

Ten coins drawn at random each month from the same lists, before costs: 0 % of 1,000 books end above the rule before costs (their median 26.1, 95th percentile 38.9).
 Rank correlation of the scores with the next month's return on the list: +0.245 (t +7.78, above 0 in 28 of 30 months).
 DSR 0.0000 (5 coins 0.0000).

Coins, USDC made out of 100, after costs: BCH +20.2, FIL +7.9, LTC +7.1, BTC +4.5, ETH +3.3, BICO +2.9 ... AXS -6.7, SOL -6.8, DOGE -7.4, XLM -7.6, XRP -7.9, ADA -8.1 (25 held). 62 of 94 buys (top-ups included) in coins the Coinbase round names.

## The second build, panel of 2026-12-10: 2024-01-01 to 2026-06-30

| book | 100 USDC became | a year | Sharpe | largest fall | 2024 | 2025 | 2026 | turnover a year | costs a year | trades | days in USDC |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **M4 rule, 10 coins** | 73.1 | -11.8 % | 0.09 | 53.3 % | +21.9 % | -40.1 % | +0.0 % | 4.8 | 3.3 % | 177 | 33 % |
| 1. BTC held | 140.1 | +14.5 % | 0.52 | 52.2 % | +121.0 % | -7.0 % | -31.9 % | 0.4 | 0.2 % | 1 | 0 % |
| 2. BTC and ETH held | 104.6 | +1.8 % | 0.29 | 58.1 % | +83.4 % | -8.7 % | -37.5 % | 0.4 | 0.2 % | 2 | 0 % |
| 3. the same list without M4 | 25.0 | -42.6 % | -0.45 | 83.4 % | -5.1 % | -73.7 % | +0.0 % | 5.3 | 3.7 % | 1607 | 33 % |
| variant, 5 coins | 77.4 | -9.8 % | 0.09 | 54.7 % | +9.7 % | -29.5 % | +0.0 % | 4.7 | 3.1 % | 100 | 33 % |
| M4 rule, maker 0.25 % | 77.1 | -9.9 % | 0.12 | 53.0 % | +25.9 % | -38.8 % | +0.0 % | 4.8 | 1.2 % | 182 | 33 % |
| list without M4, maker 0.25 % | 26.5 | -41.3 % | -0.42 | 82.5 % | -2.3 % | -72.9 % | +0.0 % | 5.3 | 1.3 % | 1607 | 33 % |
| M4 rule, a day late | 65.9 | -15.4 % | 0.01 | 54.4 % | +14.1 % | -42.3 % | +0.0 % | 4.8 | 3.2 % | 164 | 33 % |
| M4 rule before costs | 78.2 | -9.4 % | 0.14 | 53.1 % | +27.4 % | -38.6 % | +0.0 % | 4.9 | 0.0 % | 255 | 33 % |
| list without M4 before costs | 27.4 | -40.5 % | -0.40 | 82.1 % | -0.7 % | -72.4 % | +0.0 % | 5.3 | 0.0 % | 1607 | 33 % |
| BTC alone with the switch | 145.7 | +16.3 % | 0.58 | 32.2 % | +83.6 % | -20.6 % | +0.0 % | 2.4 | 1.3 % | 6 | 33 % |

Turnover counts buys and sells. The list had 50 to 79 coins (mean 64); invested in 20 of 30 months. 90 % band of the Sharpe difference: -1.21 to +0.39 against BTC held, -0.90 to +0.51 against BTC and ETH held, +0.28 to +0.78 against the same list without M4.

Ten coins drawn at random each month from the same lists, before costs: 0 % of 1,000 books end above the rule before costs (their median 26.1, 95th percentile 38.9).
 Rank correlation of the scores with the next month's return on the list: +0.244 (t +7.90, above 0 in 29 of 30 months).
 DSR 0.0000 (5 coins 0.0000).

Coins, USDC made out of 100, after costs: BCH +11.3, FIL +7.3, BTC +4.4, LTC +4.1, ETH +3.3, LINK +2.8 ... SOL -6.4, AXS -6.5, DOT -6.8, AVAX -6.9, ADA -7.5, XRP -7.6 (27 held). 64 of 96 buys (top-ups included) in coins the Coinbase round names.

The three rules on this build (reported): ends above all three 73.1 against 140.1, 104.6, 25.0: no; Sharpe above all three 0.09 against 0.52, 0.29, -0.45: no; makes money in both halves -22.2 % and -6.1 %: no. Mean daily rank correlation of the two builds' scores: 0.987; the two books share 86 % of their coins.

## The years before (reported), panel of 2026-11-02: 2022-02-01 to 2024-01-01

| book | 100 USDC became | a year | Sharpe | largest fall | 2022 | 2023 | turnover a year | costs a year | trades | days in USDC |
|---|---|---|---|---|---|---|---|---|---|---|
| **M4 rule, 10 coins** | 124.8 | +12.2 % | 0.51 | 31.2 % | +0.0 % | +24.8 % | 2.9 | 2.0 % | 70 | 61 % |
| 1. BTC held | 110.2 | +5.2 % | 0.37 | 66.5 % | -57.1 % | +157.0 % | 0.5 | 0.3 % | 1 | 0 % |
| 2. BTC and ETH held | 97.5 | -1.3 % | 0.28 | 67.4 % | -56.5 % | +124.1 % | 0.5 | 0.3 % | 2 | 0 % |
| 3. the same list without M4 | 102.7 | +1.4 % | 0.24 | 44.9 % | +0.0 % | +2.7 % | 2.7 | 1.9 % | 659 | 61 % |
| variant, 5 coins | 171.2 | +32.4 % | 0.97 | 25.0 % | +0.0 % | +71.2 % | 2.9 | 1.9 % | 41 | 61 % |
| M4 rule, maker 0.25 % | 127.5 | +13.5 % | 0.54 | 30.7 % | +0.0 % | +27.5 % | 2.9 | 0.7 % | 71 | 61 % |
| list without M4, maker 0.25 % | 105.1 | +2.6 % | 0.27 | 44.5 % | +0.0 % | +5.1 % | 2.7 | 0.7 % | 659 | 61 % |
| M4 rule, a day late | 106.2 | +3.2 % | 0.26 | 31.6 % | +0.0 % | +6.2 % | 2.9 | 2.0 % | 69 | 61 % |
| M4 rule before costs | 129.5 | +14.4 % | 0.56 | 30.9 % | +0.0 % | +29.5 % | 3.0 | 0.0 % | 111 | 61 % |
| list without M4 before costs | 106.5 | +3.3 % | 0.29 | 44.4 % | +0.0 % | +6.5 % | 2.7 | 0.0 % | 659 | 61 % |
| BTC alone with the switch | 136.6 | +17.7 % | 0.71 | 19.1 % | +0.0 % | +36.6 % | 1.6 | 0.9 % | 3 | 61 % |

Turnover counts buys and sells. The list had 34 to 63 coins (mean 55); invested in 9 of 23 months. 90 % band of the Sharpe difference: -1.14 to +1.39 against BTC held, -1.07 to +1.49 against BTC and ETH held, -0.31 to +0.81 against the same list without M4.

Ten coins drawn at random each month from the same lists, before costs: 8 % of 1,000 books end above the rule before costs (their median 105.5, 95th percentile 134.2).
 Rank correlation of the scores with the next month's return on the list: +0.135 (t +3.12, above 0 in 17 of 23 months).

Coins, USDC made out of 100, after costs: BCH +14.1, ADA +8.9, SOL +4.7, SHIB +4.0, BTC +3.5, ETH +2.8 ... AAVE -1.7, DASH -1.8, ALGO -2.8, UNI -3.2, DOT -3.6, ATOM -6.0 (24 held). 24 of 42 buys (top-ups included) in coins the Coinbase round names.

## The years before (reported), panel of 2026-12-10: 2022-02-01 to 2024-01-01

| book | 100 USDC became | a year | Sharpe | largest fall | 2022 | 2023 | turnover a year | costs a year | trades | days in USDC |
|---|---|---|---|---|---|---|---|---|---|---|
| **M4 rule, 10 coins** | 121.4 | +10.6 % | 0.46 | 31.3 % | +0.0 % | +21.4 % | 2.9 | 2.0 % | 70 | 61 % |
| 1. BTC held | 110.2 | +5.2 % | 0.37 | 66.5 % | -57.1 % | +157.0 % | 0.5 | 0.3 % | 1 | 0 % |
| 2. BTC and ETH held | 97.5 | -1.3 % | 0.28 | 67.4 % | -56.5 % | +124.1 % | 0.5 | 0.3 % | 2 | 0 % |
| 3. the same list without M4 | 102.7 | +1.4 % | 0.24 | 44.9 % | +0.0 % | +2.7 % | 2.7 | 1.9 % | 659 | 61 % |
| variant, 5 coins | 171.2 | +32.4 % | 0.97 | 25.0 % | +0.0 % | +71.2 % | 2.9 | 1.9 % | 41 | 61 % |
| M4 rule, maker 0.25 % | 124.1 | +11.9 % | 0.50 | 30.9 % | +0.0 % | +24.1 % | 2.9 | 0.7 % | 70 | 61 % |
| list without M4, maker 0.25 % | 105.1 | +2.6 % | 0.27 | 44.5 % | +0.0 % | +5.1 % | 2.7 | 0.7 % | 659 | 61 % |
| M4 rule, a day late | 103.9 | +2.0 % | 0.23 | 31.5 % | +0.0 % | +3.9 % | 2.9 | 2.0 % | 69 | 61 % |
| M4 rule before costs | 125.7 | +12.7 % | 0.52 | 31.2 % | +0.0 % | +25.7 % | 3.0 | 0.0 % | 111 | 61 % |
| list without M4 before costs | 106.5 | +3.3 % | 0.29 | 44.4 % | +0.0 % | +6.5 % | 2.7 | 0.0 % | 659 | 61 % |
| BTC alone with the switch | 136.6 | +17.7 % | 0.71 | 19.1 % | +0.0 % | +36.6 % | 1.6 | 0.9 % | 3 | 61 % |

Turnover counts buys and sells. The list had 34 to 63 coins (mean 55); invested in 9 of 23 months. 90 % band of the Sharpe difference: -1.18 to +1.35 against BTC held, -1.13 to +1.45 against BTC and ETH held, -0.32 to +0.75 against the same list without M4.

Ten coins drawn at random each month from the same lists, before costs: 11 % of 1,000 books end above the rule before costs (their median 105.5, 95th percentile 134.2).
 Rank correlation of the scores with the next month's return on the list: +0.125 (t +2.97, above 0 in 16 of 23 months).

Coins, USDC made out of 100, after costs: BCH +14.1, ADA +8.5, 1INCH +4.5, SOL +4.5, BTC +3.4, ETH +2.7 ... AAVE -1.7, DASH -1.8, ALGO -2.8, UNI -3.1, DOT -3.6, ATOM -6.0 (23 held). 25 of 42 buys (top-ups included) in coins the Coinbase round names.

## The coins that are gone: every USD product Coinbase still names, delisted ones too (reported), 2024-01-01 to 2026-06-30

| book | 100 USDC became | a year | Sharpe | largest fall | 2024 | 2025 | 2026 | turnover a year | costs a year | trades | days in USDC |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **M4 rule, 10 coins** | 71.6 | -12.6 % | 0.07 | 56.2 % | +24.7 % | -42.6 % | +0.0 % | 4.7 | 3.2 % | 167 | 33 % |
| 3. the same list without M4 | 24.4 | -43.2 % | -0.46 | 83.7 % | -6.9 % | -73.8 % | +0.0 % | 5.4 | 3.7 % | 1684 | 33 % |
| variant, 5 coins | 91.0 | -3.7 % | 0.20 | 54.1 % | +27.0 % | -28.3 % | +0.0 % | 4.3 | 2.8 % | 100 | 33 % |

The list had 53 to 79 coins (mean 66).

## The months of the judged rule

| fill | list | held |
|---|---|---|
| 2024-01-01 | 61 | ADA, BTC, CHZ, ETC, ETH, HBAR, LTC, VET, XLM, XRP |
| 2024-02-01 | 62 | ADA, ATOM, BCH, BTC, DOGE, ETC, ETH, LTC, MKR, XRP |
| 2024-03-01 | 66 | ADA, ATOM, BCH, BTC, DOT, ETC, ETH, HBAR, LTC, XRP |
| 2024-04-01 | 54 | AAVE, ADA, ATOM, BTC, DOT, ETC, ETH, SOL, XLM, XRP |
| 2024-05-01 | 57 | AAVE, AXS, BICO, BTC, DOT, ETC, ETH, MASK, MKR, SOL |
| 2024-06-01 | 55 | AAVE, AVAX, AXS, BTC, DOT, ETC, ETH, MKR, NEAR, SOL |
| 2024-07-01 | 55 | AAVE, AXS, BTC, DOT, ETC, ETH, LTC, MKR, NEAR, SOL |
| 2024-08-01 | 50 | AXS, BTC, DOT, ETC, ETH, LINK, LTC, MKR, SOL, XLM |
| 2024-09-01 | 50 | USDC |
| 2024-10-01 | 51 | USDC |
| 2024-11-01 | 56 | AAVE, ATOM, AVAX, AXS, BTC, DOT, ETH, FIL, LTC, SOL |
| 2024-12-01 | 62 | AAVE, ATOM, AVAX, AXS, BTC, DOGE, DOT, ETH, LTC, SOL |
| 2025-01-01 | 64 | AAVE, ATOM, AVAX, AXS, BTC, COMP, DOGE, DOT, ETH, SOL |
| 2025-02-01 | 63 | AAVE, ATOM, AVAX, AXS, BTC, DOGE, DOT, ETH, SOL, XRP |
| 2025-03-01 | 65 | AAVE, ATOM, AVAX, BTC, DOGE, DOT, ETH, LINK, XLM, XRP |
| 2025-04-01 | 62 | USDC |
| 2025-05-01 | 64 | ADA, BCH, BTC, DOGE, ETC, ETH, LINK, SOL, XLM, XRP |
| 2025-06-01 | 65 | ADA, BCH, BTC, DOGE, ETC, ETH, LINK, SOL, XLM, XRP |
| 2025-07-01 | 69 | ADA, BCH, BTC, DOGE, ETC, ETH, LINK, SOL, XLM, XRP |
| 2025-08-01 | 70 | ADA, BCH, BTC, DOGE, ETC, ETH, LINK, SOL, XLM, XRP |
| 2025-09-01 | 70 | ADA, BCH, BTC, DOGE, ETC, ETH, LINK, SOL, XLM, XRP |
| 2025-10-01 | 69 | ADA, BCH, BTC, DOGE, ETC, ETH, LINK, SOL, XLM, XRP |
| 2025-11-01 | 75 | ADA, BCH, BTC, DOGE, ETC, ETH, LINK, SOL, XLM, XRP |
| 2025-12-01 | 76 | USDC |
| 2026-01-01 | 69 | USDC |
| 2026-02-01 | 79 | USDC |
| 2026-03-01 | 76 | USDC |
| 2026-04-01 | 68 | USDC |
| 2026-05-01 | 69 | USDC |
| 2026-06-01 | 69 | USDC |

## Registry lines, proposed

```
{"id": "hand:m4_coinbase:k10", "family": "hand", "n": 1, "sharpe": 0.5059, "var": null, "source": "research/lab/results/m4_coinbase_prereg.md"}
{"id": "hand:m4_coinbase:k5", "family": "hand", "n": 1, "sharpe": 0.97, "var": null, "source": "research/lab/results/m4_coinbase_prereg.md"}
```
