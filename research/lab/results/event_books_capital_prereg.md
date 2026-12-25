# Stink bids and the Upbit fade on one margin account: the equity behind 180 EUR a month (pre-registration)

Registered 2026-12-25 and committed alone, before the study's code and before any of its numbers. Context:
`results/review_2026-10-27.md` (sections 2 and 3), `results/stinkbid_capital.md` (the stink bids alone),
`results/upbit_listing_fade.md` (the fade, passed) and `results/upbit_fade_prereg.md` (its paper book), R5's registry
(`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to
2026-06-30, lockbox from 2026-07-01), the readiness ladder (`lab.ops.ladder`). Code: `lab.experiments.event_books_capital`
(written after this file). Result: `results/event_books_capital.md` and `.json`. Nothing here may change once a number
exists. Paper only: no download, account, key, order or book; nothing a live bot, a wallet or the engine reads changes.

## Question

The stink bids alone need 9,942 EUR at 2x from the mean and 19,245 EUR at the lower end for 180 EUR net a month, on an
account that is idle most of the time. The fade earns on other days and is short a coin. How much equity would the two
need on one margin account? No rule, coin, level, hold, leverage or split is chosen.

**Both sets of returns are known. This is arithmetic on old results and no new evidence for either edge.** The window is
the one both were judged on. The stink bids failed step 2 of the ladder on deflation; the fade's t of 3.10 is under what
the best of 8,000 noise trials is expected to reach.

**What is known before writing.** Every published number of S1, X17, `stinkbid_capital` and the Upbit studies, event by
event. From them alone one can estimate: the split below makes the fade's leg N about 9 % of the equity at 1x and 18 % at
2x, so an open event binds more than a third of the account at 1x and nearly two thirds at 2x; at most 3 of these events
were open at once; on 2025-10-10, the stink bids' worst minute, the DOOD event was open. The rules below were not bent to
any of it. Of the recorded books only layout, coins, days and slots were looked at. **Not known:** any number of the pair,
the fade in a margin account, the weekly correlation, any depth.

## 1. Window and inputs

**Common window: 2024-01-01 00:00 to 2026-07-01 00:00 UTC** (912 days). No price, return or funding after it is read. Read
from later, for the order size only: the stored size limit of `stinkbid_capital.json`, volumes and books of November and
December 2026, the day's EUR/USD.

- **Stink bids**: `lab.experiments.stinkbid_s1` on the 20 coins as `stinkbid_capital` rebuilds them, minutes cut at
  2026-07-01. The rebuilt fills from 2022-12-01 on that exit before the cut must equal those stored in
  `stinkbid_s1.json` and `stinkbid_x17.json` in every field. Used: fills and exits inside the window. 9 bps a round trip.
- **Fade**: `upbit_listing_fade.trade` on the 49 events live on Hyperliquid in `results/upbit_listing_fade_events.csv`,
  Binance's perps, funding of both legs, 40 bps the pair. All 49 must give the stored returns within 1e-9. Used: the 48
  whose entry and exit lie in the window (KRW-MINA of 2023-10-24 is before it).

Either set not reproduced: the run stops before any number.

## 2. The account

`stinkbid_capital`'s account (its pre-registration, section 3) with the fade's two legs added. Unchanged: E0 at the start,
each result a share of it; 60 slots; all bids of an hour shrink by one factor when the free margin does not cover them;
income above E0 leaves on the first of a month; marks every minute; a liquidation costs the whole account and E0 is
paid in again at the next full hour as a loss. Added:

- **An event** is open from 00:00 UTC of d + 1 to 24:00 of d + 7: N short in the coin, N long in BTC, 40 bps of N charged at
  the entry. Its result is the study's own (perp closes); the bars below only mark it on the way.
- **Marks.** The stored hourly spot bars, each as a ratio to the spot close at the entry: the coin at the bar's **high** for
  all its minutes, BTC at the bar's **low** for all its minutes. Where the coin has no spot bars, no bar at the entry or
  another coin's price there (`upbit_fade_control.uncovered`), the perp's daily bar: its high for all minutes of the day.
  An hour missing inside the hold takes the perp's high of its day. Both are counted. The stink bids' minute lows count
  at the same moment. A bar's close counts from its last minute on, the last one before it until then.
- **Funding** of both legs is booked at the minute of each settlement, N times the rate times the last daily close over the
  entry's, as in the study.
- **Margin (main and only case).** The short sets aside **3.2 N** at either leverage, from `results/upbit_fade_prereg.md`, so
  that a tripling is covered. As in an isolated position its open P&L and its funding stay in it: what it holds
  is 3.2 N plus both, at least 0, and a gain is not free before the exit. BTC's long needs its notional / L like every
  other long.
- **Order at a full hour**: income out, then new events, then bids. New events shrink by one factor when the free margin does
  not cover (3.2 + 1/L) N each, down to 0; the bids get what is left. The event goes first because it opens once and holds
  seven days, while the bids are set again every hour.
- **Maintenance margin**: 5 % of every long marked at its low (`stinkbid_capital`'s stand-in) and **1/6 of the short marked at
  its high**, half the initial margin at 3x, the smallest largest leverage on Hyperliquid (87 perps on 2026-12-24). The margin
  ratio shown is 5 % times equity over that requirement, so with longs only it is equity over notional and under 5 %
  is a liquidation. The account is one cross margin account: the 3.2 N limits the size, a liquidation looks at all.
- The two books are kept apart per coin. Hyperliquid would net a stink bid in a coin the fade is short; such fills are
  counted. Kept gross they need more margin, not less.

## 3. Size

- **Leverage** L = 1 and 2 (3x was liquidated with the stink bids alone). As there, all 60 resting bids are L x E0: a bid is
  `q = L x E0 / 60`.
- **Split, one rule: equal expected euros a month from each book.** Expected is the plain sum of the window's net returns, every
  order full: `N = q x (sum of net over the stink bids' fills) / (sum of net over the 48 events)`. No other split is
  computed. Orders that shrink make the realized shares unequal; they are reported.
- **Each book alone, same window, same account.** The stink bids: the same q. The fade: N such that 4 events at once (the paper
  book's limit) fill the account, `N = E0 / (4 x (3.2 + 1/L))`.

## 4. Checks before the pair

The run stops unless:

1. the stink bids alone in the new account, started 2022-12-01 as in `stinkbid_capital` and cut at 2026-07-01, give at 1x and
   2x its stored weekly results for every whole week before the cut, its net a year in sample and in validation, and its
   lowest margin ratio with its minute, all within 1e-9;
2. the fade alone earns, over the window, the sum of its events' stored net returns times their size within 1e-9.

Stated beside: by how much the study's own peak (the perp's daily high) lies above the highest mark of an event.

## 5. Order size

- **Stink bids**: the measured limit of `stinkbid_capital`, 103 USD an order (10th percentile over its fills), and 71 and 144
  with every coin's volume ratio at its low and high day. Unchanged, not measured again.
- **Fade: a stand-in.** No listing week has been recorded, so the depth is that of comparable coins in quiet weeks, and
  a book right after a listing may be thinner or thicker. Books: `perps_books/hyperliquid`, whole days 2026-11-24
  to 2026-12-23, the slots from 00:00 to 00:55 UTC (the study trades at 00:00, the paper book at 00:30). Comparable: for each
  event the 5 recorded coins closest in size by the control study's measure (median daily quote volume of the Binance perp,
  ratio in logs, ties by name), the event's over d - 30 to d - 1, the recorded coin's over those 30 days. Not BTC, not
  `upbit_fade_control.NEVER`, at least 7 recorded days.
- A book's depth is the largest order whose average price is at most **10 bps** from the mid, the smaller of the two sides:
  four fills at Hyperliquid's 4.5 bps taker fee are 18 bps, two of the coin at 10 make 38, and the study's 40 leave 2 for
  BTC's two. A book whose 20 levels end before that counts with what it shows (a lower bound, counted); a half spread
  above 10 bps counts as 0.
- **The fade's size limit**: the 10th percentile over all books of all events' 5 coins, each event with the same weight; the
  median beside it. BTC's own depth is stated. Also stated: how many events were smaller than the smallest recorded coin,
  for which the stand-in is too kind.
- A limit **binds** when the order a cell needs is above it. Per cell: whether each binds at the needed equity, and the equity
  at which each begins to; the lower one binds first.

## 6. What is reported

Per leverage, for the stink bids alone, the fade alone and the pair: equity for 180 EUR net a month (2,160 EUR over the net a
year per unit of E0) from the mean and from the **2.5th percentile of 10,000 draws of whole weeks** (blocks of 7 days from Monday
2024-01-01, 130 of them and a last one of 2 days, seed 0, the same draws for every cell, as in `stinkbid_capital`);
at or below 0 no equity is enough. Liquidations; the lowest margin ratio and its minute; the worst minute (the deepest fall of
wealth from its peak at the marks) and what each leg stood at; drawdown at hourly closes; the share of fills and events with
a smaller order; what each book earned in the pair. The Pearson correlation of the two books' weekly results, each alone,
over the 130 whole weeks, and the weeks in which both lost. Beside the pair: the equity from the mean if each book earned
90 EUR on an account of its own. An event lasts a week and crosses a block's edge, so the draws miss a little of its
dependence.

**Before tax**, and without funding for the stink bids (their studies have none), venue outages and the money a paper record
still has to earn.

## The reading (no pass or fail for an edge)

- **"worth following"** only if for one of the two leverages the pair has no liquidation and its equity at the lower end is
  under 10,000 EUR;
- otherwise **"a side income at most"**.

The size limits do not decide it, but if one binds at that equity the same sentence says so. Neither reading proposes
real money, a leverage or a change to a book: F1, F2, C1 and `paper-upbit-fade` stay as they are.

## Trials

Two trials, family hand: `hand:event_books_capital:L1` and `hand:event_books_capital:L2`, one per judged leverage, counted only (no
Sharpe stored), registered in R5 before the numbers (the run's registry copy) and declared in `lab.ops.trial_audit`. The
books alone are the known series on a shorter window and pick nothing.

No number.
