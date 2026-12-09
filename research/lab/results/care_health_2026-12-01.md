# Care: the health check's lab rows of 2026-12-01

`/data/_health/system.json` of 2026-12-01 08:07 UTC listed three lab rows red: job onchain-paper (and
onchain-sol-book behind it), job pumpfun-rt-study, feed xstocks. The disk forecast, the off-site backup and the
leak row are not part of this note. No trial, no book, rule or live file changed.

## onchain-paper: HTTP 429 at Jupiter during onchain-meme's run

Run records (`_ops/runs`): onchain-paper starts when paper-live-copy ends, right after paper-families. On
11-28, 11-29 and 11-30 it started at 04:16:29, 04:16:35 and 04:16:29, after onchain-meme's even-minute run had
ended (04:16:20, 04:16:08, 04:16:09). On 12-01 paper-families ended at 04:16:13, so onchain-paper started at
04:16:14, inside onchain-meme's run (04:16:01 to 04:16:21) on the same keyless Jupiter quota. It failed after
7 s: the client's waits of 1, 2 and 4 s on /price/v3's 429 and then it gave up. onchain-sol-book was blocked.

Fix: `lab.onchain.book.PatientJupiter` for the daily and hourly runs. It waits 5, 10, 20, 40 and 40 s plus up to
half again at random (about 2 to 3 minutes, more than a meme run's 100 s at most), or longer when Jupiter's headers
ask. `jupiter.py` is unchanged, as are the live clients and every check on an answer. Test:
`tests/test_onchain_paper_patience.py` replays the failure's timing (the old client gives up after 7.1 s, the
patient one gets through 7.5, 20 and 60 s of 429).

## pumpfun-rt-study: exit 124 after 6 h, from the run's spread, not from the data

| night | s | | night | s |
|---|---|---|---|---|
| 11-12 | 21,248 | | 11-25 | 15,963 |
| 11-22 | 11,881 | | 11-26 | 19,359 |
| 11-23 | 16,503 | | 11-27 | 18,775 |
| 11-24 | 12,667 | | 11-28 | 13,480 |
| | | | 11-29 | 17,436 |
| | | | 11-30 | timeout 21,601 |

The record did not grow. Pass 2's tokens went from 404,437 (11-15) to 316,700 (11-29), and the daily trades
partitions are 98 to 147 MB. Yet the run time swung by 9,000 s between nights, and 11-12 had already used 98 %
of the 6 h. The heavy lock keeps heavy lab jobs off. Only free-perps-all (10 to 52 min) ran beside the study.
The server had 10 GB of swap in use on 12-01 at 08:16 (15 GB RAM), a likely source of the spread; there is no
record of it at 18:30.

Measured here (12-01, under the heavy lock): `sim.day_events` decodes one day (2026-11-29, 4.86 million
events) in 31 s, 2.0 GB. That is about 18 minutes over the run's 35 day-reads (pass 1 7 days, the model half
and the rules 14 each), about 6 % of a 5 h run. The rules' engine (e0) on that day takes 386 s under cProfile with
a flat profile: amm 49 %, trade 33 %, X14's early pipe 23 %, pool_drop 7 %. Sharing one read between the two
whole-record replays would save about 7 minutes and put both engines in one process, the peak --sequential
halved (2026-11-04). So reads are not the lever here. The other parts the job reads are small: shadow_stats on the
230 MB paper ledger 6.7 s, live_match 5.9 s.

Done: the study writes its seconds by stage (warm-up, pass 1, the model half, the rules of pass 2, in all) into
`reports/pumpfun_rt/latest.json` (`timing`) and a "Run time" line in latest.md. The next long night is then
measured from the report: the job's log is not kept where the lab reads. Test:
`tests/test_pumpfun_study_timing.py`.

The owner's (the job carries `env_file`, so the lab may not change its entry): the timeout from 6 h to 7 h.
Nights up to 21,248 s already ran, so 6 h leaves no room for the spread. What it pushes aside: study and
retrain hold the heavy lock. A study past 00:40 makes features (00:20, lock_wait 20 m) skip that night, and
past 01:20 pumpfun-factory (01:00, 20 m) skips too. On 11-30 the timeout itself pushed the retrain aside (no
models, X14 or Y9 rows that night). Running the model half in parallel again would end near the larger half,
at about twice the memory, which is the reason it went sequential.

## feed xstocks: Thanksgiving counted as 2 gaps

`free/xstocks/quotes.parquet` on 12-01 has no step at 2026-11-26 12:00 and 11-27 00:00 UTC. Those are
Thanksgiving in New York (07:00 and 19:00 on Thursday). The collector and the health count skip only the
weekend, so the feed row showed "quotes 2 gaps in 7 days" against max_gaps 1. Black Friday, an early close,
was quoted.

Fix in `lab.collect.xstocks` (`pit.py` is shared and stays unchanged):
- `us_holidays` lists the NYSE's full-day closures, built from the exchange's rules.
- No quote on a holiday is a note, and its steps are no gaps (`quote_health`, which counts them as `holidays`).
- A trading day's failed quote is asked once more 180 s later in the same run. If it fails again it stays an
  error, naming the provider's limit on HTTP 429, and its step stays a gap. The stored file is untouched.

Tests: `tests/test_xstocks_t10.py`, on the real record's steps (2 gaps before, 0 now, a lost Wednesday noon
still 1).
