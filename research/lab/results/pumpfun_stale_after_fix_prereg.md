# Stale pool state fills after the fix: why the paper shadow still fills on an old state. Pre-registration

Registered 2026-11-30 and committed before any number of this study was computed. On the review of 2026-10-27
(`results/review_2026-10-27.md`, sections 2 and 3), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox
from 2026-07-01; every row here is lockbox era, forward paper), R7's band (as `lab.ops.ladder` reads it), P1's taint
rule (`realistic.tainted`), G1 (`results/pumpfun_gap_reconcile_g1.md`, `reconcile_g1.stale_fill`), the pool state fix
(`results/pumpfun_pool_state_fix.md`, commits 1dc8aa2 and 60f30a9), the creation gap (`results/pumpfun_creation_gap.md`)
and the record's coverage (`reports/pumpfun_rt/coverage.md`). Paper only: nothing a live bot, its rules, sizing,
wallet, keys or caps read changes; the live service and its recorder path are not touched.

Numbers seen before this file: the fix's result (768 ledger rows from 2026-11-16 on on which G1's rule holds; P_pool0_10eur
166 stale rows, +9.10 SOL; G1's +26.1 % against +2.8 %), the ladder's P_pool0 (band -0.4 % to +3.0 % a trade, 62 days
to T8's power), `coverage.md` as rendered on 2026-11-30, and the times of the ledger's restart rows (the collector,
and with it the shadow, starts again every few hours; its first start after commit 60f30a9 of 2026-11-16 06:36 UTC
is about 08:03 UTC that day). No fill price, stale count or P&L of this study was read before this file.

## What counts as stale

G1's rule unchanged, as the fix used it for its keys (`pool_fix.ledger_stale`): `reconcile_g1.stale_fill` on a closed
ledger row of the fix's 40 books (`pool_fix.books`), restart rows and P1's tainted rows out: the coin's first pool
read (receive time, slot) came after a pool trade of an older slot and before the landing, and no pool trade came
between the read and the landing plus `realistic.FILL_WAIT_MS`. The reads and pool trades are the record's
(`<data>/pumpfun_rt/other` kind pool_state, `<data>/pumpfun_rt/amm`).

This rule says where an old engine would fill on the trade's state; it does not say where the row did fill. A row of
an engine with `fresh_pool` that took the read meets it as well. So each stale row is read once more, by its price:

- **On the trade's state**: the row's entry price is nearer (in log) to the price the engine's pool buy
  (`curve.pool_buy` on the row's stake, the coin's pool fee) gives on the state after the last pool trade before the
  read than on the read's reserves (`pb`, `curve.effective_quote(pq, vq)`).
- **On the read's state**: the other way round.
- **Undecided**: the two prices differ by less than 1 %, or the row has no stake or entry price.

Only rows on the trade's state are fills on a stale state. The count of G1's rule is shown next to it.

## The window

Signals from 2026-11-10 00:00 UTC to 2026-11-29 24:00 UTC (the last full UTC day). Before: to the collector's first
start after commit 60f30a9 (2026-11-16 06:36 UTC), read from the ledger's restart rows (the shadow loads the code at a
start; when the host deployed between the commit and that start is not on disk). After: from that start. Per UTC day
and per book: closed rows, rows under G1's rule, rows on the trade's state, on the read's state, undecided, and the
P&L of the rows on the trade's state.

## The questions and the causes

1. Does any row after the first start that loaded the fix fill on the trade's state? If none: the fix works, and the
   rows after the deploy are rows the readers skip although they filled on the read (cause: the readers' list).
2. If rows still fill on the trade's state after the deploy, which of three:
   - **(a) old code**: no row after the deploy fills on the read's state (no sign of the fix in any row), the same
     rate on the trade's state before and after. The result names it with the evidence and what the owner must
     deploy; nothing changes.
   - **(b) a path the fix misses**: some rows after the deploy fill on the read's state (the code runs) and the ones on
     the trade's state share a path: the read reaching the shadow after the fill (its handover on the chain clock),
     the read without a slot or with a slot not above the trade's, a pool read of another pool, a book type outside
     `sim.Engine.pool_state`'s reach (E1, R2, P3), the coin held for its creation (`live.Hold`). Each candidate is
     counted on the rows on the trade's state against the rows on the read's state. The named one gets a failing test
     from one real ledger row, then the fix in the lab's paper simulator (`lab/pumpfun_rt`, off the live service's
     path), red before and green after.
   - **(c) a recorder gap**: no read was in the record before the fill (none is, for a row under G1's rule, so this
     covers rows not under it): counted for completeness as rows whose coin's first read came after its fill.
3. The P&L the rows on the trade's state carry per book, and P_pool0's ladder record (`ladder.pf_entries`,
   `pf_record`: entries, mean, R7 band) with and without them, next to the record the readers give today (without
   the fix's keys).

## What changes

If the cause is the readers' list (question 1) or (b): the code and the readers named above, with tests; the keys
file of the fix (`results/pumpfun_pool_state_fix_rows.json`) is not rewritten by this study. If (a): nothing.

## Trials

None. The study counts rows and restates no book under a new rule; it picks no variant and fits nothing. R5's
registry does not change; family none. The record of P_pool0 with and without the rows is the ladder's own number,
already counted there.
