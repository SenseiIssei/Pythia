# M4 fill cost per order size on the recorded C2 books against the cost model. Pre-registration

Registered 2026-11-30 and committed before the study's first number. While scoping I read the columns of one day's
file per venue under `<data>/perps_books/` (size units: coins on both venues, PF_XBTUSD in BTC), the paper books'
journals and one m4_hl_small orders file, and the models' sources; no cost was computed. A first attempt of this task
ran the same question with a rule like the one below and its report is known to me (Kraken Futures at m4_perps' size
dearer in the tail than its model, Hyperliquid at 11.5 USD cheaper than its model, the rebalance minutes neither
cheap nor dear, every size up to 1,500 USD filled by 20 levels). It was stopped by the host before commit and none
of its code or numbers are kept; this file fixes the rule the task gives, so that knowledge cannot pick it. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's trial registry, R6's windows, the readiness ladder
(`lab.ops.ladder`). Data: `results/perps_books_c2_prereg.md` (C2). Code: `lab.experiments.m4_fill_c2` (written after
this file). Result: `results/m4_fill_c2.md`. Nothing here may change once a number exists; a change is a new
registration.

## Question

What does an order of the M4 books cost on the venue's own book, per side, at today's size and at the sizes the
weekly capital line implies, against the cost model each book books as its model cost? m4_perps' journal fills at
Binance's taker and half spread (`paper_cost_bps`); its model (the band, `results/m4_perps_forward_audit.md`) is
Kraken Futures' 5 bps taker plus 3.8 bps (`m4_perps.MODEL_SLIP`), 8.8 bps per unit traded. m4_hl_small fills at
Hyperliquid's 4.5 bps taker plus the slippage of walking its live l2Book; its model (`results/m4l.md`, M4H's judged
cell) is 4.5 + 4.4 bps (`m4_hl_small.MODEL_SLIP`). No book's cost model changes in this study.

## Data (read only, no download)

- C2's snapshots, `<data>/perps_books/<venue>/<day>.parquet`, 20 levels a side every 5 minutes: Kraken Futures for
  m4_perps (64 to 66 symbols), Hyperliquid for m4_hl_small (70 to 74). Days 2026-11-24 (the first full day) to
  2026-11-30. The rebalance snapshots are the rows marked `rebalance` (05:15 UTC on Kraken Futures, 06:00 on
  Hyperliquid); a symbol without a marked row on a day takes its snapshot nearest the book's minute within 5
  minutes, else it has none that day.
- The time of day profile: every snapshot of the full days 2026-11-24 to 2026-11-29 (2026-11-30 is partial).
- m4_perps' paper fills: `<data>/paper/m4_perps/journal.csv` (the day's target weights, `turnover`,
  `paper_cost_bps`, `equity`). The orders are rebuilt as each coin's target weight less the previous target drifted
  by the coins' Kraken mid at the two rebalance snapshots (m4_perps.mark's rule), times the day's equity; their sum
  of absolute weights is shown beside the journal's `turnover`. The booked half spread per unit traded is
  `paper_cost_bps / turnover` less Binance's 5 bps taker (`m4_ls.TAKER_UM`).
- m4_hl_small's paper fills: `<data>/paper/m4_hl_small/orders/<day>.json` (coin, side, size in coins, notional,
  the booked `slip_bps` and `slip_from`).
- `reports/forward/latest.json`'s cost ratio of each book is quoted beside, not recomputed.

## Measure

Per order: the cost of a market order of N USD (N / mid coins) walking the recorded book from the best level, in bps
of the mid ((best bid + best ask) / 2), per side: VWAP above the mid for a buy, below it for a sell. That is half the
spread plus the impact, with no cap (m4_hl_small's walk caps at 50 bps; the cap is not applied here). The taker fee
is not in it; the total beside it adds the venue's taker (Kraken Futures 5 bps, Hyperliquid 4.5 bps). A book with an
empty side or a best bid at or above the best ask is dropped and counted. An order the 20 levels cannot fill is
counted as unfilled and left out of the median and p90.

## Sizes (USD per position, both venues, both sides)

- 11.5 USD: m4_hl_small's position (5 % of its 230 USD account).
- m4_perps' paper size: 5 % of the journal's equity on the day (the entry weight 0.5 / 10), about 600 USD now.
- 150 USD (about the weekly capital line's 3,000 EUR for m4_perps at 5 %), 500 USD, 1,500 USD.

## Reported

1. Per venue and size, over every symbol of the venue's universe at the rebalance snapshots of the 7 days, both
   sides: orders, median and p90 cost in bps, the share unfilled, the median with the taker, the model beside it.
2. Cost by hour of day (UTC) at the book's own size (Kraken Futures: m4_perps' paper size, Hyperliquid: 11.5 USD) and
   at 1,500 USD: the median per hour and its ratio to the whole day's median; and the rebalance snapshots' median
   against the whole day's. The rebalance time reads **dear** above 1.25x the day's median, **cheap** below 0.8x,
   else neither.
3. The paper fills against the book at the same minute: m4_hl_small per order, the booked `slip_bps` against the
   book cost of the same coin, side and size at the rebalance snapshot (median of each, notional weighted mean of
   each, the median ratio); m4_perps per day with orders, the booked half spread per unit traded against the
   notional weighted Kraken book cost of the rebuilt orders.
4. How many rebalances the 7 days cover per venue (snapshots, days with paper orders, orders) and what more days add.

## Reading rule

Per venue at the book's own size, at the rebalance snapshots, against the model's slippage part M (Kraken Futures
3.8 bps, Hyperliquid 4.4 bps; the fee is the same on both sides of the comparison):
- **fine**: the median and the p90 both within M / 1.5 and 1.5 M.
- **model too dear**: the median below M / 1.5. **model too cheap**: the median above 1.5 M. Either way the proposed
  number is the notional weighted mean book cost of the book's own paper orders at their rebalance snapshot (the
  model's unit, cost per USD traded), rounded to 0.1 bps; without paper orders, the mean over the universe at the
  book's size.
- **tail dearer**: the median within, the p90 above 1.5 M: the model stands, the tail is named (which coins).
- The other sizes are reported against the same M and read the same way, but propose nothing: no book trades them.
- Seven days are a first look (7 rebalances per venue): no verdict changes a cost model in this task; a proposal is
  written down for the owner.

## Trials

2 in R5's registry (the run's copy of it), family hand, counted only (no Sharpe): `hand:m4_fill_c2:kraken_futures`
and `hand:m4_fill_c2:hyperliquid`, one per venue's cost measurement. Declared in `lab.ops.trial_audit`. No
strategy variant, parameter or selection: the sizes and the snapshots are fixed above.
