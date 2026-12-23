# m4_empty_day: m4_perps and the two Hyperliquid books on a day without candidates, the plan

Written on 2026-12-23, before the change exists. The owner said yes to it after `results/m4_repairs.md`, which reported
the gap. Covered: code, tests, texts, one local commit. Not covered: a push, a deploy, a running book or its state.
**0 new trials**: no rule, parameter or coin set is chosen, and no performance is computed.

## The gap

m4_perps, m4_hl_small and m4_hl_5x5 step back at most two days for a day with 20 scoreable perps. With none in reach
they go on with an empty list: the target is empty, they close every position, journal it as a normal day and end "ok".
m4_perps then publishes an empty signal, and `hl_live`, if armed, would read an empty book and close the account.
The same happens when the exchange's own list leaves fewer than k coins a side. It has not happened yet.

## The rule

- Fewer than 20 scoreable perps after the step back, or fewer than 2k of them listed on the book's exchange (20 for
  10/10, 10 for 5/5, the number below which `buffer_target` returns nothing): the book keeps what it holds. No fill, no
  journal row, no state, no orders file, no signal, exit 0. The next complete run marks the whole time since the last
  one and books its funding, as after any missed day.
- An intended close still happens: with GO_FLAT set or the book already stopped, the Hyperliquid books run as before.
- m4_hl_small takes its day from `m4_ls.last_complete`, as m4_perps does, in place of its own copy of the loop.
- **Seen, not silent:** the health report gets the lines "paper m4_perps", "paper m4_hl_small" and "paper m4_hl_5x5",
  red without a row for today. No exit code: three failures in a row would start the server's care script.

## Proof

1. Tests with synthetic rows, red on the old code: three days behind and too few listed coins leave state, journal,
   orders and signal untouched; GO_FLAT still closes; a day with candidates gives the same result as before.
2. `hl_live` on a book that did not run today: it sends nothing new and starts no close (its own `book_problem`).
3. Dry runs on the server on copies of the state: the same picks, orders and equity rule as today's code.
4. `hl_live`, `hlp_live`, `cb_live` and `hl_dryrun` byte for byte unchanged; they import with the new code.
5. The full lab tests and the catalog check.
