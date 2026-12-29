# Stopped records on the ladder and the weekly page, pre-registration

Pre-registered 2026-12-29, before the code that shows a stop and before its first run. From the review
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry, R6's windows, the readiness ladder (`lab.ops.ladder`)
and the weekly page's rules (`results/weekly_page_w1_prereg.md`, `results/weekly_paper_line_prereg.md`,
`results/weekly_capital_line_prereg.md`).

## Why

The pump.fun collector has been stopped since 2026-12-01 (the owner; the note at `pumpfun-rt-realistic` in
`research/ops/jobs.yaml`), the newest files in `<data>/reports/pumpfun_rt` are of that day. The ladder of 2026-12-29
still counts P_pool0's record from its first entry to now (66 days; its entries end after 38) and gives the days it
still needs as if it went on. The weekly page of 2026-12-27 lists the pump.fun and the EQ1 books with a week's change
of 0 and prints the calibration of 2026-12-01 without its date.

## When a record counts as stopped

One helper, `lab.ops.stopped`, for both pages. A record is stopped when one of these holds:

1. **Its job is off** in the job table, read as the watch writes it (`<data>/_health/jobs.json`, `enabled` false).
   The jobs named: `pumpfun-rt-realistic` (the pump.fun rules, R2's, F3's and P3's books), `paper-etf-books` (`eq1_*`),
   `pumpfun` (`pumpfun_migration`, `pumpfun_filtered`, `pumpfun_filtered_quick`), and the two event books' jobs below.
   Any other book whose job is switched off is caught by 2 within four days.
2. **Its newest row is over 3 days old**: the day of the row against today (UTC), more than 3 days apart. The row is
   the source's own, never the record's last trade: the newest close of any rule in the collector's paper ledger for
   everything pump.fun, the last date of a book's `paper/<book>/journal.csv` (without one, `last` in
   `reports/forward/latest.json`), the last date of a factory shadow's csv. A running book writes a flat row on a day
   without a trade, a running collector writes other rules' closes, so a quiet week is not a stop.
3. **The owner paused it** while its job stays on for others: `paused` in `reports/forward/latest.json` (the two meme
   rules in `lab.onchain.meme.PAUSED`, whose journals still get a flat row a day). The task names these books; by 1
   and 2 alone they would count on.

Books that write a row only after an event (`weekend_fade`, `upbit_fade`) are judged by 1 alone: a week between two rows
is their normal state, and a late job is already red. A record without any row has none to stop.

**Since when:** the owner's pause day where the forward report has one, else the day of the newest row.

The live bot's line on the weekly page takes 2 on the time in its own status file (`reports/pumpfun_rt/live_status.json`).

## What is shown then

- **Ladder, pump.fun rules:** the days of record end at the rule's last recorded trade. The days needed (bar and power)
  become "stopped since <date>"; in the JSON `to_bar` and `to_power` are null and `stopped` holds the day. A rule
  without one realistic entry (E_d0_x1) has no record and stays "n/a".
- **Ladder, the other stopped records:** the logged days count up to the stop day and the value names it; route (d)'s
  "needs N days at the current rate" and its date become "stopped since <date>", its status stays.
- **Weekly page:** stopped books leave their own lines and stand in one line, "gestoppt seit 01.12.2026: ...", each with
  its last value, without a week's change. The live bot's line says the same in place of a week of 0; a week in which
  its total still moved is printed as before. A line read from a report file over 3 days old (the same 3 days; the
  file's own stamp, else its time on disk) names the file's day behind it, unless the line or the file name already
  does. The Telegram summary's live and P2 lines name it too.

## What does not change

No step, condition, verdict, DSR, mean, band, effective entries, e-value or trial total; a test compares them before and
after. The paper line's sum, the wallet growth line, the capital line and their counts keep their rules, also where a
stopped book is inside; the write-up names those books. The capital line reads a pump.fun rule's days of record from
the ladder (W2's step 1 and its trades a month): that input becomes the true one, the rule stays. If a figure on that
line moves by it on today's data, the write-up says so. The forward line (best and worst since start) stays.
Nothing a live bot, a wallet or the engine reads changes.

## Trials

**0 trials.** No configuration's performance is computed and nothing is searched; the 3 days are given by the task. Declared
in `lab.ops.trial_audit`, family hand.

## Checks

Tests for each of the three signs, for a quiet week (a rule without a trade while the collector runs, an event book, a book
with flat rows) that is not called stopped, and for the numbers that must not move. Then both pages are built on the
server's data of the day with the code before and after, same clock: every line that differs is listed in
`results/stopped_records.md`, with every record called stopped.
