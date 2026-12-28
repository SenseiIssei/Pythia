# Stink bids, Upbit fade and m4_hl_small on one Hyperliquid account: the equity behind 180 EUR a month (pre-registration)

**All figures of this study are before tax.** Registered 2026-12-28 and committed alone, before the study's code and before any
of its numbers. Context: `results/review_2026-10-27.md` (sections 2 and 3), `results/event_books_capital.md` (the first two books
on one account), `results/m4h_hl_prices.md` (the third at Hyperliquid's prices), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox from
2026-07-01), the readiness ladder (`lab.ops.ladder`). Code: `lab.experiments.three_books_capital`, a second program
`lab.experiments.three_books_capital_check` (both written after this file). Result: `results/three_books_capital.md` and
`.json`. Nothing here may change once a number exists. Paper only: no download, account, key, order or book; nothing a live bot,
a wallet or the engine reads changes.

## Question

At 2x the stink bids and the fade together need 5,842 EUR from the mean and 10,918 EUR at the lower end for 180 EUR net a month, at
S1's 9 bps. m4_hl_small trades on the same venue and holds at its prices. Does the third book bring the lower end under 10,000 EUR,
once costs, fills and M4's luck are taken as measured since?

**All three return series are known. This is arithmetic on old results, not new evidence** for any of the three edges. The window is
the one all three were judged on. The stink bids failed step 2 of the ladder on deflation, the fade's t of 3.10 is under what the
best of 8,000 noise trials is expected to reach, M4's DSR is 0.003.

**What is known before writing.** Every published number of the studies named here, among them: the pair at 20 bps for the bids
needs 13,179 EUR at 2x at the lower end (`results/stinkbid_exit_depth.md`: 16.39 a year per 100); without the bids Hyperliquid
surely missed the bids alone fall from 17.5 to 14.1 a year per 100 at 2x; M4 at Hyperliquid's closes makes 51.0 % a year at a Sharpe
of 1.90, so about 27 % a year of volatility; the bids' worst minute is 2025-10-10 21:20 UTC. The stored weekly results would have
allowed computing the split below; that was not done. **Not known:** the 2024 volatilities, so every size; M4's correlation with the
other two; M4's worst minute; which coins two books held at once; any number of a pair with M4 or of the three.

## 1. Window and inputs

**2024-01-01 00:00 to 2026-07-01 00:00 UTC** (912 days, 130 whole weeks and 2 days). No price, return or funding after it is read.
From later, for order sizes and costs only, as stored: the size limits, the measured book costs of November and December 2026, and
EUR/USD 1.069845 of `event_books_capital.json`.

- **Stink bids**: `event_books_capital`'s fills of the window. Then `lab.experiments.stinkbid_hl_lows` as it is: a fill Hyperliquid's
  low of the day surely did not reach is dropped, the hourly funding of the hold is charged (the mean where it is not known), and
  the minute lows are lowered in the clock hour of the day's low where Hyperliquid fell deeper (its "low hour" version, the one
  its reading used). A fill without a Hyperliquid candle stays as it is and is counted. **20 bps a round trip.**
- **Upbit fade**: `event_books_capital`'s 48 events as they are, both legs, **40 bps**.
- **m4_hl_small**: the stored targets (names and sides), filled one close late at Hyperliquid's 00:00 closes, with its funding, size
  decimals and 10 USD minimum, as series H of `lab.experiments.m4h_hl_prices`: fills from 2024-01-03 00:00 to 2026-06-30 00:00, the
  last holding ends 2026-07-01 00:00.

## 2. The third book in the account

`event_books_capital.account` with one more argument; without it, every number of it stays bit for bit the same.

- **Size**: M4 has a capital of `c x E0`, fixed like a bid's notional and the fade's N: a new position is 5 % of it, cut back at 10 %.
  It does not compound, because income above E0 leaves the account each month. This is H's rule with a constant capital in place of
  the growing one.
- **The 10 USD minimum** depends on the size of the account, so it is applied at the bar: an equity of **10,000 EUR**, the capital
  being `c x 10,000 x 1.069845` USD. Said beside the result: from which equity on a new position is 10 USD at all.
- **Costs**, per side and USD traded: Hyperliquid's 4.5 bps taker fee plus the book cost by order size of `results/m4_fill_c2_r2.md`.
  That is the mean column of its Hyperliquid table (11.5 USD 2.3 bps, 150 2.6, 500 3.0, 1,500 4.2; straight lines between, flat below,
  the last line's slope above) plus **3.15 bps**, because the book's own orders cost 5.45 weighted where the universe's mean was 2.3: it
  trades the thinner names. The same rate for every coin and year.
- **Marks.** Inside a day a position follows Binance's hourly spot bars, as ratios to the spot close at the fill; the day ends at
  Hyperliquid's close. A long is marked at each bar's **low**, a short at each bar's **high**, for all its minutes, as the fade is.
  Where Hyperliquid's low of the day fell deeper under its close before than spot's did, the bar of spot's low takes the
  difference; the same for the high. A coin day with fewer than 20 spot bars is marked all day at Hyperliquid's low or high of the
  day, and counted. Longs at their lows and shorts at their highs in the same minute is harsher than any real minute.
- **Funding and P&L** of a day are booked at the next 00:00.
- **Margin**: both sides need their notional / L. **Maintenance 1/6** of the notional at the marks for M4's longs and shorts alike (half
  the initial margin at 3x, the smallest largest leverage on the venue; its coins are small ones). The bids' and BTC's longs keep
  5 %, the fade's short its 3.2 N and 1/6.
- **Order at a full hour**: income out, M4's rebalance (at 00:00), new events, the bids on what is left. M4 goes first because it
  always stands; it is **never shrunk**, so days on which its margin is not covered are counted. Bids and events shrink as before.
