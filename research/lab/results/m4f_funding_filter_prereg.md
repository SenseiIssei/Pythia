# M4F: a funding filter for M4's legs, a new trial family. Pre-registration

Registered 2026-12-01 and committed before any number below was computed. Approved by the owner on 2026-12-01 as one
exception to the rule of 2026-11-17 (Pflege und Messung): one family, counted in full, raising the bar for everyone.
While scoping I looked only at which inputs exist on the data folder (M4L's frozen panel
`<data>/lab-cache/m4l_panel.parquet`, sha256 36774aa37afa, and reg7n's score cache under that hash; Hyperliquid's
hourly funding in `<data>/free/hyperliquid/funding.parquet`, 33 coins from 2023-05-12, and in
`<data>/free/perps_all/hyperliquid/funding/`, 235 coins, the record M4L's band pays; the panel's columns `fund1` and
`fund7`), at M4S2's stored record of m4_hl_small (`results/m4_step2.json`) and at the registry's counts (7,477 in
R5: small 1,930, hand 2,368). I computed no return, Sharpe, funding sum, quantile or PBO.

Why: m4_hl_small paid funding of -3.1 % in 32 days on paper (about -38 % a year against -10.4 % in its backtest),
mostly from shorts in the sell-off of 2026-11-10 to 11-12 (`results/m4l.md`, the M4 notes in `reports/forward`).
picks_ls already skips shorts whose 3-day funding is negative (posted 2026-10-07, post hoc, never tested out of
sample). Builds on the review of 2026-10-27 (`results/review_2026-10-27.md`, sections 2 and 3), R5's registry
(`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01
to 2026-06-30, lockbox from 2026-07-01) and the readiness ladder (`lab.ops.ladder`). Code:
`lab.experiments.m4f_funding_filter` (written after this file), tests `tests/test_m4f_funding_filter.py`. Results:
`results/m4f_funding_filter.md` and `.json`. Nothing in this file may change once a result exists.

**A new variant, not a change.** Each variant is named `m4f_<name>`, gets its own trials and never replaces
m4_hl_small's rule, record, band or ladder row. Paper only: nothing a live bot, a wallet, the engine or a paper book
reads changes; no book is started, whatever the answer.

## Question

Does dropping the M4 names whose recent funding works against their side raise m4_hl_small's net return on the
validation days, after funding, fees and slippage, late and on time?

## The base rule (m4_hl_small, unchanged)

M4H's judged cell as M4S2 tested it (`results/m4_step2_prereg.md`): reg7n 10/10 among the 100 most liquid perps
Hyperliquid lists on the fill day, the 50 % rank buffer, a 230 USD account with Hyperliquid's size decimals and its
10 USD minimum, 01:00 fills, Hyperliquid's hourly funding over the holding period (Binance's where Hyperliquid has no
record). In sample on Binance's universe with Binance's funding, as M4H and M4S2 registered.

## The signal: 3-day summed funding, known at the decision

For coin i on decision day d (the panel's close, 00:00 UTC of d + 1; the fill is at 01:00):

- **Hyperliquid's own hourly funding where the lab holds it**: the sum of the hourly rates settled in
  (d + 1 00:00 - 72 h, d + 1 00:00], from `<data>/free/hyperliquid/funding.parquet` where it has the coin, else from
  `<data>/free/perps_all/hyperliquid/funding/<coin>.parquet`; used when that window holds at least 48 hourly rates;
- **Binance's elsewhere**: the panel's `fund1` (the funding settled over day d) summed over d - 2, d - 1 and d.
- **By period**: in sample (2022-01-01 to 2023-12-31) Binance's for every coin, as the base rule's in-sample funding;
  on the validation days Hyperliquid's where the window is held, Binance's elsewhere; the results give the share of
  the filter's decisions taken on each source by year.

Shorts pay when funding is negative, longs pay when it is positive.

## The three variants (no fourth)

The threshold X is fixed by a rule on the in-sample window only, before any validation number: over the in-sample
decision days, the candidates of a side are the 10 lowest scored (short) and the 10 highest scored (long) names of
each day's 100 most liquid (Binance's universe), with their 3-day Binance funding;

- `X_short = max(0, -q10)`, q10 the 10th percentile of the short candidates' 3-day funding;
- `X_long = max(0, q90)`, q90 the 90th percentile of the long candidates' 3-day funding.

So in sample about one candidate in ten is dropped per side (no X is searched; 10 % fixed here). Where a percentile
lies on the side's own favour, X is 0 and the rule is picks_ls's (no short with negative funding, no long with
positive).

- **`m4f_short`**: no short whose 3-day funding is below -X_short.
- **`m4f_long`**: no long whose 3-day funding is above +X_long.
- **`m4f_both`**: both.

A filtered name is neither entered nor kept on that side: a held name failing the filter leaves at the fill, and the
side fills up with the next best ranked names that pass, as the buffer does (m4h.targets otherwise unchanged; the
universe of the 100 most liquid and the ranks do not change). A funding-netted rank is left out: reg7n's score is a
rank, so netting funding needs a weight between the two, and choosing it would be a search.

## Windows, cases and costs

- **In sample** (registry Sharpes, X, PBO): decision days 2022-01-01 to 2023-12-31, Binance's universe and funding.
- **Validation** (judged): decision days 2024-01-01 to 2026-06-28 (910 days; the last holding ends 2026-06-30),
  Hyperliquid's coins and funding as the base rule. **The lockbox (from 2026-07-01) is not read**, not even once:
  this study does not judge on it. The sell-off of 2026-11 lies after it; only the paper books' forward record
  shows it.
- **Inputs**: M4L's frozen panel (cut at 2026-06-30, checked against its hash), reg7n's cached scores, M4S2's costs.
- **Two cases**, as M4S2: one close late (day t trades on t - 1's score and t - 1's funding signal; the liquidity,
  listing, marks, funding paid and costs of day t) and on time; both at the **costs of their era**: Hyperliquid's
  taker of the period (2.5 bps to 2023-12-31, 3.5 bps to 2025-04-30, 4.5 bps after) plus T4's depth cost of a 1k USD
  order at the fill hour, DT1's spread proxy where no depth file exists (`m4_step2.era_cost`). The tested series is
  the late case at the era's costs.

## Checks first (no trial before they pass)

1. The base rule on time at the band's costs (M4L) equals the stored band series `m4h_judged.parquet` day by day
   (1e-9), as M4S2's band check.
2. The study's own simulation with no filter equals `m4h.simulate` and M4S2's stored late series of m4_hl_small
   (`results/m4_step2.json`, `oos_returns`) to 1e-9.

If either fails, the run stops and says so before any trial is registered.

## What is reported per variant and the base rule

On the validation days, late and on time at the era's costs: gross (price) return, funding paid (long leg and short
leg apart), fees and slippage, net, each a year as a share of equity; Sharpe, CAGR, maximum drawdown, Sharpe by year,
one-way turnover a day, the mean number of positions held. The same rule on a 50 USD and a 100 USD account (size
decimals, the 10 USD minimum) for **positions only**: the mean number held and the share of wanted entries sent; no
return of those accounts is computed for a result or registered (they are not trials). In sample: the Sharpes, X and
the share of candidates dropped.

DSR (`metrics.dsr`) of each variant's tested series over R5's whole registry and over the small family, with this
run's trials; PBO by CSCV (`metrics.cscv`, 16 blocks, every split) over the four late series at the era's costs
(the base rule and the three variants), in sample and validation days together, as M4S2's M4H family.

## The pass rule (for a proposal only)

A variant passes when all hold on the validation days:

1. its net Sharpe is above the base rule's, late and on time (both at the era's costs);
2. its net CAGR is above the base rule's, late and on time;
3. it pays less funding a year than the base rule, late;
4. the PBO over the four is below 0.2 (the ladder's bar).

The DSRs are reported, not part of this rule: a paper book starts on step 1, and step 2 (DSR at least 0.95) is the
ladder's own judgment later. If more than one passes, the proposal is the passing variant with the highest in-sample
late Sharpe (never the best validation number). A pass is a **proposal** of a separate paper book `m4f_<name>`
next to m4_hl_small, written in the results; it is not started, the owner decides. A fail is a valid result and is
reported as plainly.

## Trials (6)

Each a line of R5's registry with its in-sample Sharpe, registered before any validation number:
`small:m4f:<short|long|both>:<late|era>` (family small, as M4H's, M4L's and M4S2's trials for m4_hl_small). The base
rule is not counted again: its late and era series are M4S2's `small:m4s2:m4_hl_small:late` and `:era`, checked equal
above. 6 small. The run writes them to a copy of the registry (`PYTHIA_TRIALS_REGISTRY` in the run's /out), which
T14's merge appends into `<data>/trials/registry.jsonl`; the DSRs are computed over that copy.

## What could fool us

- The validation days are the window reg7n was picked and judged on (m4_funding, m4_residual, M4H, M4L, M4S2): a
  better variant here is the same window again. The DSR and the PBO are the guard.
- The filter's reason is a loss in the lockbox's aftermath (November 2026), seen before this registration: the idea
  is post hoc, which is why X comes from 2022 to 2023 only and the lockbox stays closed.
- Hyperliquid's funding history starts 2023-05 and covers fewer coins early; the signal falls back to Binance's
  there, named by year.
- Binance's book stands in for Hyperliquid's depth; Hyperliquid's fee switch dates are assumed to the quarter.
