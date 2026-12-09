# hl_small_capital: the paper books at 50, 100 and 200 USD on Hyperliquid (pre-registration, re-registered)

**Re-registered on 2026-12-07, after the first run's numbers were seen (lost merge).** Lane 12064 pre-registered and
ran this study on 2026-12-01 (its commits 78835ad and c2e3b7c). Both stopped with "commits do not fit main any more
(conflict)" and are not in the repository's objects any more, so neither file is on main. This file writes the rules
again as the lane's report (`<data>/reports/lanes/12064-hl-small-capital-feasibility.json`) states them, including the
correction it named after its first run: the kept share and the leverage act on the paper share. Where the report
gives no detail, the rule below is marked (new) and was fixed here before this code's first run.

The first run's numbers, as the lane reported them (not landed, for comparison only): no good paper book fits 50 or
100 USD (nor 200); at 50 USD no position reaches the 10 USD minimum even at 2x; funding_carry, perps_neutral, m4_perps
and picks_ls_v2 never fit (Hyperliquid does not list 24, 32, 14 and 15 % of their gross weight); m4_hl_small holds all
20 positions from about 118 USD at 2x (260 USD at 1x), costs about 12 % a year in fees, spread and impact there and
paid about 79 % a year in funding (2x) over its 31 days. The rerun below is on today's books and may differ.

## Question

Which of the five perps paper books can a real account of 50, 100 or 200 USD hold on Hyperliquid, with how many of
its positions, from which capital all of them, and at what cost a year? Paper only: nothing a live bot, a wallet, an
executor or the engine reads changes; no book, size or rule changes.

## Books and data

The five perps paper books: funding_carry, perps_neutral, m4_perps, m4_hl_small, picks_ls_v2. Only the lake:
- Weights (new: one snapshot): each book's newest `<data>/paper/<book>/state.json`, as a signed share of its equity:
  `weights` (funding_carry, m4_perps, perps_neutral), `units` x `mid` / `equity_usd` (m4_hl_small), `qty` x `price`
  signed by `side` / `equity` (picks_ls_v2). The snapshot's time is the state's `last_run_ms`.
- Costs, funding and return: each book's `<data>/paper/<book>/journal.csv`, every row.
- Listing: `<data>/free/perps_all/hyperliquid/listings.json` (T12b's history; the ctx file knows only the coins a book
  asked for). A coin is listed when its base (USDT and a leading 1000 cut; Hyperliquid's kX is X) is a coin there with
  a first day and not delisted.

## Rules

1. Unlisted share: the sum of |w| of coins Hyperliquid does not list over the sum of all |w|.
2. On the paper share: an account of C USD at leverage L holds each listed coin at C x L x |w|, the paper's own weight
   (what is unlisted or too small is dropped, never handed to the other coins); L is 1 or 2 (2: lab.paper.hl_dryrun's
   gross cap). A position under 10 USD (Hyperliquid's minimum order) is not held. Kept share: the sum of |w| held over
   the sum of all |w|.
3. A book fits C when, at L = 2, the kept share is 1: nothing unlisted and every position at 10 USD or more.
4. Need: the smallest C at which every position is held, 10 / (L x the smallest listed |w|), at L = 1 and 2; never
   when the unlisted share is above 0. Next to it K1's minimum capital (`lab.ops.capital.min_capital_usd`: 10 x held
   / gross x 1.25 from the newest journal row) where the journal has those columns.
5. Costs a year from the paper record, as a share of equity at the paper's weights, the journal's sum over its days
   x 365 / days (a short record, not a forecast): fees, spread and impact (`paper_cost_bps`; picks_ls_v2: `turnover`
   x lab.paper.picks_ls.COST) and funding paid (minus `funding_pct`, plus = paid; picks_ls_v2: minus `funding_pnl` /
   equity; perps_neutral books funding inside `ret_pct` and shows n/a). At C and L both x L x kept share.
6. Return a year (new: the report names the corrected rule, not its source): the journal's equity from its first to
   its last row, simple x 365 / days, x L x kept share; the paper return already holds its costs and funding.
7. Verdict per book: the smallest of 50, 100 and 200 it fits, else its need, else never. Nothing is decided here.

## Trials

20 trials, family hand: `hand:hl_small_capital:<book>:<50|100|200|need>` for the five books, counted only.
They are in R5's registry since 2026-12-01 (source this file) from the first run. The run registers them through
metrics.register, which appends only ids not yet in the file, so they count once; trial_audit declares 20.

## Output

`lab.experiments.hl_small_capital`, `results/hl_small_capital.md` and `.json`, `tests/test_hl_small_capital.py` on a
fixture.
