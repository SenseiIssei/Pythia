# M4 fill cost per order size on the recorded C2 books

Pre-registered in `results/m4_fill_c2_prereg.md` (committed first). Code: `lab.experiments.m4_fill_c2`, tests
`tests/test_m4_fill_c2.py` (a replay on a fixture of recorded snapshots). The tables below the marker are generated.
Paper only: no cost model, book, gate, bot or wallet changed.

## Reading (2026-11-30)

- **Kraken Futures (m4_perps), own size about 600 USD: tail dearer.** Median 4.6 bps per side against the model's
  3.8 (1.20x, inside the band), p90 11.4 (3.0x). By the rule the model stands; no number is proposed. The tail is
  the thin coins the book likes to hold (ACE, BAT, PORTAL, STX, XPL, PENDLE above 1.5x the model on every order).
- **m4_perps' paper fills are booked too cheap.** The journal books Binance's half spread, 1.4 bps per unit traded
  (notional weighted, 5 days with orders, 113 orders); the same rebuilt orders on Kraken's book at 05:15 cost 11.0
  bps (median order 3.8): ACE, WLFI, XPL and TRUMP carry 68 % of it. This explains the forward cost ratio's 0.70 and
  the earlier 0.15: the paper fills are Binance's, the band's model is Kraken's. Whether m4_perps should book the
  Kraken book is the owner's call (a separate task); its model would then be about 11 bps of slippage per unit traded
  on these days, not 3.8.
- **Hyperliquid (m4_hl_small), 11.5 USD: model too dear by the median.** Median 1.3 bps against 4.4 (0.30x), p90 4.9
  (1.11x). The rule's proposal, the paper orders' notional weighted book cost, is **11.6 bps**, the other way: three
  ACE orders (7, 74 and 155 bps on 12 USD) carry 80 % of it, out of 28 orders. The universe's mean at 11.5 USD is 3.1 bps.
  Neither number is applied; with 28 orders the proposal is not stable, and 4.4 lies between the two.
- **m4_hl_small's booked slippage is not the book's.** 14 of 30 orders booked 0 bps and 2 the 50 bps cap; booked
  median 0.08 against 2.13 on the recorded book at the same minute, weighted 6.8 against 11.6. Likely cause (not tested
  here): the paper's walk measures from metaAndAssetCtxs' mid, read before the l2Book, and floors at 0; a repair is
  its own task.
- **Rebalance time: neither cheap nor dear.** 05:15 on Kraken 1.02x the day's median at the book's size (0.98x at
  1,500 USD), 06:00 on Hyperliquid 0.94x (1.02x). The dearest hours on both venues are 14 to 15 UTC (1.1 to 1.2x).
- **Size:** every size up to 1,500 USD fills within the 20 recorded levels at every rebalance snapshot (0 % unfilled).
  From 11.5 to 1,500 USD the median rises from 3.9 to 5.1 bps on Kraken and 1.3 to 2.8 on Hyperliquid; at the weekly
  capital line's size (150 USD) 4.0 and 1.6.
- **Coverage:** 7 rebalances a venue (2026-11-24 to 11-30, 455 and 510 rebalance snapshots, all marked), m4_perps
  traded on 5 of them, m4_hl_small on 6 (30 orders). The daily medians move little (Kraken 4.1 to 5.4, Hyperliquid
  1.0 to 1.5), the paper orders' weighted means a lot (a single thin coin decides them). More days add orders, not
  precision on the median: 30 more rebalances give about 100 m4_perps and 130 m4_hl_small orders, enough to judge the
  weighted cost the models stand for; a second look after 30 days is the natural point.
- **Trials:** `hand:m4_fill_c2:kraken_futures` and `hand:m4_fill_c2:hyperliquid`, counted only, already in R5's
  registry (merged from the first, stopped attempt of this task under the same ids; first id wins, so this run adds
  nothing and the pool stays 7,431). Declared in `lab.ops.trial_audit`.

<!-- generated below by lab.experiments.m4_fill_c2; edit above this line only -->

