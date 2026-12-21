# M4 fill cost on 30 days of recorded C2 books, the second look. Pre-registration

Registered 2026-12-21 and committed alone, before the study's first number. The first look
(`results/m4_fill_c2_prereg.md`, `results/m4_fill_c2.md`, 2026-11-30) rested on 7 rebalances a venue and named a
second look after about 30 days; its pre-registration does not register one, so this file does. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's trial registry (`metrics.trial_pool`), R6's windows, the
readiness ladder (`lab.ops.ladder`). Data: `results/perps_books_c2_prereg.md` (C2). Code: `lab.experiments.m4_fill_c2`
(its `--r2` run, written after this file). Result: `results/m4_fill_c2_r2.md`. Nothing here may change once a number
exists; a change is a new registration.

**What was seen before writing.** The first look's numbers (published in `results/m4_fill_c2.md`). C2's coverage page
of 2026-12-21 (`reports/perps_books/latest.md`: 100 % on every full day shown, 61 to 66 Kraken and 66 to 70
Hyperliquid symbols). The orders file of 2026-12-21 of m4_hl_small, printed for its columns: 2 orders, TRUMP buy
booked 8.12 bps and NOT sell booked -0.0 bps (both inside this window). `reports/paper_review/latest.json`'s m4_perps
row (journal to 2026-12-20): C2 at 11.0 bps, W2's line 3,343 EUR as booked and 3,602 EUR at C2. m4_hl_small's walk
(`m4_hl_small.walk`, `fill`) and the dry-run's limit price (`hl_dryrun.limit_price`: the mid 1 % through, rounded by
`price_str`). No book cost of this window was computed.

## Question

The first look's question again on 30 full days: what does an order of the M4 books cost per side on the venue's own
recorded book, against each book's model? Plus two checks the first look left open: does m4_hl_small's 0 bps booked
slippage persist, and what makes it; and what W2's capital line of m4_perps is at the measured cost. No book's cost
model, journal, bot or wallet changes; a change of a booked cost is the owner's decision and a separate task.

## Unchanged from the first look

The data, the measure (a market order of N USD walking the recorded 20 levels from the best, bps of the mid per side,
no cap, no fee; a crossed or one-sided book dropped and counted; an order the 20 levels cannot fill unfilled and left
out of the median and p90), the five sizes (11.5 USD, m4_perps' paper size at 5 % of the day's equity, 150, 500,
1,500 USD), the books (Kraken Futures for m4_perps, rebalance 05:15 UTC; Hyperliquid for m4_hl_small, 06:00 UTC; a
symbol without a marked row takes its snapshot nearest the minute within 5 minutes), the models' slippage part M
(Kraken Futures 3.8 bps, Hyperliquid 4.4 bps), the paper fills (m4_perps' orders rebuilt from its journal by
m4_perps.mark's rule, the booked half spread `paper_cost_bps / turnover` less Binance's 5 bps taker; m4_hl_small's
orders files), reported items 1 to 4, and the code's walk, as committed with `results/m4_fill_c2.md`.

## Changed: the window only

- **Rebalance days:** every day 2026-11-24 to 2026-12-23, 30 full days, 30 rebalances a venue (the first look's 7
  included).
- **Hour of day profile:** every snapshot of the same 30 full days.
- **The run:** not before 2026-12-24 00:10 UTC, when 2026-12-23's files are complete; the code refuses to run
  earlier. A venue's day without a file is reported as missing, not filled in.

## Reading rule (the first look's, unchanged)

Per venue at the book's own size (Kraken Futures: m4_perps' paper size; Hyperliquid: 11.5 USD), at the rebalance
snapshots, against M:
- **fine (the model stays)**: the median and the p90 both within M / 1.5 and 1.5 M.
- **model too dear**: the median below M / 1.5. **model too cheap**: the median above 1.5 M. Either way the proposed
  number is the notional weighted mean book cost of the book's own paper orders at their rebalance snapshot, rounded
  to 0.1 bps; without paper orders, the mean over the universe at the book's size.
- **tail dearer**: the median within, the p90 above 1.5 M: the model stands, the tail is named (which coins).
- The other sizes are read the same way and propose nothing. The rebalance time reads **dear** above 1.25x the whole
  day's median, **cheap** below 0.8x, else neither.
- No verdict changes a cost model: a proposal is written down for the owner.

## Added, reported beside (descriptive, no new rule on the cost)

1. **Old against new:** each number of the first look's reading beside the same number on the 30 days.
2. **The thin coins:** per venue, each coin's share of the book's own paper orders' notional weighted book cost (the
   six largest), and the share of ACE, WLFI, XPL and TRUMP together (the first look's 68 % on Kraken).
3. **m4_hl_small's 0 bps.** Over the window's orders with `slip_from` book: the share booked 0 bps (a booked value
   whose absolute is below 0.005), per calendar week and on the first look's days (2026-11-24 to 11-30) against the
   new days (2026-12-01 to 12-23); booked at the 50 bps cap. For each order at the recorded rebalance snapshot of its
   coin: whether the spread is one tick (best ask less best bid at most the smallest gap between any two adjacent
   recorded levels of that book, times 1.001); the paper's mid recovered as `limit_px / 1.01` for a buy, `/ 0.99` for
   a sell (rounded to the price step, within about 1 bp), its distance to the recorded mid in bps toward the order's
   side, and whether it lies at or through the recorded touch on the order's side; the walk replayed on the recorded
   book from the recorded mid and from the recovered paper mid, each floored at 0 and capped at 50 bps as
   `m4_hl_small.walk` does, and how many booked zeros each reproduces. Sells booked exactly -0.0 (the walk's VWAP
   exactly at its mid) are counted apart from sells booked 0.0 (VWAP below the mid, floored).
   - **persists** when at least 25 % of the new days' book-walked orders booked 0, else **faded**.
   - The cause reads **mid rounded to the touch** when at least 75 % of the zero orders had a one-tick spread on the
     recorded book and the one-tick share among the non-zero orders is at most half of it; **mid read before the
     book** when at least 75 % of the zero orders had a spread wider than one tick and a recovered paper mid at or
     through the recorded touch; else **not decided by the recorded book** (the recorded snapshot is not the l2Book
     the paper walked, seconds to a minute apart). Measure only: no book, walk or journal changes.
4. **W2's line of m4_perps at the measured cost.** On m4_perps' journal (`lab.paper.review_perps.journal`), the
   equity restated as `review_perps.restated` does with the per unit cost set to Kraken's taker plus the book's own
   paper orders' notional weighted Kraken book cost of the 30 days, and W2's line on it
   (`review_perps.capital_line`). Beside it the same line at the first look's 11.0 bps and as booked, on the journal
   rows up to `reports/paper_review/latest.json`'s `last` day: they agree when the EUR of both lines match
   `capital` and `capital_c2` there within 1 EUR; else the difference is explained (rows, date).

## Trials

The same 2 as the first look, the rule unchanged: `hand:m4_fill_c2:kraken_futures` and `hand:m4_fill_c2:hyperliquid`,
family hand, counted only (no Sharpe), already in R5's registry; the run registers them again into its copy of the
registry and, first id wins, adds nothing. Declared in `lab.ops.trial_audit` as the first look's trials, counted there
once. The added items 1 to 4 describe the same two measurements and propose nothing. No strategy variant, parameter
or selection: the sizes, the snapshots and the window are fixed above. No strategy return is computed; R6's lockbox
concerns backtest returns and is not read.
