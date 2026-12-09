# Stale pool state fills after the fix: the shadow runs the fix, the readers skipped its fresh rows

Pre-registration `results/pumpfun_stale_after_fix_prereg.md`. Paper ledger rows of the pool state fix's 40 books signalled 2026-11-10 to 2026-11-29 (closed, restart and P1's tainted rows out): 99,399. G1's rule (`reconcile_g1.stale_fill`, as the fix's keys) on each, and each row under it read once more by its entry price: the engine's pool buy on the row's stake on the state after the newest pool trade before the read (trade) against on the read's reserves (read), under 1 % apart undecided. The collector's first start after commit 60f30a9 (the fix): 2026-11-16 08:04 UTC (the first close after its restart rows; 138 starts in the window). No trial.

## Per day

| day | rows | G1's rule | on the trade's state | on the read's state | undecided | P&L on the trade's state SOL |
|---|---|---|---|---|---|---|
| 2026-11-10 | 5443 | 120 | 108 | 0 | 12 | +4.1040 |
| 2026-11-11 | 5380 | 43 | 42 | 1 | 0 | +0.6609 |
| 2026-11-12 | 4653 | 156 | 156 | 0 | 0 | +3.9322 |
| 2026-11-13 | 5378 | 158 | 123 | 0 | 35 | +1.2488 |
| 2026-11-14 | 4782 | 131 | 108 | 0 | 23 | +2.8905 |
| 2026-11-15 | 4333 | 123 | 59 | 0 | 64 | +11.9052 |
| 2026-11-16 | 4054 | 48 | 0 | 35 | 13 | +0.0000 |
| 2026-11-17 | 5267 | 48 | 0 | 42 | 6 | +0.0000 |
| 2026-11-18 | 3111 | 79 | 0 | 72 | 7 | +0.0000 |
| 2026-11-19 | 4303 | 181 | 0 | 82 | 99 | +0.0000 |
| 2026-11-20 | 4050 | 100 | 0 | 88 | 12 | +0.0000 |
| 2026-11-21 | 4973 | 148 | 0 | 56 | 92 | +0.0000 |
| 2026-11-22 | 5688 | 142 | 0 | 127 | 15 | +0.0000 |
| 2026-11-23 | 5154 | 152 | 0 | 129 | 23 | +0.0000 |
| 2026-11-24 | 6186 | 106 | 0 | 82 | 24 | +0.0000 |
| 2026-11-25 | 5424 | 125 | 0 | 113 | 12 | +0.0000 |
| 2026-11-26 | 5770 | 110 | 0 | 38 | 72 | +0.0000 |
| 2026-11-27 | 5258 | 95 | 0 | 70 | 25 | +0.0000 |
| 2026-11-28 | 4474 | 37 | 0 | 15 | 22 | +0.0000 |
| 2026-11-29 | 5718 | 162 | 0 | 103 | 59 | +0.0000 |
| all | 99399 | 2264 | 596 | 1053 | 615 | +24.7417 |

## Per book, before and after the start