Generated 2026-11-30T10:52:38+00:00. Rebalance days 2026-11-24 to 2026-11-30, hour profile 2026-11-24 to 2026-11-29. Cost: half spread plus impact walking the recorded 20 levels, bps of the mid per side, no fee (with taker: plus the venue's taker). Trials: hand:m4_fill_c2:kraken_futures, hand:m4_fill_c2:hyperliquid (counted only); pool 7,431.

## Kraken Futures (m4_perps)

120,747 snapshots of 68 symbols; 7 rebalances, 455 rebalance snapshots (455 marked, the rest nearest the minute), 0 without a valid book. m4_perps' paper size per day: 11-24 575, 11-25 580, 11-26 583, 11-27 580, 11-28 595, 11-29 600, 11-30 598 USD.

| size | orders | unfilled | median | p90 | mean | median with taker | model | median / model | p90 / model | reading |
|---|---|---|---|---|---|---|---|---|---|---|
| 11.5 USD | 910 | 0.0 % | 3.9 | 8.9 | 5.1 | 8.9 | 3.8 (8.8 with taker) | 1.02 | 2.33 | tail dearer |
| m4_perps paper | 910 | 0.0 % | 4.6 | 11.4 | 6.8 | 9.6 | 3.8 (8.8 with taker) | 1.20 | 3.01 | tail dearer (own size) |
| 150 USD | 910 | 0.0 % | 4.0 | 9.6 | 5.8 | 9.0 | 3.8 (8.8 with taker) | 1.06 | 2.53 | tail dearer |
| 500 USD | 910 | 0.0 % | 4.4 | 11.3 | 6.6 | 9.4 | 3.8 (8.8 with taker) | 1.17 | 2.98 | tail dearer |
| 1,500 USD | 910 | 0.0 % | 5.1 | 13.4 | 8.4 | 10.1 | 3.8 (8.8 with taker) | 1.34 | 3.53 | tail dearer |

Reading at the book's own size (m4_perps paper): **tail dearer**. No new number; the paper orders' notional weighted book cost: 11.0 bps against the model's 3.8. Coins most often above 1.5x the model at that size: ACE 100 % (median 161.3), BAT 100 % (median 28.8), PORTAL 100 % (median 24.7), STX 100 % (median 17.1), XPL 100 % (median 14.0), PENDLE 100 % (median 12.5).

Per rebalance day at the book's own size:

| day | symbols | orders | median | p90 | unfilled |
|---|---|---|---|---|---|
| 2026-11-24 | 65 | 130 | 5.4 | 16.6 | 0 |
| 2026-11-25 | 65 | 130 | 4.2 | 11.1 | 0 |
| 2026-11-26 | 66 | 132 | 4.2 | 10.8 | 0 |
| 2026-11-27 | 66 | 132 | 4.7 | 9.5 | 0 |
| 2026-11-28 | 65 | 130 | 4.4 | 11.9 | 0 |
| 2026-11-29 | 64 | 128 | 4.1 | 10.7 | 0 |
| 2026-11-30 | 64 | 128 | 4.5 | 10.5 | 0 |

Hour of day (UTC, every snapshot of the full days), median bps and its ratio to the day's:

| hour | m4_perps paper | 1,500 USD |
|---|---|---|
| 00 | 4.4 (0.98) | 5.1 (0.98) |
| 01 | 4.5 (1.00) | 5.1 (0.99) |
| 02 | 4.8 (1.08) | 5.5 (1.06) |
| 03 | 4.6 (1.03) | 5.2 (1.01) |
| 04 | 4.4 (0.97) | 5.0 (0.97) |
| 05 | 4.5 (1.01) | 5.2 (1.00) |
| 06 | 4.3 (0.96) | 5.0 (0.96) |
| 07 | 4.3 (0.95) | 5.0 (0.95) |
| 08 | 4.5 (1.01) | 5.2 (1.00) |
| 09 | 4.2 (0.94) | 4.9 (0.94) |
| 10 | 4.2 (0.95) | 4.9 (0.95) |
| 11 | 4.3 (0.95) | 5.0 (0.96) |
| 12 | 4.3 (0.96) | 5.1 (0.97) |
| 13 | 4.5 (1.01) | 5.3 (1.01) |
| 14 | 5.0 (1.12) | 5.8 (1.11) |
| 15 | 5.2 (1.15) | 6.0 (1.16) |
| 16 | 4.5 (1.01) | 5.2 (1.01) |
| 17 | 4.6 (1.03) | 5.4 (1.04) |
| 18 | 4.4 (0.99) | 5.2 (1.01) |
| 19 | 4.3 (0.95) | 5.0 (0.97) |
| 20 | 4.3 (0.96) | 5.0 (0.96) |
| 21 | 4.3 (0.95) | 5.0 (0.96) |
| 22 | 5.1 (1.14) | 5.7 (1.11) |
| 23 | 4.4 (0.99) | 5.2 (1.00) |

The rebalance snapshots (05:15) against the whole day: m4_perps paper 4.6 against 4.5 bps, 1.02x, **neither**; 1,500 USD 5.1 against 5.2 bps, 0.98x, **neither**.

The paper fills against the book at the same minute:

| day | orders | with book | turnover (journal / rebuilt) | drifted | USD | booked half spread (Binance) | Kraken book |
|---|---|---|---|---|---|---|---|
| 2026-11-24 | 23 | 22 | 0.298 / 0.312 | 0 % | 3,019 | 1.8 | 10.8 |
| 2026-11-25 | 22 | 21 | 0.185 / 0.191 | 94 % | 1,635 | 1.3 | 6.1 |
| 2026-11-26 | 22 | 22 | 0.189 / 0.194 | 94 % | 2,268 | 2.1 | 9.0 |
| 2026-11-27 | 23 | 23 | 0.295 / 0.300 | 100 % | 3,476 | 1.0 | 13.6 |
| 2026-11-28 | 23 | 23 | 0.264 / 0.264 | 100 % | 3,140 | 0.9 | 12.3 |

Over the days: booked 1.4 bps per unit traded (notional weighted), the Kraken book 11.0 (median order 3.8); 111 orders with a book, 2 without, 0 unfilled. Booked: paper_cost_bps / turnover less Binance's 5 bps taker; drifted: the previous gross with both Kraken mids.

## Hyperliquid (m4_hl_small)

135,821 snapshots of 76 symbols; 7 rebalances, 510 rebalance snapshots (510 marked, the rest nearest the minute), 0 without a valid book. m4_perps' paper size per day: 11-24 575, 11-25 580, 11-26 583, 11-27 580, 11-28 595, 11-29 600, 11-30 598 USD.

| size | orders | unfilled | median | p90 | mean | median with taker | model | median / model | p90 / model | reading |
|---|---|---|---|---|---|---|---|---|---|---|
| 11.5 USD | 1020 | 0.0 % | 1.3 | 4.9 | 3.1 | 5.8 | 4.4 (8.9 with taker) | 0.30 | 1.11 | model too dear (own size) |
| m4_perps paper | 1020 | 0.0 % | 2.0 | 6.3 | 3.9 | 6.5 | 4.4 (8.9 with taker) | 0.46 | 1.42 | model too dear |
| 150 USD | 1020 | 0.0 % | 1.6 | 5.2 | 3.4 | 6.1 | 4.4 (8.9 with taker) | 0.37 | 1.19 | model too dear |
| 500 USD | 1020 | 0.0 % | 2.0 | 5.9 | 3.8 | 6.5 | 4.4 (8.9 with taker) | 0.44 | 1.34 | model too dear |
| 1,500 USD | 1020 | 0.0 % | 2.8 | 8.1 | 5.1 | 7.3 | 4.4 (8.9 with taker) | 0.63 | 1.84 | model too dear |

Reading at the book's own size (11.5 USD): **model too dear**. Proposed slippage 11.6 bps (the paper orders' notional weighted book cost), not applied. Coins most often above 1.5x the model at that size: ACE 83 % (median 61.3), BLUR 67 % (median 7.5), RUNE 57 % (median 7.1), INIT 43 % (median 6.2), NIL 40 % (median 6.1), CHIP 33 % (median 5.4).

