# A daily fingerprint of the xs_daily panel: which old rows changed. Pre-registration

Registered 2026-12-25, committed before the module is written and before its first run. Care, not a study: no signal,
book, model or panel changes, nothing a live bot, a wallet or the engine reads changes. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry, R6's windows, the readiness ladder. Code after this
file: `lab.collect.panel_fingerprint`. Report: `reports/panel_fingerprint/latest.md`.

Looked at before writing, counts only: the panel's 68 columns, 814,025 rows, 699 segments and 27,254 coin-months (no
(coin, day) twice); the first day and eligible days of the segments listed in 2026; one rebuild of the panel in a scratch
folder from the same stored bars, equal to the stored panel in every bit of every column.

## Why

`results/gate7_replay_fix.md`: m4_perps' replay to 12-05 moved from +12.0 % to +2.5 % between two builds because the
panel's history had changed; the change was not traced and no old build is kept. `results/m4_bagged.md`: 535 of 534,590
training rows less move m4_perps' late Sharpe between 0.54 and 1.21.

## What is fingerprinted

`<data>/lab-cache/xs_daily_panel.parquet`, read only, after the last daily job that rebuilds it. One row per coin segment
(`X`, `X~0`) and calendar month (UTC): rows, first day, eligible rows, training rows of reg7n's current fold, and a hash
per column group over the month's rows in day order, the day included:

| group | columns | rounded to |
|---|---|---|
| prices | P, close | 10 decimals (the exchange gives at most 8) |
| | qv | whole USD |
| | ret, rv | 9 decimals |
| perp | perp, base | text |
| | perp_qv, perp_adv28 | whole USD |
| | fund1, fund7 | 12 decimals (the builder's own rounding) |
| | basis, perp_share, oi_chg1, oi_chg7, ls_top | 9 decimals |
| features | every other ranked feature of the M4 models | 9 decimals |
| labels | R1, fwd1, fwd3 | 9 decimals |
| | fund_hold | 12 decimals |
| eligibility | eligible | as it is |

- **Day-level columns apart.** btc_ret, btc_r1, btc_r7, btc_vol28 and disp1 are one value a day for every coin. In each
  coin's hash one changed coin would mark every coin of that day, so they are one line of their own, `(market)`.
- **Last digits.** Rounding alone leaves a value that sits on a rounding edge, where a residue of 1e-15 still flips the
  last digit: about one in a million values, and the panel has 48 million. So each group is hashed twice, rounded and cut
  off at the same step (edges half a step apart), and has changed only when **both** differ. A change of one step or
  more is always found, one below a step may not be.
- The hash is blake2b over the values' bytes, not polars' own, which may change with its version. Missing and NaN are
  different values. Row order does not matter, the rows are sorted first.
- The recipe (groups, columns, rounding) is stored with each fingerprint. After a change of the recipe nothing is
  compared once and the report says so. A column of the recipe that the panel lacks is red; a panel column in no group is
  named in the report.
- **reg7n's current fold**: `cv.walk_forward` as `results/m4_bagged.md` counts it, the newest quarter's fold, embargo 8
  days, the rows with a net 7-day label on days with at least 20 eligible coins.

## What counts as a change

Compared with the newest fingerprint of an earlier UTC day, so a second run on one day judges the same step again. **Old**
is a month that ended more than 10 days before the run. In an old month a changed group, more or fewer rows, a coin-month
that is new and one that is gone are a change and **red on that day**; the next run compares with the new state and is
green again.

Three things are expected and not red, each shown in the report:
1. **Newer months**: new rows, late archives, and **labels that fill in** (R1 and fwd3 need up to 4 later days, fund_hold
   funding of 2 later days). Counted per group, with the labels in their own column.
2. **A fresh listing.** The builder takes a coin only after 70 days of bars and then with all of them, so 2 to 3 coins a week
   (123 segments listed in 2026) bring rows for old months. Not red when the segment is new, starts at most 90 days before
   the run and has no eligible row in an old month (eligible needs 112 days): no model, rank or book reads such a row.
   Named in the report.
3. **The first fingerprint**, with nothing to compare.

Any other new segment is red. A segment the builder renames when its ticker is listed again (X becomes X~0) is red too, but
if all its hashes are the same the report says "renamed, same values".

After missed runs the step is longer than a day, and a month that has just become old may still show a late archive: the
line names the day it is compared with.

## Report and storage

`reports/panel_fingerprint/latest.md` and `.json`: per changed coin-month the groups, rows and training rows before and
after, new, vanished and renamed segments, the fold's training rows before, after and in the changed coin-months. It
shows no price, return or label value. The fingerprints lie in `<data>/panel_fingerprint/<day>.parquet`, kept 60 days by
the prune job; the measured size goes into `results/panel_fingerprint.md`.

## Job and feeds rows

- `panel-fingerprint`, daily 09:10 UTC, after `panel-perps` (09:00) and the paper jobs that rebuild the panel (the last at
  06:15 with a lock wait of up to 2 h). The feeds row is red with the reason in one line, when a run is missed and when
  the panel was not rebuilt. Its newest day is 33 h old at a run and 57 h 10 min at the next: limit 58 h.
- `panel-perps`, a daily false alarm: its newest perp day is 57 h old at the run and 81 h at the next, but the limit is
  72 h, so the row is red from 00:00 to 09:00 every night. New limit **82 h**: green until the next run, red from 10:00
  when one is missed. Its 90 % rule and its judged days stay.

## Checks before it counts

On a small panel: one changed cell in an old month is found and named with coin, month and group; another row order and
last-digit noise report nothing; a new segment is reported; labels filling in are not red; the age limits at 08:59 and
after a missed run. On the real panel: two reads, a shuffled copy and the scratch rebuild give the same fingerprint; the
panel built from the bars known some days earlier shows which old months the builder alone changes.

## Limits

It says what changed, not why. It sees one state a day: a change made and undone between two runs is not seen, and a
change inside a newer month is not told apart from the expected ones.

## Trials

**0 trials.** No configuration's performance is computed and nothing is searched; the 10 days are given by the task, 90
days and the rounding steps follow from the builder. Declared in `lab.ops.trial_audit`.

## Amendment, 2026-12-25, with the code and before the first run on the server

Two numbers of the recipe changed after the noise check on the real panel (every float times 1 plus or minus 2.3e-16):
- **The second hash** rounds on a grid moved by 0.2371 of a step instead of cutting off. Prices and volumes lie on whole
  steps, which are the edges of a cut: it flipped in nearly every coin-month and did not protect (211 false changes). With the moved
  grid 229 of 136,690 group hashes flip on the first grid, 18 on the second, none on both.
- **Prices** are rounded to 8 decimals, not 10. The exchange gives no more, so every real change is still found.
