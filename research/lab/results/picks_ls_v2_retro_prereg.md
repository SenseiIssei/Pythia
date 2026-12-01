# PLS2: picks_ls_v2, registered after the fact (nachträglich) on 2026-12-01, and the plan of its step 2 record

**This is not a pre-registration.** It is written on 2026-12-01, after the fact: the paper book picks_ls_v2 started
on 2026-10-07 (its `state.json`: started 2026-10-07T10:51:09Z), and its rule was picked on 2026-10-07 from backtest
numbers already seen (`reports/picks_ls_v2`, commits 8fb02ea, 0915957 and 2f2f9f2). Nothing in the rule below was
fixed before its first number. What this file fixes, in its own commit and before any number of the step 2 study is
computed: the rule exactly as the paper book trades it today, the trials its development made, and how its step 2
record is made. The ladder (`lab.ops.ladder`) shows it with the mark "nachträglich" so it is never read as a true
pre-registration.

While scoping I looked only at: the paper book's code, state and journal (`lab.paper.picks_ls`,
`<data>/paper/picks_ls_v2`: +14.8 % after 55 days); the forward report's row (an approximate band from the old report's
growth and volatility); the ladder's row (step 0, "no pre-registration known"); `results/perps_forward_beta.md` (beta
to BTC -0.15, residual band -4.1 % to +16.0 %, explained by exposure); which inputs exist (M2's walk-forward scores
`<data>/reports/picks_v2/scores.parquet`, written 2026-11-10, days 2022-01-01 to 2026-11-08, 1,774 days without a gap;
v1's `<data>/reports/picks/scores.parquet`, 2026-10-12, to 2026-10-11; the USD-M history under `<data>/hist/binance_um`;
T4's hourly depth files; T1's weekly leak report, which has no row for the book); the git history of `picks.py`,
`picks_ls.py` and the paper book; and R5's registry (7,503 trials: hand 2,382, factory 2,431, small 1,942, pumpfun
748; noise bar 3.27 a year). I computed no return, Sharpe, cost or PBO.

