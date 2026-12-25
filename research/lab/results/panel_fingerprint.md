# A daily fingerprint of the xs_daily panel: built, first numbers

Pre-registered in `results/panel_fingerprint_prereg.md` (committed first, one amendment to the recipe there). Code:
`lab.collect.panel_fingerprint`; tests `tests/test_panel_fingerprint.py`. **0 trials**, no return, price or label value is
shown. The panel, the books and the models are not changed.

## What runs

Job `panel-fingerprint`, 09:10 UTC. `reports/panel_fingerprint/latest.md` names every coin-month of an old month (ended more
than 10 days ago) that changed since the day before: column groups, rows and training rows before and after, new, vanished
and renamed segments. The feeds row is red that day with the reason in one line. The first run on the server only stores;
**the second one is the first that can find something.**

## Measured on the panel of 2026-12-25 06:15 UTC (814,025 rows, 699 segments)

| check | result |
|---|---|
| size | 27,254 coin-months and 84 lines of the day-level columns, **1.89 MB a day, 0.11 GB for 60 days** |
| run | 6 s, 2.1 GB at its peak (the job allows 3) |
| training rows of reg7n's current fold (2026Q4) | 549,476 |
| the panel shuffled; the panel built again from the same bars | the same fingerprint |
| every float off by 2.3e-16 (relative) | 0 coin-months reported; one hash alone would have changed in 229 of 136,690 groups |
| every float off by 3e-15 | 1 reported |
| one cell of ETHUSDT and one row of SOLUSDT changed in 2024-03 (a copy) | both named, nothing else |

What the builder does to old months by itself, from panels built with the bars known by the end of a day:

| step | old coin-months changed | fresh listings (named, not red) |
|---|---|---|
| 2026-12-23 to 12-24 | 0 | 0 |
| 12-09 to 12-10, the first day on which November is old | 0 | 0 |
| 12-15 to 12-24 | 0 | 5 |
| 12-10 to 12-24 | 0 | 9 |

So a red row means that stored bars, the universe or the builder's code changed, not the passing of time. These panels are
cut from today's stored bars: an archive that arrived late or was replaced in these weeks does not show in them.

## The false alarm of `panel-perps`

Its newest perp day is 57 h old at the 09:00 run and 81 h at the next one, the limit was 72 h: red from midnight to 09:00
every night. Now 82 h: green until the next run, red from 10:00 when one is missed. The 90 % rule is unchanged.

## Limits

- It says what changed, not why; the change of the panel behind `results/gate7_replay_fix.md` stays untraced, no
  fingerprint of that time exists.
- A change inside a month that is not old yet is only counted, together with the expected ones.
- A deploy that changes a feature's formula, or a coin listed again under its old ticker (X becomes X~0), is red once. That
  is meant: the past the models train on is another one.
