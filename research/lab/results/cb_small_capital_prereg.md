# cb_small_capital: the slow spot paper books at 50, 100 and 200 USD on Coinbase (pre-registration)

Pre-registered on 2026-12-09, before the code and before any book was looked up on Coinbase's product list. The
owner chose this study on 2026-12-09 from five Coinbase ideas. It is the spot twin of `results/hl_small_capital.md`:
Hyperliquid's 10 USD minimum order kept every perps book out of a 50 or 100 USD account; Coinbase's minimum is about
1 USD, but its fees are higher (the owner's account read on 2026-12-09 through the read-only connector: maker
0.25 %, taker 0.50 %, Coinbase calls the tier Intro; the next tier, 0.20 and 0.40 %, needs 10,000 USD of spot volume
in 30 days).

What was looked at before writing: the forward report of 2026-12-09 (`<data>/reports/forward/latest.md`: each
book's return, drawdown and turnover so far), each listed book's newest state and the header and first and last
row of its journal (to learn the columns), and Coinbase's best bid and ask of BTC, ETH, SOL, XRP and DOGE against
USDC at 06:53 UTC. The books below are picked by what they hold (rule 0), not by any of those numbers.

## Question

Which spot paper books can a real Coinbase account of 50, 100 or 200 USD hold, from which capital all of their
positions, and what would Coinbase's fees and spread have cost them a year on their paper record so far? Paper only:
nothing a live bot, an executor, a key or the engine reads changes; no book, size or rule changes; no order, no
preview of an order.

## Books (rule 0)

A book is in when it holds only coins, only long, without leverage, traded on a central exchange's spot book:
tsmom, tsmom_regime, tsmom_top20, breakout_top10, tsmom_tranches, tsmom_tranches_lowmax, tsmom_tranches_lowkr,
memes_rotation, memes_tsmom, trend4h_pullback, btc_gated, small50_tsmom1, small50_tsmom1_wk,
small100_breakout_sol3 (14). Out, and why: m4_ls, picks_ls and picks_ls_v2 (short legs), funding_carry,
perps_neutral, m4_perps, m4_hl_small and m4_hl_5x5 (perps), small40_spy_trend, small40_spy_trend_wk,
small40_vol_target and small40_vol_target_wk (the S&P 500 and gold tokens), the onchain_* and pumpfun_* books
(Solana DEX tokens), the eq1_* books (stocks), hlp (a vault), stinkbid and stinkbid_cb (C1 and F1 have their own
pre-registrations). A row with a weight below 0 or a sum of weights above 1 (+1e-6) takes the book out at run time,
named in the results.

## Data

- Holdings: every row of each book's `<data>/paper/<book>/journal.csv` up to the run, its `weights` column (a JSON
  object, coin to share of equity at the end of the row's day), `turnover`, `paper_cost_bps` and `equity`.
- Listing (one snapshot at run time): Coinbase Exchange's public `GET /products`
  (`api.exchange.coinbase.com`, no key). A coin is listed when a product `<coin>-USD` has status `online` and is not
  `trading_disabled` or `cancel_only` (Coinbase quotes -USD and -USDC on one book). Its minimum order is the
  product's `min_market_funds`, 1 USD where the field is missing. The coin's name is the journal's, unchanged.
- Spread (one snapshot at run time): `GET /products/<coin>-USD/ticker` for every coin any row holds; half spread =
  (ask - bid) / (ask + bid). A coin without an answer gets the median half spread of the coins that answered.
- Fees: maker 0.25 % and taker 0.50 %, the account's rates read on 2026-12-09.
- Whether the owner's EU account may trade each listed product is not in the public list. The session reads it once
  for the coins held, through the read-only connector, and reports it beside the results; it is not part of a verdict.

## Rules

1. Unlisted share of a row: the sum of the weights of coins Coinbase does not list over the sum of all weights. The
   book's unlisted share is the largest over its rows with holdings; the coins are named.
2. At capital C (50, 100, 200 USD) a row holds each listed coin at C x w, the paper's own weight; a position under the
   coin's minimum order is not held, and nothing is handed to the other coins. Kept share of a row: the held weights
   over all weights. Spot: no leverage.
3. A book fits C when every row with holdings keeps a share of 1 at C: nothing unlisted, every position at its minimum
   or more.
4. Need: the smallest C at which every row holds every position, the largest over rows of (the coin's minimum / w)
   over its positions; never when any row holds an unlisted coin.
5. Small trades (reported, not judged): a row's trade in a coin is approximated by |w today - w the row before| (the
   first row against an empty book); at C, the share of the record's summed |dw| in trades under the coin's minimum.
   Those trades could not be placed, so a real account drifts from the paper there.
6. Coinbase cost of a row: the row's `turnover` x (fee + the book's half spread), the book's half spread being each
   coin's half spread weighted by its summed |dw| over the record. Two lines: taker (0.50 %, the books trade at the
   touch today) and maker (0.25 %, a lower bound: resting orders that always fill). A year: the sum over the rows
   after the first x 365 / (rows - 1).
7. Paper cost a year: `paper_cost_bps` / 1e4 summed over the same rows x 365 / (rows - 1).
8. Return a year: the paper's, (last equity / first equity - 1) x 365 / (rows - 1); at Coinbase's cost, the paper's
   plus its paper cost a year less Coinbase's cost a year (taker and maker lines). A short record, not a forecast;
   most books have been flat since BTC fell below its 200-day average.
9. Verdict per book: the smallest of 50, 100 and 200 it fits, else its need, else never: unlisted. Beside it the cost
   a year at taker and at maker, and the share of small trades at 100 USD. Nothing is decided here; the owner decides.

## Trials

**No trial**: no new rule, no parameter, no variant, nothing is picked; the study measures the books as they run.
R5's registry does not change (declared 0 in `lab.ops.trial_audit`).

## Output

`lab.experiments.cb_small_capital`, `results/cb_small_capital.md` and `.json` (the listing and spread snapshot
inside the json), `tests/test_cb_small_capital.py` on a fixture without network.
