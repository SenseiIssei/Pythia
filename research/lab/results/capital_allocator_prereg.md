# K1: the capital allocator, pre-registration

Pre-registered 2026-12-01, before its code and before its first run. The owner's decision of 2026-12-01: he agrees
once to a fixed rule, after which Pythia moves real money into and out of books on its own, within hard limits that
live in code; raising the budget needs a short confirmation from him each time. This page is that rule. A change to a
number here is a change to the constants in `research/lab/lab/ops/capital.py` in the same commit, with a new date.

The allocator reads what A4 already hands over (`<data>/promotions/live_ready.json`, ladder step 4 passes only,
`results/ladder_promotion_a4_prereg.md`) and today's ladder (`reports/ladder/latest.json`). It decides how many EUR
each book may trade with, and when a book loses its money again. It does not choose strategies, compute performance
numbers or register trials: it adds no trial to R5.

## Modes

- **paper** (the default, and the only mode until the owner writes the ack below): the allocator decides as if it were
  live and writes what it would have done (`<data>/capital/journal.jsonl`, `reports/capital/latest.json` and `.md`).
  Nothing is armed, signed or sent; no executor reads its output.
- **live**: only while `/etc/pythia/capital.ack` holds the line `I accept that I can lose all of it` and a line
  `date=YYYY-MM-DD` not in the future. Then it also writes each funded book's `<book>/live/allocation.json` (the USD
  the executor may size on) and sets `<book>/live/GO_FLAT` for a book it withdraws. The executor's own gates
  (`lab.paper.hl_live`: its env, its ack, 250 USD, 2x gross, the -20 % stop) stay as they are, and it refuses to send
  without an allocation.

## The rule

1. **Budget.** `<data>/capital/settings.json` `budget_eur`, 50 EUR when missing (the owner's rule of 2026-12-01: every
   real-money start at 50 EUR, at most 100). It can only rise through the raise in rule 6; never above
   `CEILING_EUR` = 1,000 EUR (above that is a code change). EUR to USD at the Kraken mid the lab already records, else
   the last ECB fixing (`lab.exec.alpaca_paper.eurusd`).
2. **Eligible.** A book is eligible when all hold: it is in `live_ready.json`; it stands on step 4 or higher on today's
   ladder; it has an executor (`EXECUTORS`; today only `m4_hl_small` on Hyperliquid through `lab.paper.hl_live`); its
   minimum capital fits (rule 3). A book that fails one is listed with the reason, never funded.
3. **Minimum capital.** From the book's newest journal row: `MIN_ORDER_USD * held / gross`, with `held` the number of
   positions and `gross` the long plus short exposure as a share of equity, times `MIN_MARGIN` = 1.25 for drift
   between rebalances. Hyperliquid's `MIN_ORDER_USD` is 10 USD. A row without these columns: not eligible (fail
   closed). For `m4_hl_small` today (20 positions, gross 0.88) this is about 284 USD, so it cannot run on 50 EUR;
   the allocator says so instead of trading a version of the book the paper record never ran.
4. **Start.** Eligible books, ordered by ladder step (higher first), then by the lockbox date (older first), then by
   id, each get their minimum capital (rounded up to the next 5 EUR) while the budget lasts. What is left stays
   unallocated. A book never starts on more than its minimum.
5. **Withdraw.** A funded book's allocation goes to 0 (paper: noted; live: `GO_FLAT` in its live folder) when any
   holds, checked once a day:
   - its ladder step falls below 4;
   - its live value is 20 % or more below its peak since funding (`STOP_FROM_PEAK`), or the executor's own stop fired;
   - after `GAP_MIN_DAYS` = 14 days funded, its live return minus its paper book's return over the same days is below
     `-GAP_PP` = 5 points;
   - the executor's reconciliation drift is above `DRIFT_MAX` = 10 % on 3 days in a row;
   - its step 5 condition `failed` (two failed swaps in a row) fails on the ladder.
   A withdrawn book is not funded again by this rule; the owner can clear it (`<data>/capital/state.json`).
6. **Growth and raise.** After `GROW_DAYS` = 60 days funded with positive live P&L and none of rule 5 hit, a book may
   double its allocation from the unallocated budget. When the budget is fully used and a book meets this, the
   allocator proposes once to double the budget (Telegram, category trades). The raise applies only when the owner
   writes `/etc/pythia/capital-raise.ack` with `budget=<EUR>` and `date=YYYY-MM-DD` (not in the future, at most twice
   the current budget, at most the ceiling). The allocator never raises its own budget.
7. **Profit sweep.** When a funded venue account is worth more than its allocation by 25 % and by at least 20 EUR, the
   allocator proposes taking the excess back to the owner's own wallet (an API wallet cannot withdraw; the owner moves
   it). A proposal at most once a week per venue.
8. **Reporting.** One Telegram card when an allocation changes, a withdrawal fires, or a raise or sweep is proposed.
   The step 5 record the ladder reads (`reports/execution/latest.json`: start, cap_eur, top-ups, reconcile mismatches,
   drift) is written for each funded book from the executor's files in live mode only.

## What is not decided here

Which strategies exist, pass or fail: the ladder's. The execution quality numbers (swap costs against the model) need
fills read back from the venue; until the executor writes them, step 5's `costs` condition stays failing, as it should.

No number. No trial.
