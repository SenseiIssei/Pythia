# Stopped records on the ladder and the weekly page, result

Pre-registration: `results/stopped_records_prereg.md` (2026-12-29, committed before this code and run). Code:
`lab.ops.stopped` (the one rule), read by `lab.ops.ladder` and `lab.ops.weekly`. 0 trials, R5's registry unchanged.

## Run

Both pages built twice on the server's data of 2026-12-29, 10:30 UTC, same clock, written to a scratch folder: with the
code of the pre-registration's commit and with this one. No step, condition, DSR, mean, band, effective entries, e-value,
count or trial total differs, compared field by field over the ladder's JSON.

## The records called stopped today: 30 on the ladder

| since | records | sign |
|---|---|---|
| 2026-12-01 | pump.fun rules P_pool0, P_pool0_wait, P_pool0_wait_norug_half, P_cmig_model, E_d0_x1 | job `pumpfun-rt-realistic` off; the collector's newest row is of 12-01 |
| 2026-12-01 | P_pool5_top30t_sw10o1n, _sw10o2n, _sw10o3n, P_pool0_10eur, P_pool0_wait_10eur, P_cmig_model_10eur | the same |
| 2026-12-01 | the ten `eq1_*` books | the owner's pause; job `paper-etf-books` off, newest row 11-30 |
| 2026-12-01 | pumpfun_migration, pumpfun_filtered, pumpfun_filtered_quick | the owner's pause; job `pumpfun` off |
| 2026-12-01 | onchain_meme_momentum_trail, onchain_meme_trend_top | the owner's pause; their job runs on for two other rules and still writes them a flat row a day |
| 2026-11-13 | factory shadow 44444c97ba5e (retired) | newest row over 3 days old |
| 2026-11-30 | factory shadows 1aa46b2042a8, e0805d34fe2a (retired) | the same |
| 2026-12-03 | factory shadow f816878de7f6 (retired) | the same |

The weekly page also calls the live bot stopped since 2026-12-01, the last write of its status file (it was paused on
2026-10-29 already). Not stopped: `weekend_fade` (newest row 12-22, it writes one a weekend) and `upbit_fade` (no event
yet), judged by their jobs, which are on.

## The ladder, before and after

| rule | days of record | days needed: bar / power |
|---|---|---|
| P_pool0 | 66.4 -> 38.5 | never at its mean / 116 -> stopped since 2026-12-01 |
| P_pool0_wait | 66.4 -> 38.5 | never / never at its mean -> stopped since 2026-12-01 |
| P_pool0_wait_norug_half | 66.1 -> 38.2 | never at its mean / 25,709 -> stopped since 2026-12-01 |
| P_cmig_model | 66.4 -> 38.5 | never / never at its mean -> stopped since 2026-12-01 |

E_d0_x1 has no realistic entry and stays "n/a". The same fault was in route (d)'s column of three retired shadows, "not
yet (needs 8,297 / 7,707 / 9,169 days at the current rate)" with a date in 2048 to 2052: now "not yet (stopped since
<date>)", the status unchanged. The sentence above the pump.fun table says what a stopped record shows. The other 75 of
78 rows of the main table and E_d0_x1's of the second are the same to the letter in `latest.md`.

Only in `latest.json`: each of the 30 rows carries `stopped`, and the logged days of the stopped books name the day. For
the two meme rules they end there, 68 -> 40 of 30 days; that condition passed before and passes now.

## The weekly page, before and after

70 lines before, 55 after. The 16 lines of the stopped wallets (6 in SOL with "Woche +0,0000 SOL", 10 of EQ1 with "Woche
+0,00 EUR") became one:

```
gestoppt seit 01.12.2026: P_pool5_top30t_sw10o3n 0,7334 SOL, ..., eq1_hold_sp500_once 49,57 EUR, ..., pumpfun_migration -99,5 % (`reports/pumpfun_rt/realistic.json` vom 01.12.2026, `reports/etf_books/latest.json` vom 30.11.2026, `reports/forward/latest.json`)
```

Nine more lines differ, none in a figure:

- Live line: "Woche +0,0000 SOL = +0,00 € (Gesamt-P&L gegen 2026-12-27)" -> "gestoppt seit 01.12.2026".
- Calibration and P2: `realistic.json` now "vom 01.12.2026".
- The paper line, "nicht addiert", the wallet growth line and two capital lists: the days of the old files behind their
  source, which now also names `etf_books/latest` (read before, not named).
- Capital rule line: P2's gap "+8,8 Punkte (Stand 01.12.2026)".

The page is the same when it reads the new ladder file: all four rules' lower ends stay below 0 after P2's gap, so the shorter
record moves no capital figure. The Telegram summary says "Live: gestoppt seit 01.12.2026" and dates P2's points.

## Stopped books inside a sum, left alone

- "Papier nach der Kapital-Regel" (-11.39 EUR from 7 books): none.
- "Wallet-Wachstum, zählt nicht" (+0.46 EUR over 23 books): 16 stopped wallets, each with 0; the change is the 7 others'.
- Counts only: "nicht addiert", the capital lists and "Forward: 56 Bücher" still hold them; that line's worst book,
  pumpfun_migration, is a stopped one.

## Limits

- A book's job is looked up only for the books named in the rule; any other book is caught by its rows, up to four days
  late. Two event books are never caught by their rows, only by their job.
- A book on an exchange calendar could look stopped over a holiday of more than 3 days. Only EQ1's books had such a
  journal, and they are off.
- If the owner starts the collector again, days of record count through the gap again (first entry to now). Then the
  gap needs a rule of its own.

## Tests

`tests/test_stopped.py` (each sign; a quiet week that is none), four new in `tests/test_ladder.py` (numbers before and
after a stop, the job off, a paused book, the server's data), three in `tests/test_weekly.py`. Two ladder fixtures ended
weeks before the test's clock and are now running books: the journals end on the clock's day, the pump.fun ledger has
another rule's fresh row. No expected value changed, and the byte-identity fixture of route (d) still passes.