Per rebalance day at the book's own size:

| day | symbols | orders | median | p90 | unfilled |
|---|---|---|---|---|---|
| 2026-11-24 | 71 | 142 | 1.4 | 4.0 | 0 |
| 2026-11-25 | 74 | 148 | 1.2 | 5.7 | 0 |
| 2026-11-26 | 74 | 148 | 1.2 | 4.4 | 0 |
| 2026-11-27 | 74 | 148 | 1.4 | 4.6 | 0 |
| 2026-11-28 | 74 | 148 | 1.5 | 6.6 | 0 |
| 2026-11-29 | 73 | 146 | 1.0 | 4.1 | 0 |
| 2026-11-30 | 70 | 140 | 1.2 | 4.8 | 0 |

Hour of day (UTC, every snapshot of the full days), median bps and its ratio to the day's:

| hour | 11.5 USD | 1,500 USD |
|---|---|---|
| 00 | 1.3 (0.96) | 2.7 (0.97) |
| 01 | 1.3 (0.96) | 2.7 (0.99) |
| 02 | 1.4 (1.00) | 2.8 (1.02) |
| 03 | 1.4 (0.97) | 2.7 (0.98) |
| 04 | 1.3 (0.95) | 2.6 (0.97) |
| 05 | 1.4 (0.99) | 2.7 (0.98) |
| 06 | 1.4 (0.99) | 2.7 (1.00) |
| 07 | 1.4 (1.01) | 2.7 (1.00) |
| 08 | 1.4 (0.99) | 2.7 (0.99) |
| 09 | 1.4 (0.99) | 2.7 (0.99) |
| 10 | 1.3 (0.96) | 2.6 (0.95) |
| 11 | 1.4 (0.98) | 2.8 (1.01) |
| 12 | 1.3 (0.96) | 2.7 (0.97) |
| 13 | 1.5 (1.04) | 2.8 (1.03) |
| 14 | 1.6 (1.11) | 2.9 (1.08) |
| 15 | 1.7 (1.19) | 3.2 (1.15) |
| 16 | 1.5 (1.08) | 2.9 (1.05) |
| 17 | 1.5 (1.06) | 2.9 (1.07) |
| 18 | 1.5 (1.04) | 2.8 (1.02) |
| 19 | 1.3 (0.94) | 2.6 (0.96) |
| 20 | 1.4 (0.97) | 2.6 (0.95) |
| 21 | 1.4 (0.98) | 2.6 (0.97) |
| 22 | 1.4 (0.97) | 2.6 (0.96) |
| 23 | 1.3 (0.95) | 2.6 (0.96) |

The rebalance snapshots (06:00) against the whole day: 11.5 USD 1.3 against 1.4 bps, 0.94x, **neither**; 1,500 USD 2.8 against 2.7 bps, 1.02x, **neither**.

The paper fills against the book at the same minute:

28 orders with a book (2 without, 0 unfilled), 328 USD. Booked slippage median 0.08 bps, notional weighted 6.76; the recorded book at the same minute median 2.13, weighted 11.60; median ratio booked / book 0.11. Booked 0 bps on 14 of 30 orders and at the 50 bps cap on 2 (m4_hl_small's walk floors at 0 and caps).
