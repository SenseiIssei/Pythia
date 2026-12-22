# T1's red line in xs_daily.build_panel fixed, M4S2, FCS2 and PNS2B restated on the clean panel

Pre-registered in `results/xs_daily_leak_fix_first_prereg.md` (3359dda, committed first). Code:
`lab.experiments.xs_daily` (the fix), `lab.experiments.xs_daily_leak_fix` (the restatement), tests `tests/test_leak.py`
and `tests/test_xs_daily_leak_fix.py`. The tables below the marker are generated.

**Two pre-registrations.** This run follows `results/xs_daily_leak_fix_first_prereg.md`, committed as 3359dda on
2026-12-21 at 06:18 UTC, before the fix and before any number (the comparison below generated at 06:39
UTC, this result committed at 06:55 UTC as 39f9a29). `results/xs_daily_leak_fix_prereg.md` is a second attempt's text, committed to main as ae3d702
at 09:51 UTC, after these numbers existed in the first run's clone; it is kept as it was published. Where the two
differ is listed below (The two pre-registrations); none changes a number here.

Run 2026-12-21 under the heavy lock with `OMP_WAIT_POLICY=PASSIVE`: the clean panel in 22 s, PNS2B about 8 minutes
(reg7n, reg3n and reg5n refit on the clean panel), M4S2 and FCS2 under a minute each on those refits, the comparison
under a minute. `--no-register`: 0 new trials (declared in `lab.ops.trial_audit`). The old records are kept in
`results/xs_daily_leak_fix_old.json`. Paper only: no paper book, job, cost model, gate, live bot or wallet changed.

## Reading

**T1 is green for `xs_daily.build_panel`. No book's step 2 verdict moved: all four still fail on DSR and PBO and stay
on step 1. funding_carry's record and band did not move at all; perps_neutral's band barely; the M4 books' numbers
moved a lot, and they move this much from very few cells.**

- **The cause** was one rule in two joins: an older segment of a ticker is named X~0 only once a later listing
  exists, and `build_panel` took both the perp's base (`strip_suffix("USDT")` leaves "XUSDT~0") and BTC's rows
  (`symbol == "BTCUSDT"`) from that name. In the harness a missing, shuffled or shifted bar after the cut is a break,
  so BTC's and ETH's rows before it lost their perp and, for BTC, every coin's BTC terms (`beta56`, residuals). On
  the fixture the old builder is red under all three kinds; the new one passes all of them, also with a real second
  listing. On the server's rows (BTC, ETH and three young listings, 500 days) T1 is green: 16 runs, no leak.
- **The fix**: BTC's rows and the perp's base come from the ticker (`xs_daily.perp_join`). The names stay. On disk
  BTC has one segment, so only the perps of five older segments change: CVC, LUNA, BNX, FTT and STRAX, 1,870 eligible
  days, 79 of them in the holdout (STRAX), exactly the segments 12058 found.
- **picks_ls_v2's red line stays** (on the server today: "(rows) at 2026-01-15 moves when the data after 2026-06-02
  06:00 changes"). Its own code repeats the rule (`picks.build_raw` and the harness's `pls_decisions` join the perp on
  the segment's name); it does not share xs_daily's builder, and fixing it changes M2 v2's training panel and so the
  paper book's targets: a task of its own, the same one line.
- **Old against new** (table below): m4_perps late 0.89 to **0.64**, on time 0.71 to **0.48**, PBO 0.58 to 0.27;
  m4_hl_small late 1.43 to **1.32**, on time 1.22 to **1.90**, PBO 0.58 to **0.98**; perps_neutral (PNS2B) late 1.10 to
  **1.01**, on time 1.10 to **1.06**, PBO 0.73 to 0.76; funding_carry late 0.73, on time 0.75 unchanged, PBO 0.24 to
  0.28. Every DSR is 0.000 to 0.001 over today's 7,769 trials, old and new alike.
- **The bands** (90 days, median and 5 to 95 %): no restated median lies outside its old band. funding_carry's is
  identical (+2.7 %, -14.2 to +22.2), perps_neutral's nearly (+4.9 %, -10.2 to +20.8 against -10.5 to +21.3). The M4
  bands move: m4_perps +5.4 % to +4.4 % (band Sharpe 0.71 to 0.47), m4_hl_small +8.5 % to **+13.6 %** (band Sharpe
  1.20 to 1.89). FCS2's and PNS2B's bands are in their json, which the forward report reads: it now holds the paper
  records against the restated ones. The M4 books' bands are M4L's exported series (`<data>/lab-cache`, frozen by
  design, read only here): the forward report and gate 7 keep the old M4 bands until they are exported again on the
  fixed panel (a new M4L freeze and `lab.experiments.m4h --export-series`), the owner's call.