| book | rows before | G1 / trade / read before | P&L on the trade's state before SOL | rows after | G1 / trade / read after | P&L on the trade's state after SOL |
|---|---|---|---|---|---|---|
| P_cmig_model | 1380 | 0 / 0 / 0 | +0.0000 | 3293 | 0 / 0 / 0 | +0.0000 |
| P_cmig_model@e1_b02 | 1082 | 0 / 0 / 0 | +0.0000 | 2692 | 0 / 0 / 0 | +0.0000 |
| P_cmig_model@e1_b05 | 1177 | 0 / 0 / 0 | +0.0000 | 2874 | 0 / 0 / 0 | +0.0000 |
| P_cmig_model@e1_b10 | 1248 | 0 / 0 / 0 | +0.0000 | 3053 | 0 / 0 / 0 | +0.0000 |
| P_cmig_model@e1_b100 | 1380 | 0 / 0 / 0 | +0.0000 | 3293 | 0 / 0 / 0 | +0.0000 |
| P_cmig_model@e1_b20 | 1324 | 0 / 0 / 0 | +0.0000 | 3215 | 0 / 0 / 0 | +0.0000 |
| P_cmig_model@e1_b30 | 1380 | 0 / 0 / 0 | +0.0000 | 3293 | 0 / 0 / 0 | +0.0000 |
| P_cmig_model@e1_b60 | 1380 | 0 / 0 / 0 | +0.0000 | 3293 | 0 / 0 / 0 | +0.0000 |
| P_cmig_model@e1_s05 | 1356 | 0 / 0 / 0 | +0.0000 | 3268 | 0 / 0 / 0 | +0.0000 |
| P_cmig_model@e1_s15 | 1368 | 0 / 0 / 0 | +0.0000 | 3281 | 0 / 0 / 0 | +0.0000 |
| P_cmig_model@e1_s30 | 1372 | 0 / 0 / 0 | +0.0000 | 3287 | 0 / 0 / 0 | +0.0000 |
| P_pool0 | 632 | 33 / 26 / 0 | +1.1144 | 1249 | 67 / 0 / 48 | +0.0000 |
| P_pool0@e1_b02 | 460 | 36 / 28 / 0 | +1.1238 | 1025 | 49 / 0 / 31 | +0.0000 |
| P_pool0@e1_b05 | 530 | 33 / 26 / 0 | +1.1144 | 1117 | 57 / 0 / 38 | +0.0000 |
| P_pool0@e1_b10 | 576 | 33 / 26 / 0 | +1.1144 | 1185 | 60 / 0 / 41 | +0.0000 |
| P_pool0@e1_b100 | 635 | 33 / 26 / 0 | +3.3334 | 1252 | 67 / 0 / 48 | +0.0000 |
| P_pool0@e1_b20 | 617 | 33 / 26 / 0 | +1.1144 | 1227 | 64 / 0 / 45 | +0.0000 |
| P_pool0@e1_b30 | 622 | 33 / 26 / 0 | +1.1144 | 1236 | 65 / 0 / 46 | +0.0000 |
| P_pool0@e1_b60 | 632 | 33 / 26 / 0 | +1.1144 | 1249 | 67 / 0 / 48 | +0.0000 |
| P_pool0@e1_s05 | 630 | 34 / 27 / 0 | +1.0573 | 1249 | 67 / 0 / 48 | +0.0000 |
| P_pool0@e1_s15 | 632 | 34 / 27 / 0 | +1.0520 | 1248 | 67 / 0 / 48 | +0.0000 |
| P_pool0@e1_s30 | 632 | 34 / 27 / 0 | +1.0521 | 1249 | 67 / 0 / 48 | +0.0000 |
| P_pool0_10eur | 632 | 33 / 26 / 0 | +6.1826 | 1249 | 67 / 0 / 48 | +0.0000 |
| P_pool0_wait | 815 | 28 / 23 / 0 | +0.3934 | 1507 | 58 / 0 / 40 | +0.0000 |
| P_pool0_wait@e1_b02 | 622 | 30 / 25 / 0 | +0.3979 | 1288 | 43 / 0 / 25 | +0.0000 |
| P_pool0_wait@e1_b05 | 701 | 29 / 24 / 0 | +0.4060 | 1383 | 51 / 0 / 33 | +0.0000 |
| P_pool0_wait@e1_b10 | 745 | 29 / 24 / 0 | +0.4060 | 1444 | 53 / 0 / 35 | +0.0000 |
| P_pool0_wait@e1_b100 | 818 | 29 / 24 / 0 | +0.3661 | 1510 | 58 / 0 / 40 | +0.0000 |
| P_pool0_wait@e1_b20 | 783 | 29 / 24 / 0 | +0.4060 | 1489 | 57 / 0 / 39 | +0.0000 |
| P_pool0_wait@e1_b30 | 800 | 28 / 23 / 0 | +0.3934 | 1500 | 58 / 0 / 40 | +0.0000 |
| P_pool0_wait@e1_b60 | 815 | 28 / 23 / 0 | +0.3934 | 1507 | 58 / 0 / 40 | +0.0000 |
| P_pool0_wait@e1_s05 | 803 | 27 / 22 / 0 | +0.2196 | 1503 | 57 / 0 / 40 | +0.0000 |
| P_pool0_wait@e1_s15 | 812 | 28 / 23 / 0 | +0.2997 | 1505 | 57 / 0 / 40 | +0.0000 |
| P_pool0_wait@e1_s30 | 813 | 28 / 23 / 0 | +0.3932 | 1507 | 58 / 0 / 40 | +0.0000 |
| P_pool0_wait_norug_half | 567 | 17 / 15 / 1 | +0.2285 | 919 | 45 / 0 / 29 | +0.0000 |
| P_pool5_top30t_sw10o1n | 157 | 4 / 2 / 0 | -0.0164 | 524 | 33 / 0 / 24 | +0.0000 |
| P_pool5_top30t_sw10o2n | 170 | 4 / 2 / 0 | -0.0164 | 581 | 35 / 0 / 25 | +0.0000 |
| P_pool5_top30t_sw10o3n | 174 | 4 / 2 / 0 | -0.0164 | 583 | 35 / 0 / 25 | +0.0000 |

