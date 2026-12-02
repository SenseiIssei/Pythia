# C1: stink bids forward on Coinbase's own minutes, paper first (pre-registration)

Pre-registered 2026-12-02, before the code and before any recorded minute. Follows S1 (`results/stinkbid_s1.md`:
passed on Binance spot 2022-12 to 2026-11, 346 fills, +85 bps net a fill at 9 bps a round trip, 4 of 4 years
positive, drawdown 3.2 %, but the last year +14 bps on 42 fills, t 0.3) and runs beside F1
(`results/stinkbid_f1_prereg.md`, the same rule on Hyperliquid). The owner asked on 2026-12-02 for Pythia to trade
on Coinbase as well, paper first. What was looked at before writing: S1's result, F1's pre-registration, Coinbase's
public candle endpoint (layout only) and the fee figures below. No Coinbase price was read.

What C1 is for, said plainly: S1 was tested on spot minutes, which is what Coinbase sells, but at Hyperliquid's
costs. Coinbase's costs are five to thirteen times higher. On S1's own gross (93.7 bps a fill pooled, 23.2 bps in
the last year) a 50 bps round trip leaves +44 bps pooled and -27 bps in the last year; 120 bps leaves -26 and -97.
C1 cannot change that arithmetic. It records whether the fills happen on Coinbase's book as they did on Binance's,
and it is the paper record the executor needs before any real order.

## Recording (`lab.collect.cb_candles`, job `free-cb-candles`, hourly at :52)

Coinbase Exchange's public candles (`api.exchange.coinbase.com/products/{BTC,ETH,SOL}-USD/candles`, granularity
60), from the newest stored minute (at most 3 days back) to now, 300 minutes a request; only minutes that have
closed (the open minute is dropped). Stored point in time (`lab.collect.pit`) in `free/cb_candles/m1.parquet`, key
(coin, ts_us), ts_us the minute's open: open, high, low, close, volume. Health in `free/cb_candles/health.json`, a
`feeds` row. A minute without trades is absent on Coinbase; it stays absent. The USD book is the one Coinbase also
quotes as -USDC (one unified book), the pair the executor trades.

## Paper book (`lab.paper.stinkbid_cb`, job `paper-stinkbid-cb`, daily at 01:15 UTC)

S1's rule unchanged (`lab.experiments.stinkbid_s1`: levels 4, 7, 10 %, bid at the last close before every full
hour, fill when a minute's low runs 0.2 % through, out at +3 % or after 6 hours, one position per coin and level,
10 USD orders, a 90 USD book), replayed every day on every stored Coinbase minute from 2026-12-03 00:00 UTC to the
last full hour. Only the costs change. A fill pays the maker rate on entry (a resting bid), the maker rate on a
take profit (a resting sell) and the taker rate on a time exit (a market sell). Three fee schedules, each its own
book, all three written every day:

| schedule | maker | taker | round trip with a take profit | with a time exit | where it comes from |
|---|---|---|---|---|---|
| eu_entry | 0.25 % | 0.50 % | 50 bps | 75 bps | Coinbase Advanced, EU, first tier from 10,000 USD a month (the change of 2026-09-16, as reported) |
| mid | 0.40 % | 0.60 % | 80 bps | 100 bps | the lowest tier as listed before that change |
| intro | 0.60 % | 1.20 % | 120 bps | 180 bps | the dearest intro tier reported in 2026 |

The judged book is the cheapest schedule whose maker and taker rates are both at or above the rates the owner's
account really pays, read by the executor from `GET /api/v3/brokerage/transaction_summary` the first time the owner's key
exists. Until then, and if that read never happens, `intro`. An account paying more than `intro` has no book: the
executor refuses. The account's rates are a fact about the account, not about the outcome, so picking by them
selects nothing after the fact.

A fill whose exit the data has not reached is open, marked at the last close less the entry's maker fee. The
twin: the same replay on the live Binance minutes (`lab.candles.store`, binance_rest), reported, never judged; the
journal counts fills in both, only on Coinbase and only on Binance, by coin, level and hour.

Book: `<data>/paper/stinkbid_cb/` (fills.csv, journal.csv, latest.json).

## Judging

Judged on 2027-12-03 on the judged book's closed fills: at least 20 closed fills (S1's 50 are not reachable in a
year at its rate of about 40; with fewer, twelve more months once, as F1), mean net per closed fill above 0 bps
after Coinbase's fees, and the book's drawdown below 15 %. All three: pass. Anything else: fail, and the owner is
told to withdraw the executor's ack. One trial, `hand:stinkbid_c1:forward`, declared here and registered when
judged. No level, coin, fee or variant is tried after seeing a number.

## The executor (`lab.paper.cb_live`, job `cb-live`, added disabled)

Real orders only when every gate holds, each refusal a line in `live/log.jsonl` (a card only when the reasons
change):

- env: `CB_LIVE_DIR/cb-live.env` names the key (`CB_LIVE_KEY_NAME`), the file holding its ECDSA private key in PEM
  (`CB_LIVE_KEY_FILE`) and the portfolio it is bound to (`CB_LIVE_PORTFOLIO`). The owner makes the key on
  Coinbase's developer platform: View and Trade, never Transfer, ECDSA, the server's IP on its allowlist, bound to a
  portfolio of its own.
- ack: `cb-live.ack` with the line `I accept that I can lose all of it` and a line `date=YYYY-MM-DD` not in the
  future.
- record: the paper book has at least 30 days in its journal. 30 days are about 3 fills: they test the plumbing,
  not the edge. Going on after them is the owner's call, written as the ack.
- key: `GET /key_permissions` says can_trade true, can_transfer false, and the portfolio named in the env file. A
  key that can transfer is refused, whatever else holds.
- fees: the account's rates fit one of the three schedules (above); that schedule is the judged book from then on.
- account: the portfolio's value above 0 and at most 120 USD.
- stop: the value above 80 % of the value at the first armed run; once below, stopped for good (only the owner
  clears it). The day: 8 % below the UTC day's first value sets GO_FLAT in the live folder.
- flat: no GO_FLAT in the book's folder nor its live folder.

On a refusal by stop, day or flat with every other gate holding, the executor cancels its open orders and sells,
at market, only the coins its own bids bought. It never touches anything else in the portfolio, never moves money
between portfolios and cannot withdraw (the key has no Transfer right, and the code has no such call).

What it does when it may: every 5 minutes it syncs its orders; at a new hour it places post-only limit bids that
expire at the hour's end (`limit_limit_gtd`) at 4, 7 and 10 % below the last minute's close of BTC-, ETH- and
SOL-USDC, 10 USD each, for every coin and level without a position; a filled bid gets a post-only limit sell at +3 %;
after 6 hours an unsold position is sold at market. Live fills will not equal the paper's (a real bid fills on the
touch, the paper only 0.2 % through); `live/log.jsonl` records every live bid, fill and exit next to the paper's
`fills.csv`, so the difference is seen.
