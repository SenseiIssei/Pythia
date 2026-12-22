# T1's red line in xs_daily.build_panel fixed, M4S2, FCS2 and PNS2B restated on the clean panel: pre-registration

Pre-registered 2026-12-21, before the fix is committed and before any run that makes a performance number. From the
review `results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox
from 2026-07-01) and the readiness ladder (`lab.ops.ladder`). Paper only: nothing a live bot, a wallet or the engine
reads changes; no paper book's code, state or journal is touched.

## Why

T1's weekly check (`reports/leak/latest.md`) has shown `xs_daily.build_panel (the M4 and carry books' panel)` red in
every run since 2026-12-01, on 2026-12-20: "(rows) at 2025-11-27 moves when the data after 2026-04-12 01:05 changes
(nan, shift, shuffle)". The row date is the first eligible day of the harness's window (its newest 500 days, plus
r112's 112 days): every row of BTCUSDT or ETHUSDT before the cut moves, so it walks one week a run. 12058
(`results/xs_daily_pit.md`) traced the perp half of it and left the fix to its own task.

## The cause, as found in code

`picks.hourly_segments` splits a symbol's hourly bars after a gap of over three days or a tenfold hour (looking back
only, which is right). `xs_daily._symbol_frames` then names the segments by whether a later one exists:

    for j, seg in enumerate(segs):
        name = sym if j == len(segs) - 1 else f"{sym}~{j}"

