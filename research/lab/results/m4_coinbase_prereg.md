# m4_coinbase: does M4's ranking earn anything on Coinbase spot, long only and once a month? (pre-registration)

Pre-registered on 2026-12-10, before the study's code and before any return of it was computed. The owner released it
the same day. History only: no paper book, no job, no order, no key, no account, nothing a bot or the engine reads.

**The question.** M4 (model reg7n) is long ten coins and short ten on perps and turns over about 4.5 % of the account
a day. Coinbase spot has no short side and costs the owner 0.50 % a fill instead of 0.045 %; M4 as it stands would pay
somewhere between a third and a half of the account a year in fees there. Does its ranking still earn something when one
only buys, changes coins at most once a month, and does it earn more than simply holding?

## What was known before writing

- **M4's own record**: 10 long and 10 short on Hyperliquid, 2024-01 to 2026-06, Sharpe 1.79 on the panel of 2026-10-30
  and 1.20 on that of 2026-11-02 (`m4h.md`, `m4l.md`); never past deflation (DSR 0.024 and 0.002). Much of it is the
  low volatility factor (`m4_residual.md`). How its long side does alone was not looked up for this file and was not
  computed.
- **The market**: BTC made about +120 % in 2024, -5 % in 2025 and -32 % to June 2026, BTC and ETH half each +65 %,
  -9 % and -41 % (`cb_round20.md`); most other coins did worse. BTC above its 200 day average is a switch the lab knows
  well (`gated_btc.md`, `cb_slow_t8.md`: about level with holding, smaller falls).
- **The years 2024 to 2026-06 are not fresh**: reg7n was picked on them (`m4_funding.md`). Its parameters were
  compared on 2022 and 2023. No window is clean; this one is the lab's judged window (R6).
- For this file only the shape of the stored files was read (columns, days, coin names, that no score exists before 2022,
  the smallest and largest value of a column) and today's list of Coinbase's products. No return of any long-only, monthly
  or Coinbase book of M4 was computed.

**Expected, said now**: it fails. A model trained to say which coins do worse than others over a week, on a label that
charges funding, has no reason to keep its edge over a month in the long half alone, in a window in which most coins
other than BTC lost money.

## The mismatch, named

reg7n is trained on the rank of the next **7 days'** return less the funding a long pays. Here a coin is held for about
30 days and no funding is paid. The score is used as it is. A model with a monthly label would be another study with
its own registration; it is not part of this one and is not tried after the numbers.

## Data

- **Scores**: reg7n's walk-forward scores (`two_leads_t6b.reg7n_scores`: quarterly refits from 2022-01, each trained only
  on rows 8 days or more before its quarter, embargo as in M4H). Two builds of xs_daily's panel, both cut at 2026-06-30:
  - **judged**: the frozen one of 2026-11-02 (sha256 36774aa37afa), scores already stored by M4L
    (`lab-cache/m4h/reg7n_scores_36774aa37afa.parquet`). It is the build the lab holds its M4 books against.
  - **reported**: the panel the paper jobs built on the day of the run, scores refit by the same function. M4L found
    a Sharpe of 1.79 on one build and 1.20 on another; both builds are shown, the first alone is judged. If they disagree on the
    verdict, the reading says the result hangs on the build.
- **Prices**: the panel's `P`, Binance spot against USDT at the close of the first hour after the decision day (01:00 UTC),
  for every book and every comparison. Coinbase's own hourly history is not fetched.
- **What Coinbase listed**: the owner's account trades 144 USDC pairs; that list is in no file of the repository (only
  some exceptions are named in `cb_round20_prereg.md`). So: Coinbase's public list of USDC pairs of the day of the run (405),
  without BNB, LDO, MORPHO, stablecoins, gold, wrapped and staked coins. **This list is wider than the account's**, so the
  rule may hold coins the owner cannot buy; how many of its buys are in coins the round's rules name (known to be in the
  account) is reported.
- **Listed at the time**: Coinbase Exchange's public daily candles (coin against USD) to 2026-06-30. A coin can be
  bought on a decision day only if Coinbase has a candle with volume for that day and for at least 28 of the last 30
  days, and the median gap between Coinbase's and Binance's close over those days is at most 3 % (a guard against two
  coins with one ticker). CGLD is CELO, COSMOSDYDX is DYDX, JUPITER is JUP.
- Nothing from 2026-07-01 on is read or asked for (the lockbox stays shut): the last price used is that of 2026-06-30
  01:00 UTC.

## The rule (main, judged)

