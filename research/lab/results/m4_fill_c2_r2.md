# M4 fill cost on 30 days of recorded C2 books, the second look

Pre-registered in `results/m4_fill_c2_r2_prereg.md` (committed first). Code: `lab.experiments.m4_fill_c2 --r2`, tests
`tests/test_m4_fill_c2.py`. The tables below the marker are generated. Paper only: no cost model, book, gate, bot or
wallet changed.

## Reading (2026-12-24)

30 rebalances a venue (2026-11-24 to 12-23, no day missing), the registered rule unchanged. "Derived" marks a figure
that is not in the tables below: recomputed from the same run's orders and journal rows, descriptive, not registered.

- **Kraken Futures (m4_perps), own size about 630 USD: tail dearer, the model stands.** Median 4.4 bps per side against
  3.8 (1.16x, inside the band), p90 12.7 (3.35x), over 3,834 universe orders. First look: 4.6 and 11.4 over 910. The
  other four sizes read the same (medians 4.0 at 11.5 USD to 5.0 at 1,500 USD).
- **m4_perps' paper fills are still booked too cheap.** 529 rebuilt orders on 24 trading days (9 more without a book)
  cost 9.5 bps on Kraken's book, notional weighted (median order 4.3), against 2.1 booked from Binance. First look:
  11.0 against 1.4 over 111 orders. The rule judges the universe's median, so this proposes nothing.
- **Hyperliquid (m4_hl_small), 11.5 USD: model too dear by the median.** Median 1.2 bps against 4.4 (0.26x), p90 4.6
  (1.05x), over 4,202 universe orders; first look 1.3 and 4.9 over 1,020. All five sizes read too dear (medians up to
  2.7 at 1,500 USD). The book's own 114 orders on 21 days (10 more without a book) cost 5.5 bps weighted, median 2.1;
  first look 11.6 over 28 orders.