and `build_panel` joins two things on that name:

    btc = p.filter(pl.col("symbol") == "BTCUSDT").select(
        "day", btc_ret="ret", btc_r1="r1", btc_r7="r7", btc_vol28="vol28")
    ...
    btc28 = p.filter(pl.col("symbol") == "BTCUSDT").select("day", _b28="r28")
    ...
    p = (p.with_columns(base=pl.col("symbol").str.strip_suffix("USDT"))
         .join(pf, on=["day", "base"], how="left")

So a break after day t renames every row before it X~0 in a later build: `strip_suffix("USDT")` leaves "XUSDT~0", which
joins no perp (no `perp`, funding, basis, `perp_adv28`: out of the perp books' universe), and if X is BTC, BTC's columns
(`btc_ret`, `btc_r1`, `btc_r7`, `btc_vol28`, hence `beta56`, `corr56`, `ivol56`, the residuals, `resid28`) are null
for every coin on those days. A build on any day before the break had them. The harness makes such breaks by changing
the bars after t (a missing close, a shuffled or shifted one is a tenfold hour); in the real history the perp half hit
CVC, LUNA, BNX, FTT and STRAX (1,870 eligible coin-days, `results/xs_daily_pit.md`); BTC has one segment on disk, so
the BTC half has not changed a real row yet. On the harness's fixture (`tests/test_leak.py`'s three coins) the old
builder is red under all three kinds, first on `beta56` (BTC renamed) and, with only the cut, on the rows (AAA's perp).

## The fix

In `build_panel` nothing joins on a segment's name any more; the ticker is the name up to "~":

- BTC's columns from the rows of ticker BTCUSDT that have a day's `ret` (only the segment holding that day's bars has
  it, so one row a day; on disk the same rows as today);
- the perp's base from the ticker (`str.split("~").list.first().str.strip_suffix("USDT")`), the proposal of 12058.

The names stay as they are (X~j for an older segment, so segments stay apart in the rolling terms and the books). An
older segment now carries its perp on every day it has, also on the up to `EXTEND_D` (10) days it is carried at its last
close after its end; those rows are never eligible (no features), and a build on such a day had them the same way.
This differs from 12058's point in time panel (`xs_daily_pit.pit_panel`) only on carried days after the next listing,
which that panel left without a perp.

Checks: the leak harness on the fixture is red before and green after (a new test that fails on the old builder), and
`lab.leak.checks.xs_builder` on the server's raw rows is green. The picks_ls_v2 line is not fixed here: its red comes
from the same naming rule in its own code (`picks.build_raw` names segments the same way and joins the perp on
`symbol.str.strip_suffix("USDT")`, as does the harness's `pls_decisions`), not from xs_daily's builder; the code is not
shared. Fixing it changes M2 v2's training panel and so picks_ls_v2's paper targets: a task of its own.

## The paper books

Today's rows do not change: a coin alive today is its ticker's last segment, named X, and BTC has one segment, so every
book's candidates, features and filters on the decision day are the same. What changes is history: m4_perps,
m4_hl_small (and m4_ls) retrain their model every 7 days (`m4_ls.RETRAIN_DAYS`) on every labelled row of the panel,
which now includes the older segments' perps and funding (LUNA's and FTT's before their collapse, STRAX in 2024 Q1).
**Their targets can move at the first retrain after the fix is deployed**; perps_neutral's M4 leg with them.
funding_carry ranks today's fund7 only and does not move. No paper book is changed in this task; the bands M4L
exported for m4_perps and m4_hl_small (`<data>/lab-cache`, read only here) are not rewritten, their restated band is
reported in the result.

## The restatement

The clean panel: M4L's frozen cut (`<data>/lab-cache/m4l_panel.parquet`, 36774aa37afa, cut 2026-06-30) with the fixed
perp join applied to its older segments' rows, i.e. what the fixed builder makes from the same rows (BTC's rows do not
change on disk; eligibility and dispersion do not read the perp). The perps from `xs_daily.perp_daily()` on today's
history, as 12058 and PNS2B did. Built once, its hash stamped, the three studies run on that one file:

- **M4S2** (`lab.experiments.m4_step2`, `results/m4_step2.md` and `.json`): m4_perps, m4_hl_small, perps_neutral;
  reg7n, reg3n and reg5n refit walk-forward on the clean panel. Its band check (the rebuild on time at the band's
  costs equals M4L's stored series) runs on the frozen panel, where the stored series come from; on the clean panel
  the stored series are not expected to match.
- **FCS2** (`lab.experiments.funding_carry_step2`, `results/funding_carry_step2.md` and `.json`): its check (the
  rebuild against funding_carry's own code) runs on the clean panel as written.
- **PNS2B** (`lab.experiments.perps_neutral_step2b`, `results/perps_neutral_step2b.md` and `.json`): its point in time
  panel is the clean panel; its checks unchanged (the clean panel restores xs_daily_pit's five segments, the frozen
  panel's components equal the stored M4S2 and FCS2 series, so PNS2B runs before M4S2 and FCS2 are rewritten).

Run under the heavy lock with `OMP_WAIT_POLICY=PASSIVE` (12063), `--no-register`. The judged days, costs, venues,
listings, funding sources, families and every rule as their pre-registrations say; nothing from 2026-07-01 is read.

## Decision rule

The restated M4S2, FCS2 and PNS2B records and their forward bands (FCS2's and PNS2B's `band` in their json, read by
`lab.paper.forward_report`) **replace the old ones** in `results/`; the ladder and the forward report read the same
json paths as before. No rule, parameter, universe, cost or window changes. A book's step 2 verdict is what its
restated conditions say (late and on time positive, DSR over R5 and over its family at least 0.95, PBO below 0.2); the
result says plainly for each book whether its verdict or its band moved. A move in either direction is reported, none
is a reason to change a rule.

## Trials

**0 new trials.** A restatement of a registered rule on corrected data: the same trial ids (M4S2's 30, FCS2's 16,
PNS2B's 26) are already in R5's registry and are not registered again (`--no-register`; `metrics.trial_pool` counts an
id once). Declared with 0 in `lab.ops.trial_audit`. The DSRs are over today's pool, the old ones also recomputed over
it so the two can be told apart from the pool's growth.

## Result

`results/xs_daily_leak_fix.md`: the cause and fix, T1 before and after (fixture and server rows), and per book old
against new: late Sharpe, on time Sharpe (costs of the era), DSR, PBO, the band's median and its 5 and 95 % edges (the
bootstrap the forward report uses, at 90 days), and whether the step 2 verdict or the band moved. The gate 7 replay
correlation (`lab.paper.review_perps --replay`) only if it reruns cheaply on the fixed builder; else the result says
why not.
