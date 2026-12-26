# T1 for the event books, and the Upbit book on the ladder and in the reports: pre-registration

Registered **2026-12-26** and committed alone, before the code and before any of these checks ran in this lane. On T1
(`results/leak_harness_prereg.md`, whose rules hold unchanged) and its book list (`results/leak_coverage_prereg.md`).
Context: `results/review_2026-10-27.md` (sections 2 and 3), R5 (one trial registry, `metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6 (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox from
2026-07-01), the readiness ladder (`lab.ops.ladder`). Code, written after this file: `lab.leak.checks`,
`lab.leak.__main__`, `lab.ops.ladder`, `lab.paper.forward_report`, `lab.ops.weekly`. Write-up:
`results/event_books_leak.md`. Paper only: nothing a live bot, a wallet or the engine reads changes.

**0 trials.** No rule, parameter or cost is chosen and no performance number is computed. Declared in `lab.ops.trial_audit`.

## Said openly

An earlier lane built the same thing and was stopped because it changed a locked file; none of it is on main. Its
report is known: all five checks green, each red with a built in look ahead, 24 s together. The code here is written
again, not taken over. So a green result here is no surprise and is no proof of an edge: it only says that a decision
does not read what came after it.

**Looked at before writing**: the books' code and pre-registrations; of the stored inputs the columns, row counts and
first and last times; the paper books' own state files (F2 has three closed fills since 2026-12-07, R3F two weekends
with positions, the Upbit book none).

## 1. The checks

Each runs the book's own decision function through `lab.leak.check` on the full rows and, per cut t, on four copies: the
rows known after t shuffled, shifted, missing, and dropped. Every decision stamped at or before t must stay the same.
A decision is stamped when the book can make it first. The cuts sit **at the decisions**, not only at quantiles of the
time: these books decide on few moments, and a look ahead of one bar shows only at a cut right after a decision.

| check | the decision | inputs, and when a row is known | cuts |
|---|---|---|---|
| `stinkbid_f2` | `stinkbid_f2.find_start` (the start day) and `stinkbid_f2.replay` (every fill's entry, and its exit unless the data ended first), stamped at the end of the minute, never before the start day has ended | `free/hl_candles/m1`, X17's 17 coins, the newest 90 days; a minute at its end | the harness's 4 quantiles and the 6 newest times the book decided |
| `stinkbid_cb` | `stinkbid_cb.replay`, entries and exits with the net of every fee schedule | `free/cb_candles/m1`, BTC, ETH, SOL, the newest 90 days; a minute at its end | the same |
| `weekend_fade` | `weekend_fade.signal` per market, `weekend_fade.enter` (which markets, which side) at Monday 00:00 UTC, and `weekend_fade.stop_out` over the Monday | `free/hip3/ctx`, the 8 markets, hourly: a day's close is the last mark recorded on that day, its volume the 24 hour volume recorded with it; a row when it was collected | Monday 00:00 UTC of the 4 newest stored weekends that count, and the time of every stop among them |
| `upbit_fade` | `upbit_fade.eligible` for a made up listing and `upbit_fade.controls` for the first coin that passes, at the entry of 00:30 UTC on d + 1 | `free/hl_perps_1d/candles` (a day at its end) and the lake's Binance daily bars `hist/binance_um/klines_1d` with `free/um_daily_rest` (the same), the newest 150 days, of the 40 perps traded most on Hyperliquid over the newest 30 days and the 5 listed last | the entry of d for d = the last day but one, and 10, 20 and 30 days before it |
| `hlp` | `hlp.step` run after run, every day at 00:40 UTC: in, exiting or out, why, the index, the fall from the peak and the worst 24 hours | `free/hlp/snap`, the newest 90 days; a snap when it was collected. A snap of an hour the run already covers but collected after it is left out, as the file did not hold it; a snap of a later hour is handed over, so the book's own cut is what is tested | the harness's 4 quantiles, over the runs |

**The made up listing.** The Upbit book has seen no new market yet. So each of the 45 coins is taken as if Upbit had
listed it on d. A listing brings no history of its own here: Upbit's price is set equal to Hyperliquid's mark (no ticker
clash), no other coin counts as newly listed, and a perp counts as live when it has a candle on d.

**What stays outside**, with the reason: every fill price and spread (the live order book of the moment, no history); the
exit days of the Upbit book and R3F (the calendar); the Upbit book's liquidation hour (it reads hourly candles that are
not stored); Upbit's list of markets (read at run time); the books' accounting after an exit.

**Red, never silently green.** A missing input, an input without a decision, or no cut gives a red line with the reason,
as T1's other books do. On stored data a rule that rarely fires (R3F's 10 % stop, HLP's exits) may have no case; the
result says how many decisions each check compared.

**The built in leaks.** For each book a test changes the decision function so that it reads ahead, and the check must turn
red: F2 books only fills that later reach their target; C1's bid stands under the close of the hour it is in; R3F reads
Monday's close as Sunday's; the Upbit book asks for the day after the listing day; HLP's run reads a day of snaps that
came after it. The same scenes without the change must be green, and each check without its input must be red.

## 2. The Upbit book on the ladder and in the reports

- `lab.ops.ladder`: a candidate with `results/upbit_fade_prereg.md`, its study `results/upbit_listing_fade.md` named as
  tested history, against 0 (a short against a BTC long of the same size). The rows of all other candidates and
  `evidence.json` must be the same before and after on the same inputs; a test compares them, and so does one run on the
  server's data.
- `lab.paper.forward_report`: a row for a book of events. Before its first closed event it says "no event yet" (or how
  many are open) with the events seen, entered, skipped and missed and that it is judged once, at the 40th entered
  event. No return, no drawdown and no band is shown until an event has closed, never 0 %.
- `lab.ops.weekly`: one German line with the same, written where it is shown.
- `lab.paper.power`: no row. What a row would need decided first is listed in the result.

## 3. Accepted when

1. the five checks are green on the server's data and each is red with its built in leak;
2. every other ladder row and `evidence.json` are identical before and after;
3. the five checks together add less than 2 minutes to the weekly job, measured;
4. no locked file (`lab/ops/i18n.py`, `lab/ops/jobs.py`, `catalog/`) is in `git diff --name-only`.

A check that is red on the server's data without a built in leak is a finding: it is reported with its first moved
decision and the book is not changed in this lane.
