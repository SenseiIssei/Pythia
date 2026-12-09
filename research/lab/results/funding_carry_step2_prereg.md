# FCS2: step 2 of the readiness ladder for funding_carry, and its backtest band. Pre-registration

Registered 2026-11-30 and committed before any number below was computed. While scoping I looked only at which inputs
exist on the data folder (M4L's frozen panel `<data>/lab-cache/m4l_panel.parquet` with its stamp, sha256 36774aa37afa,
built 2026-11-02, days 2020-01-01 to 2026-06-30; Kraken Futures' hourly funding from `lab.collect.kraken_futures`
under `<data>/kraken_futures/funding`, 31 PF perpetuals, each from 2025-10-15 08:00 UTC; T4's hourly depth files;
Kraken's listing), at the ladder's row of funding_carry (step 1; leak passes; late, era and both DSRs "no tested
record"; PBO "not measured"), at reports/forward (funding_carry: "No backtest range to compare with"; no file
`reports/forward/backtest/funding_carry.json`) and at the registry's trial counts (7,415 in R5: hand 2,306, factory
2,431, small 1,930, pumpfun 748). I computed no return, Sharpe, cost or PBO.

Builds on the review of 2026-10-27 (`results/review_2026-10-27.md`, sections 2 and 3), R5's registry
(`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01
to 2026-06-30, lockbox from 2026-07-01), the readiness ladder (`lab.ops.ladder`) and M4S2, which did the same for the
M4 books (`results/m4_step2_prereg.md`, `results/m4_step2.md`), whose code this study reuses. Code:
`lab.experiments.funding_carry_step2` (written after this file), tests `tests/test_funding_carry_step2.py`. Results:
`results/funding_carry_step2.md` and `results/funding_carry_step2.json` (the stored series the ladder and the forward
report read). Nothing in this file may change once a result exists. Paper only: nothing a live bot, a wallet or the
engine reads changes; no book, gate, target or cost model of a paper book changes.

## Question

funding_carry passed as registered but was not confirmed (`results/funding_carry.md`: holdout Sharpe 0.74 at 10 bps,
2026 about 0, deflated p 0.0004). It stands on step 1 of the ladder. Step 2 needs: the leak check, still positive
filled one close late, still positive at the costs of its era and on the funding of the venue it trades, DSR at least
0.95 over R5's whole registry and over its family as of the run day, and a PBO below 0.2 for the family its rule was
picked from. Does it have that record? And what band should its paper record be held against at gate 7?

This tests what is already on paper and selects nothing: no new rule, parameter, universe or cost case beyond the
ones the ladder names and the venue's funding the task names; no pick; no change to the book whatever the answer.

## The rule, frozen (as the paper book runs it)

funding_carry's pick F7 (`results/funding_carry_prereg.md`, `lab.paper.funding_carry`): each decision day, of the 100
most liquid perps (28-day perp volume) whose coin Kraken Futures lists on the fill day (from the UTC day after its
`openingDate`, today's list only, `daytrade_dt1.kf_listings` as M4S2's Carry leg), long the 10 with the lowest funding
settled over the 7 days to the decision day (Binance's, `fund7`, the signal the paper book reads), short the 10
highest, half the capital a side, three overlapping 3-day tranches (`xs_daily.book`), filled at 01:00 UTC (the
panel's entry), funding paid and received while held. This is M4S2's Carry leg (`m4_step2.carry_matrices`,
`carry_run`), alone at full capital.

**Inputs.** The xs_daily panel of M4L's frozen cut (checked against its hash, `m4h.frozen_panel`); Kraken's hourly
funding files, hours up to 2026-06-30 01:00 only; T4's depth files to 2026-06-30. Nothing from 2026-07-01 on is read.

**Check, not judged, before any trial.** The rebuild on the Binance universe, on time, at the study's 10 bps flat
with Binance's funding (`carry_run` without the listing) must equal funding_carry's own code on the same panel
(`funding_carry.load` with `xs_daily.build_panel` returning the frozen cut, `run_book` and `net` at `pc.JUDGED`) day
by day to 1e-9 over the in-sample and judged days; otherwise the study stops and says so, before any trial is
registered. The same numbers are the F7 10/10 3-day book of the PBO family below (no extra trial).

## Windows

- **Judged**: decision days 2024-01-01 to 2026-06-28 (910 days; the last holding ends 2026-06-30), M4S2's and M4L's
  days.
- **In sample** for the registry's Sharpes and the PBO: decision days 2020-08-01 to 2023-12-31, funding_carry's
  selection window, on the Binance universe (no venue cut, as the pick was made).

## Step 2's rows

- **leak**: T1 already covers funding_carry: `lab/leak/__main__.py` line 93,
  `("funding_carry", lambda: checks.xs_book("funding_carry", xp()))`, the paper book's own tranche choice
  (`lab.leak.checks.xs_choice`) on the xs_daily panel's rows cut at each point; its weekly row in
  `reports/leak/latest.json` passes (12 cuts). The ladder reads that row as before; this study adds no leak check.
- **late**: one close late. Day t trades on day t - 1's F7 (`m4_step2.late_score`, as T6, T6b and M4S2), the
  liquidity ranking, listing, returns, funding and costs of day t. At the era's costs and the venue's funding (below).
  Pass: CAGR over the judged days above 0 (Sharpe beside it).
- **era**: on time at the era's costs and the venue's funding. Pass: CAGR over the judged days above 0, the proxy
  periods named.
  - **Costs of their era**, per unit of one-way turnover, as M4S2 set them for the Carry leg: Kraken Futures' base
    taker 5 bps (`m4_step2.FEE_KF`; the lab holds no dated Kraken schedule, so the whole window takes it, a proxy
    said in the results), plus the depth cost of a 1k USD market order from T4's hourly row nearest the fill (the
    latest hour of the decision day, `two_leads_t6b.fill_hours`, `depth_matrix`; 500 bps where the hour cannot price
    it); where no depth file exists (all of 2020 to 2022 and coin-days without one) T5's half-spread tier
    (`pit_universe_t5.half_spread`). T4 records Binance USD-M's book: it stands in for Kraken's (never measured).
  - **The venue's funding** (`results/kraken_funding_gap.md`: Kraken's funding is lower than Binance's on 26 of 30
    coins): the book trades on Kraken Futures, so its funding is Kraken's wherever the lab has it. Per coin and
    decision day, where Kraken's file for the coin (PF_<coin>USD, XBT for BTC) holds all 24 hourly rates of the
    holding day (settlements after 01:00 UTC of d + 1 up to 01:00 of d + 2, the panel's `fund_hold` window), their
    sum (`relativeFundingRate`, positive: longs pay, the same sign as Binance's) replaces Binance's `fund_hold`; else
    Binance's stays. In practice: the 31 coins Kraken's collector holds, from 2025-10-15. The results give the share
    of the book's held gross whose funding is Kraken's, by year (the rest is Binance's, a proxy said), and over the
    coin-days Kraken covers the funding a year the book received under each venue's funding. The signal stays
    Binance's F7, as the paper book reads it.
  - **Information, not judged**: the on-time case at the era's costs with Binance's funding throughout, to separate
    what the venue's funding changes from what the costs change.
- **dsr_all**, **dsr_family**: the DSR (`metrics.dsr`, higher is better) of the late case (the tested series) at
  least 0.95, over R5's whole registry and over the **hand** family (funding_carry's 13 trials are hand), with the
  trial counts of `<data>/trials/registry.jsonl` on the run day plus this run's trials. The DSR over small is
  reported, not judged.
- **pbo**: below 0.2. CSCV (`metrics.cscv`, T2's tool: 16 blocks, every split, the in-sample best by Sharpe) over
  funding_carry's 12 books, the family its pick came from (`results/funding_carry_prereg.md`: signal F1, F7, F28 x
  10/10 or 20/20 x 3-day or weekly tranches), as the pick was made: the 100 most liquid perps of Binance's universe,
  Binance's funding, on time, 10 bps; over the in-sample and judged days together (2020-08-01 to 2026-06-28).

The tested series (the late case, the judged days) goes into `results/funding_carry_step2.json` with its days, family
and the run day's counts, in the shape of a book of `results/m4_step2.json`, so the ladder recomputes both DSRs over
each day's registry. The ladder reads the json for funding_carry only; no rule of the ladder changes (step 2 needs
all its rows as before).

## The band for gate 7

The forward report holds a paper book against a bootstrap band of its backtest's daily returns. funding_carry's paper
record books Binance's funding and a model cost of 10 bps per unit of turnover (`lab.paper.funding_carry`,
`MODEL_COST = pc.JUDGED`), so its band is the rule above as the paper book books it: on time, Kraken's coins, 10 bps
flat, Binance's funding, the judged days (910). Stored as the json's `band` (its returns, days, source and the frozen
panel's stamp); `lab.paper.forward_report` reads it for funding_carry when `reports/forward/backtest/funding_carry.json`
is absent (an exported file still comes first). No band method, horizon or sentence of the forward report changes.

## Trials (16)

Each a line of R5's registry with its in-sample Sharpe (2020-08-01 to 2023-12-31, the Binance universe), registered
before any number of the judged days is computed:

- `hand:fcs2:funding_carry:late`, `hand:fcs2:funding_carry:era` (the two judged cases);
- `hand:fcs2:funding_carry:era_binance` (the information case);
- `hand:fcs2:band` (the band series);
- funding_carry's 12 books rebuilt on the frozen panel: `hand:fcs2:pbo:<F1|F7|F28>:<10|20>:<3|7>` (12, new numbers of
  old configurations, counted again as M4L and M4S2 did).

16 hand. The run writes them to a copy of the registry (`PYTHIA_TRIALS_REGISTRY` in the run's /out), which T14's
merge appends by id into `<data>/trials/registry.jsonl`; the DSRs are computed over that copy, so they count this
run's 16.

## What follows

A pass on all of step 2's rows moves funding_carry to step 2 on the ladder (it then needs step 3's 30 days and T8);
a fail keeps it on step 1 with the failing row and its number. A fail is a valid result and is reported as plainly as
a pass. The band only gives gate 7 something to compare with; no book, job, cost model, target or gate changes either
way.

## What could fool us

- The judged days are funding_carry's holdout, the window it was judged on: a pass here is the same window again, not
  fresh evidence. The DSR is the guard for that.
- Kraken's funding covers 31 coins from 2025-10-15 only; the rest of the window and most of the book's coins keep
  Binance's funding, which `results/kraken_funding_gap.md` says overstates a Kraken short's on most coins.
- Kraken's listing holds today's perps only (survivorship, which flatters every Kraken book).
- Binance's book stands in for Kraken's; Kraken's fee history is a proxy.
- The band books Binance's funding as the paper book does; if the paper book ever books Kraken's, the band is stale.
