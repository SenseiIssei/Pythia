# SB2: step 2 of the readiness ladder for S1's stink bids, and the band of F1 and C1. Pre-registration

Registered 2026-12-07 and committed before any number below was computed. While scoping I looked only at which inputs
exist (the lake's Binance spot 1 minute files of BTCUSDT, ETHUSDT and SOLUSDT, monthly to 2026-11 and daily files
after it; `results/stinkbid_s1.json` with S1's fills; `<data>/paper/stinkbid_cb/latest.json` for C1's three fee
schedules and its default `intro`), at the ladder's row of `stinkbid` (step 1, its tested history
`results/stinkbid_s1.md`, step 2 "no tested record", PBO "not measured"; the ladder already reads
`results/stinkbid_step2.json` in M4S2's shape when it exists) and at the registry's trial counts (7,677 in R5:
hand 2,556, factory 2,431, small 1,942, pumpfun 748). I computed no fill, return, Sharpe, cost or band.

Builds on the review of 2026-10-27 (`results/review_2026-10-27.md`, sections 2 and 3), R5's registry
(`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01
to 2026-06-30, lockbox from 2026-07-01), the readiness ladder (`lab.ops.ladder`, `results/readiness_ladder_prereg.md`)
and the step 2 studies before it (M4S2, FCS2, PNS2B). Code: `lab.experiments.stinkbid_step2` (written after this
file, reusing `lab.experiments.stinkbid_s1`), tests `tests/test_stinkbid_step2.py`. Results:
`results/stinkbid_step2.md` and `results/stinkbid_step2.json` (the stored per fill series the ladder reads, and the
bands the forward report reads). Nothing in this file may change once a result exists. Paper only: nothing a live
bot, a wallet or the engine reads changes; no book, job schedule, executor (hl-live-send, cb-live), gate or cost
model of a paper book changes.

## Question

S1 (`results/stinkbid_s1.md`) passed its own rules; F1 (`stinkbid`, Hyperliquid) and C1 (`stinkbid_cb`, Coinbase)
run its rule forward on paper. The ladder holds F1 on step 1: step 2 needs the leak check, still positive filled one
bar late, still positive at the costs of its era, DSR at least 0.95 over R5's whole registry and over its family as
of today, and a PBO below 0.2. Does S1's rule have that record? And what band should F1's and C1's paper records be
held against?

This tests what is already on paper and selects nothing: no new level, coin, exit or cost case beyond the two the
ladder names (one bar late, the era's costs) and C1's three schedules the task names; no pick; no change to any
book whatever the answer.

## The rule, frozen

S1's rule unchanged (`results/stinkbid_s1_prereg.md`, `lab.experiments.stinkbid_s1`): BTC, ETH, SOL; levels 4, 7,
10 % below the reference close of every full UTC hour; filled when a minute's low runs 0.2 % through the bid; out at
+3 % (0.2 % through) or after 6 hours; one position per coin and level; 10 USD orders; a 90 USD book.

**Inputs.** Binance spot 1 minute candles from the lake, minutes opening before 2026-12-01 00:00 UTC (S1's last
judged minute; X17's cut, `stinkbid_x17.CUT`). Nothing later is read.

**Check, not judged, before any trial.** The rerun on time at S1's 9 bps on that cut must equal
`results/stinkbid_s1.json` (its judged result and every fill before the cut, `stinkbid_x17.reproduces`); otherwise
the study stops and says so before any trial is registered. Those numbers are S1's own trial
(`hand:stinkbid_s1:grid`), not a new one.

## Windows

- **Judged**: S1's validation years, fills from 2022-12-01 00:00 to 2026-11-30 24:00 UTC (1,461 days). They are the
  window S1 was judged on and overlap R6's in sample (to 2023-12-31) and R6's lockbox (2026-07 to 2026-11), both
  already read by S1: a pass here is the same window again, not fresh evidence. The DSR is the guard for that.
- **In sample** for the registry's Sharpes: S1's before period, each coin's first minute to 2022-11-30 (reported by
  S1, never judged).

## Step 2's rows and the pass rule (the ladder's)

- **leak (T1)**: a new book check `stinkbid` in T1's weekly run (`lab.leak.checks.stinkbid`, called from
  `lab.leak.__main__.other_books`): S1's fills (`stinkbid_s1.run_all`) on the newest 90 days of the three coins'
  minutes, a frame of rows known at each minute's end; the output one row per fill's entry (known at its fill
  minute's end) and one per exit (known at its exit minute's end); an exit the data's end forces (`end`) is left
  out (an artefact of where the data stops, not a decision). The harness's shuffle, shift, NaN and cut cases at its
  4 cuts; anything at or before a cut that moves is a leak. The study runs the check once and reports it; the ladder
  reads T1's weekly row named `stinkbid` as for every book, so this row passes on the ladder only once the weekly
  report holds a passing row.
- **late**: **one bar late**: each hour's bids are set at the close of the last minute opening before H + 1 minute
  (the minute [H, H + 1 min) when it exists, else the last minute before it within the hour before, as S1) and can
  fill only from the minute opening at H + 1 minute up to the hour's end. Exits, positions and the next bid after an
  exit as S1. At the era's costs (below). Pass: the 90 USD book's CAGR over the judged days above 0 (its daily Sharpe
  and the net bps a fill beside it).
- **era**: on time at the era's costs. Pass: the book's CAGR over the judged days above 0.
- **Costs of their era**, per leg by the UTC day of the leg (entry: the fill minute, exit: the exit minute), in S1's
  structure: the maker fee on the entry, the taker fee on the exit (also on a take profit, conservative as S1), plus
  S1's 3 bps adverse selection a round trip:
  - legs before 2023-05-12: **Binance spot**, base tier (VIP 0, no BNB discount), maker 10 bps, taker 10 bps
    (Binance's published spot schedule for a regular user; the lab's taker `pit_universe_t5.SPOT_FEE`, 2026-10);
  - legs from 2023-05-12, the first day of Hyperliquid's funding history the lab holds (`hl_funding_t11.FIRST`,
    `results/dex_funding_gap.md`): **Hyperliquid perps, base tier**, taker 2.5 bps to 2023-12-31, 3.5 bps
    2024-01-01 to 2025-04-30, 4.5 bps from 2025-05-01 (T11's `HL_FEES`, switch dates assumed to the quarter as T11
    said); maker 1.5 bps throughout (tier 0 read 2026-12-01 from Hyperliquid's docs, Trading / Fees,
    `results/maker_c2_prereg.md`; the lab holds no dated maker rate before, a proxy said in the results).
    Hyperliquid's spot schedule (4 / 7 bps) is not used: F1's bids rest on Hyperliquid's perps.
  - Round trips: 23 bps in the Binance era; 7, 8 and 9 bps in Hyperliquid's three periods.
- **dsr_all, dsr_family**: the DSR per fill of the tested series (the late case at the era's costs, the judged
  fills), as the ladder computes it for the pump.fun rules (`results/ladder_pumpfun_prereg.md`, R7): the Sharpe per
  fill (mean over standard deviation of the fills' net returns, ddof 1, skew and kurtosis with it) deflated
  (`metrics.deflated_sharpe`) on the effective fills of the mean's standard error clustered by the fill's UTC day
  (`pumpfun_rt.factory.by_day`). N: today's R5 count of all and of the **hand** family (S1, X17, F1 and C1 are hand;
  this run's trials in). The noise variance: R5's per-day variance of all and of hand (`metrics.trial_pool`) put on
  the fill's clock, times the judged calendar days over the effective fills (a noise trial's Sharpe over that many
  days a fill); F3's per-entry pool is pump.fun's and does not apply. Pass at 0.95 over both (higher is better).
  The json stores every judged fill (its UTC day, net return) and the days, so the ladder recomputes both each day
  over that day's registry.
- **pbo (T2)**: **not measurable.** S1's nine coin and level cells are not variants: the book holds all nine at
  once, one trial judged once on the pooled grid (`stinkbid_s1_prereg.md`: "the pooled 3 x 3 grid is one book judged
  once"; "a level or coin that looks better alone is no finding"). PBO is the chance that the in-sample best of
  alternatives falls below the median out of sample; no cell was picked over another, so there is nothing whose
  pick could be overfit. The cells are also too sparse to rank (S1: 1 to 167 judged fills each, most days none). The
  json says so with this reason; by the ladder's rule a PBO not measured fails, so **step 2 fails on this row
  whatever the other numbers are**, and the stink bids stay on step 1 until a study has a family to measure.

Step 2 passes only when all six rows pass, exactly as the ladder says; nothing else is judged.

## The band for F1 and C1

The forward report holds a paper book against a bootstrap band of its backtest's daily returns. The series: the 90
USD book's daily returns over the judged days (S1's equity rule: cash plus realized net P&L plus open positions
marked at the last close, here at each UTC midnight), on time, at the costs each paper book books:

- **F1** (`stinkbid`): S1's 9 bps a round trip. These are S1's own numbers (the check above), no new trial.
- **C1** (`stinkbid_cb`), one band per schedule of `lab.paper.stinkbid_cb.SCHEDULES` (as in its latest.json):
  `eu_entry` (maker 25, taker 50 bps), `mid` (40, 60), `intro` (60, 120); its `cost`: maker in, maker out on a take
  profit, taker out on a time exit (and on the data's end); no adverse selection term, as the paper book.

The bootstrap: the forward report's (`forward_report.bootstrap_band`: moving blocks, 4,000 draws, seed 7, 5 % and
95 %) with blocks of 7 days (by week). The same draws give, per horizon, the fills (fills a month: the 30 day
horizon) and the net bps a fill (the drawn days' net sum over their fills; draws without a fill left out). Horizons
30, 60 and 90 days; median, 5 % and 95 %; the equity band in USD of 90. Stored in the json's `bands` (each with
its returns, daily fills, daily net sums, `block_days` 7, its source); `lab.paper.forward_report` reads `stinkbid`'s
and, for `stinkbid_cb`, the band of the schedule its latest.json names `default_schedule`, when no exported file
exists, and bootstraps with the stored block length. No band method, horizon or sentence of the forward report
changes otherwise; a test replays the stored bands exactly.

## Trials (5)

Each a line of R5's registry with its in-sample Sharpe (the before period's daily book returns, annualised with
365 days), registered before any number of the judged days is computed:

- `hand:sb2:late`, `hand:sb2:era` (the one bar late and the era's costs: the two variants step 2 names);
- `hand:sb2:band:c1:eu_entry`, `hand:sb2:band:c1:mid`, `hand:sb2:band:c1:intro` (C1's cost cases, new numbers).

F1's band is S1's registered trial; the PBO computes nothing. 5 hand. The run writes them to a copy of the registry
(`PYTHIA_TRIALS_REGISTRY` in the run's /out), which T14's merge appends by id into `<data>/trials/registry.jsonl`;
the DSRs are computed over that copy, so they count this run's 5. Declared in trial_audit.

## What follows

A pass on all six rows would move `stinkbid` to step 2; with the PBO not measurable it stays on step 1, now with
its numbers instead of "no tested record". A fail is a valid result and is reported as plainly as a pass. The bands
only give gate 7 something to compare with; no book, job, cost model, target or gate changes either way.

## What could fool us

- The judged years are S1's own validation (and R6's in sample and lockbox, already read): not fresh evidence.
- Binance spot wicks stand in for Hyperliquid's perps and Coinbase's book; a fill at the bid in a cascade is assumed.
- Hyperliquid's maker fee before 2026 and its taker switch dates are proxies; the Binance era covers only the
  judged window's first five months.
- Fills cluster in the same cascades across coins and levels; the day clustering of the DSR takes part of that, not
  all (one cascade can span two UTC days).
