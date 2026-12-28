# Gate 7 for picks_ls_v2: pre-registration

Registered **2026-12-28**, before the replay's code exists and before any replay return, correlation, shared name, half
spread or venue share of this study was computed. Context: `results/review_2026-10-27.md` (sections 2 and 3), R5's
registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation
2024-01-01 to 2026-06-30, lockbox from 2026-07-01), the readiness ladder (`lab.ops.ladder`), gate 7 as
`results/gate7_perps_prereg.md`, `results/gate7_replay_fix_prereg.md` and `results/gate7_book_hour_prereg.md` registered
it. Code: `lab.paper.gate7_picks`, called by `lab.paper.review_perps`. Write-up: `results/gate7_picks.md`. **0 trials**:
no rule, parameter, coin set or limit is chosen; the replay is PLS2's band on days the paper book already trades. A
change to the text below after the first new number is an addendum of its own.

## Question

The weekly page prints 28,122 EUR of capital for picks_ls_v2 with "Tor 7 ohne Zeile". Does the book do what its band
does, what does it cost on a venue the owner can reach, and are its coins listed there? The book, its rule, its journal
and its record are not touched.

Known before this text: the journal (12 rebalances from 2026-10-07 to 2026-12-23, equity 12,048.76 on 2026-12-28), which
of its coins have a recorded book at all, and `results/picks_ls_v2_leak_fix.md`.

## Gate 7, unchanged (`lab.paper.review`, `lab.paper.review_perps`)

30 days of record, 30 rebalances (turnover over 0.01), booked costs at most 1.5x the model, daily correlation with the
replay at least 0.70 over 11 rows or more; nothing rounded. The book rebalances every 7 days, so 30 rebalances are there
about the end of April 2027. Until then the verdict is "not yet" **whatever the correlation is**.

The journal books 10 bps per unit of turnover, which is the band's own cost. The cost ratio is therefore 1.00 by
construction and proves nothing; the row says so.

## The replay

1. **Rule**: the band of `lab.experiments.picks_ls_v2_step2`: `simulate(..., 10, 50, paying=False, 10 bps, "paper")` on
   `picks_ls.perp_panel(exact=True)`, on time, Binance's funding, from an empty book. Decision days: the day before the
   book's first row (2026-10-06) and every 7th day after it. A paper rebalance that slips is a difference the gate sees.
2. **Score**: M2 v2's walk-forward as `picks.main` makes it (quarterly folds, 7 days of embargo, the module's
   parameters), only the folds whose quarter holds a decision day of the paper window, on today's raw panel and code.
3. **One difference to PLS2's frame**: it drops a coin without a 7-day forward return, which nobody knows on the
   decision day and which the last week never has. The replay does not ask for it; the "paper" booking never reads it.
4. **End**: the last UTC day on which at least half of the perps that had a daily bar in the 7 days before have one, and
   at least half of those have a funding row; an unfinished week is booked up to there. Days inside without perp rows
   stay as they are and are named.
5. **Days**: a decision on day t earns from the close of t (00:00 UTC of t+1), so its first return day is t+1, the UTC
   day of the paper's row dated t+2, as for the other books.

**Check first.** PLS2's stored band (`results/picks_ls_v2_step2.json`, 903 daily returns, 2024-01-07 to 2026-06-27) must
come back within **5e-11** a day from the same calls. Its scores (c0f49be76f8c) are no longer on the server: they are
fitted again (rows to 2026-06-30, today's code) and kept in the review's cache once the band comes back. If it does not
come back the book gets no replay, "not yet (no replay)", no correlation is computed, and the parts below that need no
replay are still written.

**The lockbox**: the paper days lie inside it. Rows from 2026-07-01 to the paper's start enter only as training rows and
feature history; no return of them is computed or shown.

## Fill time

The first line is the replay as above, filled at 00:00 UTC. The second line is the one
`results/gate7_book_hour_prereg.md` defines (the book's own run from the job's log, `gate7_gap`'s pricing, a decision
day without perp rows keeps the book, a row without a known run time or with most of its weight without bars left out).
**Judged are only rows dated after 2026-12-28**, with their own 30 days and 30 rebalances; earlier rows are described,
never judged. The row of 2026-12-29 starts at the run of 2026-12-28 05:30, a few hours before this text.

## Which score the paper used

`lab.paper.picks_ls --v2` refits M2 v2 inside every rebalance and does not store the fit; the two fits in
`<data>/models/picks_7d` (2026-10-07, 2026-11-10) are the engine's export and the book never read them. Since the
rebalance of 2026-10-21 the shadow file `shadow_m2_lowvol.jsonl` holds the rank of every coin from the fit the book used.
Per rebalance the 20 legs (perp and side) of the paper are compared with:

- **R** the replay's; **N** the paper's own recipe run again on today's data cut at that day (fit on all rows older than
  7 days before it, today's code); **O** the same with the code before the leak fix; **S** the recorded ranks put
  through today's perp panel. The live list of tradable perps is not stored: a perp counts with a bar on that day.

Every leg of the paper that R lacks gets one reason, in this order: in N, **the fit** (weekly refit against the
quarter's); else in O, **the leak fix**; else in S, **the spot panel** (the recorded score differs from what the same
recipe gives on today's data); else with recorded ranks, **the perp side** (volume, funding filter, live list); else
**cannot be told**. Only names are compared, no return of N, O or S is computed.

## Costs

- Weight traded per coin and rebalance: the new weight (0.05 a leg) less the old one drifted on Binance's hourly bars
  between the runs, as shares of equity; its sum is checked against the journal's turnover.
- Half spread per coin and venue: (best ask - best bid) / 2 / mid in bps, the median of the recorded snapshots
  (`perps_books/`, since 2026-11-23) in the 5-minute slot the book runs in (05:30 UTC). Rebalances before the recording
  take the same median. The best quote only: no depth for the size.
- A coin with a recorded book costs the venue's taker (Kraken Futures 5 bps, Hyperliquid 4.5 bps) plus its half spread. A
  coin without one is **named**, with its share of the traded weight, and stays at the booked 10 bps: nothing is guessed.
- The row's second line ("at C2's recorded books") takes Kraken Futures, the venue of the three other Kraken books, as
  one number: the mean cost per unit traded over all twelve rebalances. Hyperliquid stands beside it in the write-up.

## Reach, a description and not a rule

Per rebalance the share of the 20 legs listed on Hyperliquid and on Kraken Futures on that day (`free/perps_all`; from the
day after the first record or the opening, to the last day of a delisted one), and the paper's return with the reachable
legs alone: each kept at its paper weight, the rest in cash, prices from run to run on Binance's bars, Binance's funding,
10 bps on their own trades, compounded over the twelve weeks. All 20 legs computed the same way stand beside it and
against the journal, so the method's own error can be seen. The net exposure left (long less short) is given too. A run
before the job's log starts (2026-10-16) takes the state file's start for the first and 05:30 for the others.

## What counts as done

The row stands in `reports/paper_review/latest.md` and `.json`; the weekly page no longer says "ohne Zeile"; the four
other books' rows are the same to the digit before and after, from the same panel and journals; the time and memory of
the weekly job `gate7-replay` stay within its limits (1 hour, 6 GB). The write-up says in one sentence whether the capital
number can be believed; with the gate at "not yet" the answer cannot be yes.