- **The M4 records are fragile, not just moved.** The clean panel differs from 12058's point in time panel (on which
  PNS2B ran) on 8 rows only: BNX's and STRAX's older segment carried at its last close after the next listing, which
  now has its perp. On that panel M4S2's code gives m4_perps 1.02 late and 0.64 on time; on the clean one 0.64 and
  0.48. The refit is deterministic (a second fit on the clean panel equals the first to 3e-17), so 8 cells out of
  about 50 million move reg7n's walk-forward enough to change m4_perps' Sharpe by about 0.4. A Sharpe that moves this
  much on so little is a further reason not to read these records as an edge; the restated ones are the record now.
- **The paper books.** Today's rows do not change (a coin alive today is its ticker's last segment; BTC has one), so
  no book's candidates or filters move on the day the fix is deployed. m4_perps, m4_hl_small and m4_ls retrain every 7
  days on the whole panel, which now holds the five segments' perps: their targets can move at the first retrain after
  deploy, perps_neutral's M4 leg with them. funding_carry does not move. No paper book was changed here.
- **Gate 7's replay correlation** was not rerun: `lab.paper.review_perps --replay` replays on today's full xs_daily
  panel, which would have to be rebuilt with the fixed builder from all raw history and its paper quarter refit; not
  cheap, and the paper days hold no older segment, so only the refit's training rows differ. It can be rerun as it
  is once the morning's cache is built by the fixed builder.

## The two pre-registrations (added 2026-12-22)

3359dda (`xs_daily_leak_fix_first_prereg.md`, 06:18 UTC) is the rule this run followed; ae3d702
(`xs_daily_leak_fix_prereg.md`, 09:51 UTC) came after the numbers. Times from the commits. Where ae3d702 asks for
something else:

1. **PNS2B's component checks against the restated M4S2 and FCS2 series.** Here, as 3359dda says, PNS2B ran first and
   its components on the frozen panel equal the stored (old) M4S2 and FCS2 series (5e-11). ae3d702's check was run
   afterwards on 2026-12-22 (below, marked as such); it changes no number.
2. **`perp_daily` cut at 2026-06-30.** Here uncut. The cut cannot matter: the five older segments that get a perp end
   by 2024-03-30 (CVC 2022-12-19, LUNA 2022-05-13, BNX 2023-02-26, FTT 2022-11-25, STRAX 2024-03-30, table below), and
   their rows are joined by day. Measured on 2026-12-22: a join with `perp_daily` cut at 2026-06-30 gives the same
   perp on every one of the 8,286 rows and the same 1,870 eligible days with a perp.
3. **The reruns register into a copy of R5's registry.** Here `--no-register`. 0 new trials either way; both texts are
   declared with 0 in `lab.ops.trial_audit`.
4. **The old numbers in `xs_daily_leak_fix.json`.** Here `xs_daily_leak_fix_old.json`.
5. **funding_carry's universe "can" take an older segment's days**; 3359dda says it does not move. The restated FCS2
   did not move.

## Cross-check (2026-12-22)

- **ae3d702's check, run afterwards on 2026-12-22** (not part of the rule this run followed): PNS2B's components
  rebuilt on the clean panel 323ec629e5d4 against the restated series in `results/`: m4_perps against M4S2's and
  funding_carry against FCS2's, both within 5e-11 (the json's rounding), and M4S2's perps_neutral within 5e-11. It
  passes and changes no number.
- **T1** on the server's rows again: the deployed builder (before the fix) red, "(rows) at 2025-11-29 moves when the
  data after 2026-04-14 01:10 changes (nan, shift, shuffle)"; the fixed one green, 16 runs, no leak.
- **The clean panel rebuilt** from the same frozen cut and today's perp history: the same 729,239 rows, the same five
  segments and 1,870 eligible days, every row without "~" equal to the frozen panel, the perps equal to a join of
  `perp_daily` on the ticker written apart from `clean_panel` (also with `perp_daily` cut at 2026-06-30). Only
  `fund1`, `fund7` and `fund_hold` differ, on 60, 351 and 54 rows of the older segments, by at most 7e-18: the order in
  which a day's funding settlements are summed. Its hash is 9f120547be86, not 323ec629e5d4.
- **FCS2** on the rebuilt panel: every number of `results/funding_carry_step2.json` equal (late 0.73, on time 0.75,
  PBO 0.28, the band); only the panel's hash differs.
- **M4S2 and PNS2B** on the stored clean panel 323ec629e5d4: every daily series equal to the committed ones
  (difference 0). On the rebuilt panel 9f120547be86, which differs from it only by that rounding:

