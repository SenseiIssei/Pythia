# m4_empty_day: no more selling everything on a day without candidates (2026-12-23)

Plan: `results/m4_empty_day_prereg.md` (12a8f94, before the change). **0 new trials**, no rule changed, no running book or
file on the server touched. m4_ls got its guard in `results/m4_repairs.md`; this is the same for the three other M4 books.

## What changes

When Binance's files are three days behind, or the book's exchange lists fewer than k coins a side, there is nothing to
choose from. Until now that read as "hold nothing": the book closed every position and ended "ok".

| | before | now |
|---|---|---|
| m4_perps | sells all, publishes an empty signal | keeps its positions, no row, no new signal |
| m4_hl_small, m4_hl_5x5 | sell all, write the closing orders | keep their positions, no row, no orders |
| `hl_live`, if armed | would have followed and closed the account | sends nothing new that day ("the paper book last ran on ...") |
| the engine | an empty target | the last signal stays valid for 36 hours, then the engine holds still |

- The next complete run books the price move and the funding of the whole time, as after any missed day.
- With `GO_FLAT` set or the book stopped, the Hyperliquid books still close.
- The -20 % stop of a Hyperliquid paper book is not checked on such a day. The live account's own hourly watch does not
  depend on it.
- One shared function, `m4_ls.too_few`. m4_hl_small now takes its day from `m4_ls.last_complete` in place of its own copy.

**Visible:** the health report gets "paper m4_perps" (from 06:00 UTC), "paper m4_hl_small" and "paper m4_hl_5x5" (from
07:00). Red without a row for today, posted after two hourly runs. The job itself does not fail, so the care script does
not start. These lines need `deploy_ops`; the guard itself needs `deploy_lab`.

## Checks

- **Tests:** 21 new ones. On the old code 7 fail, among them all six "nothing to choose from" cases; on the new code all pass.
- **Same decisions on a normal day.** Old and new code side by side on the server, on copies of the books' state:
  m4_perps and m4_hl_small equal in every field of the row. m4_hl_5x5 has the same orders and differs by 0.004 USD,
  because each run fetched its own live prices.
- **The case itself on real data:** the same panel with the perps of its last days removed. All three books: exit 0,
  state unchanged, nothing written.
- `hl_live`, `hlp_live`, `cb_live` and `hl_dryrun` are byte for byte unchanged; the three live programs import with the
  new code. `hl_live` counts a book that did not run today as a reason to send nothing, never as a reason to close.

## Still open

- In the same case funding_carry and perps_neutral stop with an error, as before. After three days in a row the care
  script would look at them.
- picks_ls and picks_ls_v2 do not check how old their perp rows are.
- funding_carry and perps_neutral have no "paper" line; a failed run of theirs shows in their job line.