- **After a liquidation** the whole account is lost and paid in again as before; M4 opens its book of the day at the next 00:00 and pays
  the costs of all of it.

## 3. Coins held by two books

Hyperliquid holds one position a coin. **Main case: netted.** Where one book is long and another short in the same coin (a bid or BTC's
long against M4's short, the fade's short against a bid or an M4 long), the smaller of the two values leaves the initial margin of
the long and of M4's short, and leaves the maintenance margin at 5 % for the long and 1/6 for the short. The fade's 3.2 N stay
aside: they are the book's own rule, not the venue's. P&L stays that of the books, each at its own mark, which is harsher than the
venue. Orders are still reserved in full.

Counted: fills and events that met an opposite position, the hours with one, the margin set free (mean while there is one, and
most, in % of E0), and the lowest margin ratio and the smaller orders with and without netting. Fills in a coin M4 already held long
are counted too; they add up and need no rule.

## 4. The split, one rule

**Equal weekly volatility of the three books, measured on 2024 only** (the 52 whole weeks from 2024-01-01), each alone in the account at
leverage L, at the costs above. The bids are the anchor, as in both studies before: all 60 resting bids are L x E0, `q = L x E0 / 60`.
The fade's N and M4's c are scaled until each book's standard deviation of weekly results equals the bids'. Both are linear in
their size, so one division gives them: the fade from its stored size alone (no event shrunk there), M4 from its targets on a capital
of 1 without rounding and minimum. **No second split, no other anchor, no rescaling of the total.** Leaving a book out changes no
other book's size, so a pair is the three less one book.

## 5. M4 is one draw of many

The same rule gave late Sharpes from 1.23 to 1.75 when 0.1 % of the training rows were missing (`results/m4_bagged.md`), and the series
used here is the best of those four. So every cell with M4 comes twice:

- **as stored**;
- **halved**: every day of M4 less half of its own mean daily net return over the window, so the volatility and the path's shape stay
  and the mean is half. **This is the case judged.** The split is the same.

## 6. Order size

Largest order that a book may send, from the studies that measured it:

- bids: **1,943 USD** (`results/stinkbid_exit_depth.md`, 10th percentile over the judged fills; the first coin's limit is 1,000);
- fade: **992 USD** a leg (`results/event_books_capital.md`, a stand-in: no listing week is recorded);
- M4: **1,500 USD**, the largest size `results/m4_fill_c2_r2.md` measured (mean 4.2 bps, 90th percentile 8.0), a lower bound. Its largest order
  is a position at the 10 % cap, closed whole.

Per cell: whether each binds at the needed equity, from which equity on each does, and which one first. They do not decide the reading;
if one binds at the judged equity, the same sentence says so.

## 7. What is reported

For 1x and 2x, as stored and halved, for each book alone, each of the three pairs and all three: equity in EUR for 180 EUR net a month
from the mean and at the **2.5th percentile of 10,000 draws of whole weeks** (`stinkbid_capital`'s draws, seed 0), liquidations, the lowest margin
ratio and its minute, the worst minute (the deepest fall of wealth from its peak at the marks, in % of the starting equity) and what
each book stood at in it, the fall on 2025-10-10, the smaller orders, the binding limit. The weekly correlation of each two books, each
alone, over the 130 weeks. Beside, deciding nothing: the worst drop with M4 marked at the bars' closes.

## 8. Checks, each a stop

1. `event_books_capital`'s stored cells at 1x and 2x (bids, fade, pair, their equities) come back **exactly**, from the same code,
   before anything is added.
2. The fills surely missed and the mean funding are those stored in `stinkbid_hl_lows.json`.
3. `m4h_hl_prices`' step `repro` holds, and the code that builds M4's leg here gives its stored series H within 1e-9 a day when it runs on
   230 USD, growing, at that study's costs.
4. Each book alone earns in the account the sum of its own results within 1e-9 of E0.
5. A second program that does not import the study builds M4's leg from the raw bars, candles and settlements, the split, the
   netting and the account as a plain loop over minutes, and confirms the 2x cell of all three, as stored and halved, within 1e-9.
   It takes over the targets and the paths of the fills and events, which check 1 ties to the stored ones.

## The reading

At **2x in the halved case**, all three books, netted:

1. the equity at the lower end is under **10,000 EUR**;
2. no liquidation;
3. the worst drop is at most **50 %** of the starting equity;
4. the three together need less at the lower end than the best of the three pairs (the one that needs least, same case).

All four: **"worth a proposal once the ladder allows it"**. Otherwise: **"side income at most"**, with the number.

The fourth condition is a weak one: the three carry one more book on the same equity than a pair does, so any book that earns enough
will meet it. The third holds against that. Neither reading proposes real money, a leverage, a split or a change to a book: F1, F2, C1, `paper-upbit-fade`
and m4_hl_small stay as they are.

## Limits known now

2024 sets the split and is also in the window. The bids' take profits and exits stay spot's, fills only Hyperliquid would have given
are missing. The maintenance margins are stand-ins, the venue's own table is not stored. An event lasts a week and M4 holds for
weeks, so draws of single weeks miss some of their dependence and the lower end is somewhat too kind. Not in the numbers: tax, outages, thinner books in a crash,
delistings, and whether any of the three edges is real.

## Trials

Two trials, family hand: `hand:three_books_capital:L1` and `hand:three_books_capital:L2`, one per leverage, counted only (no
Sharpe stored), registered in R5 before the numbers (the run's registry copy) and declared in `lab.ops.trial_audit`. The two
cases, the pairs and the books alone pick nothing.

No number.