| book | late, committed | late, rebuilt | on time, committed | on time, rebuilt | PBO, committed | PBO, rebuilt |
|---|---|---|---|---|---|---|
| m4_perps | 0.64 | 0.46 | 0.48 | 1.29 | 0.27 | 0.62 |
| m4_hl_small | 1.32 | 1.62 | 1.90 | 1.74 | 0.98 | 0.97 |
| perps_neutral (M4S2) | 1.01 | 0.97 | 1.06 | 1.40 | 0.76 | 0.73 |
| perps_neutral (PNS2B) | 1.01 | 0.97 | 1.06 | 1.39 | 0.76 | 0.73 |

  reg7n's walk-forward refit turns differences of 1e-18 in three funding columns into differences of up to 0.8 Sharpe.
  No verdict moves (every DSR 0.000 to 0.004, every PBO above 0.2), but **the M4 Sharpes are one draw of the refit,
  not a measurement to two decimals**: m4_hl_small's on time 1.90 (old 1.22) is 1.74 on the rebuild, m4_perps' on time
  0.48 is 1.29. By the decision rule the committed records stay the record; they reproduce exactly only from the
  stored panel 323ec629e5d4 (`<reports>/xs_daily_leak_fix/clean_panel.parquet` of the 2026-12-21 run). The M4 paper
  books rebuild the panel every morning, so their weekly refits carry the same noise.

<!-- generated below by lab.experiments.xs_daily_leak_fix; edit above this line only -->

Generated 2026-12-21T06:39:14+00:00. M4L's frozen panel 36774aa37afa (built 2026-11-02, cut 2026-06-30); the clean panel 323ec629e5d4 is it with the fixed perp join. DSR over today's pool: 7,769 trials, noise bar 3.35 a year.

T1 on the server's raw rows (`lab.leak.checks.xs_builder`): **green**, no leak (16 runs at 2026-04-13 01:10, 2026-08-02 17:30, 2026-11-24 05:55, 2026-12-18).

## Rows that got their perp

| segment | perp | rows | eligible days | in the holdout | first | last |
|---|---|---|---|---|---|---|
| CVCUSDT~0 | CVCUSDT | 769 | 729 | 0 | 2020-11-11 | 2022-12-19 |
| LUNAUSDT~0 | LUNAUSDT | 466 | 465 | 0 | 2021-01-28 | 2022-05-13 |
| BNXUSDT~0 | BNXUSDT | 306 | 301 | 0 | 2022-04-01 | 2023-02-26 |
| FTTUSDT~0 | FTTUSDT | 225 | 214 | 0 | 2022-04-15 | 2022-11-25 |
| STRAXUSDT~0 | STRAXUSDT | 172 | 161 | 79 | 2023-10-11 | 2024-03-30 |

## Old against new (band: on time at the band's costs, 90 days, median and 5 to 95 %)

| record | book | late | on time | DSR (stored) | DSR today | PBO | band | band Sharpe | step 2 | verdict moved | band median outside the old band |
|---|---|---|---|---|---|---|---|---|---|---|---|
| M4S2 old | m4_perps | 0.89 | 0.71 | 0.0004 | 0.0001 | 0.58 | +5.4 % (-20.3 to +33.4) | 0.71 | fail: dsr_all, dsr_family, pbo |  |  |
| M4S2 new | m4_perps | 0.64 | 0.48 | 0.0000 | 0.0000 | 0.27 | +4.4 % (-23.6 to +32.1) | 0.47 | fail: dsr_all, dsr_family, pbo | no | no |
| M4S2 old | m4_hl_small | 1.43 | 1.22 | 0.0050 | 0.0014 | 0.58 | +8.5 % (-12.7 to +32.0) | 1.20 | fail: dsr_all, dsr_family, pbo |  |  |
| M4S2 new | m4_hl_small | 1.32 | 1.90 | 0.0009 | 0.0009 | 0.98 | +13.6 % (-8.7 to +38.3) | 1.89 | fail: dsr_all, dsr_family, pbo | no | no |
| M4S2 old | perps_neutral | 1.23 | 1.04 | 0.0019 | 0.0005 | 0.67 | n/a | n/a | fail: dsr_all, dsr_family, pbo |  |  |
| M4S2 new | perps_neutral | 1.01 | 1.06 | 0.0001 | 0.0001 | 0.76 | n/a | n/a | fail: dsr_all, dsr_family, pbo | no | n/a |
| PNS2B old | perps_neutral | 1.10 | 1.10 | 0.0004 | 0.0002 | 0.73 | +4.9 % (-10.5 to +21.3) | 1.01 | fail: dsr_all, dsr_family, pbo |  |  |
| PNS2B new | perps_neutral | 1.01 | 1.06 | 0.0001 | 0.0001 | 0.76 | +4.9 % (-10.2 to +20.8) | 0.97 | fail: dsr_all, dsr_family, pbo | no | no |
| FCS2 old | funding_carry | 0.73 | 0.75 | 0.0001 | 0.0000 | 0.24 | +2.7 % (-14.2 to +22.2) | 0.63 | fail: dsr_all, dsr_family, pbo |  |  |
| FCS2 new | funding_carry | 0.73 | 0.75 | 0.0000 | 0.0000 | 0.28 | +2.7 % (-14.2 to +22.2) | 0.63 | fail: dsr_all, dsr_family, pbo | no | no |
