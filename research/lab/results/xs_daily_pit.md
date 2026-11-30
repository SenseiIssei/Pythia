# xs_daily's features rebuilt per cut instead of read from the cache

Pre-registered in `results/xs_daily_pit_prereg.md` (committed first). Code: `lab.experiments.xs_daily_pit`, the leak
harness's `xs_daily.build_panel` check in `lab.leak.checks`, tests `tests/test_xs_daily_pit.py` and
`tests/test_leak.py`. The tables below the marker are generated.

## Reading

**Leak by the pre-registered rule, red in T1, and it runs the other way than feared: the cache makes m4_perps look
worse, not better.** Cells: on every one of the 30 cuts the rebuild from the rows up to the cut and both stored panels
agree on at most 6 of about 17,000 cells (largest share 0.036 %, bar 1 %). The cached panel (2026-11-30) and M4L's
frozen one (2026-11-02) differ from each other on no cut-day cell but rounding: the two builds do not drift, so M4L's
1.79 against 1.20 does not come from the panel's cells on these days (the 2026-10-30 build is not on disk to compare).

Two causes, both traced:

- **A coin listed again loses its perp before that listing.** `picks.hourly_segments` starts a new segment after a gap
  of over three days or a tenfold hour; the older one is renamed X~0, and `build_panel` takes the perp's base from the
  name (`str.strip_suffix("USDT")` leaves "X~0"), so every row of the old segment joins no perp: no `perp`, funding,
  basis or `perp_adv28`, hence out of the perp books' universe. A build on any day before the new listing had them.
  On disk: CVC to 2022-12, LUNA to 2022-05 (its collapse), BNX to 2023-01, FTT to 2022-11 (its collapse), STRAX to
  2024-03, 1,870 eligible coin-days, 79 of them in the holdout (STRAX, 6 cells on each of the first three cuts).
  It is information from the future (the later listing), and it removes coins that crashed from the books' history.
- **Rounding.** `fund7` (a rolling sum) and `fund1` (a group sum) add the same settlements in another order; where the
  week's funding nets to zero the two builds leave 1e-18 of different sign, which the relative tolerance counts:
  1 to 4 cells a cut from 2025-07, all within 1e-15 absolute (shown apart). Not a leak.

