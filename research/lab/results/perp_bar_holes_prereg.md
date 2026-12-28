# The days missing in the perp daily bars, asked again from the public API (pre-registration)

Pre-registered 2026-12-28, before the code and before the first run. Data only, care and not a study: no book, rule,
signal or parameter changes, no performance number is made, no book, panel or replay reads the filled bars. Context:
`results/panel_holes.md` (the cause), `results/perps_bars_rest_prereg.md` (the collector and the parity rule),
`results/upbit_fade_unread.md` (its look refuses to run until 2026-10-28 and 10-31 exist). What was looked at before
writing: per day since 2026-09-01 how many perps have a bar in `hist/binance_um/klines_1d` and how many of those have
no trade, which single symbol days are missing, and four requests to the API for the format (2026-10-28 of BTCUSDT, of
MKRUSDT, of MATICUSDT and of a symbol that does not exist). No return, fill or book value was used.

Seen there: 2026-10-28 has no bar of any perp (886 the day before), 2026-10-31 has 23 (892 the day before), 2026-11-30
is back with 906. Single days: MDTUSDT 10-13 to 10-20 and GRTUSDT 10-05. The API gives a perp in settlement flat bars
without a trade (as the archive does), a ticker gone since 2024 an empty list, an unknown one HTTP 400 with code -1121.

## Source

`GET /fapi/v1/klines?symbol=S&interval=1d&startTime=..&endTime=..&limit=n` of the public futures API without a key,
through the client of `lab.collect.um_daily_rest`: one request every 0.25 s at weight 1 (n is under 100), a 429 waits
Retry-After (at least 30 s), the third one or a wait over 10 minutes stops the run, a 418 or 403 stops it at once, and
so do 40 minutes. What was read until then is stored, the next run asks for the rest. One request per perp and stretch
of missing days in a row; of the answer only bars that open exactly on a missing day are taken.

## What counts as a hole

Judged are the 90 days up to today - 2 (UTC), the day the archive is due in the backfill of that morning. Only `hist/`
counts, not the filled bars.

- **Hole day:** under 90 % of the perps of the previous day have a bar. The previous day is the newest earlier day
  that is no hole itself, so two holes in a row are both found. Looked for are that day's perps without a bar, and the
  perps whose first bar comes after the hole, up to the next day that is no hole (they may have been listed in it).
- **Single day:** any other day without a bar between a perp's first and its last bar in `hist/`.
- Not a hole: the days after a perp's last bar and before its first one, the hole days aside.

Each symbol day looked for is then one of:

- **filled:** the API's bar is stored.
- **unanswered:** the API answered without a bar of that day (or with code -1121). Counted and named, no bar is
  guessed, not asked again. A perp whose first bar comes after the hole is counted apart as **not listed yet**.
- **open:** not asked yet, or the request failed. Asked again by the next run.

A hole day on which, after the filling, under 90 % of the perps that traded on the previous day have a bar stays open as
a whole, its unanswered perps are asked again: an API that answers nothing does not close a hole. (Those that traded,
because 135 of the 886 perps of 10-27 no longer did.)

## Storage

`free/um_daily_rest/holes_1d.parquet`, a table of its own with the columns of `klines_1d.parquet` there: known_us is the
time the answer was in, backfilled is always true. `holes_unanswered.parquet` names what got no bar. Never into `hist/`,
and a stored row is never replaced (`lab.collect.pit`). When the archive brings a day later, its bar wins in the loader
and the filled one stays where it is.

`perp_bars_filled()` returns the bars of `hist/` plus the filled ones, with `source` (`hist` or `filled`) and the filled
ones' known_us. Nothing is switched to it here.

## Parity check

For the days 2026-10-27, 2026-10-30 and 2026-11-30 (the days before the two holes, and the month end that came back),
50 perps each are asked the same way, one request per symbol day, and stored in `holes_parity.parquet`. The 50: of the
perps quoted in USDT with a trade in `hist/` on all three days (749), the first 50 by the SHA-256 of the symbol. The
rule is that of `results/perps_bars_rest_prereg.md`: open, high, low, close, quote volume and taker buy volume each
within 1e-9 of the larger value, a missing bar is a difference, **equal** at 99.9 % of the symbol days. Of 150 that
means all of them. Under 150 compared: **not yet**. Every difference is listed. Asked once, not every day.

If it says not equal, the filled bars stay stored and marked, the report says so, and no switch may be proposed on them.

## Job and feeds row (`um-perp-holes`)

`python -m lab.collect.um_daily_rest holes`, daily right after the backfill succeeded (03:30 UTC, about 03:45). A
morning without a hole sends no request. The feeds row is red when a symbol day whose UTC day ended more than 3 days ago
is still open, and when the run itself fails or is missing. `reports/um_daily_rest/latest.md` gains a section with the
holes found, filled, unanswered and open.

The download happens in the job on the server, not while this is written.

## Trials

**0 trials.** No configuration's performance is computed and nothing is searched. The 90 days, 90 %, 3 days and 50 perps
are the task's, the parity rule is the registered one. Declared in `lab.ops.trial_audit`.
