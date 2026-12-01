# S1: standing maker bids deep in the book during liquidation cascades ("stink bids"), pre-registration

Pre-registered 2026-12-01, before the study's code and before any fill was counted. Idea 4 of
`proposals/2026-12-01-new-edge-ideas.md`: in a cascade the market makers pull their size and the price runs far
below fair value for minutes; an order that already rests there is filled in the flush and earns the premium for
giving liquidity when it is missing (Nagel 2012, "Evaporating Liquidity"). Unlike `reversal`, `flush_long` and
`fast_maker`, which entered after a close, the order stands before the move. The risk: the fill comes exactly when
the price keeps falling.

What was looked at before writing: the lake's 1 minute archive only for its layout and months
(`hist/binance_spot/klines_1m/symbol=XUSDT/YYYY-MM.parquet`, columns open_time_us, open, high, low, close, volume;
BTC and ETH from 2020-01, SOL from 2020-08, all to 2026-11). No price, low or fill was read.

## The data

Binance spot 1 minute candles of BTCUSDT, ETHUSDT and SOLUSDT from the lake. Spot stands in for Hyperliquid's perps,
where the order would rest: wicks on Hyperliquid can be deeper or shallower than on Binance spot, and the perps'
funding (a few hours at most per position) is left out. A pass is a reason for a forward record on Hyperliquid's own
candles, never for money.

## The rule (fixed, nothing fitted)

- Per coin three levels d = 4 %, 7 % and 10 %. At every full UTC hour H the bid of each level is set at
  `close(H) x (1 - d)`, where close(H) is the close of the last minute before H, and stands for the 60 minutes
  [H, H + 60 min). Over the hour it rests, the bid is at d below the price of at most an hour before. It is below the
  price when placed, so post-only always accepts it.
- **Fill:** the first minute in the hour whose low is at least 0.2 % below the bid (`low <= bid x 0.998`); filled in
  full at the bid. A touch without 0.2 % through is no fill.
- **One position per coin and level:** while a level's position is open, that level places no bid; the next bid is
  the one set at the first full hour after the exit minute.
- **Exit:** a take profit at `entry x 1.03`, live from the minute after the fill minute, filled when a minute's high
  is at least 0.2 % above it (the same rule as the entry), at the take profit price; else at the close of the first
  minute that ends 6 hours (360 minutes) or more after the fill minute's end. When the take profit and the time exit
  fall in the same minute, the lower of the two prices. No stop.
- **Costs per round trip:** 1.5 bps maker in, 4.5 bps taker out (also on a take profit, conservative), 3 bps
  adverse selection: 9 bps off every fill's return. Net return per fill = `exit / entry - 1 - 0.0009`.
- Missing minutes are skipped; an hour without a minute before it places no bid.

## The book

10 USD per order, nine orders (3 coins x 3 levels), cash 90 USD that funds every order at once. Equity: the cash plus
the realized net P&L plus open positions marked at each hour's last close. Drawdown: the largest fall of that hourly
equity from its running peak, in % of the peak.

## Periods

- **Validation, judged:** 2022-12-01 00:00 to 2026-11-30 24:00 UTC, four years as 12 month blocks (Y1 2022-12 to
  2023-11, Y2 2023-12 to 2024-11, Y3 2024-12 to 2025-11, Y4 2025-12 to 2026-11). A fill belongs to the year of its
  fill minute; positions open at the end are closed at the last close.
- **Before (reported, not judged):** from each coin's first month to 2022-11-30. Nothing is fitted on it.

## The pass (all must hold, validation, all coins and levels pooled)

1. at least 50 fills;
2. mean net return per fill above 40 bps;
3. at least 3 of the 4 years with a positive net P&L sum (a year without a fill is not positive);
4. the book's drawdown below 15 %.

Also reported, not judged: each coin, each level, each year; gross per fill; the share of take profit exits; the
worst fill; the t statistic of the net return per fill; the before period. A level or coin that looks better alone
is no finding; only the pooled rule counts.

## What follows from it

Pass: a pre-registration for a forward paper record on Hyperliquid's own 1 minute candles (`free-hyperliquid`), the
same rule, on BTC, ETH, SOL; still no money. Fail: the idea ends; the result stays as a record.

## Trials

One trial, `hand:stinkbid_s1:grid`, family hand: the pooled 3 x 3 grid is one book judged once. Registered in R5
before the numbers (the run's registry copy; the server's registry gets it when the study runs there) and declared in
trial_audit.

No number.