## The fix's keys the readers skipped

`results/pumpfun_pool_state_fix_rows.json` (4,016 keys, G1's rule up to 2026-11-23 13:15 UTC), on the whole ledger, by the row's close against the start.

| book | keys closed before | their P&L SOL | keys closed after | their P&L SOL |
|---|---|---|---|---|
| P_pool0 | 134 | +2.3914 | 33 | +0.0101 |
| P_pool0@e1_b02 | 138 | +2.7576 | 25 | -0.0426 |
| P_pool0@e1_b05 | 135 | +2.9844 | 28 | -0.0505 |
| P_pool0@e1_b10 | 135 | +3.6929 | 30 | +0.0231 |
| P_pool0@e1_b100 | 132 | +5.5044 | 33 | +0.0101 |
| P_pool0@e1_b20 | 134 | +3.7764 | 31 | +0.0336 |
| P_pool0@e1_b30 | 133 | +4.1445 | 32 | +0.0208 |
| P_pool0@e1_b60 | 133 | +3.6891 | 33 | +0.0101 |
| P_pool0@e1_s05 | 134 | +4.0104 | 33 | +0.0146 |
| P_pool0@e1_s15 | 134 | +4.3286 | 33 | +0.0098 |
| P_pool0@e1_s30 | 134 | +3.2622 | 33 | +0.0098 |
| P_pool0_10eur | 133 | +9.0651 | 33 | +0.0358 |
| P_pool0_wait | 125 | +3.4902 | 29 | +0.0664 |
| P_pool0_wait@e1_b02 | 128 | +4.5387 | 20 | -0.0207 |
| P_pool0_wait@e1_b05 | 126 | +4.4579 | 25 | -0.0122 |
| P_pool0_wait@e1_b10 | 126 | +2.4968 | 27 | +0.0635 |
| P_pool0_wait@e1_b100 | 125 | +2.4823 | 29 | +0.0664 |
| P_pool0_wait@e1_b20 | 125 | +2.5489 | 28 | +0.0791 |
| P_pool0_wait@e1_b30 | 124 | +2.4560 | 29 | +0.0664 |
| P_pool0_wait@e1_b60 | 124 | +2.8017 | 29 | +0.0664 |
| P_pool0_wait@e1_s05 | 120 | +2.5745 | 29 | +0.0690 |
| P_pool0_wait@e1_s15 | 124 | +3.3805 | 29 | +0.0662 |
| P_pool0_wait@e1_s30 | 124 | +2.8339 | 29 | +0.0662 |
| P_pool0_wait_10eur | 1 | +0.0055 | 0 | +0.0000 |
| P_pool0_wait_norug_half | 64 | +12.3265 | 19 | -0.0661 |
| P_pool5_top30t_sw10o1n | 55 | +0.4118 | 18 | +0.0142 |
| P_pool5_top30t_sw10o2n | 78 | +0.9650 | 19 | +0.0142 |
| P_pool5_top30t_sw10o3n | 83 | +0.9958 | 19 | +0.0124 |

## P_pool0's record (the ladder's)

| readers | entries | mean | R7 band | days traded | stale rows out | days to T8's power |
|---|---|---|---|---|---|---|
| before this study: every key out | 4021 | +1.3 % | -0.4 % to +3.0 % | 38 | 167 | 61 |
| now: keys closed before the start out | 4054 | +1.3 % | -0.4 % to +3.0 % | 38 | 134 | 63 |
| no row out | 4188 | +2.6 % | +0.9 % to +4.3 % | 38 | 0 | 0 |

## The cause

- After the start no row filled on the trade's state (0 of 1520 under G1's rule; 1052 on the read's, the rest undecided). Before it 596 did. Of the fix's keys 755 were rows closed after the start and 3261 before.
- Rows whose coin's first read came after the fill (no fresher read at the fill, (c)): 3374; none of them is under G1's rule.

## Reading (written 2026-11-30, after the numbers above)

- **Cause: none of the three the task named. The shadow runs the fix, and runs it as the record replays.** Since
  the collector's first start after commit 60f30a9 (2026-11-16 08:04 UTC) no ledger row filled on an older trade's
  state: 0 of 1,520 rows under G1's rule, 1,052 on the read's state, 468 undecided (read and trade under 1 % apart).
  Before that start 596 of 744 did (+24.74 SOL over the 40 books from 2026-11-10), none on the read's. The switch
  sits at that start to the hour (11-16: 13 undecided rows before it, 35 rows on the read's state after it). The
  collector restarts every few hours (138 starts in the window), so the fix was loaded within 90 minutes of its
  commit. So not (a) old code, not (b) a path the fix misses (no row after the start fills on the old state, in
  any book: the four realistic books, P3's, R2's and E1's alike), not (c): (c) does not apply to a row under G1's
  rule, which has a read before its fill by definition; 3,374 rows had their coin's first read only after the fill.
- **What went wrong is the rule, not the engine.** G1's rule describes the situation (a read after an older trade,
  no trade until the fill), not the fill. A fixed engine takes the read and the row still meets the rule. The
  evidence is the fill price: on every decided row the entry price equals the engine's pool buy on the chosen state
  to the last digit (log distance 0 at the median and p90), against a median 9 to 13 % to the other one. Example
  (the test's row): PushCoin, P_pool0, 2026-11-22, read 39 slots and 0.45 s after the migration slot's pool trade;
  the old engine would have filled at 6.1e-7 SOL a token unit, the shadow filled at the read's 4.47e-6 and lost
  43 %. The fix's result said a sample of fill prices put the rows after the deploy on the older state; that is
  not borne out here.
- **The readers skipped fresh rows.** The fix's keys (G1's rule on the ledger up to 2026-11-23 13:15) held 755
  rows closed after the start, all filled on the read or undecided, worth +0.64 SOL together: not the winners
  (P_pool0 33 rows +0.01 SOL, P_pool0_10eur 33 rows +0.04 SOL). The 3,261 keys before the start carry +98.37 SOL;
  they are the stale winners and stay out. Changed: `realistic.stale` is false for a row closed at or after
  `realistic.FRESH_FROM_MS` (the start); P3's and R2's replays, E1's forward table and the ladder read it. The keys
  file is not rewritten. P_pool0_10eur now leaves out 133 rows (+9.07 SOL) instead of 166 (+9.10 SOL).
- **P_pool0's record does not get shorter.** 4,054 entries instead of 4,021, mean +1.3 %, band -0.4 % to +3.0 %
  as before; T8's days to power 63 instead of 61 (the 33 returned rows are about 0 a trade and lower the Sharpe a
  little). With every row in it would be +2.6 % (band +0.9 % to +4.3 %), which is the old state's number, not a
  record. What P_pool0 needs is time, not fewer skipped rows.
- Test: `tests/test_pumpfun_stale_after_fix.py`, the PushCoin row (coin name only, no address): its key in the
  fix's file, `realistic.stale` true before the change (red), false after (green); the same key closed before the
  start still skipped; the ladder counts it in. No trial.
