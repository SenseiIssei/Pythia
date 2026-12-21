# Panel holes: the three days without perp rows in the xs_daily panel

As pre-registered in `results/panel_holes_prereg.md`, 2026-12-21. Care, 0 trials. From the stored files under `<data>`
only, nothing downloaded.

## Where the perp rows come from

`lab.experiments.xs_daily.perp_daily` takes a perp's close and volume only from Binance's daily perp bars,
`hist/binance_um/klines_1d/symbol=<S>/` (month files `YYYY-MM.parquet`, day files `YYYY-MM-DD.parquet` for the
running month). A day without a bar has no perp row, whatever the funding, Hyperliquid or Kraken collectors hold
(the panel reads none of them). The bars are written by `recorder.backfill --only um_all`, job `backfill` at 03:30
UTC, in the `pythia-recorder` image (`kind: image`: the code baked into the image, no code mount). Binance's daily
1d perp archive of day d is there by the run of d+2: the day files of December were all written at 03:3x two days
later (12-19's on 12-21). On the first of a month the finished month is glued from the daily archives (the monthly
archive is not out yet), the day files are deleted and the month is not asked again.

The panel cache (built 2026-12-21 06:16) has 364 perp rows a day in late October, 361 from 11-14, and 0 on 10-28,
10-31 and 11-30 (and on 12-20, the normal two-day lag, not a hole).

## Cause per day

| day | stored bars (month file) | cause |
| --- | --- | --- |
| 2026-10-31 | in 23 of 892 October files | The October files were glued on 2026-11-01 03:38, when Binance's daily archive of 10-31 was not out (it comes by the run of d+2). The 23 that hold it are perps listed in October whose file was glued on 11-03, when it was out; none of them has a spot pair in the panel, so the panel's count is 0. The other 869 were never asked again. |
| 2026-11-30 | in 12 of 906 November files | The same at the next month end: the November files glued 2026-12-01 03:38 lack 11-30; the 12 that hold it were written 12-03 (new listings, likewise outside the panel). |
| 2026-10-28 | in 0 of 892 October files | Binance's daily archive of 10-28 was not served when the month was glued on 11-01, and still not on 11-03 (the 23 files glued that day lack it as well). A hole inside a month is never asked again. |

Not the cause: the panel build (it reproduces the files' days exactly); the collectors under `lab.collect` (the panel
does not read them); funding (`hist/binance_um/funding`, from the monthly archive and REST, holds 10-28, 10-31 and
11-30 for 754, 759 and 772 perps); a lock skip or a timeout (all 15 `backfill` runs of 10-26 to 11-04 and
11-29 to 12-03 in `<data>/_ops/runs` exit 0 in 9 to 20 minutes, the heavy lock got).

Why nothing repaired 10-31 and 11-30: `recorder.backfill.missing_tail` (commit 149f7ed, 2026-10-27) tops up a month
file that stops before its last day, for 40 days. On a copy of the stored BTCUSDT October file it returns 10-31 for
every date from 11-02 to 12-10, and Binance's daily archive of 10-31 was out by 11-03, yet none of the 869 files was
rewritten after 11-01. So the `pythia-recorder` image the job runs was built before that commit:
`deploy_lab.sh` and `deploy_ops.sh` copy the lab code and the job table, only `bootstrap.sh` (without `--no-build`)
rebuilds the recorder image. Its build time is not readable from here (`_ops/installed.json` is root only). Even
deployed, `missing_tail` would not catch 10-28: it looks only after the month file's last row. And a failed symbol
job does not reach the job's status: the backfill catches it, logs it and still exits 0.

## What changed

- Feeds row `panel-perps` (`lab.collect.panel_perps`, job `panel-perps`, daily 09:00 UTC, after the M4 paper jobs
  rebuilt the panel): red when one of the 7 days up to today - 2 has under 90 % of the perp rows of the previous day
  with perp rows, or is not in the panel; each red day is a line naming the day and both counts. On today's panel
  (judged 12-13 to 12-19, 361 each) it is green. Replayed on the same stored panel it would have been red on 10-30
  (10-28: 0 against 364 on 10-27), on 11-02 (also 10-31: 0 against 364 on 10-30) and on 12-02 (11-30: 0 against 361
  on 11-29), the mornings each day was due. Reads two columns of the cache (85 MB, 0.4 s).
- No code fix: the cause is in `research/recorder`, outside what this change may touch, and it would reach the server
  only with an image rebuild. No paper book's rule, bot, wallet, key or cap changed.

## What stays a hole, and what the owner can do

The raw bars of 10-28, of 10-31 (869 perps) and of 11-30 (894 perps) are not stored, so the panel rows cannot be
rebuilt here; the three holes stay.

1. Rebuild the recorder image (`research/ops/bootstrap.sh --no-install --no-engines`). Its next backfill tops up
   November from the monthly archive, so 11-30 returns in the next panel; only until the run of 2027-01-09 (40 days).
   October is past that window.
2. October (10-28 and 10-31): move the `hist/binance_um/klines_1d/symbol=*/2026-10.parquet` files aside; the next
   backfill fetches the monthly archive of October instead (whether it holds 10-28 was not checked: no download).
3. In the recorder, for the next month end and a hole inside a month: let `missing_tail` return the first missing day
   of the month, not only the one after the last row, and fetch the monthly archive first, then only the missing day
   files (the current tail path appends every day from the first missing one, which would duplicate the days after a
   hole). Its own change with a test.

Until then each month end (the first of the month) loses the last day again, and `panel-perps` shows it red on the
second.

0 trials (declared in `lab.ops.trial_audit`).
