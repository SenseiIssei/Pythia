# PNS2B: perps_neutral's step 2 record brought up to date with FCS2 and the point in time panel, and its band. Pre-registration

Registered 2026-12-01 and committed before any number below was computed. While scoping I looked only at which inputs
exist on the data folder (M4L's frozen panel `<data>/lab-cache/m4l_panel.parquet` with its stamp, sha256 36774aa37afa,
built 2026-11-02, and reg7n's score cache under that hash; the sweep panel as the paper jobs build it, rebuilt daily;
Kraken Futures' hourly funding under `<data>/kraken_futures/funding`, 31 PF perpetuals from 2025-10-15; T4's hourly
depth files; Kraken's listing), at the stored series (`results/m4_step2.json`: m4_perps' and perps_neutral's late
series, 910 days each; `results/funding_carry_step2.json`: funding_carry's late series and band), at the ladder's row
of perps_neutral (step 1; late and era pass; DSR 0.001 over 7,431 trials, 0.000 over the hand family's 2,322; PBO
0.67, M4S2), at reports/forward (perps_neutral: "No backtest range to compare with; +12.18 % after 40 days"; no file
`reports/forward/backtest/perps_neutral.json`) and at the registry's trial counts (7,431 in R5). I computed no return,
Sharpe, cost or PBO.

Builds on the review of 2026-10-27 (`results/review_2026-10-27.md`, sections 2 and 3), R5's registry
(`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01
to 2026-06-30, lockbox from 2026-07-01), the readiness ladder (`lab.ops.ladder`), M4S2 (`results/m4_step2_prereg.md`,
`results/m4_step2.md`), FCS2 (`results/funding_carry_step2_prereg.md`, `results/funding_carry_step2.md`) and
xs_daily_pit (`results/xs_daily_pit_prereg.md`, `results/xs_daily_pit.md`), whose code this study reuses. Code:
`lab.experiments.perps_neutral_step2b` (written after this file), tests `tests/test_perps_neutral_step2b.py`. Results:
`results/perps_neutral_step2b.md` and `results/perps_neutral_step2b.json` (the stored series the ladder and the
forward report read). Nothing in this file may change once a result exists. Paper only: nothing a live bot, a wallet
or the engine reads changes; no book, gate, target or cost model of a paper book changes.

## What M4S2 measured for perps_neutral, and on which inputs

M4S2 (2026-11-23) rebuilt perps_neutral's ERC over three legs, each on Kraken's coins: M4 (m4_perps' rule, reg7n on
M4L's frozen panel, Binance's funding), Carry (F7 10/10, three 3-day tranches, on the frozen panel, Binance's funding)
and LowVol (the sweep's beta-neutral low-vol book on the sweep panel of that day, Binance's funding), one close late
and on time at the costs of their era (Kraken 5 bps plus T4's 1k depth, the legs' proxies without a file). It found:
late Sharpe 1.23 (CAGR 23.2 %), on time 1.04, DSR 0.002 over 7,390 trials (hand 0.000), PBO 0.67 (the highest of
reg7n's family 0.58 over 18 books and perps_neutral's pick 0.67 over 6). It stays on step 1 on DSR and PBO.

Since then two inputs got better: FCS2 gave Carry Kraken's own funding where the lab holds it (a full holding day of
Kraken's hourly rates), and xs_daily_pit found that the frozen panel drops the perp of a coin's older segment once the
coin is listed again (CVC, LUNA, BNX, FTT, STRAX: 1,870 eligible coin-days, 79 in the holdout) and built a point in
time panel that restores them (equal to the rebuild at all 30 cuts). This study runs M4S2's measurement again on
those inputs. Same rule, better inputs: no new weight, component, parameter, universe or cost case, no search.

## The rule, frozen (as M4S2 and the paper book run it)

perps_neutral_portfolio's pick: ERC on the trailing 90 daily returns (at least 60), reweighted on the first return
day of each month, drifting between, book reweights at 10 bps, over M4, Carry and LowVol, each on the coins Kraken
Futures lists on the fill day (`m4_step2.pn_legs`, `pn_candidates`, unchanged), M4 and Carry booked on d + 1.

**Inputs (the refresh).**

- **The point in time panel**: M4L's frozen panel (checked against its hash) with xs_daily_pit's restoration
  (`xs_daily_pit.pit_panel`, `segment_starts` from `xs_daily.hourly_segments` of the tickers with an older segment,
  `xs_daily.perp_daily`). M4's reg7n is refit walk-forward on it as xs_daily_pit did (`m4h.build`, its scores cached
  under the panel's hash); Carry's matrices come from it (`m4_step2.carry_matrices`).
- **The venue's own funding**: the book trades on Kraken Futures, so wherever Kraken's file of the coin holds all 24
  hourly rates of the holding day (FCS2's `kraken_fund`, the panel's `fund_hold` window), Kraken's sum replaces
  Binance's funding, for the M4 leg (its `Fb`) and the Carry leg (FCS2's `venue`); Binance's elsewhere. LowVol lives
  on the sweep panel with its own day convention; it keeps Binance's funding (a proxy, said; its coins are mostly the
  same majors).
- **Costs of their era** as M4S2: Kraken's 5 bps taker for the whole window (no dated schedule, a proxy) plus T4's 1k
  depth cost at the fill hour (500 bps where the hour cannot price it), DT1's spread proxy for M4 and T5's half-spread
  for Carry and LowVol where no depth file exists.
- **LowVol** on the sweep panel as the paper jobs build it, cut at 2026-06-30. Nothing from 2026-07-01 on is read.

**Checks, not judged, before any trial** (the components as they are stored now):

1. The point in time panel restores exactly xs_daily_pit's segments (CVC, LUNA, BNX, FTT, STRAX with 729, 465, 301,
   214 and 161 eligible days, 1,870 in all).
2. On the frozen panel, M4S2's m4_perps late case (decision days o0 to o1, Kraken's coins, era costs, Binance's
   funding) equals `results/m4_step2.json`'s stored m4_perps series, and FCS2's late case (Carry with Kraken's funding)
   equals `results/funding_carry_step2.json`'s stored series, each day by day to 1e-9.

If either check fails the study stops and says so, before any trial is registered. Information, not a check: the
largest daily difference of M4S2's perps_neutral rebuilt on the frozen panel with today's sweep panel against its
stored series (the sweep panel is rebuilt daily, so LowVol may move).

## Windows

- **Judged**: M4S2's 910 return days 2024-01-02 to 2026-06-29 (decision days 2024-01-01 to 2026-06-28).
- **In sample** for the registry's Sharpes and the PBO: perps_neutral from 2022-03-01 to 2023-12-31 (its selection
  window), the legs from decision day 2022-01-01, on the Binance universe (no venue cut), as M4S2.

## Step 2's rows (the ladder's bars, unchanged)

- **late**: the ERC one close late (each leg on the previous close's signal, `t5.late` for LowVol) at the era's costs
  and the venue's funding: CAGR above 0 (Sharpe beside it). The tested series.
- **era**: on time at the era's costs and the venue's funding: CAGR above 0, the proxy periods named.
- **dsr_all**, **dsr_family**: `metrics.dsr` of the late case at least 0.95, over R5's whole registry and over the
  **hand** family, with the counts of `<data>/trials/registry.jsonl` on the run day plus this run's trials. Over
  small reported, not judged.
- **pbo**: below 0.2, CSCV (16 blocks, every split) over the in sample and judged days together, the highest of the
  two families M4S2 defined for perps_neutral, both rebuilt on the point in time panel:
  - **reg7n's family**: m4_funding's 18 funding-aware books (reg3n, reg5n, reg7n x the 50 and 100 most liquid x
    tranches or the 30 % and 50 % buffers), Binance's universe and funding, 15 bps, reg3n and reg5n refit on the
    point in time panel with their own embargoes (`m4_step2.family_matrices`, `fa_books`);
  - **perps_neutral's pick**: M4, Carry, LowVol, EW, IV and ERC, late at the era's costs, the Binance universe to
    2023-12-31 and Kraken's coins with the venue's funding after (M4S2's splice).

The tested series goes into `results/perps_neutral_step2b.json` in the shape of a book of `results/m4_step2.json`
(study "PNS2B"); the ladder reads it for perps_neutral in place of M4S2's row and recomputes both DSRs from it over
each day's registry, as `m4s2_tested` does. No rule of the ladder changes.

## The band for gate 7

The forward report holds a paper book against a bootstrap band of its backtest's daily returns. perps_neutral's paper
record charges its sub-books' targets on Kraken's coins with Binance's funding and a model cost of 10 bps per unit of
turnover (`lab.paper.perps_neutral`, `MODEL_COST = pc.JUDGED`), so its band is the rule above as the paper book books
it: on time, each leg at 10 bps flat, Binance's funding, Kraken's coins, ERC with reweights at 10 bps, on the point in
time panel, the 910 judged days. Stored as the json's `band`; `lab.paper.forward_report` reads it for perps_neutral
when `reports/forward/backtest/perps_neutral.json` is absent (an exported file still comes first), as for
funding_carry. No band method, horizon or sentence of the forward report changes.

## Can it ever pass the DSR bar?

From the tested series: its per-day Sharpe, skew and kurtosis, today's noise bar SR0 over the whole registry and over
the hand family (`metrics.expected_max_sharpe` of the pool's N and variance), the Sharpe a year the series would need
over its 910 days to reach DSR 0.95 at today's N, and the length of record at its own Sharpe, skew and kurtosis that
would reach 0.95 against N = 1 (a single pre-registered forward test, no deflation) and against today's N (none when
its Sharpe is below the bar). Arithmetic on the tested series, no new trial.

## Trials (26)

Each a line of R5's registry with its in-sample Sharpe, registered before any number of the judged days is computed:

- `hand:pns2b:perps_neutral:late`, `hand:pns2b:perps_neutral:era` (the two judged cases);
- `hand:pns2b:band` (the band series);
- perps_neutral's other candidates on the new inputs: `hand:pns2b:pbo:pn:<M4|Carry|LowVol|EW|IV>` (5; its ERC is the
  late case);
- reg7n's family on the point in time panel: `hand:pns2b:pbo:fa:<model>:<50|100>:<hold|buf30|buf50>` (18, new numbers
  of old configurations, counted again as M4L and M4S2 did).

26 hand. The run writes them to a copy of the registry (`PYTHIA_TRIALS_REGISTRY` in the run's /out), which T14's merge
appends by id into `<data>/trials/registry.jsonl`; the DSRs are computed over that copy, so they count this run's 26.

## What follows

A pass on all of step 2's rows moves perps_neutral to step 2 on the ladder; a fail keeps it on step 1 with the failing
row and its number, now the refreshed one. A fail is a valid result and is reported as plainly as a pass. The band
only gives gate 7 something to compare with; no book, job, cost model, target or gate changes either way.

## What could fool us

- The judged days are the holdout reg7n and the combination were judged on: a pass here is the same window again, not
  fresh evidence. The DSR is the guard for that.
- Kraken's funding covers 31 coins from 2025-10-15 only; LowVol keeps Binance's throughout.
- Kraken's listing holds today's perps only (survivorship, which flatters every Kraken book).
- Binance's book stands in for Kraken's; Kraken's fee history is a proxy.
- The sweep panel is rebuilt daily: LowVol's history may differ from M4S2's day.
- The band books Binance's funding as the paper book does; if the paper book ever books Kraken's, the band is stale.
