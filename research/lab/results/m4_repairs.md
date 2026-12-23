# m4_repairs: three repairs of the M4 paper books (2026-12-23)

Plan: `results/m4_repairs_prereg.md` (3860647, before any changed code). **0 new trials**, nothing registered, no band
and no old report recomputed, no running book or file on the server touched while preparing it. Rolled out later that
day. One commit a repair; each of the three can be reverted alone (tried).

| repair | commit | what |
|---|---|---|
| 1 | 4ad63b0 | funding sums rounded, true ties in a fixed order |
| 2 | cdade0e | every M4 model kept with its date |
| 3 | 34d5f78 | m4_ls decides on the last complete day, its empty time is a gap |

## 1. Rounding and ties

Run on the server's files of 2026-12-23 (`python -m lab.experiments.m4_repairs`), decision day 2026-12-21, the newest
with perps.

- **Two builds with the new code are identical:** 813,047 rows, 68 columns, no cell differs. Against the panel stored at
  06:16 UTC by the old code only the three rounded columns differ.
- **Every book picks what it picked this morning.** Old code on the stored panel against new code on a new build, with
  today's models: m4_perps (66 listed), m4_hl_small (68), m4_hl_5x5 (68), m4_ls (100) and funding_carry (84): no name
  differs and no place in the list. The old side equals the stored run of m4_perps, both Hyperliquid books and
  funding_carry exactly. No M4 score is tied; funding_carry has 2 tied scores, none at its cut.
- **Leak check green** for `xs_daily.build_panel` (16 runs), m4_perps, m4_hl_small, funding_carry and perps_neutral's
  low vol leg (12 each). In the same run memes and btc_gated could not be checked, because the container had no network.
- **One point of the plan is not met word for word.** It asked for "the same trees" from two fits. The picks are the
  same on all 30 days for reg7n and rank3, the model files are not: single leaf values differ in the last digits.
  The panel is not the cause. Two fits on one and the same build differ too, once in one split of rank3. LightGBM adds up
  in 8 threads, and the order of that sum is not fixed. The comparison of one build fitted twice was added after the
  first run showed this. LightGBM has a setting for it (`deterministic`); it is a change of the models and was not made.

Other sorts of the same kind (`argsort` without a fixed order for ties) remain in older studies and were left alone.

## 2. Model archive

- `<data>/models/m4/<book>_<model>_<decision day>.json.gz`, metadata and trees in one file, written aside and renamed.
  A model is also kept if it was trained before the archive existed, and before a new training overwrites it.
- **Size:** 0.36 MB for each reg7n, 0.48 MB for m4_ls: 1.5 MB a week for the four books, about 80 MB a year.
- **Backup:** inside `models`, which the nightly backup already takes. An archive (886 MB on 2026-12-23) grows by about
  9 % after a year. The books' `lab-cache` is not in the backup, so until now no M4 model was.
- **Disk overview:** counted under `models` (0.68 GB, limit 20 GB), with a line of its own in the weekly list. One side
  effect: `models` turns red when its newest file is over 36 hours old, and a retrain day's copy counts as new.
- **Failure:** the book goes on; the reason stays in the cached metadata and the health line "M4 model archive" is red
  until a later run succeeds. That line needs `deploy_ops`, the archive itself only `deploy_lab`.
- **Proposed retention, not set:** 400 days, about 90 MB. As a dataset in `research/ops/jobs.yaml`, which the nightly
  `prune` then applies: `name: m4-models`, `path: models/m4`, `max_gb: 1`, `retention_days: 400`,
  `pattern: ["m4_*.json.gz"]`.

## 3. m4_ls

- **It finds candidates again.** A dry run on copies of its state and model, with public prices: decision day
  2026-12-21, 100 perps, all three tranches filled, 50 % long and 50 % short in 33 coins, entry cost 6.7 bps.
  31 seconds, 1.9 GB at its peak.
- m4_perps uses the same function and decides as before (tested against its old loop at 0 to 3 days behind). m4_hl_small
  and m4_hl_5x5 keep their own loop with the same constants, their files are unchanged.
- **Alarm:** with no complete day in reach it trades nothing and writes no row; "paper m4_ls" in the health report turns
  red from 06:00 UTC and is posted after two hourly runs. The job does not count as failed. The server's care script
  starts an agent task after 3 failures in a row (`RUNS = 3`), so an exit code would have started it on the third day.
- **Forward report on the real journal:** 71 rows kept, 0 days counted, "it held nothing on 68 days from 2026-10-11 to
  2026-12-23, a gap and not a return of 0 %". The run of 2026-10-10 closed the last positions.
- **Restart marker:** the first run with candidates fills every tranche like a new book and writes `restarted` into the
  state. The fresh record starts by itself after the last empty run, from the equity at that point (9,847.07).

### Other books that could idle silently (reported only)

The three other M4 books got their guard and their health lines the same day: `results/m4_empty_day.md`.

- **m4_perps, m4_hl_small, m4_hl_5x5: yes.** They step back two days, but check nothing after that. If Binance's files
  were three days behind, the target would be empty: they would close every position and end "ok". m4_perps would also
  publish an empty signal, and `hl_live`, if armed, would read an empty target from the Hyperliquid book it follows.
  It has not happened so far: m4_perps has no empty run after its start day, the two others none at all.
- **picks_ls, picks_ls_v2: not empty, but stale.** They take each perp's newest row whatever its age.
- funding_carry and perps_neutral stop with an error in this case.
- The trend books are flat for weeks as well. That fits their market filter; it was not checked book by book.
- The health report's list of books has m4_ls, but not m4_perps, m4_hl_small, m4_hl_5x5, funding_carry, perps_neutral.

## Real-money programs

`hl_live`, `hlp_live`, `cb_live`, `hl_dryrun`, `m4_hl_small` and `m4_hl_5x5` are byte for byte unchanged. None of the
three live programs calls a changed function or reads the panel; all three import with the new code in the lab image.
`hl_live` reads the followed paper book's state, so a changed pick of that book would reach it.

## What changes with the rollout

Rolled out on 2026-12-23 at 11:13 UTC (966b78e, `deploy_lab` and `deploy_ops`). The first runs with the new code are on
2026-12-24; the training dates stay as they were.

| book | first run | what changes |
|---|---|---|
| m4_ls | 24.12. 04:45 | holds positions again, with the model of 22.12.; fresh record; new model 30.12. |
| m4_perps | 24.12. 05:15 | nothing in the rule; first training on rounded sums 30.12. |
| funding_carry | 24.12. 05:45 | rounded sums and the tie order at once: another pick on 15 of 352 days in 2026 (`xs_fund_noise`, rounding alone) |
| m4_hl_small | 24.12. 06:00 | nothing in the rule; first training on rounded sums 26.12. |
| m4_hl_5x5 | 24.12. 06:15 | nothing in the rule; first training on rounded sums 29.12. |
| perps_neutral | 24.12. 06:15 | only through the signals of m4_perps and funding_carry |

At each first training about 2 of 20 names can differ from what the old build would have given, as after any rebuild.

## Not done

- No forced training. The four current models are only in the lab cache until the first run.
- Bands with rounded sums and the retention. The guard and the health lines for the three other M4 books came after the
  rollout, as a commit of their own (`results/m4_empty_day.md`).
