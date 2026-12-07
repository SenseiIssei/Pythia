# X17: S1's stink-bid rule, unchanged, on 17 Binance coins it never saw, pre-registration

Pre-registered 2026-12-07, before the study's code and before any price of these coins was read. S1
(`stinkbid_s1.md`) passed on BTC, ETH and SOL: 346 fills, +84.7 bps net per fill (t 5.2), but fading by year to
+14 bps on 42 fills in its last block (t 0.33). The question: is S1's pass an edge of resting deep bids in a cascade,
or luck on three coins? The same rule, nothing changed, on coins it never touched. Paper only, history only: nothing
a live bot, a wallet or the engine reads changes. Under the owner's rule of 2026-11-17 this is the one study the task
names; no level, coin or variant is tried after it.

What was looked at before writing: the lake's 1 minute archive only for its layout and months
(`hist/binance_spot/klines_1m/symbol=XUSDT/YYYY-MM.parquet` and `.absent`): the coins below have parquet months from
2020-01 or from their first listed month (AAVE, FIL and NEAR from 2020-10, AVAX and UNI from 2020-09, DOT from
2020-08, PEPE and SUI from 2023-05), all to a partial December 2026 file. BTC, ETH and SOL were rerun with S1's
unchanged code on today's lake: S1's result block reproduces exactly; the only difference is fills after 2026-12-01.
No price, low, fill or listing of the 17 coins was read.

## The coins

AAVE, ADA, ATOM, AVAX, BCH, DOGE, DOT, FIL, LINK, LTC, NEAR, PEPE, SUI, TRX, UNI, XLM, XRP: the USDT pairs of Binance
spot, from 2020-01 or the first month present. An `.absent` month is missing, not zero: its minutes do not exist, an
hour without a minute before it places no bid (S1's rule). The minutes stop at 2026-11-30 24:00 UTC (open time
before 2026-12-01 00:00); the December file is partial and not read past that.

## The rule (S1's, exactly as `lab.experiments.stinkbid_s1` runs it)

- Per coin three levels d = 4 %, 7 % and 10 %; at every full UTC hour the bid is `close x (1 - d)`, the close of the
  last minute before the hour (when that minute lies within the hour before), standing for 60 minutes.
- Fill: the first minute in the hour whose low is at least 0.2 % below the bid, filled in full at the bid.
- One position per coin and level; the next bid is the one set at the first full hour after the exit minute.
- Exit: take profit at `entry x 1.03` from the minute after the fill, filled 0.2 % through, at the take profit
  price; else the close of the first minute ending 6 hours or more after the fill; the lower of the two when both
  fall in one minute. No stop. Positions open at the end are closed at the last close (2026-11-30).
- 10 USD an order; costs 9 bps a round trip (S1's: 1.5 maker in, 4.5 taker out, 3 adverse selection). A second run
  at 20 bps a round trip for thinner books, reported, not judged.
- The book: cash 17 x 3 x 10 = 510 USD that funds every order at once; hourly equity = cash + realized net P&L +
  open positions marked at each hour's last close; drawdown the largest fall from its running peak, in % of the peak.

The code reuses S1's module unchanged in its logic (a coin list and a cost argument are added; S1's own output on
its own coins stays byte identical, tested).

## Periods

- Judged: 2022-12-01 to 2026-11-30, S1's four 12 month blocks (Y1 2022-12 to 2023-11, Y2 2023-12 to 2024-11,
  Y3 2024-12 to 2025-11, Y4 2025-12 to 2026-11); a fill belongs to the block of its fill minute.
- Before (reported, not judged): from each coin's first month to 2022-11-30.

## The pass (all must hold; judged window, all 17 coins and 3 levels pooled, 9 bps)

1. at least 150 fills;
2. mean net return per fill above 40 bps;
3. at least 3 of the 4 blocks with a positive net P&L sum (a block without a fill is not positive);
4. the last block (2025-12 to 2026-11) with a mean net per fill above 0;
5. of the coins with 10 or more judged fills, at least 60 % with a positive net P&L sum (no such coin: fail);
6. the 510 USD book's drawdown below 15 %.

## Reported, not judged

- The period before 2022-12; the whole 20 bps run (the same table of rules, read as a description); each coin, each
  level, each block; gross per fill, take profit share, worst fill, t of the net per fill.
- Net per fill by block and by tercile of the coin's 30 day realized volatility at the fill, pooled with BTC, ETH and
  SOL rerun by S1's code on the same cut (20 coins). Volatility: the standard deviation of hourly log returns of the
  closes before each full hour over the 720 hours before the hour of the fill, annualised by sqrt(24 x 365);
  terciles cut at the 1/3 and 2/3 quantiles of all judged fills of the 20 coins. Shown for the 20 together, the 17
  and S1's 3: whether S1's weak last block is fewer deep wicks (fewer fills in the high tercile) or a worse fill
  (lower net within a tercile).
- Capital: the cash the resting orders tie up (510 USD), net USD a year per 100 USD tied (judged window, at 9 and
  20 bps), the same for S1's 90 USD book; and which of the 17 Hyperliquid lists as perps today, read from
  `free/hyperliquid` in the lake (no new fetch).

## What follows from it

Pass: S1's edge is not three coins' luck; at most a pre-registration to extend F1's forward paper record, still no
money. Fail: S1's pass stands as a record but is read as likely luck on BTC, ETH and SOL; F1 and C1 keep running as
measurement only, nothing is added. No coin, level or variant is picked from these numbers either way.

## Trials

One trial, `hand:stinkbid_x17:rule`, family hand: the pooled 17 x 3 book is one rule judged once (the 20 bps run and
the breakdowns are descriptions of it). Registered in R5 before the numbers (the run's registry copy, T14 merges it)
and declared in trial_audit.

No number of the 17 coins.
