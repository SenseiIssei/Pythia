# A plain low volatility rule in place of the M4 model on Hyperliquid (pre-registration)

Registered 2026-12-25 and committed alone, before this study's code and any number of it. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox
from 2026-07-01, not read), the readiness ladder (`lab.ops.ladder`). Code: `lab.experiments.lowvol_hl_small` (written
after this file). Result: `results/lowvol_hl_small.md` and `.json`. Paper only: no book is built, changed or switched
on, nothing a live bot, a wallet or the engine reads.

## Question

Does m4_hl_small's return need the M4 model at all, or does ranking the same coins by their 28-day volatility do?

**Why it should exist and who pays.** Buyers of wild coins pay for the chance of a large win and hold them too dear;
the book shorts those and holds calm ones. A rule without training also has no training noise: leaving out 0.1 % of the
training rows moves m4_hl_small's late Sharpe between 1.23 and 1.75 (`results/m4_bagged.md`).

## What was known before writing: much of the answer

- `results/m4_residual.md` ran nearly this rule on nearly these days: minus the 28-day volatility, 10/10 of the 100
  most liquid Binance perps, rank buffer 50 %, on time, an ideal account. Sharpe 1.81 at 41 bps (1.88 at 15) from
  2024-01-01 to 2026-09-28, but 0.01 (0.08) in 2022 and 2023 and -0.51 in 2023 (-0.45 at 15 bps).
- `results/family_lowvol.md`: the 60-day form made 1.78 to 1.91 out of sample at 41 bps, 0.3 to 0.5 in sample; the
  years from 2024 were the kind this bet likes.
- `results/perps_forward_beta.md`: in the backtest M4 earned what the low volatility book of its universe earned.

**So a pass is to be expected and is no proof.** This period has been read by many studies, the rule's sign and window
were known to have worked in it, and nobody can take that knowledge back. New here is only whether the premium survives
m4_hl_small's exact shape: Hyperliquid's coins, funding, size decimals and 10 USD minimum, 230 USD, one close late.

## The rule: one trial

One trial, family hand, `hand:lowvol_hl_small:vol28`, registered in R5 before the numbers (the run's registry copy).

- **Score:** minus `vol28` of `lab.experiments.xs_daily` (the root of the mean daily realised variance of hourly
  returns over 28 daily bars), on exactly the coin days M4 has a score for.
- **Everything else is m4_hl_small's** (`lab.experiments.m4_step2.m4_run`, `lab.experiments.m4h.simulate`): the 100 most
  liquid Binance perps of the day, of those the ones Hyperliquid lists on the fill day; 10 long and 10 short; a name
  leaves only when it falls out of its side's better half; a new name enters at 5 % of the account, a held one is cut
  back at 10 %; 01:00 UTC fills; sizes rounded to Hyperliquid's decimals, no order under 10 USD unless it closes a
  position; Hyperliquid's hourly funding (Binance's where it has none); 230 USD at the start.
- No other window, count, buffer, filter or account is tried. Gold or pegged coins are not removed if they are listed
  (M4's book does not remove them either).

## Data and checks before the run

- The clean panel cut at 2026-06-30 as `lab.experiments.m4_bagged` builds it (hash 796dcc6ca1d8). Nothing from
  2026-07-01 on is read.
- **Reproduction, a stop.** (a) `m4_bagged`'s step 1: reg7n refit on the frozen panel gives M4L's stored band series and
  M4S2's stored late series; (b) the clean panel has the stored hash; (c) reg7n refit on it gives the stored late series
  of m4_hl_small in `results/m4_bagged.json`; (d) so do the late Sharpes of the three panels with missing rows. Each
  within 1e-9 a day (Sharpes 1e-9). Otherwise the run ends without a number of the rule.
- **Leak check on the score, a stop.** `lab.leak.check` on the score from the panel's daily rows (shuffled, shifted,
  missing and cut after t); the score rebuilt from the daily variances must equal the panel's `vol28`. The panel's own
  builder is checked weekly (T1).

## Judging

Decision days 2024-01-01 to 2026-06-28 (910), one close late (day t trades on t-1's score), at the costs of the era
(M4S2: Hyperliquid's taker of the period plus T4's 1k depth cost, the spread proxy where no depth file exists). Pass
only when all four hold:

1. **late Sharpe at least 1.23**, the lowest of the model's four panels;
2. **mean daily return above 0 at flat 20 bps a side** in place of the era's costs (funding stays);
3. **2024, 2025 and 2026 to June 28 each above 0**: the compounded return of the year's decision days, era's costs;
4. **the 230 USD account never under 200 USD for more than 30 days in a row**: its value after each day at the era's
   costs, nothing paid in.

A pass proposes a paper twin of m4_hl_small with its own registration, nothing more. A fail ends the idea: no other
window, count, filter or account follows.

## Reported beside, judging nothing

- the overlap of the 20 names with M4's (same coin, same side, ideal accounts, one close late, as `m4_bagged` counts
  it), against each of M4's four panels;
- the names kept when 0.1 % of the rows are missing: the rule has no training rows, so the same three draws of missing
  coin days (`m4_bagged.drop_rows`, panels 1 to 3) are taken out of the daily variances instead. `vol28` is then the
  mean of the last 28 rows still there, and a missing day keeps the day before's. Universe, prices and funding stay. The
  median over all days and six pairs of panels, beside M4's 16 of 20;
- turnover, costs, funding, the worst drawdown, orders wanted, sent and under the minimum, the names held most;
- the return left after BTC: the daily late return regressed on BTC's return over the same holding day, the intercept a
  year with its standard error, the beta, and the Sharpe of the return less beta times BTC;
- the DSR over R5's whole registry and over family hand (bar 0.95);
- the same figures of the single M4 on the clean panel, where they exist, for comparison.

The in-sample Sharpe for the registry (2022 and 2023, one close late, every coin, Binance's funding, as `m4_bagged`) is
computed first and registered before any judged number. The 20 bps run and the missing rows are the same configuration
and no trials of their own. Declared in `lab.ops.trial_audit` with the code.
