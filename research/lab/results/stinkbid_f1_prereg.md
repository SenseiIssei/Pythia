# F1: stink bids forward on Hyperliquid's own minutes, paper (pre-registration)

Pre-registered 2026-12-01, before the code and before any recorded minute. Follows S1 (`results/stinkbid_s1.md`:
passed on Binance spot 2022-12 to 2026-11, 346 fills, +85 bps net a fill, 4 of 4 years positive, drawdown 3.2 %, but
the last year +14 bps on 42 fills, t 0.3). S1's own text: a pass is a reason for a forward record on Hyperliquid's
candles, never for money. What was looked at before writing: that the lake has no Hyperliquid minutes yet (only
`free/hyperliquid` ctx and funding), that `candleSnapshot` gives at most the last 5,000 candles (about 3.5 days of
minutes), and that the live Binance minutes are stored under `candles/source=binance_rest/asset=X/tf=1m` (layout
only). No price was read.

## Recording (`lab.collect.hl_candles`, job `free-hl-candles`, hourly at :50)

`candleSnapshot` with interval 1m for BTC, ETH and SOL, from the newest stored minute (at most 3 days back) to now;
only minutes that have closed. Stored point in time (`lab.collect.pit`) in `free/hl_candles/m1.parquet`, key
(coin, ts_us), ts_us the minute's open: open, high, low, close, volume. Health in `free/hl_candles/health.json`, a
`feeds` row. A gap the API no longer serves stays a gap.

## Paper book (`lab.paper.stinkbid`, job `paper-stinkbid`, daily at 01:10 UTC)

S1's rule unchanged (`lab.experiments.stinkbid_s1`: levels 4, 7, 10 %, bid at the hour's reference close, fill when
the low is 0.2 % through, take profit +3 % with the same 0.2 %, time exit at 6 h, 9 bps a round trip, one position per
coin and level, 10 USD an order, 90 USD cash), replayed every day on every stored Hyperliquid minute from
2026-12-02 00:00 UTC to the last full hour. A position whose exit the data has not reached is open and marked at the
last close. The twin: the same replay on the live Binance minutes of the same span, reported next to it, never
judged. Book in `<data>/paper/stinkbid/`: fills.csv (venue, coin, level, fill, entry, exit, how, net, open),
journal.csv (day, `equity_usd` of the Hyperliquid book, closed and open fills, the twin's equity and fills),
latest.json.

## Judged on 2027-12-01 (twelve months)

On the Hyperliquid book's closed fills, all must hold:
1. at least 20 closed fills;
2. mean net return per fill above 40 bps;
3. the book's drawdown below 15 % (S1's hourly equity rule).
Fewer than 20 fills on 2027-12-01: the record runs twelve more months once, then is judged the same way on all its
fills. Pass: a proposal to the owner for real orders (10 USD each, post-only, through `lab.paper.hl_live`'s gates),
his decision. Fail: the idea ends.

Reported every day, not judged: fills on Hyperliquid against the twin's fills in the same hours and levels (both,
only one), the mean net on each, the deepest low under each bid.

## Trials

One trial, `hand:stinkbid_f1:forward`, registered when judged, declared now in trial_audit.

No number.