Decided at the end of the last UTC day of each month, on that day's scores, filled at 01:00 UTC on the 1st. Nothing is
traded in between, whatever happens.

1. **Switch**: BTC's daily close below its 200 day average: everything in USDC for the month.
2. **The list**: M4's universe of that day (the 100 scored coins with the most liquid perps, as M4H takes them), of
   which only those that can be bought on Coinbase. Fewer than 20 names: USDC.
3. **Keep**: a coin held stays while it is in the better half of that list by score. Otherwise it is sold.
4. **Fill up** to **10 coins** with the highest scores not held.
5. **Weights**: each of the 10 is set to a tenth of the account, also the ones that stay; an order under 1 USDC is
   not made.

**Why these values**: ten coins, the best half as the buffer and the 100 perps are M4's own long side unchanged, so
nothing is tuned for this study; M4H saw three and five names a side fall much deeper. Ten orders of 10 USDC
are well above the minimum, and ten is few against the 40 to 80 names of the list. The 200 day average of BTC is the only market switch
the lab uses everywhere; it is read once a month because more than one change a month is ruled out. Equal weights
each month cost little (a twentieth of the account or so) and keep the rule and comparison 3 comparable.

**The second variant** (a trial, reported, it cannot rescue the main rule): the same with **5 coins**, the number the
Coinbase round's books use.

## Costs

Judged: 0.50 % taker plus slippage of 5 bps for BTC and ETH and 20 bps for every other coin (`cb_round20`), on every
USDC bought and sold. USDC earns nothing. Reported: maker, 0.25 % and no slippage, as if every resting order filled.

## The comparisons, over the same days, each from 100 USDC on 2024-01-01 01:00 UTC

1. **BTC held**: bought once at the judged cost, never touched.
2. **BTC and ETH held**, half each, bought once at the judged cost, not rebalanced.
3. **The same list without M4** (the important one): every coin of step 2's list at the same weight, the same switch, the
   same days, the same costs, set back to equal weights every month; no 1 USDC minimum, since 100 USDC could not be split
   over that many coins. It shows whether M4 adds anything or only the switch and the coins do.

## Windows

- **Judged**: fills from 2024-01-01 to 2026-06-01, returns to 2026-06-30 01:00 UTC. Halves: to 2025-03-31 and from
  2025-04-01, 15 months each.
- **Reported**: 2022-02-01 (the first month end with scores) to 2023-12-31, started fresh from 100 USDC.

## Passed only if all hold (main rule, judged build, judged window, judged costs)

1. It ends above all three comparisons, after costs.
2. Its daily Sharpe (times the root of 365) is above that of all three.
3. It makes money in both halves.

**Deflation**, as M4H counted it: the DSR of the daily returns over R5's pool of all trials (the server's registry, read
only, plus these two) stands beside the verdict. Passed with a DSR of 0.95 or more is "confirmed"; passed with less is
"passed, not confirmed" and is not evidence of an edge. **Failed is failed**, whatever the DSR.

## Reported, not judged

Return by year, largest fall, end value of 100 USDC, turnover and costs a year, number of trades, share of the days in
USDC, how many coins the list had; the 90 % band of the Sharpe difference against each comparison (M4H's stationary bootstrap);
the rule filled a day later; the rule before any cost; BTC alone with the same monthly switch; the coins that carried the
result; 1,000 books of ten coins drawn at random from the same lists with the same switch (before costs): the share
that ends above the rule before costs; the rank correlation of the scores with the next month's return on the list.

**The coins that are gone.** The list is today's, so every coin Coinbase has taken off since is missing: the rule and
comparison 3 both look better than they could have been. To size it, both are also run with every USD product Coinbase Exchange still
names, delisted ones included (same exceptions). That is a view of the same rule, not a variant.

## What follows

- **Failed**: the idea ends here. No other number of coins, buffer, switch, window, horizon or label is tried after a number
  was seen.
- **Passed**: a paper book may be proposed to the owner under its own registration. No money either way.
- Mistakes in the code may be corrected after the run; each is named in the result with what it changed.

## Trials

2 trials, family hand: `hand:m4_coinbase:k10` and `hand:m4_coinbase:k5`, with their Sharpe of 2022 and 2023, computed before the judged window.
The run does not write R5's registry; the two lines stand in the result as a proposal. Comparisons, costs, builds and
windows are views.

## Output

`lab.experiments.m4_coinbase`, `results/m4_coinbase.md` and `.json`, `tests/test_m4_coinbase.py` on synthetic data without
network.

No number.
