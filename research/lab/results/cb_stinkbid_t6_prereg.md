# cb_stinkbid_t6 (T6): S1's stink bids, unchanged, on Coinbase's own minutes, 2022-12 to 2026-11 (pre-registration)

Pre-registered on 2026-12-09, before the study's code and before any Coinbase 1 minute candle of the window was read.
The owner chose this study on 2026-12-09 (idea T6 of the Coinbase ideas). C1 (`stinkbid_c1_prereg.md`) runs S1's rule
forward on Coinbase's minutes since 2026-12-03 and is judged in 2027; this study asks the same question backwards: do
S1's deep wicks happen on Coinbase's book as they did on Binance's, and does the rule earn anything after the fees
the owner's account really pays? Paper only, history only: nothing C1's book, the executor `cb_live`, a key or the
engine reads changes; no order.

What was known before writing: S1 on Binance spot BTC, ETH and SOL, 2022-12 to 2026-11 (`stinkbid_s1.md`): 346
fills, gross 93.7 bps a fill pooled, 23.2 bps in its last year (2025-12 to 2026-11); at a 50 bps round trip that
leaves about +44 bps pooled and about -27 bps in the last year (C1's own arithmetic). The owner's spot rates, read
with the connector on 2026-12-09: maker 0.25 %, taker 0.50 % (C1's eu_entry). Coinbase's hourly BTC-USD closes were
used by T3 (`cb_premium_t3`). No Coinbase minute of the window, no Coinbase low, no fill. An expected outcome: a
fail on the last year.

## Data

Coinbase Exchange's public 1 minute candles (`GET /products/{BTC,ETH,SOL}-USD/candles`, granularity 60, no key),
minute opens from 2022-12-01 00:00 to 2026-12-01 00:00 UTC, fetched once by the run (300 a request, paced) and kept
in memory; nothing is written to the lake. A minute Coinbase does not return does not exist (S1's rule: an hour with
no minute before it places no bid). The twin: Binance spot's 1 minute candles of the same coins and window from the
lake (`hist/binance_spot/klines_1m`), as S1 reads them.

## The rule (S1's, exactly as `lab.experiments.stinkbid_s1` runs it)

- Per coin three levels d = 4 %, 7 % and 10 %; at every full UTC hour the bid is `close x (1 - d)`, the close of the
  last minute before the hour (when that minute lies within the hour before), standing for 60 minutes.
- Fill: the first minute in the hour whose low is at least 0.2 % below the bid, filled in full at the bid.
- One position per coin and level; exit at `entry x 1.03` filled 0.2 % through, else the close of the first minute
  ending 6 hours or more after the fill. No stop. 10 USD an order, a 90 USD book (3 coins x 3 levels).
- S1's functions are called unchanged (`hours`, `simulate`, `book`); only the minutes come from Coinbase.

## Costs (C1's, per fill)

- Judged: eu_entry, the owner's tier: the maker rate 0.25 % on the entry (a resting bid), the maker rate 0.25 % on a
  take profit (a resting sell), the taker rate 0.50 % on a time exit; a round trip costs 50 or 75 bps.
- Reported, not judged: mid (0.40 / 0.60 %), intro (0.60 / 1.20 %), and S1's 9 bps a round trip (the rule's edge on
  Coinbase's book before Coinbase's fees).

## Periods

Judged: 2022-12-01 to 2026-11-30, S1's four 12 month blocks (Y1 2022-12 to 2023-11, Y2 2023-12 to 2024-11, Y3
2024-12 to 2025-11, Y4 2025-12 to 2026-11); a fill belongs to the block of its fill minute. Nothing before.

## The pass (all must hold; Coinbase's minutes, 3 coins and 3 levels pooled, eu_entry)

1. at least 50 fills;
2. mean net per fill above 0 bps with a t statistic above 2;
3. at least 3 of the 4 blocks with a positive net P&L sum (a block without a fill is not positive);
4. the last block (Y4) with a mean net per fill above 0;
5. the 90 USD book's drawdown below 15 %.

## Reported, not judged

- The same table at mid, intro and 9 bps; each coin, level and block; gross per fill, take profit share, worst fill.
- The twin on Binance's minutes at the same costs, and the match: fills on both venues in the same coin, level and
  hour, only on Coinbase, only on Binance; the gross per fill of the matched ones on each venue.
- The minutes Coinbase returned per coin, and the hours without a bid for lack of a minute.
- Net USD a year on the 90 USD book at eu_entry.

## What follows

Pass: C1's forward book and its judging stay as they are (a history pass judges nothing forward); the owner hears
that S1 earned after his fees on Coinbase's own book. Fail: C1 keeps recording as a measurement, and the owner hears
plainly that the rule did not earn after his fees on Coinbase's history, which weighs against ever arming `cb_live`;
nothing is switched by this study either way. No level, coin, fee, window or variant is tried after a number is
seen.

## Trials

One trial, `hand:cb_stinkbid_t6:rule`, family hand, registered in R5 by the run before it fetches the first candle,
and declared in trial_audit.

## Output

`lab.experiments.cb_stinkbid_t6`, `results/cb_stinkbid_t6.md` and `.json`, `tests/test_cb_stinkbid_t6.py` on
synthetic minutes without network.

No number.
