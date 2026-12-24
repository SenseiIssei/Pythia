# m4_hl_fill_log: the quote behind each paper fill of m4_hl_small. Pre-registration

Registered 2026-12-24 and committed alone, before the code and before the first logged order. It follows
`results/m4_fill_c2_r2.md`: 52 of 124 book-walked orders booked 0 bps, cause "not decided by the recorded book",
because the book keeps neither the time nor the touch of the l2Book it walked. Context: `results/review_2026-10-27.md`
(sections 2 and 3), R5's registry, the readiness ladder. Code (after this file): `lab.paper.m4_hl_small` writes the
log, `lab.paper.m4_hl_fill_log` reads it. Nothing here may change once 60 orders are logged; a change is a new
registration.

**0 trials.** A log and its description: no rule, parameter or cost model is chosen. Declared in `lab.ops.trial_audit`.

**What was seen before writing.** The numbers of `results/m4_fill_c2_r2.md`; the orders per day of m4_hl_small's
files; the job's run times. The mid is read at the start of the run and the l2Books only after the panel and the model
are loaded: the orders file of 2026-12-21 to 12-24 was written 40 to 71 seconds after 06:00. No fill log exists yet.

## What does not change

No extra network call, the same calls in the same order. Orders, state, journal and booked cost stay as they are, and
so does the walk: from the old mid, floored at 0, capped at 50 bps. `lab.paper.hl_live` reads this book's state and
orders file; a test runs the old and the new code on the same fixtures and compares the files byte for byte. The log is
written last, after the state. If that fails, the run prints one line and ends as before. `--dry-run` writes no log.

## The log: `<data>/paper/m4_hl_small/fills/<date>.json`

One file a run day, also on a day without orders; a second run on the same day replaces it, as it does the orders file.
Per order, in the orders file's order:

| field | meaning |
|---|---|
| `coin`, `side`, `size` | as in the orders file |
| `mid`, `mid_sent_ms`, `mid_got_ms` | the mid the book used (metaAndAssetCtxs); local time before and after that call |
| `book_sent_ms`, `book_got_ms`, `book_venue_ms` | the l2Book: local time before and after the call, the venue's own time |
| `bid`, `bid_sz`, `ask`, `ask_sz` | the best level of each side |
| `book_mid` | (bid + ask) / 2; null when a side is missing or the book is crossed |
| `tick` | the price step at `book_mid` by Hyperliquid's rule (5 significant figures, at most 6 - szDecimals decimals) |
| `vwap` | the average price of walking the book at the order's size; null without a book deep enough |
| `slip_old_bps` | the slippage against `mid`, toward the order's side, before the floor and the cap |
| `slip_own_bps` | the same VWAP against `book_mid`, no floor, no cap |
| `slip_bps`, `slip_from` | what was booked, as in the orders file |

A failed l2Book call leaves the book's fields null; the order is then booked at half the impact spread, as today.
m4_hl_5x5 runs the same function, so it gets the same log in its own folder; this reading does not use it.

## The measures (`python -m lab.paper.m4_hl_fill_log`, by hand)

Under 60 logged orders it prints only the count. From 60 on:
1. orders logged, and how many walked a book (`slip_from` book);
2. the share of the book-walked orders booked at 0 (below 0.005 bps, as in the second look);
3. seconds between mid and book, `book_got_ms - mid_got_ms`: median and 90th percentile;
4. the cost against the book's own mid (`slip_own_bps`): median and notional weighted, beside the booked one on the
   same orders; the same for the zero bookings alone;
5. the return the book would have shown with it: over the journal days from the first logged one, each logged day's
   return less the sum of notional x (`slip_own_bps` - `slip_bps`) over the equity before the day, compounded, beside
   the booked return. An order without `slip_own_bps` and a day without a log keep what was booked, and are counted.

## The reading, fixed now

On the zero bookings with a `book_mid`, at the first run with 60 or more logged orders:
- **stale mid**: at least 75 % have a positive cost against the book's own mid, counted from half a tick up: more
  than half a tick.
- **real**: at least 75 % cost at most half a tick.
- **mixed**: otherwise.

Half a tick is in price units, with 0.1 % slack for rounding. Why "positive" starts above it: in any book that is not
crossed a taker pays more than the mid, at least half a tick. Counted from zero, "stale mid" would be true of every
book by construction and would overlap "real" on every one-tick book. The report prints the share above zero too.

Two limits, stated before the data:
- Half a tick is not always small. On a coin near 0.00037 with a step of 0.000001 it is about 13 bps. So "real" says
  the order paid the least that book allows, not that 0 bps was right; item 4 gives the bps.
- A move between the calls works both ways: toward the order it makes the fill look cheaper, cut off at 0; against it,
  dearer, up to the 50 bps cap. Item 4 on all orders shows the net.

## When

About 4 orders a day (124 book-walked ones in the second look's 30 days), so 60 orders take roughly two weeks: from a
first logged run on 2026-12-25, about 2027-01-08. The orders come unevenly, so the count decides, not the date. No
change of the cost model follows from this file; that is the owner's decision and a separate task.
