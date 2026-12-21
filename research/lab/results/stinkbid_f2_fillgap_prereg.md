# F2's fill gap: replay and explain, pre-registration

Registered 2026-12-21, before any replay, count or drop of this study was computed. F2 (`stinkbid_f2_prereg.md`,
`lab.paper.stinkbid_f2`) runs S1's rule unchanged on Hyperliquid's minutes of X17's 17 coins from its registered start
2026-12-07 00:00 UTC. Its book shows 1 closed fill in its first 12 days and 2 by 2026-12-21 (`fills.csv`: NEAR 4 % on
2026-12-10, DOGE 4 % on 2026-12-20), while X17 averaged about 2.9 fills a day over 2022-12 to 2026-11 (4,261 judged
fills) and F2's band (`stinkbid_f2_band.json`) puts 30 days at 20 / 77 / 191 fills (5th / 50th / 95th percentile).
Paper and history only: nothing a live bot, a wallet or the engine reads changes; no download.

**What was seen before writing.** F2's fills.csv, journal.csv, start.json and latest.json; the forward report's lines
on F1, F2 and C1; the stored minutes' coins and first and last minute only (`free/hl_candles/m1.parquet`: the 17 coins
from 2026-12-06 08:50 UTC, so 2026-12-07 is the first full day, as start.json says); that the lake holds Binance spot
minutes of the 17 coins for every day 2026-12-01 to 2026-12-20 (`klines_1m/symbol=XUSDT/2026-12-DD.parquet`, names
only); F1's fills.csv: its 15 Hyperliquid fills fall on 2026-12-03, 12-04 and 12-05, all before F2's start, and none
after. So "F1 got 15 fills over the same days" does not hold: over F2's days F1 has 0. No price, low or drop of the 17
coins on either venue was read.

## The three explanations

- **(a) A quiet market**: few hours on these coins fell 4 % or more below the last hour's close on any venue; the
  window is a low but ordinary draw from X17's history.
- **(b) Hyperliquid's minutes differ**: the same rule on Binance's minutes of the same coins and hours fills clearly
  more, because Hyperliquid's lows are shallower (or its closes higher) than Binance's.
- **(c) A fault in the book**: levels, the last hour's close, kPEPE's scale, the handling of gaps or the start rule
  make the book's fill list differ from what S1's rule gives on the same minutes.

## The window

From F2's start 2026-12-07 00:00 UTC to 2026-12-21 00:00 UTC (14 full days, the last day both venues hold), minutes
from one hour before the start (for the first hour's close). F2's 12 days of the task (to 2026-12-19 00:00) are
reported beside it.

## Measurements

1. **Replay match (c)**: `lab.experiments.stinkbid_s1.run_all` with X17's arguments (S1's levels, 0.2 % through, +3 %,
   6 hours, 9 bps) on the stored Hyperliquid minutes of the window, fills from the start on, against F2's fills.csv
   (coin, level, fill minute, entry; exit minute and price where the exit lies inside the window). Match: yes or no.
2. **Book checks (c)**: per coin the median ratio of Hyperliquid's close to Binance's close at the same minute
   (kPEPE against PEPE x 1,000), the missing minutes in the window, and the start day by the prereg's rule recomputed.
3. **Binance replay (b)**: the same call on Binance spot minutes of the 17 coins (PEPE for kPEPE) over the window.
4. **Per coin and venue**: hours with a bid, the deepest drop of an hour's low below its last hour's close, hours
   whose low reached each level's fill price (level and 0.2 % through), fills at 4, 7 and 10 %.
5. **History (a)**: on X17's judged daily fill counts stored in `stinkbid_f2_band.json` (2022-12-01 to 2026-11-30),
   the share of 12-day windows with at most 1 fill and of 14-day windows with at most the window's Hyperliquid replay
   count; once over every rolling window, once by the forward report's block bootstrap in blocks of 7 days
   (`forward_report.block_draws`, seed 7, as SB2 did).
6. **Context, reported**: the Binance replay of the 17 coins over 2026-12-01 to 2026-12-07 (F1's cascade days, before
   F2's start and before the 17 coins' recording), and F1's fills by day.

## The rule that names the cause

- **(c)** if measurement 1 does not match. Then and only then the code is fixed, a test is added that fails before
  and passes after, and the book is replayed from its registered start 2026-12-07 as its prereg allows (the daily job
  replays from the start anyway); start.json, the rule and the record's past rows are not touched. A scale or mapping
  difference in measurement 2 that leaves the fill list equal is reported, not fixed (S1's returns do not depend on
  it).
- else **(b)** if the Binance replay has at least twice the Hyperliquid replay's fills and at least 4 more, and the
  median coin's deepest drop is at least 0.5 percentage points deeper on Binance than on Hyperliquid.
- else **(a)**, with measurement 5's shares; below 1 % is stated as a rare quiet window, still (a).

No change to F2's rule, coins, levels, start or record follows from (a) or (b).

## The band's fills line

F2's prereg band defines expected fills a month, `stinkbid_f2_band.json` stores them (horizon 30), and the forward
report does not show them: its F2 line gets "expected fills in 30 days 5th / 50th / 95th percentile" read from the
stored band. Display only.

## Trials

**No trial**: no rule, level, coin or parameter is chosen or run besides F2's own declared rule
(`hand:stinkbid_f2:forward`) on its own days and X17's stored judged fills; this measures the record and selects
nothing (declared 0 in `lab.ops.trial_audit`).

No number of this study.
