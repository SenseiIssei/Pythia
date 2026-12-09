# cb_perp_t5 (T5): S1's stink bids on Coinbase's US perp-style futures, paper only (pre-registration)

Pre-registered on 2026-12-09, before the study's code and before any futures candle was read. The owner decided on
2026-12-09: "T5 nur auf Papier rechnen". The question: S1's rule loses after Coinbase's spot fees (0.25 / 0.50 %),
but Coinbase shows the owner's account 0.02 % on US futures; does the rule earn on Coinbase's perp-style futures at
that cost? A paper study on public history only.

**Whether the owner may trade these futures at all is not settled.** They are listed on Coinbase Derivatives (CDE), a
US venue under US rules; whether a private client living in Germany may open, be approved for or trade them is
unclear, and so is Coinbase International. This study changes nothing about that: no order, no preview of an order,
no futures account, no application, no enrollment, no unlock is touched; nothing a live bot, an executor, a key or
the engine reads changes. A pass would answer only the arithmetic, never the permission.

What was seen before writing (read-only connector and Coinbase's public product page, 2026-12-09 about 10:30 UTC):

- the products: BIP-20DEC30-CDE (nano BTC Perp, 0.01 BTC a contract), ETP-20DEC30-CDE (nano ETH Perp, 0.1 ETH),
  SLP-20DEC30-CDE (nano SOL Perp, 5 SOL); hourly funding; one contract the smallest order; their prices that
  moment put one contract at about 490, 145 and 305 USD; overnight margin about 21 to 56 % of that;
- the owner's futures rates: maker 0.02 %, taker 0.02 %, marked as a promotion, with "cost plus commission" (a fee
  per contract on top, whose size the tool does not give);
- the public candle endpoint answers for BIP (`api.coinbase.com/api/v3/brokerage/market/products/<id>/candles`),
  read once for a window in 2020 that holds no candle. No candle, low or fill of these products.

Known from before: S1 on Binance spot 2022-12 to 2026-11 grossed 93.7 bps a fill pooled, 23.2 bps in its last year.

## Data

The public 1 minute candles (granularity ONE_MINUTE, 350 a request, paced) of BIP-, ETP- and SLP-20DEC30-CDE, from
2025-07-01 00:00 or the first minute the endpoint returns if later, to 2026-12-01 00:00 UTC, fetched once and kept in
memory; nothing is written to the lake. A minute not returned does not exist. The twin: Binance spot's 1 minute
candles of BTC, ETH and SOL in the same window, from the lake.

## The rule (S1's, exactly as `lab.experiments.stinkbid_s1` runs it)

Levels 4, 7 and 10 % below the last close before every full UTC hour, filled when a minute's low is 0.2 % through,
out at +3 % (0.2 % through) or the close after 6 hours, one position per coin and level, long only; S1's `hours`,
`simulate`, `book` and `stats` unchanged, on each perp's own minutes. Returns in bps of the order; the 90 USD book
(10 USD an order) as S1's, unlevered; the contract size is reported, not modelled.

## Costs

- Judged: 10 bps a round trip: 0.02 % in and 0.02 % out (the owner's promotional rate), 3 bps adverse selection as
  in S1, and 3 bps for the per contract exchange and clearing fees whose size is not known.
- Reported, not judged: 20 bps a round trip (no promotion, a thinner book) and the owner's spot eu_entry fees (C1's:
  maker in, maker on a take profit, taker on a time exit). Funding is not charged: positions last 6 hours at most,
  and CDE's funding history is not public to this study; the funding rate seen (a few millionths an hour) is reported.

## Periods

The whole window is judged, split at the middle minute between the first and the last returned minute into two
halves; a fill belongs to the half of its fill minute.

## The pass (all must hold; the perps' minutes, 3 coins and 3 levels pooled, 10 bps)

1. at least 30 fills;
2. mean net per fill above 0 bps with a t statistic above 2;
3. both halves with a positive net P&L sum (a half without a fill is not positive);
4. the 90 USD book's drawdown below 15 %.

## Reported, not judged

The same at 20 bps and at eu_entry; each coin, level and half; gross per fill, take profit share; the Binance twin at
the same costs and the fill match by coin, level and hour; minutes returned per product; the capital one contract per
coin and level would tie up (notional and overnight margin at the prices seen above), against the owner's account.

## What follows

Pass: a note to the owner that the arithmetic works on CDE at the promotional rate, with the open permission
question and the contract sizes said plainly; nothing more until the owner has settled whether the owner may trade them.
Fail: the futures idea ends here. No level, coin, cost, window or venue is tried after a number is seen.

## Trials

One trial, `hand:cb_perp_t5:rule`, family hand, registered in R5 by the run before it fetches the first candle, and
declared in trial_audit.

## Output

`lab.experiments.cb_perp_t5`, `results/cb_perp_t5.md` and `.json`, `tests/test_cb_perp_t5.py` on synthetic minutes
without network.

No number.