- **The five dearest coins** (share of the paper orders' weighted book cost, derived):

  | venue | coins (orders, weighted bps) | orders | share of USD | share of cost | bps without them |
  |---|---|---|---|---|---|
  | Kraken Futures | WLFI (16, 20.7), CFG (6, 19.3), APE (9, 39.6), XPL (12, 11.8), ACE (3, 63.7) | 46 of 529 | 21 % | 47 % | 6.3 |
  | Hyperliquid | ACE (4, 63.0), INIT (8, 6.4), SOPH (5, 8.0), BLUR (5, 6.4), MEME (2, 14.3) | 24 of 114 | 22 % | 69 % | 2.2 |

  On Kraken the tail has spread: the first look's four coins carry 35 % instead of 68 %. On Hyperliquid it is one coin:
  ACE's four orders (6.8, 74.0, 154.6 and 7.7 bps, 50 USD in all) carry 43 %.
- **Hour profile: the rebalance times are neither cheap nor dear.** 05:15 on Kraken 0.98x the whole day's median
  (551,579 snapshots), 06:00 on Hyperliquid 0.99x (604,244). Dearest on Kraken 22 UTC (1.14x) and 14 UTC (1.11x), on
  Hyperliquid 14 and 15 UTC (1.17x each); the cheapest hours are 0.95x and 0.92x.
- **m4_hl_small's 0 bps: persists, cause not decided by the recorded book.** 52 of 124 orders booked 0, 38 of 94 on the
  new days (40 %, the bar is 25 %). Neither registered cause reaches its 75 %:
  - Mid rounded to the touch: a one-tick spread on 29 % of the 49 zeros with a book, against 23 % of the 65 others.
  - Mid read before the book: a wider spread with the paper's mid at or through the recorded touch on 49 % of the zeros.
  - What is seen: on the zeros the paper's mid lies 4.7 bps toward the order's side of the recorded mid (others -1.2).
    The walk replayed from the paper's mid gives 0 on 31 of the 49, from the recorded mid on none. So the zeros come
    from a mid that does not match the book, floored at 0. A mid at or past the touch books 0 by construction, so this
    does not show why the two differ. The code does read the mids (metaAndAssetCtxs) in a separate call before the
    l2Book; recording both times and the book walked would settle it.
  - The floor does not make the total too cheap here: booked 6.5 bps weighted against 5.5 on the book, with 3 orders at
    the 50 bps cap.
- **W2's line of m4_perps: 4,205 EUR for 180 EUR a month (+4.28 % a month)** at Kraken's 5 bps taker plus the measured
  9.5, on 59 journal rows to 12-23; as booked 3,918 EUR (+4.59 %). `reports/paper_review/latest.md` has 3,966 EUR at
  C2's 11.0 bps and 3,657 EUR as booked, on 58 rows to 12-22; the same rows here give the same two figures. The step
  from 3,966 to 4,205 is the extra day, not the cost (derived):

  | journal rows | as booked | at 9.5 bps | at 11.0 bps |
  |---|---|---|---|
  | 58, to 12-22 (paper_review's) | 3,657 EUR | 3,911 EUR | 3,966 EUR |
  | 59, to 12-23 | 3,918 EUR | 4,205 EUR | 4,267 EUR |

  One day of -0.36 % moves the line by about 260 to 300 EUR, the 1.5 bps by about 60. It is the lower end of a 95 % band
  on a 59-row record, not a forecast.
- **Trials:** the same two ids, already in R5's registry; the run added nothing (its copy is byte for byte unchanged)
  and the pool stays 8,055. `lab.ops.trial_audit` counts them once (`m4_fill_c2` 2 declared, 2 registered, 0 missing;
  `m4_fill_c2_r2` in m4_fill_c2).

**Proposal (one, by the registered rule, not applied): m4_hl_small's modelled slippage 5.5 bps instead of 4.4.** It is
still too thin to rely on. The value is above the model although the median reads "too dear", and ACE's four orders
decide that: without them the other 110 orders cost 3.2 bps, and the 86 orders of the new days alone 3.4, both below 4.4
(derived). For Kraken Futures the rule proposes nothing: the 3.8 bps stay. Any change is the owner's decision and a
separate task.

<!-- generated below by lab.experiments.m4_fill_c2_r2; edit above this line only -->

Second look: rebalance days and hour profile 2026-11-24 to 2026-12-23; the first look's days 2026-11-24 to 11-30. Days without a file: Kraken Futures none; Hyperliquid none.

## Old against new (each book's own size, at the rebalance snapshots)

| book | measure | first look | second look |
|---|---|---|---|
| Kraken Futures (m4_perps) | rebalances | 7 | 30 |
| Kraken Futures (m4_perps) | median bps | 4.6 | 4.4 |
| Kraken Futures (m4_perps) | p90 bps | 11.4 | 12.7 |
| Kraken Futures (m4_perps) | reading | tail dearer | tail dearer |
| Kraken Futures (m4_perps) | paper orders with a book | 111 | 529 |
| Kraken Futures (m4_perps) | paper orders' weighted book cost bps | 11.0 | 9.5 |
| Kraken Futures (m4_perps) | booked bps (weighted) | 1.4 | 2.1 |
| Kraken Futures (m4_perps) | rebalance time / whole day | 1.02 | 0.98 |
| Kraken Futures (m4_perps) | ACE, WLFI, XPL, TRUMP share | 68 % | 35 % |
| Hyperliquid (m4_hl_small) | rebalances | 7 | 30 |
| Hyperliquid (m4_hl_small) | median bps | 1.3 | 1.2 |
| Hyperliquid (m4_hl_small) | p90 bps | 4.9 | 4.6 |
| Hyperliquid (m4_hl_small) | reading | model too dear | model too dear |
| Hyperliquid (m4_hl_small) | paper orders with a book | 28 | 114 |
| Hyperliquid (m4_hl_small) | paper orders' weighted book cost bps | 11.6 | 5.5 |
| Hyperliquid (m4_hl_small) | booked bps (weighted) | 6.76 | 6.46 |
| Hyperliquid (m4_hl_small) | rebalance time / whole day | 0.94 | 0.99 |
| Hyperliquid (m4_hl_small) | booked 0 bps | 14 of 30 | 52 of 124 |

The paper orders' weighted book cost by coin (the six largest shares):

- Kraken Futures: WLFI 15 %, CFG 9 %, APE 8 %, XPL 8 %, ACE 7 %, TRUMP 5 %; ACE, WLFI, XPL and TRUMP together 35 %.
- Hyperliquid: ACE 43 %, INIT 9 %, SOPH 6 %, BLUR 5 %, MEME 5 %, BERA 4 %; ACE, WLFI, XPL and TRUMP together 46 %.

## m4_hl_small's 0 bps

52 of 124 book-walked orders booked 0 bps (42 %), 3 at the 50 bps cap. The first look's days 14 of 30, the new days from 2026-12-01 38 of 94: **persists** (at 25 % or more of the new days' orders). Of 25 zero sells, 6 booked exactly -0.0 (VWAP exactly at the paper's mid), the rest below it, floored.

| week from | orders | booked 0 |
|---|---|---|
| 2026-11-23 | 30 | 14 |
| 2026-11-30 | 20 | 10 |
| 2026-12-07 | 48 | 18 |
| 2026-12-14 | 20 | 7 |
| 2026-12-21 | 6 | 3 |

At the recorded rebalance snapshot (49 zero and 65 other orders with a book): a one-tick spread on 29 % of the zeros and 23 % of the others; a wider spread and the paper's mid at or through the recorded touch on 49 % of the zeros. Median spread 5.90 bps (zeros) against 3.26; the paper's mid toward the order's side 4.70 bps of the recorded mid (zeros) against -1.17. Replaying m4_hl_small's walk on the recorded book gives 0 on 0 of the zeros from the recorded mid and on 31 from the paper's mid (8 of the others). Cause: **not decided by the recorded book**. Measure only: no walk, book or journal changed.

## W2's line of m4_perps

Journal 2026-10-21 to 2026-12-23 (59 rows): as booked +4.59 % a month, 3,918 EUR for 180 EUR a month; at Kraken's 5 bps taker plus the measured 9.5 bps +4.28 % a month, 4,205 EUR for 180 EUR a month.

Against paper_review (journal to 2026-12-22, 58 days there, 58 rows here): as booked +4.92 % a month, 3,657 EUR for 180 EUR a month here, +4.92 % a month, 3,657 EUR for 180 EUR a month there; at C2's 11.0 bps +4.54 % a month, 3,966 EUR for 180 EUR a month here, +4.54 % a month, 3,966 EUR for 180 EUR a month there: **agree** (within 1 EUR).

## The first look's tables on the 30 days

Generated 2026-12-24T00:31:32+00:00. Rebalance days 2026-11-24 to 2026-12-23, hour profile 2026-11-24 to 2026-12-23. Cost: half spread plus impact walking the recorded 20 levels, bps of the mid per side, no fee (with taker: plus the venue's taker). Trials: hand:m4_fill_c2:kraken_futures, hand:m4_fill_c2:hyperliquid (counted only); pool 8,055.

## Kraken Futures (m4_perps)

551,579 snapshots of 80 symbols; 30 rebalances, 1,917 rebalance snapshots (1,872 marked, the rest nearest the minute), 0 without a valid book. m4_perps' paper size per day: 11-24 575, 11-25 580, 11-26 583, 11-27 580, 11-28 595, 11-29 600, 11-30 598, 12-01 586, 12-02 588, 12-03 595, 12-04 605, 12-05 629, 12-06 617, 12-07 620, 12-08 617, 12-09 628, 12-10 636, 12-11 629, 12-12 635, 12-13 640, 12-14 649, 12-15 646, 12-16 644, 12-17 649, 12-18 654, 12-19 654, 12-20 648, 12-21 644, 12-22 645, 12-23 643 USD.

| size | orders | unfilled | median | p90 | mean | median with taker | model | median / model | p90 / model | reading |
|---|---|---|---|---|---|---|---|---|---|---|
| 11.5 USD | 3834 | 0.0 % | 4.0 | 11.0 | 5.5 | 9.0 | 3.8 (8.8 with taker) | 1.06 | 2.91 | tail dearer |
| m4_perps paper | 3834 | 0.0 % | 4.4 | 12.7 | 6.4 | 9.4 | 3.8 (8.8 with taker) | 1.16 | 3.35 | tail dearer (own size) |
| 150 USD | 3834 | 0.0 % | 4.1 | 11.3 | 5.8 | 9.1 | 3.8 (8.8 with taker) | 1.08 | 2.98 | tail dearer |
| 500 USD | 3834 | 0.0 % | 4.4 | 12.3 | 6.2 | 9.4 | 3.8 (8.8 with taker) | 1.15 | 3.23 | tail dearer |
| 1,500 USD | 3834 | 0.0 % | 5.0 | 14.1 | 7.4 | 10.0 | 3.8 (8.8 with taker) | 1.31 | 3.70 | tail dearer |

Reading at the book's own size (m4_perps paper): **tail dearer**. No new number; the paper orders' notional weighted book cost: 9.5 bps against the model's 3.8. Coins most often above 1.5x the model at that size: ACE 100 % (median 161.3), APE 100 % (median 32.4), BAT 100 % (median 28.8), CFG 100 % (median 19.0), EIGEN 100 % (median 17.6), PORTAL 100 % (median 17.3).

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
| 2026-12-01 | 65 | 130 | 3.9 | 10.0 | 0 |
| 2026-12-02 | 64 | 128 | 3.4 | 8.8 | 0 |
| 2026-12-03 | 64 | 128 | 5.4 | 11.8 | 0 |
| 2026-12-04 | 62 | 124 | 5.1 | 14.0 | 0 |
| 2026-12-05 | 62 | 124 | 6.5 | 17.4 | 0 |
| 2026-12-06 | 62 | 124 | 5.7 | 13.8 | 0 |
| 2026-12-07 | 63 | 126 | 5.4 | 15.4 | 0 |
| 2026-12-08 | 63 | 126 | 5.1 | 13.3 | 0 |
| 2026-12-09 | 63 | 126 | 4.1 | 10.5 | 0 |
| 2026-12-10 | 67 | 134 | 4.5 | 12.9 | 0 |
| 2026-12-11 | 63 | 126 | 4.2 | 11.3 | 0 |
| 2026-12-12 | 64 | 128 | 4.6 | 12.9 | 0 |
| 2026-12-13 | 63 | 126 | 4.6 | 11.7 | 0 |
| 2026-12-14 | 63 | 126 | 4.2 | 12.9 | 0 |
| 2026-12-15 | 63 | 126 | 4.2 | 10.7 | 0 |
| 2026-12-16 | 63 | 126 | 4.7 | 12.2 | 0 |
| 2026-12-17 | 65 | 130 | 4.1 | 12.3 | 0 |
| 2026-12-18 | 62 | 124 | 3.5 | 10.8 | 0 |
| 2026-12-19 | 61 | 122 | 4.1 | 12.7 | 0 |
| 2026-12-20 | 63 | 126 | 3.7 | 10.4 | 0 |
| 2026-12-21 | 63 | 126 | 3.7 | 10.2 | 0 |
| 2026-12-22 | 67 | 134 | 3.8 | 13.6 | 0 |
| 2026-12-23 | 67 | 134 | 4.6 | 14.0 | 0 |

Hour of day (UTC, every snapshot of the full days), median bps and its ratio to the day's:

| hour | m4_perps paper | 1,500 USD |
|---|---|---|
| 00 | 4.4 (0.99) | 5.0 (0.99) |
| 01 | 4.5 (0.99) | 5.1 (1.00) |
| 02 | 4.6 (1.03) | 5.2 (1.02) |
| 03 | 4.5 (1.00) | 5.1 (0.99) |
| 04 | 4.3 (0.96) | 4.9 (0.97) |
| 05 | 4.4 (0.98) | 5.0 (0.98) |
| 06 | 4.3 (0.96) | 4.9 (0.96) |
| 07 | 4.3 (0.95) | 4.9 (0.96) |
| 08 | 4.5 (1.00) | 5.1 (1.00) |
| 09 | 4.4 (0.97) | 5.0 (0.97) |
| 10 | 4.4 (0.97) | 5.0 (0.97) |
| 11 | 4.3 (0.95) | 4.9 (0.96) |
| 12 | 4.4 (0.99) | 5.1 (0.99) |
| 13 | 4.6 (1.01) | 5.2 (1.01) |
| 14 | 5.0 (1.11) | 5.7 (1.11) |
| 15 | 4.9 (1.08) | 5.5 (1.08) |
| 16 | 4.6 (1.03) | 5.2 (1.02) |
| 17 | 4.5 (1.01) | 5.2 (1.01) |
| 18 | 4.5 (0.99) | 5.1 (1.00) |
| 19 | 4.3 (0.96) | 5.0 (0.97) |
| 20 | 4.4 (0.99) | 5.1 (1.00) |
| 21 | 4.4 (0.98) | 5.0 (0.99) |
| 22 | 5.1 (1.14) | 5.8 (1.13) |
| 23 | 4.5 (0.99) | 5.0 (0.99) |

The rebalance snapshots (05:15) against the whole day: m4_perps paper 4.4 against 4.5 bps, 0.98x, **neither**; 1,500 USD 5.0 against 5.1 bps, 0.98x, **neither**.

The paper fills against the book at the same minute:

| day | orders | with book | turnover (journal / rebuilt) | drifted | USD | booked half spread (Binance) | Kraken book |
|---|---|---|---|---|---|---|---|
| 2026-11-24 | 23 | 22 | 0.298 / 0.312 | 0 % | 3,019 | 1.8 | 10.8 |
| 2026-11-25 | 22 | 21 | 0.185 / 0.191 | 94 % | 1,635 | 1.3 | 6.1 |
| 2026-11-26 | 22 | 22 | 0.189 / 0.194 | 94 % | 2,268 | 2.1 | 9.0 |
| 2026-11-27 | 23 | 23 | 0.295 / 0.300 | 100 % | 3,476 | 1.0 | 13.6 |
| 2026-11-28 | 23 | 23 | 0.264 / 0.264 | 100 % | 3,140 | 0.9 | 12.3 |
| 2026-12-01 | 21 | 21 | 0.096 / 0.097 | 100 % | 1,142 | 2.8 | 6.4 |
| 2026-12-03 | 21 | 21 | 0.100 / 0.101 | 100 % | 1,207 | 2.6 | 9.3 |
| 2026-12-04 | 24 | 23 | 0.379 / 0.379 | 100 % | 3,984 | 2.7 | 5.9 |
| 2026-12-05 | 24 | 24 | 0.351 / 0.374 | 94 % | 4,705 | 3.6 | 14.4 |
| 2026-12-06 | 22 | 22 | 0.167 / 0.168 | 100 % | 2,075 | 1.1 | 11.9 |
| 2026-12-07 | 21 | 21 | 0.102 / 0.103 | 100 % | 1,277 | 2.1 | 6.4 |
| 2026-12-08 | 21 | 21 | 0.084 / 0.085 | 100 % | 1,049 | 1.7 | 11.5 |
| 2026-12-09 | 26 | 22 | 0.518 / 0.519 | 100 % | 4,014 | 1.9 | 11.3 |
| 2026-12-10 | 27 | 27 | 0.658 / 0.657 | 77 % | 8,353 | 2.1 | 8.5 |
| 2026-12-13 | 21 | 21 | 0.099 / 0.100 | 100 % | 1,279 | 0.7 | 2.2 |
| 2026-12-14 | 22 | 22 | 0.195 / 0.196 | 100 % | 2,539 | 1.3 | 5.0 |
| 2026-12-15 | 21 | 21 | 0.096 / 0.097 | 100 % | 1,249 | 6.3 | 19.3 |
| 2026-12-16 | 23 | 21 | 0.268 / 0.269 | 100 % | 2,178 | 3.7 | 12.3 |
| 2026-12-17 | 24 | 24 | 0.379 / 0.382 | 89 % | 4,954 | 2.4 | 8.4 |
| 2026-12-18 | 22 | 22 | 0.201 / 0.202 | 100 % | 2,642 | 1.3 | 8.9 |
| 2026-12-19 | 22 | 22 | 0.219 / 0.220 | 100 % | 2,875 | 2.2 | 5.3 |
| 2026-12-20 | 21 | 21 | 0.102 / 0.104 | 100 % | 1,342 | 1.5 | 7.7 |
| 2026-12-21 | 21 | 21 | 0.095 / 0.096 | 100 % | 1,242 | 1.4 | 8.6 |
| 2026-12-22 | 21 | 21 | 0.085 / 0.087 | 100 % | 1,117 | 1.3 | 6.6 |

Over the days: booked 2.1 bps per unit traded (notional weighted), the Kraken book 9.5 (median order 4.3); 529 orders with a book, 9 without, 0 unfilled. Booked: paper_cost_bps / turnover less Binance's 5 bps taker; drifted: the previous gross with both Kraken mids.

## Hyperliquid (m4_hl_small)

604,244 snapshots of 86 symbols; 30 rebalances, 2,101 rebalance snapshots (2,101 marked, the rest nearest the minute), 0 without a valid book. m4_perps' paper size per day: 11-24 575, 11-25 580, 11-26 583, 11-27 580, 11-28 595, 11-29 600, 11-30 598, 12-01 586, 12-02 588, 12-03 595, 12-04 605, 12-05 629, 12-06 617, 12-07 620, 12-08 617, 12-09 628, 12-10 636, 12-11 629, 12-12 635, 12-13 640, 12-14 649, 12-15 646, 12-16 644, 12-17 649, 12-18 654, 12-19 654, 12-20 648, 12-21 644, 12-22 645, 12-23 643 USD.

| size | orders | unfilled | median | p90 | mean | median with taker | model | median / model | p90 / model | reading |
|---|---|---|---|---|---|---|---|---|---|---|
| 11.5 USD | 4202 | 0.0 % | 1.2 | 4.6 | 2.3 | 5.7 | 4.4 (8.9 with taker) | 0.26 | 1.05 | model too dear (own size) |
| m4_perps paper | 4202 | 0.0 % | 1.9 | 6.1 | 3.2 | 6.4 | 4.4 (8.9 with taker) | 0.42 | 1.38 | model too dear |
| 150 USD | 4202 | 0.0 % | 1.4 | 5.0 | 2.6 | 5.9 | 4.4 (8.9 with taker) | 0.32 | 1.15 | model too dear |
| 500 USD | 4202 | 0.0 % | 1.7 | 5.8 | 3.0 | 6.2 | 4.4 (8.9 with taker) | 0.38 | 1.32 | model too dear |
| 1,500 USD | 4202 | 0.0 % | 2.7 | 8.0 | 4.2 | 7.2 | 4.4 (8.9 with taker) | 0.60 | 1.82 | model too dear |

Reading at the book's own size (11.5 USD): **model too dear**. Proposed slippage 5.5 bps (the paper orders' notional weighted book cost), not applied. Coins most often above 1.5x the model at that size: NOT 100 % (median 18.3), MEME 100 % (median 14.3), RESOLV 100 % (median 7.4), EIGEN 100 % (median 7.1), W 100 % (median 6.8), ACE 83 % (median 7.4).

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
| 2026-12-01 | 71 | 142 | 1.2 | 4.1 | 0 |
| 2026-12-02 | 70 | 140 | 1.2 | 4.2 | 0 |
| 2026-12-03 | 70 | 140 | 2.7 | 7.7 | 0 |
| 2026-12-04 | 69 | 138 | 1.6 | 5.6 | 0 |
| 2026-12-05 | 69 | 138 | 1.7 | 5.6 | 0 |
| 2026-12-06 | 68 | 136 | 1.7 | 7.1 | 0 |
| 2026-12-07 | 71 | 142 | 1.2 | 4.8 | 0 |
| 2026-12-08 | 71 | 142 | 0.9 | 4.0 | 0 |
| 2026-12-09 | 69 | 138 | 0.8 | 4.6 | 0 |
| 2026-12-10 | 73 | 146 | 1.4 | 4.2 | 0 |
| 2026-12-11 | 70 | 140 | 0.9 | 3.5 | 0 |
| 2026-12-12 | 69 | 138 | 0.9 | 3.3 | 0 |
| 2026-12-13 | 69 | 138 | 0.9 | 3.6 | 0 |
| 2026-12-14 | 69 | 138 | 1.0 | 3.1 | 0 |
| 2026-12-15 | 69 | 138 | 1.3 | 3.5 | 0 |
| 2026-12-16 | 69 | 138 | 1.2 | 3.8 | 0 |
| 2026-12-17 | 70 | 140 | 0.8 | 4.0 | 0 |
| 2026-12-18 | 67 | 134 | 0.9 | 3.7 | 0 |
| 2026-12-19 | 66 | 132 | 0.8 | 2.9 | 0 |
| 2026-12-20 | 67 | 134 | 0.9 | 2.8 | 0 |
| 2026-12-21 | 66 | 132 | 0.8 | 3.0 | 0 |
| 2026-12-22 | 69 | 138 | 0.8 | 4.5 | 0 |
| 2026-12-23 | 70 | 140 | 0.8 | 3.6 | 0 |

Hour of day (UTC, every snapshot of the full days), median bps and its ratio to the day's:

| hour | 11.5 USD | 1,500 USD |
|---|---|---|
| 00 | 1.1 (0.92) | 2.5 (0.97) |
| 01 | 1.2 (0.99) | 2.5 (0.99) |
| 02 | 1.2 (1.03) | 2.6 (1.02) |
| 03 | 1.1 (0.96) | 2.5 (0.99) |
| 04 | 1.1 (0.95) | 2.5 (0.97) |
| 05 | 1.2 (0.99) | 2.5 (1.00) |
| 06 | 1.1 (0.97) | 2.5 (0.98) |
| 07 | 1.1 (0.95) | 2.5 (0.98) |
| 08 | 1.1 (0.92) | 2.4 (0.96) |
| 09 | 1.1 (0.98) | 2.5 (0.98) |
| 10 | 1.1 (0.97) | 2.5 (0.98) |
| 11 | 1.1 (0.92) | 2.5 (0.99) |
| 12 | 1.2 (1.00) | 2.5 (1.00) |
| 13 | 1.3 (1.09) | 2.6 (1.04) |
| 14 | 1.4 (1.17) | 2.8 (1.10) |
| 15 | 1.4 (1.17) | 2.8 (1.10) |
| 16 | 1.2 (1.07) | 2.6 (1.04) |
| 17 | 1.2 (1.03) | 2.6 (1.02) |
| 18 | 1.2 (1.02) | 2.5 (1.00) |
| 19 | 1.1 (0.94) | 2.5 (0.98) |
| 20 | 1.1 (0.98) | 2.5 (0.99) |
| 21 | 1.1 (0.98) | 2.5 (0.98) |
| 22 | 1.1 (0.92) | 2.4 (0.96) |
| 23 | 1.1 (0.96) | 2.5 (0.97) |

The rebalance snapshots (06:00) against the whole day: 11.5 USD 1.2 against 1.2 bps, 0.99x, **neither**; 1,500 USD 2.7 against 2.5 bps, 1.05x, **neither**.

The paper fills against the book at the same minute:

114 orders with a book (10 without, 0 unfilled), 1,327 USD. Booked slippage median 1.78 bps, notional weighted 6.46; the recorded book at the same minute median 2.12, weighted 5.45; median ratio booked / book 0.97. Booked 0 bps on 52 of 124 orders and at the 50 bps cap on 3 (m4_hl_small's walk floors at 0 and caps).
