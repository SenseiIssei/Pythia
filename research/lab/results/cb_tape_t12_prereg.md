# cb_tape_t12 (T12): were T5's fills real? Its 78 fills against the perps' own trades (pre-registration)

Pre-registered on 2026-12-09, before the code and before any trade around a fill was read. The owner chose it on
2026-12-09 ("T12 Käufe prüfen") from the session's proposals. T5 (`results/cb_perp_t5.md`) passed on one minute
candles of Coinbase's perp-style futures: 78 fills, +95.1 bps net a fill at 10 bps, t 2.98, against +37.9 bps on
Binance's candles. Its reading names the doubt: a low or a high of a thin minute can be one small trade. The trades
themselves are public, so each fill can be looked up. Paper and history only: no order, key or account.

**Whether the owner may trade these futures is still open.** Nothing here answers it.

## Known before writing

- All of T5's numbers, its halves, coins and levels; 24 of its fills are on the perps only.
- The trade endpoint was tried on minutes picked by the clock, not by the rule: 2025-07-22 16:00 (SOL, no trade),
  2025-07-25 13:30 (BTC), 2025-12-01 00:00 (BTC; SOL its first hour), 2026-02-04 14:30 to 14:39 (BTC),
  2025-08-06 13:30 (SOL, no trade), 2026-06-01 00:00 (ETH; SOL its first hour). On the ten BTC minutes of
  2026-02-04 volume, low and high of the trades equal the candle's exactly. T5's json holds no fill list and none was
  rebuilt, so whether one of these minutes lies near a fill is not known. The trades carry no bid, no ask.
- What to expect: a venue that fills by price must fill a resting bid before any trade below it, so one contract
  traded through is in principle a fill. The doubt is about prints that are not such a trade and about exits at a
  stale last price. A pass is therefore more likely than not, and worth only what it says.

## Data

`GET api.coinbase.com/api/v3/brokerage/market/products/<id>/` `candles` (as T5) and `ticker` (trades, 1,000 a request,
newest first, paged back by time, duplicates dropped by trade id), BIP-, ETP- and SLP-20DEC30-CDE, 2025-07-01 to
2026-12-01, no key, paced. Trades are fetched only for the minutes named below. Binance's twin: the lake, read only.

**Gate 1, the same fills:** T5's own functions on candles fetched anew must give 78 fills and +95.1 bps (within 0.1).
Otherwise the history was changed and nothing is judged. **Gate 2, the whole tape:** in at least 95 % of the fetched
minutes the trades' low and high equal the candle's; otherwise nothing is judged.

## The strict replay of each T5 fill

Same coin, level, bid, hour, take profit of +3 % and 6 hours; S1's 0.2 % through stays. Added:

1. **Entry.** The bid rests from 10 seconds after the hour's start (an order needs time to be placed). It counts as
   filled at the bid when, within its hour, **at least 10 contracts** in total traded at 0.2 % or more below it; the
   fill's time is the trade that completes the 10. Else the fill did not happen and earns nothing.
2. **Take profit.** It rests from the minute after the fill, at least 10 seconds after it, and counts when at least 10
   contracts in total traded at 0.2 % or more above it before the time exit. Filled at its price.
3. **Time exit.** 6 hours after the fill minute's end a market sell gets the **lowest** trade price of the next minute
   that has a trade, not the last price before. (No such minute before the data ends: the last close.)
4. **One position per coin and level.** If the strict exit is later than T5's and T5's next bid of that coin and level
   was placed while the position was still open, that next fill is dropped.

One contract is the owner's smallest order; 10 contracts are about 0.1 BTC, 1 ETH or 50 SOL. Only T5's own fills are
replayed: a bid that could have filled later because the strict rule freed its place is not looked for. Minutes
fetched: the fill's hour from T5's fill minute on, and the holding time, each only where the candle's low or high
reaches the price in question.

## Verdict

T5 **stands** when T5's own four rules hold on the strict fills at 10 bps a round trip (T5's window and halves):

1. at least 30 fills;
2. mean net per fill above 0 with a t statistic above 2;
3. both halves with a positive net P&L sum;
4. the 90 USD book's drawdown below 15 %.

Any rule missed: T5 does **not stand** on the tape, and its pass is withdrawn in this study's text (T5's file stays
as it is, with a pointer).

## Reported, not judged

How many fills are confirmed, filled later in the hour, or gone, and what each of the four changes costs in bps; the
same replay with 1 and with 50 contracts; 20 bps a round trip; contracts and trades through each bid (median,
smallest); the fills on the perps only against those Binance shares; the number of separate days with a fill and the t
statistic over day sums, because fills of one crash are not separate bets; coins and levels; how old the reference
close was at the bid.

## What follows

Stands: T13 (the rule on more of these perps) has a ground and may be proposed again; still no order, and the open
permission question first. Does not stand: the futures branch ends, T13 and T14 are withdrawn. No contract number,
delay, level or coin is tried after these numbers.

## Trials

**No trial**: no new rule, no parameter picked, nothing selected; T5's registered rule is replayed with stricter
fills on the same window, which can only take its pass away. R5's registry does not change (declared 0 in
`lab.ops.trial_audit`).
