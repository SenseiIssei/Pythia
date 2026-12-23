# Gate 7's weekly replay repaired

Pre-registered in `results/gate7_replay_fix_prereg.md` (a3d53e3, committed first). Code: `lab.paper.review_perps`; tests
`tests/test_review_perps.py`. Run 2026-12-23 on the journals through 2026-12-23 and the xs_daily panel of 06:16 UTC,
into a scratch folder. **0 trials**. Gate 7's rule and bars, every book, cost model, band, live program and job schedule
are unchanged, `research/ops/jobs.yaml` too.

## Verdicts

The replay runs through (exit 0) and covers the return days to **2026-12-21**; until now it ended on 2026-12-05.
**One verdict got worse: m4_hl_small goes from pass to fail.** No verdict got better.

| book | correlation old (rows) | new, the old rows alone | **new, all rows** | costs booked / C2 | verdict old | **verdict new** |
|---|---|---|---|---|---|---|
| m4_perps | 0.365 (41) | 0.374 (41) | **0.336** (57) | 0.76x / 1.82x | fail | **fail**: correlation 0.34 |
| perps_neutral | 0.586 (42) | 0.607 (42) | **0.580** (58) | 0.67x / 1.16x | fail | **fail**: correlation 0.58 |
| funding_carry | 0.410 (41) | 0.410 (41) | **0.564** (57) | 0.70x / 1.16x | fail | **fail**: correlation 0.56 |
| m4_hl_small | 0.748 (34) | 0.757 (34) | **0.671** (50) | 1.36x / 0.69x | pass | **fail**: correlation 0.67 |

Old is `results/gate7_perps.json` of 2026-12-07 on today's journals. The cost ratios come from the journals alone, so
they are the same for old and new. At C2's costs the verdicts are the same; m4_perps also fails there on costs (1.82x).

| book | paper, same rows | replay, same rows | return days covered |
|---|---|---|---|
| m4_perps | +29.2 % | +12.1 % | 2026-10-21 to 12-21, 62 of 62 |
| perps_neutral | +15.0 % | +15.1 % | 2026-10-21 to 12-21, 62 of 62 |
| funding_carry | +20.7 % | +23.6 % | 2026-10-21 to 12-21, 62 of 62 |
| m4_hl_small | +11.7 % | +2.8 % | 2026-10-30 to 12-21, 53 of 53 |

- **m4_hl_small: the new days did it, not the changed replay.** On the old rows it still tracks (0.757). The 16 rows
  since then pull it under 0.7; the widest of them are 12-07 (paper +0.8 %, replay +5.5 %), 12-18 (+0.6 %, -2.8 %)
  and 12-21 (+0.1 %, -3.2 %). Why was not looked into: no visible reason fits, which leaves marks, timing or
  targets. 12089 saw 0.697 on a panel two days shorter; both are under 0.7.
- **The M4 replays also moved on the old days**, by up to 4.4 points a day for m4_perps and 1.4 for m4_hl_small
  (m4_perps to 12-05: +2.5 %, stored +12.0 %). Carry and low vol are equal to the stored ones to the digit. Refitting is
  not the cause: two fits on today's panel give the same replay exactly. What changed is the panel's history between
  the two builds; which change did it was not traced. A verdict near 0.7 can therefore turn from one week to the next.
- **The tie order does not matter here.** With the order before 4ad63b0 funding_carry's replay is the same on all 62
  days, and so is its 0.564.

## Days left out

| day | reason |
|---|---|
| decision day 2026-12-21 | no living coin has its next return yet; its funding is not complete |
| decision day 2026-12-22 | the same, and Binance's perps archive had not arrived |
| 2026-12-23 to 12-26 | no real rows: PNUTUSDT, dead since 2026-12-15, carried at its last close |

So of the journals only the row of 2026-12-23 waits for the next run. The decision days 2026-10-28, 10-31 and 11-30
have no perp rows in the panel; they are inside the replay as before, as holes and not repaired.

## What was broken and what changed

1. **The crash (confirmed).** The low vol leg read `<data>/agent-strategies`, whose sweep panel ends on 2026-10-11. It
   now reads a temporary copy of the paper jobs' panel in `<data>/lab-cache/cache`. 12089 wanted `PYTHIA_AGENT_OUT` in
   the job for this. With that the replay could rewrite a perp file there that other books read, so the job's entry
   stays as it is. A panel that ends too early is now an error that names both days.
2. **Carried rows (confirmed).** The replay ends at the last decision day the panel really has (`last_days`). The old
   code would today have added an invented day for 2026-12-22, on which only the dead coin had a return, of 0.
3. **The leftover cache (new).** The failed run left scores named 2026-12-26. The next Sunday run ends on just that day
   and would have read them, with no scores after 2026-12-18 (the pre-registration says 12-19, one day off). The name
   now carries the panel's hash; the old file is never read again and can stay.
4. **funding_carry's check (new since this morning).** The fixed tie order of `m4_repairs` made the check against FCS2's
   stored band fail (3.9e-3), so the book would have lost its replay without a word. The check now puts the band's own
   tie order back and gives the band again on 910 of 910 days (5.0e-11). Tolerance and rule are unchanged.
5. **One failing book (confirmed).** Each book runs on its own. A failure or a failed check is named in the json, the
   tables, the review's sentence and the log, the others are written, and the run ends with exit 1.

## Checks

- 12 new tests, all red on the code before and green now (dead coin, cache name, late perps archive, one failing book
  for three books, a failed check, the shared input, no complete day, the panel's copy, the tie order, the declaration).
- A fresh run takes about 2 to 3 minutes and 2.6 GB at its peak; the job allows 1 hour and 6 GB.
- `lab.paper.gate7_gap`, which wraps these functions, runs on the new code and all its own checks are 0.0.

## What the owner sees and when

The deploy never replaces a file in the server's `results/`, so `reports/paper_review/latest.md` keeps the old rows
until the job has run: Sunday 2026-12-27 22:30 UTC, or earlier by hand (`jobs.py run gate7-replay`). The review of
the next morning then shows m4_hl_small as failed. `results/gate7_perps.md` and `.json` in the repository stay those of
2026-12-07 for the same reason.
