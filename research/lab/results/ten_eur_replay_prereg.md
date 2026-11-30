# The P3 and R2 pump.fun books replayed without the stale rows, and the weekly paper line: pre-registration

Pre-registered 2026-11-30, before the code that replays and before its first run. From the review
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`),
R6's windows (the books trade forward from their deploy, all of it in R6's lockbox era from 2026-07-01; no back test),
P3 (`results/ten_eur_p3_prereg.md`), R2 (`results/pumpfun_smallwallet_r2_prereg.md`), the pool state fix
(`results/pumpfun_pool_state_fix.md`), W2 (`results/weekly_capital_line_prereg.md`) and W3
(`results/weekly_paper_line_prereg.md`). Paper only: nothing a live bot, its sizing, a wallet or the engine reads
changes.

## Why

`reports/pumpfun_rt/realistic.json` of 2026-11-30 shows P_pool0_10eur at -3.468 SOL from a 0.109 SOL start, no top-up,
half the wallet a trade, one open; R2's P_pool5_top30t_sw10o2n at -0.320 SOL. A wallet that stakes a share of itself
cannot fall below 0. The cause: `realistic.ten_status` and `small_status` take the collector's wallet (state.json, the
book as it ran, the stale rows in it) and subtract the stale rows' P&L afterwards (`less_stale`, +9.10 SOL of 166 rows
for P_pool0_10eur). The stale winners were staked by a wallet that had compounded, and every later stake grew with
them: without them the book stakes less from then on, so their P&L cannot just be taken off the end.

The weekly page of 2026-11-29 says "Papier nach der Kapital-Regel: +34.237,14 EUR im Monat", +34,251.51 EUR of it
from P_pool0_10eur, whose band per entry starts at -1.0 % and P2's gap is +8.8 points. `weekly.paper_month` stakes P3's
share of the wallet now where that is under the cap; at -3.468 SOL that stake is negative, and the negative edge times
the negative stake gives money. Under W2's step 5 a discounted lower end not above 0 is "keins".

## The replay rule (P3's three books and R2's three)

1. **Rows.** The book's closed paper ledger rows (`<data>/paper/pumpfun_rt/ledger.csv`) without restart rows, without
   P1's tainted rows (`realistic.tainted`) and without the stale rows (`realistic.stale`), all dropped before any
   sizing, not subtracted after; and the book's failed buys (`failed.csv`). Both counted.
2. **Order.** By time: a trade's buy at its landing (`land_ms`, else `signal_ms`), its close at `exit_ms`, a failed buy
   at its landing (else its signal); at the same time closes first.
3. **Sizes from the replayed wallet.** At each buy the book's own fixed sizing on the replayed wallet
   (`PaperWallet.limits`, as the collector sizes it: P3 half the wallet, one open, the brake on, floor 0, the rent;
   R2 as picked), its brake and proof count from the replayed trades. The buy is paid when the stake is above 0, a
   slot is free and the wallet can pay stake, reserve and (P3) the rent with its slippage room; else the row is not
   paid and counted. A kept trade's P&L is its ledger return (its P&L over its stake, its fees and any lost rent in
   it) times its replayed stake. A failed buy's fee is booked when the book could have paid that buy then.
4. **No top-up for P3, R2's own.** A P3 wallet is never topped up: one that cannot pay a trade with nothing open stops
   and every later row is not paid. An R2 wallet tops up to its start when it cannot pay with nothing open, as the
   collector does (R2's books run so since their deploy), counted as top-ups.
5. **Never below 0.** A loss larger than what the wallet holds is cut to it.
6. **What is left out.** Positions open at the report are not in the ledger and not in the replay: the wallet is as
   of its last closed trade. The stake's own price impact is the ledger's at the old stake, not recomputed.

The numbers then: the wallet (start, top-ups and every replayed result, held rent counted as the wallet's), the paid
trades, P3's mean, median and band (`ten_stats`, its 2,000 draws, seed 0) over the paid trades with their replayed
stakes, P3's gate unchanged. The tables of `realistic.md`, `realistic.json` (`ten`, `small`), the paper books and the
ladder read them.

## The weekly paper line

W3 unchanged but for the pump.fun 10 EUR books, by W2's step 5: a book whose band's lower end per entry minus P2's
gap is not above 0 is "keins" and adds 0 EUR; so is a book whose wallet is at or below 0 or cannot pay a trade (no
trade a month). They are named with why, not added. The paper books keep W3's rule (a figure below 0 added as it is).

## What counts as fixed

On today's data: no P3 or R2 book with a wallet below 0; each replayed wallet equals its start, top-ups and the sum of
its paid rows' replayed P&L; the weekly paper line agrees with the capital rule (expected: no pump.fun book adds
money); `realistic.md` and the ladder render. Shown, not judged: the replay with the stale and tainted rows kept,
next to the collector's wallet. Tests fail before the fix and pass after: a short ledger with one stale winning row
in the middle and the replayed wallet; a band below 0 after the gap giving 0 EUR; a negative or unpayable wallet
adding nothing.

## Trials

None. The replay restates the books P3 and R2 registered, with their rules fixed there; it picks no variant and fits
nothing. The weekly line is W2's arithmetic. R5's registry does not change; family none. No performance number is
written here.
