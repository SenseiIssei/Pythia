# cb_listing_t7 (T7): is a coin freshly listed on Coinbase one to leave alone for a month? (pre-registration)

Pre-registered on 2026-12-09, before the study's code and before any price of it was read. The owner released it the
same day (idea T7 of the Coinbase ideas). Spot on Coinbase can only be bought, not sold short, so the question is a
**filter**, not a book: should a book that picks coins on Coinbase leave a coin out for its first month there? Paper
only, history only: no order, no key, no account; nothing a running book or the engine reads changes.

**What was seen before writing, and why this is not a clean idea.** The proposal said no listing idea was tested
before; that was wrong. W6 (`results/listings.md`, 2026-10-15) already measured coins with 30 days or more on Binance
that were then listed on Coinbase (141) or Kraken (165), priced on Binance, net of 35 bps a side, against BTC: out of
sample -2.8 % at 3 days, -3.4 % at 7, -9.1 % at 30 (114 events). N3 (`hl_listing_short_n3.md`) saw new Hyperliquid
perps lag BTC by 458 bps over 30 days. So a negative average here is the expected outcome, and rules 2 and 3 below
alone would prove little. What W6 did not ask, and what T7 is for: (a) the coins W6 left out, those without 30 days on
Binance first; (b) prices on Coinbase's own book; (c) a comparison with Coinbase's older coins instead of BTC alone,
since a filter chooses between coins; (d) whether it is the listing's first month, or just these coins, at any age.
Also looked at on 2026-12-09: the public product list (names and status: 497 USD products, 398 online, 99 delisted)
and, for 11 of them, only the dates and the number of daily candles. No price and no volume was looked at. Seen there:
the delisted products still answer, and the candles run on without a gap after a delisting or a halt.

## Data

- Coinbase Exchange's public product list and daily candles (`GET /products`, `GET /products/{id}/candles`,
  granularity 86400, no key) of every product quoted in USD, delisted ones included, days from 2019-06-01 to
  2026-06-30, fetched once by the run, paced, kept in memory. Nothing at or after 2026-07-01 is asked for (R6's
  lockbox stays shut).
- A day counts as **traded** when its candle has a volume above 0. Candles without volume only carry the last price.
- The first hourly bar of each coin's USDT pair on Binance, from the lake (`hist/binance_spot/klines_1h`), only to
  tell which events W6 could have seen.
- Left out by name, before any price: stablecoins, gold and wrapped or staked duplicates (BUSD, CBETH, DAI, EURC,
  GUSD, GYEN, JITOSOL, LSETH, MSOL, MUSD, PAX, PAXG, PYUSD, RAI, USD1, USDS, USDT, UST, WBTC). Left out as events, but
  not as older coins: new tickers of a coin Coinbase already traded (AXL, CFG, G, GLM, MANTLE, NOM, POL, RENDER,
  RONIN, SKY, SYRUP, T, WRON, ZETA). Coinbase drops some products from its list altogether; those are missing here.
- If more than 5 % of the products do not answer, nothing is judged.

## Events and returns

- **Listing day L**: a product's first traded day. **Event**: L from 2021-01-01, entry and exit by 2026-06-30.
- **Entry** at the close of day L + 1, the first full UTC day. **Exit** at the close of day L + 1 + 30. A coin
  delisted or halted inside keeps its last price.
- **Older coins**: every product (the named ones above apart) whose first traded day lies at least 365 days before
  the entry day and which traded on the entry day; at least 10 of them, else the event is left out and counted. Their
  return is the equal-weighted mean over the same days.
- **Excess** = the coin's return minus the older coins' return. No fee: a filter swaps one purchase for another.
- **The same coin later**: the same excess from the close of day L + 91 to the close of day L + 121, for events whose
  day L + 121 lies by 2026-06-30 and where the coin traded on day L + 91.
- **Unseen by W6**: events whose ticker has no Binance USDT pair that began at least 30 days before L.

## The pass (all must hold; 30 days, all events pooled)

1. at least 100 events, at least 40 of them unseen by W6;
2. mean excess below 0 with t below -2, and the 95th percentile of a bootstrap over listing months (10,000 draws,
   seed 7) below 0;
3. mean excess below 0 in at least 4 of the 6 years of L (2021 to 2026), and over all L from 2025-01-01 together;
4. mean excess of the events unseen by W6 below 0;
5. the first month worse than the later one: the mean over events of (excess from L + 1, minus the same coin's excess
   from L + 91) below 0.

Reported, not judged: the median and the share of coins that beat the older ones; the same over 1 and 7 days from the
same entry; the excess over BTC; rule 4's and rule 5's t; each year; the effect of the five largest winners left out;
the events whose volume fell to 0 inside; and what a buyer would have made: the coin's return net of the owner's
taker rate, 0.50 % on each side.

## What follows

Pass: a written proposal to the owner that books picking coins on Coinbase leave a coin out until 31 days after its
first day there, after looking up whether that would change any of today's books; nothing is switched. Fail: the idea
ends and the result stays as a record. Buying listings is not judged and not proposed either way. No day, age,
benchmark, coin list or variant is tried after a number is seen.

## Trials

One trial, `hand:cb_listing_t7:rule`, family hand, registered in R5 by the run before it fetches the first candle, and
declared in trial_audit. The 1 and 7 day returns, the years and BTC are views of the same rule, nothing is picked.

## Output

`lab.experiments.cb_listing_t7`, `results/cb_listing_t7.md` and `.json`, `tests/test_cb_listing_t7.py` on synthetic
candles without network.

No number.