**The books.** The point in time panel is the frozen one with the old segments' perps restored as the build of their
own days had them; it equals the rebuild at all 30 cuts beyond rounding. m4_perps (M4S2's rule, reg7n refit on it):
late 0.89 to **1.11** (+0.22), on time at era costs 0.71 to **1.09** (+0.38), both over the 0.2 bar. The rerun on the
frozen panel gives M4S2's 0.8857 and 0.7132 exactly, and a fresh refit there gives the cached scores to 6e-17, so the
move is the restored perps (reg7n now trains with LUNA's and FTT's funding and basis before their collapses, and the
book can hold STRAX in 2024 Q1), not refit noise. funding_carry's pick: 1.12 to **1.11** (-0.01) over 2024-01-01 to
2026-06-29 (published 0.74 ran to the funding archive's end in 2026-10; here both stop at R6's lockbox).

**The leak harness.** `lab.leak` now checks `xs_daily.build_panel` from its raw rows weekly (books part). On the newest
500 days of BTCUSDT, ETHUSDT and three young listings it is **red**: a missing, shuffled or shifted bar after the cut
splits BTC's or ETH's segment, the rows before it lose their perp (the cause above). The fixture tests show the check
also turns red when a funding row is known later than its stamp.

**Late corrections** (a value Binance changed after the cut) cannot be tested: the history to 2026-09 was fetched in
one batch on 2026-10-06 and the rows carry no arrival time. That needs the 03:30 history backfill to keep each day's
file as first fetched, with `lab.collect.pit`'s collected_us and known_us; then the harness's late-row check applies.

**What this changes.** Nothing was changed in the panel, the bands, the ladder or a paper book. The cache's error makes
M4's bands and M4S2's step 2 numbers pessimistic, not optimistic; funding_carry's do not move. M4S2's verdict (DSR and
PBO fail) stands at both Sharpes. Proposal for the owner, one line in `xs_daily.build_panel`: take the base from the
ticker (`pl.col("symbol").str.split("~").list.first().str.strip_suffix("USDT")`), then the harness turns green; the
cache, the M4 models and M4L's frozen panel would then have to be rebuilt and the bands drawn again, so it is left for
a task of its own.

<!-- generated below by lab.experiments.xs_daily_pit; edit above this line only -->

Generated 2026-11-30T09:24:32+00:00. Cached panel `xs_daily_panel.parquet` built 2026-11-30; M4L's frozen panel built 2026-11-02 (cut 2026-06-30, 729,239 rows, 36774aa37afa). **leak**: largest share of differing cells 0.036 % (bar 1 %), Sharpe moves m4_perps late +0.22, m4_perps era +0.38, funding_carry -0.01 (bar 0.2).

## Cells per cut

| cut | coins | cells | cache differ | frozen differ | rounding | features (cache) | universe (cache) | top 100 | renamed |
|---|---|---|---|---|---|---|---|---|---|
| 2024-01-01 | 315 | 17,010 | 6 (0.035 %) | 6 (0.035 %) | 0 / 0 | fund1 1, fund7 1, basis 1, perp_share 1, perp 1, perp_adv28 1 | same | 0 / 0 | STRAXUSDT / STRAXUSDT~0 |
| 2024-02-01 | 309 | 16,686 | 6 (0.036 %) | 6 (0.036 %) | 0 / 0 | fund1 1, fund7 1, basis 1, perp_share 1, perp 1, perp_adv28 1 | same | 1 / 1 | STRAXUSDT / STRAXUSDT~0 |
| 2024-03-01 | 319 | 17,226 | 6 (0.035 %) | 6 (0.035 %) | 0 / 0 | fund1 1, fund7 1, basis 1, perp_share 1, perp 1, perp_adv28 1 | same | 0 / 0 | STRAXUSDT / STRAXUSDT~0 |
| 2024-04-01 | 347 | 18,738 | 0 (0.000 %) | 0 (0.000 %) | 0 / 0 | none | same | 0 / 0 | none |
| 2024-05-01 | 351 | 18,954 | 0 (0.000 %) | 0 (0.000 %) | 0 / 0 | none | same | 0 / 0 | none |
| 2024-06-01 | 350 | 18,900 | 0 (0.000 %) | 0 (0.000 %) | 0 / 0 | none | same | 0 / 0 | none |
| 2024-07-01 | 343 | 18,522 | 0 (0.000 %) | 0 (0.000 %) | 0 / 0 | none | same | 0 / 0 | none |
| 2024-08-01 | 287 | 15,498 | 0 (0.000 %) | 0 (0.000 %) | 0 / 0 | none | same | 0 / 0 | none |
| 2024-09-01 | 298 | 16,092 | 0 (0.000 %) | 0 (0.000 %) | 0 / 0 | none | same | 0 / 0 | none |
| 2024-10-01 | 296 | 15,984 | 0 (0.000 %) | 0 (0.000 %) | 0 / 0 | none | same | 0 / 0 | none |
| 2024-11-01 | 310 | 16,740 | 0 (0.000 %) | 0 (0.000 %) | 0 / 0 | none | same | 0 / 0 | none |
| 2024-12-01 | 349 | 18,846 | 0 (0.000 %) | 0 (0.000 %) | 0 / 0 | none | same | 0 / 0 | none |
| 2025-01-01 | 350 | 18,900 | 0 (0.000 %) | 0 (0.000 %) | 0 / 0 | none | same | 0 / 0 | none |
| 2025-02-01 | 334 | 18,036 | 0 (0.000 %) | 0 (0.000 %) | 0 / 0 | none | same | 0 / 0 | none |
| 2025-03-01 | 331 | 17,874 | 0 (0.000 %) | 0 (0.000 %) | 0 / 0 | none | same | 0 / 0 | none |
| 2025-04-01 | 287 | 15,498 | 0 (0.000 %) | 0 (0.000 %) | 0 / 0 | none | same | 0 / 0 | none |
| 2025-05-01 | 302 | 16,308 | 0 (0.000 %) | 0 (0.000 %) | 0 / 0 | none | same | 0 / 0 | none |
| 2025-06-01 | 308 | 16,632 | 0 (0.000 %) | 0 (0.000 %) | 0 / 0 | none | same | 0 / 0 | none |
| 2025-07-01 | 262 | 14,148 | 4 (0.028 %) | 4 (0.028 %) | 4 / 4 | fund7 4 | same | 0 / 0 | none |
| 2025-08-01 | 330 | 17,820 | 2 (0.011 %) | 2 (0.011 %) | 2 / 2 | fund7 2 | same | 0 / 0 | none |
| 2025-09-01 | 318 | 17,172 | 1 (0.006 %) | 1 (0.006 %) | 1 / 1 | fund7 1 | same | 0 / 0 | none |
| 2025-10-01 | 294 | 15,876 | 1 (0.006 %) | 1 (0.006 %) | 1 / 1 | fund7 1 | same | 0 / 0 | none |
| 2025-11-01 | 305 | 16,470 | 1 (0.006 %) | 1 (0.006 %) | 1 / 1 | fund7 1 | same | 0 / 0 | none |
| 2025-12-01 | 287 | 15,498 | 3 (0.019 %) | 3 (0.019 %) | 3 / 3 | fund7 3 | same | 0 / 0 | none |
| 2026-01-01 | 230 | 12,420 | 1 (0.008 %) | 1 (0.008 %) | 1 / 1 | fund7 1 | same | 0 / 0 | none |
| 2026-02-01 | 255 | 13,770 | 1 (0.007 %) | 1 (0.007 %) | 1 / 1 | fund7 1 | same | 0 / 0 | none |
| 2026-03-01 | 217 | 11,718 | 2 (0.017 %) | 2 (0.017 %) | 2 / 2 | fund7 2 | same | 0 / 0 | none |
| 2026-04-01 | 181 | 9,774 | 1 (0.010 %) | 1 (0.010 %) | 1 / 1 | fund7 1 | same | 0 / 0 | none |
| 2026-05-01 | 232 | 12,528 | 1 (0.008 %) | 1 (0.008 %) | 1 / 1 | fund7 1 | same | 0 / 0 | none |
| 2026-06-01 | 219 | 11,826 | 2 (0.017 %) | 1 (0.008 %) | 2 / 1 | fund7 2 | same | 0 / 0 | none |

Cells: a universe cell per coin eligible in either panel on the cut day, 53 feature cells (51 features, perp, perp_adv28) per coin eligible in both. Rounding: of the differing cells, those within 1e-15 absolute (cache / frozen). Universe: + only in the rebuild, - only in the panel. Top 100: members of the 100 most liquid eligible perps that differ (cache / frozen). Renamed: rebuild / cache, a coin under another segment name (not a cell).

Largest relative difference per feature: fund7 2 (cache), fund7 2 (frozen).

## The point in time panel

Checked against the rebuild at all 30 cuts: 0 differing cells beyond rounding (19 within 1e-15).

| symbol | perp | days | holdout | first | last |
|---|---|---|---|---|---|
| CVCUSDT~0 | CVCUSDT | 729 | 0 | 2020-11-11 | 2022-12-08 |
| LUNAUSDT~0 | LUNAUSDT | 465 | 0 | 2021-01-28 | 2022-05-12 |
| BNXUSDT~0 | BNXUSDT | 301 | 0 | 2022-04-01 | 2023-01-31 |
| FTTUSDT~0 | FTTUSDT | 214 | 0 | 2022-04-15 | 2022-11-14 |
| STRAXUSDT~0 | STRAXUSDT | 161 | 79 | 2023-10-11 | 2024-03-19 |

Eligible days of each old segment that get their perp back (holdout: from 2024-01-01).

## The books' holdouts

| book | days | frozen | pit | change | cagr | max dd | in sample |
|---|---|---|---|---|---|---|---|
| m4_perps, one close late, era costs | 2024-01-01 to 2026-06-28 | 0.89 | 1.11 | +0.22 | 26.0 % / 34.4 % | 33.1 % / 30.6 % | 1.06 / 0.97 |
| m4_perps, on time, era costs | 2024-01-01 to 2026-06-28 | 0.71 | 1.09 | +0.38 | 19.3 % / 33.2 % | 27.2 % / 27.5 % | 1.01 / 1.14 |
| funding_carry, F7 10/10 3-day, 10 bps | 2024-01-01 to 2026-06-29 | 1.12 | 1.11 | -0.01 | 36.0 % / 35.5 % | 31.3 % / 31.3 % | 2.14 / 1.75 |

m4_perps on the frozen panel against `results/m4_step2.json`: late 0.8857 (stored 0.8857), era 0.7132 (stored 0.7132). In sample: m4_perps 2022-2023 (the Binance universe), funding_carry its selection window from 2020-08-01. Trials: hand:xs_daily_pit:m4_perps:late, hand:xs_daily_pit:m4_perps:era, hand:xs_daily_pit:funding_carry:frozen, hand:xs_daily_pit:funding_carry:pit; pool 7,415.
