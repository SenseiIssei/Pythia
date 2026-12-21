# Panel holes: why the xs_daily panel lost every perp row on three days, and a health row for the next one (pre-registration)

Pre-registered 2026-12-21, before the code of the health row and before its first run. Care, not a study: no book,
rule, signal or parameter of a book changes, no performance number is made. What was looked at before writing: the
day counts of rows with a perp in `<data>/lab-cache/xs_daily_panel.parquet` from 2026-10-20 (built 2026-12-21
06:16), the days each `hist/binance_um/klines_1d/symbol=*/2026-10.parquet` and `2026-11.parquet` holds and their
modification times, the same for `hist/binance_spot/klines_1h` and `hist/binance_um/funding`, and the `backfill`
job's runs in `<data>/_ops/runs` (all exit 0). No return, fill or book value was read.

## Question

`results/perps_forward_beta.md` (10-28, 10-31) and `results/gate7_gap.md` (11-30) found days with no perp row in the
panel; the paper books then carry the day before without a red line. Per day: which input was missing, why, can the
rows be rebuilt from what is stored, and what turns red the next time.

## Trace (per day)

The panel's perp columns come from `lab.experiments.xs_daily.perp_daily`, which reads only
`hist/binance_um/klines_1d` (Binance's daily perp bars) and funding and metrics beside it; a day without a bar has no
perp row. Those bars are written by `recorder.backfill --only um_all` (job `backfill`, 03:30 UTC, the
`pythia-recorder` image). Not the Hyperliquid or Kraken collectors: the panel never reads them. For each day the
stored month files, their modification times and the spot and funding files of the same nights are named as the
evidence in `results/panel_holes.md`.

## Health row (the feeds row `panel-perps`)

A job `panel-perps` (`python -m lab.collect.panel_perps`, daily 09:00 UTC, after the M4 paper jobs rebuilt the panel,
their heavy lock wait included) reads the panel cache's `day` and `perp` columns and writes
`<write root>/panel_perps/health.json` in `lab.collect.pit`'s health format. Binance's daily perp archive of day d is
there by the backfill of d+2, so the days judged are the 7 days up to today - 2 (UTC). A judged day is red when its
perp rows are under 90 % of the previous day's (the task's threshold, not searched); when the previous day has none,
the newest earlier day with perp rows is the reference, so two holes in a row are both red. A judged day missing from
the panel is red as well (the panel was not rebuilt). Each red day is one entry under `errors`, naming the day, its
count and the reference day's count. The feeds row's max age is 3 days (the newest perp day is normally 2 days and 9
hours old at the run), its max gaps 0 (the red days in the window).

## Fix and repair

If the cause is in the lab's code it is fixed with a test that fails before and passes after. Code outside the lab
(the recorder) is not changed here: the fix is described for the owner. The rows are rebuilt only from stored raw
bars; nothing is downloaded. A day whose bars are not stored stays a hole and is named.

## Trials

**0 trials.** No configuration's performance is computed; the 90 % threshold, the 2-day lag and the 7-day window are
given by the task and the archive's publishing time, not chosen from data. Declared in `lab.ops.trial_audit`.
