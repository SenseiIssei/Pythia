# C3 and C4: how the 30 day verdict is computed (addendum to `hip3_leaders_prereg.md`)

Written 2026-12-23, before the verdict's code and before any number. It changes no rule and no bar of
`results/hip3_leaders_prereg.md` (2026-12-01); it settles what that text left open. Looked at before writing: the
recordings' hours and days, the market names, their `delisted` flag, growth mode and deployer fee scale, and the dates
in the ETF files. No funding, price, spread, signal or return was read or computed.

## Days

- **C3**: `free/hip3/ctx.parquet` starts 2026-12-01 10:00 UTC. The first full UTC day is **2026-12-02**, the 30th is
  **2026-12-31**: 720 hours, 2026-12-02 00:00 to 2027-01-01 00:00 UTC. Rows outside are not used.
- **C4**: `free/hl_leaders/signal.parquet` starts with 2026-12-02 (read at 00:05 UTC). The first full day is
  **2026-12-02**, the 30th **2026-12-31**; the last return ends at the mid of 2027-01-01 00:05. 30 days, three coins, 90
  coin days.
- **Due**: 2027-01-02 00:00 UTC for both, so that the ETF job's run of 2027-01-01 22:30 UTC has had a second try at the
  close of 2026-12-31. Before that the code prints "not yet" and the date, and reads no recording.
- **Once**: the first run after the due time registers the trials, judges and freezes
  `reports/hip3_leaders/verdict.json`; `results/hip3_leaders_verdict.md` is written from that file alone. Neither is
  computed again. If an ETF file does not reach 2026-12-31 yet, the run waits and says so, without a number, until
  2027-01-09 00:00 UTC; from then on it judges with the closes there are. An unreadable recording is an error, not a
  verdict.

## C3: which markets

A market is a candidate when its name after the dex prefix is exactly one of the seven names: `SP500`, `US500`, `SPX`
against SPY; `XYZ100`, `NDX` against QQQ; `GOLD`, `XAU` against GLD. A candidate delisted in any recorded hour of the
30 days is named as **not judged** and is no trial. Today that is GOLD on cash, flx, hyna, io, km and mkts, and US500 on
km and mkts, all delisted since the first hour. Left to judge today: `xyz:XYZ100`, `xyz:SP500`, `xyz:GOLD`.

## C3: the three numbers

- **Missing hours** are left out, never filled or carried forward; an hour whose field is empty is missing for that
  field. A market is judged only with at least 648 of the 720 hours (90 %) for the funding and for the spread, and at
  least 15 daily returns for the tracking; else it is "not judged, record too thin", neither a pass nor a trial. These
  counts are taken before any number. Missing hours are reported per day.
- **Holding cost**: the mean of the recorded hourly `funding` times 8,760, plus 12 round trips of two taker fills. The
  fee a fill is the HIP-3 constant of the existing studies, `hip3_spread_d2.fee_bps` (4.5 bps base taker times 2 for
  HIP-3, `results/hip3_spread_d2_prereg.md`; the same 9 bps in `hip3_weekend_q1` and `earnings_hip3_e4`), times the
  market's fee scale, cut by 90 % in growth mode; the mean over the recorded hours, should a mode change. The spread
  is not in the holding cost, as the first text has it.
- **Tracking**: the US sessions of the window are its weekdays without 2026-12-25 (Christmas): 21 closes, 20 returns.
  The close is 21:00 UTC; on **2026-12-24** the exchanges close at 13:00 New York, so the hour nearest the ETF's close
  is 18:00 UTC. The mark is the row of that hour (read at :25; the 25 minutes stay in the difference). The return over
  a weekend or the holiday runs to the next session's close, for both. A session whose mark or ETF close is missing
  drops the two returns that touch it; no neighbouring hour stands in and no return bridges it. The ETF closes are
  `etf/daily` as the file holds them at the run (Yahoo's are adjusted for dividends); no correction, the closes used
  are kept in the json. The 95th percentile interpolates linearly (numpy's default).
- **Spread**: the median over all recorded hours, nights and weekends included.
- Every bar is strict: exactly 4 %, 0.5 % or 5 bps is a fail. A market passes with all three.

## C4: the number

A coin day needs the day's signal and mid and the next day's mid (a mid of 0 is missing); a missing day therefore costs
up to two days of all three coins. No day is bridged. Judged with at least 72 of the 90 coin days, else "not judged,
record too thin". Spearman with mean ranks for ties, pooled; n in the t statistic is the coin days used. A constant
signal has no correlation and fails. A signal read from fewer than 50 accounts counts as recorded; the smallest count
is reported.

## What follows

As the first text says. A C3 pass names a venue and nothing else: the `smallaccount_s2` rules on it need their own
pre-registration. A C4 pass means more recording, never trading. A C4 fail ends the idea, and the result proposes
stopping the job `free-hl-leaders`; the owner decides, the code stops nothing. "Not judged" ends the question as
unanswered; another 30 days would need a new text. The data lies after 2026-07-01 (R6's lockbox); no parameter is
chosen on it, and this is its one look for these two questions.

## Trials

**No new trial.** The ids are the first text's: `hand:hip3_c3:<market>` per judged C3 market and
`hand:hl_leaders_c4:ic`, counted only, registered in R5 by the judging run before its first number. The 8 declared there
stay the upper bound.
