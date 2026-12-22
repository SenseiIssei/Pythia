# picks_ls_v2_leak_fix, addendum: funding sums rounded to exact zero

Addendum of 2026-12-22 to `results/picks_ls_v2_leak_fix_prereg.md` (f806c60, unchanged). Written after the segment fix
was run on the server's rows and before any number of the fixed code; committed before the runs it adds. The decision
rule, the trials and the cut are the pre-registration's.

## Why, and when it was found

The pre-registration expected T1 green on the server's rows once nothing joins on a segment's name. Run on them with
the fixed code (not committed yet at the time), the row passed the cuts of 2026-06-03 and 2026-09-01 (the old code was
red at the first) and was red at 2026-11-30 20:00 on the recursive kind: "(rows) at 2026-11-18 moves when the data
after 2026-11-30 20:00 changes (recursive)". The cause is not the segment rule. `picks_ls.perp_panel`'s
`fund_past = funding.rolling_sum(3)` is a float sum whose rounding residue depends on how long the series is: where
the three days' funding is exactly 0 it came out +5.4e-20 on the full series and -5.4e-20 cut at the end of
2026-11-30, so the short filter `fund_past >= 0` ("funding over the last three days not negative") took BNBUSDT as a
short on 2026-11-18, -24 and -25 in one and not in the other. The same holds for M2 v2's feature `fund7`
(`picks.perp_features`, a 7-day rolling sum), where a residue can reorder coins tied at zero.

Known when this was written (all with the old code unless said): T1 on the server's rows, old code red at "(rows) at
2026-01-16 ... after 2026-06-03 06:00 (nan, shift, shuffle)", fixed code as above; the fixture tests (old code 4 red,
fixed 6 green); M2 v1 refit on the run day, rank IC 0.1415 (0.1839 among the 50 most liquid), its raw panel equal under
both codes (593,797 rows); M2 v2 old code refit on the run day, rank IC 0.1373 (0.1718); PLS2 rebuild A (old code,
the scores on disk: v1 6cc240508121, v2 66db2514c0de of 2026-12-08) late Sharpe 1.25, on time 1.25, DSR 0.001, PBO
0.29, band 1.20; PLS2 rebuild B (old code, the run day's refits: v1 667ea0382cf4, v2 578d415e6928) late 1.25, on time
1.05, DSR 0.001, PBO 0.46, band 1.00 (pool 7,769, replay check ok in both). No run of the fixed code has a number.

## Measured on the raw rows before the threshold was set

The server's Binance USD-M funding (935 perps, 3,025,401 settlements, 2026-12-22): every rate is a multiple of 1e-8
(largest deviation of rate x 1e8 from an integer 2.3e-10); the smallest nonzero |rate| is 1e-8 (74 times); 87,275
rates are 0. Summed per day as `perp_panel` does and rolled over 3 and 7 days in exact integer units: the smallest
nonzero |3-day sum| and |7-day sum| are both 1e-8; 7,809 3-day sums and 3,223 7-day sums are exactly 0. The float sums
there are not: up to 5.6e-18 (3 days) and 6.9e-18 (7 days), negative in 1,339 and 589 of them. Where the sum is not 0
the float error is at most 2.2e-16.

## The change

Each of the two rolling sums is rounded to 12 decimals right after it is taken, which makes an exact zero 0.0 and moves
no other value by more than 5e-13: four orders below the smallest real sum (1e-8), six above the noise (7e-18).

- `fund7` in `picks.perp_features` (M2 v2's feature; M2 v1 has no perp features): always.
- `fund_past` in `picks_ls.perp_panel`: only when asked (`perp_panel(exact=True)`), by picks_ls_v2's selection: PLS2
  (`picks_ls_v2_step2`), T1's row (`lab.leak.checks.pls_decisions`) and the paper book with `--v2`
  (`lab.paper.picks_ls.pick_book`, `perp_panel(exact=V2)`). The v1 paper book (`picks_ls`, running) and every other
  reader of `perp_panel` (`picks_ls.main`, `fam_common._perp_daily`, `m2_v3`) keep today's behaviour; that is named in
  the result as its own question.

## Checks added

A fixture test with three days of exactly zero funding for a short candidate: the choice is the same on the full and
the cut series, and the candidate counts as "not negative". Then T1 on the server's rows at all its cuts.

## Runs added

The pre-registration's runs are kept and reported apart, so that each change shows what it moves:

| run | code | M2 v2 scores |
|---|---|---|
| old, rebuild A, rebuild B | old | as pre-registered (done, above) |
| segment only | segment fix, no rounding | M2 v2 refit with that code |
| new | segment fix and rounding (final) | M2 v2 refit with the final code |
| new, refit | final | M2 v2 refit again from a second build of its panel |

with M2 v1 of the run day in all three, and PLS2 of the segment and of the final code on rebuild B's scores (the score
join and the filter alone). The paper book's stored choices (journal, read only) are counted for how often a short was
decided by this residue. xs_daily's funding sums (fund1, fund7, fund_hold) are checked for the same noise and only
reported. **0 new trials**; the decision rule is unchanged.
