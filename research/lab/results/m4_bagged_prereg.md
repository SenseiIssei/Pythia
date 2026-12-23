# M4 as an average of ten refits: does bagging remove the model's sensitivity to tiny data changes? (pre-registration)

Registered 2026-12-23 and committed alone, before this run's code and any number of it. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox
from 2026-07-01, not read), the readiness ladder (`lab.ops.ladder`). Code: `lab.experiments.m4_bagged` (written after
this file). Result: `results/m4_bagged.md` and `.json`. Paper only: no running book, stored model, band, cost model or
gate changes, nothing a live bot, a wallet or the engine reads.

## Question

M4's score is one LightGBM walk-forward (reg7n). Is the mean of ten refits on resampled training days stable where the
single one is not? Judged first on stability, only then on return.

**Why it should work and who pays.** The premium is M4's own (holders of volatile, crowded perps overpay,
`results/m4_residual.md`). Bagging adds no premium, it should remove estimation noise: 8 cells of about 50 million
moved m4_perps' Sharpe by about 0.4 (`results/xs_daily_leak_fix.md`), about 2 of 20 names change at any retrain
(`results/m4_repairs.md`). Closest in the catalog: family_ensemble and blend_study mix different strategies; this
averages one model.

## What was known before writing: a first attempt failed

This is the second attempt at the same task. The first ran on 2026-12-23 and was thrown away by the host because it
had changed a file outside its task; its code, seeds and tables are gone. Its report is left and was read before this
text. It said **failed**: median overlap 17 of 20 for the bag against 16 for the single model (18 needed); range of the
late Sharpe over the four panels 0.44 against 0.66 (m4_perps) and 0.43 against 0.52 (m4_hl_small), half needed; mean
late Sharpe 0.92 against 0.94 and 1.45 against 1.47; above 0 at 20 bps. So this run is not blind. The rules are the
task's, unchanged; where the task leaves a definition open it is fixed below, without knowing how the first attempt
fixed it. New seeds are a second draw, and a second draw must not rescue a failed rule: **the idea passes only if this
run passes too and the first attempt had, which it did not. If this run passes, the result is "not settled, the two
draws disagree", and nothing is proposed.** What this run is for is the record: the numbers, the code and the tables.

## Data

- M4L's frozen panel 36774aa37afa (`<data>/lab-cache/m4l_panel.parquet`, cut 2026-06-30), read only.
- The clean panel as `lab.experiments.xs_daily_leak_fix.clean_panel` makes it from the frozen one, with the perp
  history cut at 2026-06-30. The stored clean panel 323ec629e5d4 was not kept, so it is rebuilt; its hash is reported.
- The scores' walk-forward is T6b's reg7n (`two_leads_t6b.reg7n_scores`): quarterly folds from 2022-01-01, 8 days
  embargo, `xs_daily.REG_PARAMS`, unchanged.
- The books are M4S2's (`lab.experiments.m4_step2.m4_run`): m4_perps (10/10 of the 100 most liquid perps Kraken
  Futures lists, rank buffer 50 %, ideal account) and m4_hl_small (Hyperliquid's coins, 230 USD), judged on the 910
  decision days 2024-01-01 to 2026-06-28, one close late, at the costs of their era.

## Step 1: reproduce the stored single model

reg7n is refit on the frozen panel. It must give M4L's stored band series of both books (on time, `band_check`) and
M4S2's stored late series on that panel (`results/xs_daily_leak_fix_old.json`) within 1e-9 a day. Otherwise the run
stops. The restated series in `results/m4_step2.json` belong to the lost clean panel and need not come back; the
difference on the rebuilt panel is reported.

## Step 2: the bag

Ten fits. Fit m (0 to 9) of fold f trains on a random 80 % of the distinct training days of that fold, drawn without
replacement by `numpy.random.default_rng([20261223, m, f])`; all coins of a drawn day are in. LightGBM's parameters and
its own seed stay as they are. Each fit's scores are ranked per day over the scored coins (0 to 1, ties averaged) and
the ten ranks averaged. Everything after the score (universe, buffer, costs, one close late) is the single model's.

## Step 3: the perturbed panels

Four panels: the clean one (0) and three (1 to 3) that each miss a random 0.1 % of the training coin days (rows with a
7-day label, over all folds), drawn without replacement by `numpy.random.default_rng([20261223, 1000 + p])`. The
missing rows leave the training of every fold; the days that are scored, prices, funding and universe stay, so only the
model can differ. The bag draws the same days on every panel, as a book with fixed seeds would. Single and bag are fit
on each.

**Time rule.** One single fit of the last (largest) fold is timed first with `OMP_WAIT_POLICY=PASSIVE` under the heavy
lock and scaled to all fits by their training rows. Over 2.5 hours in all: five fits a bag (m 0 to 4). Decided and
written down before any score is looked at.

## What is reported

Per book, for single and bag:
- **Name overlap** between two panels on a day: the coins held on the same side in both, of 20, by the rule's ideal
  account on the book's coins, one close late (m4_hl_small also in the ideal account, so the 10 USD minimum does not
  blur the names). The book decides every day, so every judged day is a rebalance day. The median over all days and the
  six pairs of panels; the mean beside it.
- **Late Sharpe** on each panel at the era's costs; its range (highest less lowest) and mean over the four.
- **Turnover** a day (the sum of the traded weights) and the yearly return at the era's costs and at flat 10 and
  20 bps a side in place of them.
- On the clean panel, as the ladder reads it: DSR over R5's whole registry and over the book's family (bar 0.95), PBO
  (bar 0.2) as the highest over the families the rule went through: M4S2's 18 funding-aware books plus the bagged one,
  for m4_hl_small also M4H's k 3, 5 and 10 plus the bagged one. These are read, not judged.

## Decision rule

A book passes only if all four hold:
1. the bag's median overlap is at least 18 of 20 and above the single model's;
2. the bag's range of the late Sharpe is at most half the single model's;
3. the bag's mean late Sharpe is no more than 0.1 below the single model's;
4. the bag's yearly return at 20 bps a side is above 0 on every one of the four panels.

The run passes only if both books pass. A fail ends the idea: no other share, number of fits, seed or averaging is
tried. A pass could at most have proposed a separately registered forward shadow; see above for why not even that here.

## Trials

Two trials: `hand:m4_bagged:m4_perps` and `small:m4_bagged:m4_hl_small`, one in family hand, one in family small.
The registry already holds both ids from the first attempt, with its in-sample Sharpes (0.68 and 0.71); the first line
of an id counts, so this run adds no row. The same two configurations are measured again, nothing is picked. The run
still offers them to its registry copy before any number of the judged days. Declared in `lab.ops.trial_audit`.
