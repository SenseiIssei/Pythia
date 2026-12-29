# The thin days of picks_ls_v2: Binance's archive had half of the day

As pre-registered in `results/picks_thin_panel_prereg.md` (committed first; the 80 % borne out in its addendum, before the
guard's code). Code: `lab.experiments.picks_thin_panel`, numbers in `results/picks_thin_panel.json`; the guard in
`lab.paper.picks_ls`; tests `tests/test_picks_thin_panel.py`. Run 2026-12-29 on the server's stored files, read only,
nothing downloaded. **0 trials**, no return computed.

## Verdict

**Suspect A, confirmed: at 03:30 UTC Binance's archive did not yet have yesterday's hourly file of 40 to 50 % of the
coins. The backfill counts a missing file, ends "ok" and asks again the next night, when the file is there.** The book, two
hours later, ranked what it found. From now on a last day under 80 % of the week's median chooses nothing:
the book keeps its positions and tries again the next morning. The line would have held on 2026-11-25, 12-09 and 12-16
and on no other of the twelve rebalances.

## The evidence

| rebalance | ranked | today's panel | rebuilt from the files of that moment | the missing coins' files |
|---|---|---|---|---|
| 2026-12-09 | 95 | 173 | **95, the same names** | 78 of 78 written 2026-12-10 03:3x, 24 rows each |
| 2026-12-16 | 102 | 183 | **102, the same names** | 81 of 81 written 2026-12-17 03:3x, 24 rows each |
| 2026-12-02, 12-23 (ordinary) | 171, 181 | 172, 181 | 171, 181, the same names | none late (HYPE, the one between 171 and 172, had its 70th day on 12-02; the panel leaves out younger coins) |
| 2026-11-25 | 89 | 162 | not possible, November's day files are glued | by names and size, below |

**It is an order of publishing, not failed downloads.** On the six nights of December with late files (41 to 271 of about
520) the coins late on the milder night are late on every worse one: over all 15 pairs no coin steps out of line, where chance
would put 11 to 124 into each pair. A random timeout or checksum error does not do that. The engine's own ranking,
made from live candles at 00:48 to 01:05 the same mornings, had 161, 173 and 182 coins: the candles existed, the archive's
files did not.

**2026-11-25** has no file times any more. Its 73 missing coins are all among the late ones of 12-03 and 12-26, and its 89
ranked coins all among those in time on 12-02, 12-08, 12-14 and 12-15: the same order again, no coin out of line, cut
between 12-08 (230 late) and 12-03 (257). The disk job's record agrees: `hist/` grew by 7.26 MB on 11-24, 8.38 on 11-25 and 9.64 on 11-26 against 8.4 on
an ordinary night (a file is 5.4 KB), which is what about 200 late files on 11-24 and 235 on 11-25 give. So: confirmed by
names, the size a weak second trace, the file times not provable.

| | suspect | verdict |
|---|---|---|
| A | the archive's file was not there at 03:30 | **confirmed** for 12-09 and 12-16 by file times, for 11-25 by names |
| B | a partly written file | ruled out for December: written aside and renamed, 24 rows, no file time near the book's run; 11-25 not provable |
| C | the 20 hour, age or volume filter | ruled out for December: the rebuild without the late files gives the recorded names exactly; 11-25: the same filters, no sign of it |
| D | a stale list of symbols | ruled out for December: every missing coin had files from the nights before; 11-25 not provable by file, the ranked and missing coins follow the same order |
| E | failed downloads | ruled out as the cause by the order above; the backfill's output is not kept, so a single failure among the late files is not provable |
| F | the code of that morning | ruled out for December: today's code on that morning's files gives the recorded names |

Not known: when the late files were published. The backfill asks once a night, so the record only says "after 03:31,
before the next 03:31".

## The mornings since October

Coins on the last day against the median of the seven days before (`found`: as a book at 05:30 had it; all days in the json).

| morning | coins found / complete | against the median | rebalance |
|---|---|---|---|
| 2026-10-07 to 11-18, seven rebalances | 175 to 249 / 177 to 249 | 0.94 to 1.02 | yes |
| 2026-11-25 | 89 / 162 | **0.53** | yes |
| 2026-12-02 | 171 / 172 | 1.02 | yes |
| 2026-12-03 | 133 / 173 | 0.79 | no |
| 2026-12-04 | 81 / 174 | 0.48 | no |
| 2026-12-09 | 95 / 173 | **0.55** | yes |
| 2026-12-15 | 179 / 182 | 1.01 | no |
| 2026-12-16 | 102 / 183 | **0.57** | yes |
| 2026-12-23 | 181 / 181 | 0.98 | yes |
| 2026-12-27 | 85 / 174 | 0.47 | no |
| every other morning of December | complete to 1 coin | 0.95 to 1.03 | |

2026-10-07 and 10-14 have no recorded ranks; their number is today's panel. In November only the size record and the perps
books (below) speak for the days without a rebalance: 11-16, 11-19, 11-24 and 11-25 look thin, and no morning from 10-16 to
11-15 that this record can judge (the month's turn and the nights of 11-06, 11-08 and 11-09, when the backfill was skipped
for the busy lock, it cannot). **So it seems to have begun in the middle of November and hit nine mornings in six weeks,
three of them rebalances. It can happen again any night.**

## Who else reads the last day

| reader | reads | met the thin days |
|---|---|---|
| picks_ls (v1) | the same panel, 05:30 | yes, all three: the same 89, 95 and 102 coins, name for name |
| the shadow ranking (M2 + low vol) | that panel | yes, all three; those three days are scored on half the coins |
| the engine's export (`lab.export.picks`) | the same build, all labelled days | no: exported on 2026-10-07 and 11-10 only, and its fit ends 7 days before the last day |
| the engine's weekly ranking | its own live candles | no: 161, 173, 182 coins |
| m2_v3's shadow | Mondays 08:30 | no thin Monday in December; Monday 11-16 looks thin, not provable |
| perps_neutral, low vol leg | the sweep panel at 06:15, two days back, once a week | no: it chose on the rows of 11-25, 12-02, 12-09, 12-16 and 12-23, each two mornings later, the late files in by then |
| **m4_ls, m4_perps, m4_hl_small, m4_hl_5x5, funding_carry** (so perps_neutral's two other legs) | the `xs_daily` panel, two days back | **indirectly, yes**: a coin counts on day d only with its entry price, the first hour of d+1, and that is in the late file. Seen in the code and in the journals' `listed_universe`, their lists were not rebuilt: funding_carry has 74 to 81 on ordinary mornings and **51** (11-19), **64** (11-24, 11-25), **59** (12-04), **67** (12-09), **68** (12-16), **64** (12-27) on the thin ones. The M4 books fell on 11-19 (51 for 70 to 76) and 12-04; on the others less liquid coins moved up into their 100. m4_ls keeps no count |
| **breakout_top10** (its signal, and the live twin's copy of it) | the sweep panel at 04:15, the last day | **yes, on 2026-12-27**: HYPE's file was late, a coin without a bar counts as gone, and the book sold HYPE; on the complete panel it keeps it. The next day's signal had HYPE again, the paper book did not buy it back. On the other thin mornings its orders are the same |
| tsmom_top20, the tranche books, small50_tsmom1 | the same panel | the same days, but they held nothing |

The safe autopilot's stored orders name no HYPE order on that day; its account was not looked at further.

## The guard

- `picks_ls.thin_day`: coins on the last day under 80 % of the median of the seven days before. The three thin rebalances
  lie at 0.53 to 0.57, the nearest other at 0.94. Run on the panels of all recorded rebalances it holds on exactly the three.
- On such a morning the book marks and books funding as always, keeps its positions, writes its row (same columns,
  `rebalanced` False), prints the reason and is due again the next day. It looks before the fit, so the shadow writes no
  ranking of half a day.
- **An ordinary run is unchanged**: journal, state and printed row equal the old code's byte for byte (test, made-up panel).
- **Gate 7's row of picks_ls_v2** is the same with the code before and after (`review_perps.review()` on the stored
  journals); neither it nor the replay imports the book.

What it does not do:

- **After a held morning the book's week starts a day later, the replay's does not** (`gate7_picks.decision_days`: every
  7th day from the first). From then on the two choose on neighbouring days and their correlation falls for that reason
  alone. Nothing is changed there (not this task); it must be known when the row is judged.
- With the guard in force since October the calendar would have moved: 11-25 to 11-26, then due on 12-03 (0.79, held),
  12-04 (held) and 12-05. A held book is up to some days older, never half chosen.
- A day with a fifth of its coins missing passes. A night without any backfill gives a complete, older day; the guard says
  nothing to that, as before.

## Proposals, not done here

1. **Recorder, the cause** (`research/recorder/recorder/backfill.py`): run `--only klines_1h_all` a second time shortly
   before the paper books; a file that is there is skipped, so it asks for the late ones only. Whether they are out by then
   is not known; the run would show it.
2. **Recorder, say it**: count the coins that had a file for the day before yesterday and got none for yesterday, print the
   number, and let the job end red above a tenth. Today a half empty night is "ok".
3. If the second run still finds them missing: take yesterday's hours from the public candles endpoint into the same day
   file, as the backfill does for funding. The engine had them at 00:48.
4. **breakout_top10 and the perps books** need a check of their own. The first matters most: a coin whose file is late is
   sold as if it were delisted, and its signal is the one with a live twin. A coin should count as gone only after more
   than one missing day.