Builds on the review of 2026-10-27 (`results/review_2026-10-27.md`, sections 2 and 3), R5's registry
(`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to
2026-06-30, lockbox from 2026-07-01), the readiness ladder and M4S2 and FCS2, which made the same record for the other
perps books (`results/m4_step2_prereg.md`, `results/funding_carry_step2_prereg.md`), whose code this study reuses.
Code: `lab.experiments.picks_ls_v2_step2` (written after this file), tests `tests/test_picks_ls_v2_step2.py`. Results:
`results/picks_ls_v2_step2.md` and `results/picks_ls_v2_step2.json`. Nothing in this file may change once a result
exists. Paper only: nothing a live bot, a wallet or the engine reads changes; the book, its rule and its costs stay.

## The rule, as the paper book trades it (`python -m lab.paper.picks_ls --v2`, cron 05:30 UTC)

Unchanged since 2f2f9f2 (2026-10-07) but for where it writes (603bfaa) and an off-by-default shadow (a017078).

- **Every run** (daily): mark every position to Binance USD-M's last price and book the funding Binance settled since
  the last run on the position's quantity at that price (a long pays a positive rate, a short receives it).
- **Rebalance** when 7 days less 6 hours have passed since the last one (`HORIZON = 7`):
  - retrain M2 v2 (`lab.experiments.picks`: LightGBM LambdaRank, `PARAMS`, the 16 `FEATURES` plus the 3
    `PERP_FEATURES` fund7, basis and perp_share, cross-sectional ranks per day; label the forward 7-day return in
    quintiles per day) on every labelled coin-day more than 7 days before the panel's last day, and score the coins of
    that last day (the last complete UTC day);
  - universe: the scored coins with a USDT perpetual that Binance lists as PERPETUAL and TRADING now, joined by base on
    the perp's latest row (`picks_ls.perp_panel`); the 50 with the highest `adv28` (the perp's 28-day mean quote volume);
  - longs: the 10 best scores; shorts: of the other 40, those whose `fund_past` (funding summed over the last three
    days, missing as 0) is at least 0, the 10 worst scores;
  - 0.5 / 10 of the equity on each name, traded to target at live prices; the cost is 10 bps of the value traded, the
    target less what is held (kept names resized too). Start 10,000 USD, no leverage beyond gross 1.

## How the study replays it

- **Scores.** M2 v2's walk-forward scores (`lab.experiments.picks`: quarterly folds from 2022, 7-day embargo; each
  quarter scored by a model fit on the days before it). The file of 2026-11-10 is frozen on the first run into the
  study's report folder with its sha256 (later runs check it). The v1 scores (2026-10-12) for the PBO family only.
- **Perps.** `picks_ls.perp_panel` (every USDT perp ever listed, delisted ones settle at their last close; daily
  closes, Binance's funding per day, `adv28`, `fund_past`), days up to 2026-06-30 only.
- **Calendar.** `picks_ls.long_short`'s weeks: every 7th scored day from 2022-01-01; a decision at day d's close
  holds the 7 calendar days to d + 7; a week with fewer than 2 x 10 names or 10 short candidates is flat.
- **Daily series.** The ladder deflates daily returns (`metrics.dsr`), so each week is kept as its 7 daily returns:
  each name's close against its entry, ffilled (a delisted perp stays at its last close), and the funding of each day.
  Two ways of booking a week:
  - *backtest* (`long_short`'s): turnover is the names entering or leaving a side at 0.5 / 10 each, the funding of the
    week on the entry notional, the week's last day is the panel's own 7-day return and funding; the 7 daily returns
    compound to `long_short`'s weekly return exactly.
  - *paper* (the paper book's): at each rebalance the drifted book is traded to equal weights (the target less the
    drifted weight of every name, kept names included), funding each day on the notional at the previous close.
- **Differences from the paper book, named and not modelled:** weekly retraining on everything (the paper book)
  against quarterly walk-forward scores (the replay); the perps of history (with delisted ones) against today's
  TRADING list; the fill at the decision day's close against the run's live price at about 05:30 UTC the next day
  (the late case bounds that from the other side); the week's phase (the paper book's weeks start 2026-10-07).

**Check, not judged, before any trial.** The replay in *backtest* mode, on time at a flat 10 bps, compounded per week,
must equal `picks_ls.long_short`'s own weekly returns on the same frozen scores and panel for all 16 variants of the
PBO family below, every week to the last decision day 2026-06-23, to 1e-9; otherwise the study stops and says so
before any trial is registered.

## Windows

- **Judged**: decision days 2024-01-01 to 2026-06-23 (the last holding ends 2026-06-30), the daily returns of those
  weeks.
- **In sample** for the registry's Sharpes: decision days 2022-01-01 (the first scored day) to 2023-12-31.
- **PBO**: in sample and judged days together, 2022-01-01 to 2026-06-23.
- Nothing after 2026-06-30 is read for a judged number. The rule itself was picked on a report reaching 2026-10-07:
  the judged window, and the lockbox from 2026-07-01, were seen before the rule was fixed (below).

## Step 2's rows

- **leak**: T1 has no row for this book. A new row `picks_ls_v2` in T1's weekly leak check (`lab.leak`, the ladder's
  other books): the book's daily choice (longs and shorts) from the raw rows it reads (Binance spot hourly bars, USD-M
  daily bars and funding) of 25 liquid coins over their newest 400 days, through `picks.build_raw` with the perp
  features, `rank_cross_section`, `perp_panel` and the selection above, at the harness's cuts. M2's fit is not in the
  harness (it is refit on every call, as M4's model is held fixed there): a fixed scorer (fixed weights on the ranked
  features) stands in, and the fit's window (labels more than 7 days before the decision day) is a unit test. The
  ladder reads T1's row as for the other books; the study runs the same check once and reports it (information). A
  red row is reported as it is.
- **late**: one close late. The week decided at day d trades on day d - 1's scores, `adv28` and `fund_past`, with day
  d's closes, funding and costs, *paper* mode, the era's costs. Pass: CAGR over the judged days above 0.
- **era**: on time, *paper* mode, the era's costs and the venue's funding. Pass: CAGR above 0.
  - **Costs of their era**, per unit of one-way turnover per name: Binance USD-M's taker 5 bps (`pit_universe_t5.
    PERP_FEE`; the lab has no dated Binance schedule, a proxy said in the results) plus the depth cost of a 1k USD
    market order from T4's hourly row nearest the fill (the latest hour of the decision day,
    `two_leads_t6b.fill_hours`, `depth_matrix`; 500 bps where the hour cannot price it), where T4 has a file; else
    T5's half-spread tier on the perp's `adv28` (`pit_universe_t5.half_spread`). T4 records Binance USD-M's own book,
    the venue the book trades: no stand-in. The paper book's orders are about 500 USD (below 1k).
  - **The venue's funding**: Binance USD-M's, which the paper book books and the panel holds.
- **dsr_all**, **dsr_family**: the DSR (`metrics.dsr`, higher is better) of the late case's daily series at least
  0.95 over R5's whole registry and over the **hand** family, with the run day's registry plus this run's trials
  (the development block below included). Small reported, not judged.
- **pbo**: below 0.2. CSCV (`metrics.cscv`: 16 blocks, every split) over the 16 variants picks_ls_v2 was picked from
  (`picks_ls`'s 8, top and bottom 5 or 10 of the 50 or 100 most liquid perps, with or without paying shorts, on M2 v1's
  scores and on M2 v2's, the "16 variants" of 2f2f9f2), as the pick was made: *backtest* mode, on time, 10 bps,
  Binance's funding, daily.

The tested series (the late case's daily returns over the judged days) goes into `results/picks_ls_v2_step2.json` in
the shape of a book of `results/m4_step2.json` (study, family hand, first, last, late, era, DSRs, PBO, conditions,
`oos_returns`), so the ladder recomputes both DSRs over each day's registry, as for funding_carry (FCS2).

## The ladder's mark

`lab.ops.ladder` gets picks_ls_v2's registration as a retro one: step 1's rows pass only with the mark
"nachträglich" in their text and in the row (the day registered, 2026-12-01, against the book's first number,
2026-10-07), and only when this file was committed on its own before the study's results. It never reads as "pre-
registered before its first number". No other rule of the ladder changes; step 2 needs all its rows as before.

## The band for gate 7

The forward report holds the paper record against a bootstrap band of its backtest's returns. Today it has none for
this book (the approximate band from the old report's CAGR and Sharpe). The band: the rule above as the paper book
books it, *paper* mode, on time, 10 bps, Binance's funding, the judged days' daily returns, stored as the json's
`band`; `lab.paper.forward_report` reads it for picks_ls_v2 when no exported file exists. No band method, horizon or
sentence of the forward report changes.

## Trials

- **Development, counted after the fact: 139**, one block line `hand:pls2:development` (n 139, no Sharpe: it adds to
  N, not to the variance). From git and the reports folders:
  - M2's report (`picks.py`), 10 numbers deflated per run (M2 and 28-day momentum top 5, 10 and 20, M2 top K with the
    regime filter, the decile spread): v1 three runs (before and after the segment fix 40bb05e, 2026-10-12), v2 three
    (2026-10-07, 2026-10-13, 2026-11-10): 60;
  - `picks_ls.py`: v1's first 4 variants and the 3x stress (bf6779e), v1's 8 with the no-paying-shorts rule and the
    stress (8fb02ea), v2's 8 and the stress (2f2f9f2): 23;
  - the model it was chosen over (M3, Pythia-Net, `research/net`): attempt one and the hybrid, 9 rows each counted as
    M2's, and the blend's 6 weights (`ensemble.py`): 24;
  - not traceable: the no-paying-shorts rule's three-day look-back was chosen after seeing the funding drag (8fb02ea
    says so) and no other look-back left a trace; counted as if two more had been tried on all 16 variants: 32.
  None of these is in R5's registry by id. The seed's block `hand:to_c16` (377, backed out of a published bar) may
  hold some of them; it cannot be split, so they are counted again (the conservative side).
- **This study: 19**, each with its in-sample Sharpe (2022-01-01 to 2023-12-31), registered before any judged number:
  `hand:pls2:picks_ls_v2:late`, `hand:pls2:picks_ls_v2:era`, `hand:pls2:band`, and the PBO family rebuilt
  `hand:pls2:pbo:<v1|v2>:<5|10>:<50|100>:<pay|nopay>` (16, old configurations, new numbers, counted again as M4S2 and
  FCS2 did).

158 hand in all. The run writes them to a copy of the registry (`PYTHIA_TRIALS_REGISTRY` in the run's /out), which
T14's merge appends by id into `<data>/trials/registry.jsonl`; the DSRs count them.

## What follows

A pass on every row moves picks_ls_v2 to step 2 (marked nachträglich); a fail leaves it on step 1 with the failing
row and its number. Either is reported as plainly. Nothing about the book, its rule, its cost model or any gate
changes either way.

## What could fool us

- **Not out of sample.** The rule was picked on 2026-10-07 on a backtest from 2022 to then: the judged window and R6's
  lockbox (from 2026-07-01) were both seen. A pass here is the same data again; only the DSR and PBO guard it. The
  only data the rule never saw is the paper record since 2026-10-07.
- **The count of development trials** is a floor of what left a trace plus an allowance; local runs that left none
  cannot be counted.
- **Exposure.** `results/perps_forward_beta.md` explains the forward gain by a short lean; this study measures the
  backtest, not why the paper book made money.
- **The scores** are a rerun of 2026-11-10, not the run the rule was picked on (2026-10-07, overwritten); a quarter's
  scores depend only on the days before it, but the file is not the one that was seen.
- **Costs**: Binance's 5 bps for the whole window is a proxy; T4's depth exists only from its start, the tiers before.
- **Squeezes inside the week, margin and exchange risk** are not modelled, as in the original study.
