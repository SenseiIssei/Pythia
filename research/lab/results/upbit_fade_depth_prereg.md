# The Upbit fade's order size limit from recorded Hyperliquid books (pre-registration)

Registered 2026-12-30 and committed alone, before the study's code and before any book was walked for it. Context:
`results/review_2026-10-27.md` (sections 2 and 3), `results/event_books_capital.md` (992 USD a leg, a stand-in),
`results/three_books_capital.md` (that limit binds first, from 3,143 EUR at 2x; at 10,878 EUR a leg would be 3,434 USD),
`results/stinkbid_exit_depth.md` (the same measurement for the bids: 103 to 1,943 USD), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox from
2026-07-01), the readiness ladder (`lab.ops.ladder`). Code, written after this file: `lab.experiments.upbit_fade_depth`, a
second program `lab.experiments.upbit_fade_depth_check`. Result: `results/upbit_fade_depth.md` and `.json`. Nothing here may
change once a number exists. Paper only: no download, account, key, order or book; nothing a live bot, a wallet or the engine
reads changes, and the paper book `upbit_fade`, its rule and its caps stay as they are.

## Question

992 USD is the 10th percentile of the depth within 10 bps of the mid. It is not a cost, and 37 % of those books end inside
the 10 bps, so it is a lower bound. What does the whole pair cost at each size on the recorded books, and up to which size
does it stay at the 40 bps the fade was judged at?

## Said openly

- **0 trials.** No event, rule, day, stop or cost level changes and nothing is searched: a cost measurement on events already counted.
  Declared in `lab.ops.trial_audit`.
- **`upbit_quotes` has recorded no listing week yet** (seeded 2026-12-24; its one new market has no perp). These are books of
  comparable coins. The result **proposes no real money and no larger order**, whatever comes out.
- **The general recorder did run through listings, which the task did not know.** Of the unread markets of
  `results/upbit_fade_unread_events.csv` three are among the recorded coins with their week inside the window: STRK (listed
  2026-12-07), BNB (12-15) and NOT (12-17, recorded only from 12-20). Those events are the lockbox's one look, which has not been
  made. So **no price move of theirs is computed**: their books of the days d + 1 to d + 8 are in none of the sets below. Their
  cost against the mid in the paper book's hours of d + 1 (entry) and d + 8 (exit) is shown apart. That is a cost of a moment, says
  nothing about direction or return, and decides nothing: two entries and three exits are no measurement.
- **Looked at before writing**: layout, coins, slots and days of the books, and the number of stressed books per coin (section 2), for which
  only mids were compared. No spread, walk or cost at any size. That count: 36 days, 62 of the 72 comparable coins with
  at least 30 stressed books, every event with at least three such coins among its five. INIT (2,845) and STRK (1,769) have the most.
- Known from before: `event_books_capital`'s depths (10th percentile 992 USD, median 21,196).

## 1. Books and coins

`<data>/perps_books/hyperliquid`, slots of the full UTC days 2026-11-24 to 2026-12-29, one book every 5 minutes, up to 20 levels a side.

- **Comparable coins**: the 72 that `event_books_capital` matched to its 48 events, five an event by volume, exactly as stored there.
- **Past event coins**, apart from them and not deciding: every recorded coin with a judged event in
  `results/upbit_listing_fade_events.csv`. A coin can be in both.
- A book without a bid or an ask, or crossed, has no mid: **broken**, left out, counted. So is a slot without a usable BTC book.

**The walk.** A leg of S USD is the quantity S / mid. Selling goes into the bids from the best one down, buying into the asks from
the best one up. Cost in bps of S: the distance of the average price from the mid, against us. If the 20 levels end first the
order is **not filled** and its cost infinite, never cheap. Sizes: 250, 500, 1,000, 2,000, 3,500, 5,000, 10,000 USD.

- **Entry** of the pair: sell the coin, buy BTC, both in the same slot. **Exit**: buy the coin back, sell BTC, same slot.
- Fees: 4.5 bps a fill, four fills, 18 bps. What is left for the books under 40 bps is 22.

## 2. The two sets

1. **Trading hours**: the slots from 00:30 to 03:30 UTC, both included, the runs of the paper book.
2. **Stressed**: the coin's mid is at least 10 % above its mid exactly 24 hours before (the same slot of the day before; without a
   usable book there, not stressed), at any hour. The short leaves in a squeeze, so **this set decides the exit**.

Stated with them: books, separate days, coins. Neighbouring stressed books are one squeeze, so the days count more than the books.

## 3. The limit

**Round trip of a coin at a size** = 18 + mean entry cost in trading hours + mean exit cost in the stressed set. **The coin's limit is the
largest of the seven sizes at which that is at or under 40 bps.** One book that is not filled makes the mean infinite, so the size
does not pass. 0 if 250 USD fails; nothing between the sizes and nothing above 10,000, which means "10,000 or more".

- A coin with under **30** stressed books, or trading hours on under **7** days, has **no limit of its own** and is left out of its events. An
  event none of whose five coins has one keeps 992 USD.
- **The study's limit is the 10th percentile over the 48 judged events**, taken as `event_books_capital` did: every event weighs 1, shared
  equally by its coins that have a limit; the smallest limit with at least 10 % of the weight at or below it.

## The reading, fixed now

- **"the limit was the stand-in"** from 2,000 USD on;
- **"the limit is real"** under 1,250 USD;
- otherwise **"in between"**. By this percentile the limit is always one of the seven sizes or 992, so it cannot fall there; the third
  version below can.

Beside it, not deciding, each with what it would read:

1. the exit from the trading hours' books instead of the stressed ones (a calm exit);
2. up to 1 % of a set's books not filled allowed, the mean over the filled ones (20 levels are what the recorder keeps, not the
   whole book, so a size not filled can be the recording's end and not the market's);
3. one number an event, the median of its coins' limits, and numpy's 10th percentile over the 48;
4. 992 USD for the coins without a limit of their own.

For each coin: whether its limit ends at the cost or at a book that did not hold the next size.

## 4. In the accounts

The new limit goes in the place of 992 USD, nothing else changes: `event_books_capital` (the fade alone, the pair) and
`three_books_capital` (every set of books with the fade in it, M4 as stored and halved), 1x and 2x. Per cell, before and after: the equity from
which the fade's limit binds, which limit binds first and from where, and the income a month up to there from the mean
and at the lower end, before tax. The bids' limits stay each study's own (103 and 1,943 USD), M4's 1,500.

**The checks that come first; one that fails stops the run and there is no result.** Equal means within 1e-12 relative, a double's
rounding.

- `event_books_capital`'s depth again from the books and volumes, with the 992 USD, every stored field.
- Its fills, events and stored cells rebuilt, every field.
- `three_books_capital`: its cells without M4 rebuilt with the stored split; for all cells the needs, orders and binding limits from the
  stored weeks. M4's own path is not fitted again: the limit enters only after the account, and the stored weeks are what it is
  applied to.

**After the run** a second program without this one's code walks a sample of books, drawn with a fixed seed, to the same costs (within
1e-9 bps), and works out the coins' limits its own way.

## Limits known now

- Comparable coins in ordinary weeks, not a listing week. A listing week can be deeper (everyone trades the coin) or thinner.
- One book every 5 minutes: the seconds in which a squeeze empties the asks are mostly missed. A shown quote can be pulled.
- 36 days, one market climate. Stressed means 10 %; the fade's worst event more than doubled.
- After a rise the short is worth more than N, so buying it back is a larger order than the S walked here, and its cost in bps of N larger.
- The BTC leg is walked at the coin's slots; fees are the base tier.

No number.
