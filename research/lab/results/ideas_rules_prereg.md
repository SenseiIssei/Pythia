# The rules of the app's Ideas page, exactly as they are (pre-registration)

Registered 2026-12-28 and committed alone, before the study's code and any return. Approved by the owner the same day ("Ja, messen").
Context: R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation
2024-01-01 to 2026-06-30, lockbox from 2026-07-01). The rules: `src/ideas/rules.ts`, `src/ideas/watch.ts` and `src/trading/scan.ts` at
commit 8abb0285. Code, written after this file: `lab.experiments.ideas_rules`. Result: `results/ideas_rules.md` and `.json`. Nothing here
may change once a return is known. No download, key, order or book; nothing the engine or a live bot reads changes.

## Question

The Ideas page names coins that stand out at the end of an hour and gives an entry, a stop and a target. It quotes the closest rules the lab
has tested, because these exact ones were not. Do they pay after costs, and do they do better than the same bet on any other coin at the
same moment?

**Expected: no.** The closest rules all failed: `chart_patterns` (CP1), `daytrade_dt1` (yesterday's high, volume jumps),
`fast_strategies` (large candles, averages). Whatever comes out replaces the page's quotes.

## Looked at before writing: counts and columns only

720 spot symbols have hourly bars, all against USDT, none a leveraged token, from 2020-01 on, delisted ones included. No signal and no
return was computed. The page itself has run for two hours on 2026-12-28; its handful of ideas is not used.

## Data

`<data>/hist/binance_spot/klines_1h`: open, high, low, close, volume, quote volume. **No row from 2026-07-01 on is read**; an idea whose 72
hours would end after that is not taken. Reused tickers are split as in `picks.hourly_segments`: more than 3 days without a bar, or a tenfold
move from one bar to the next, starts another coin. Ideas from 2020-01-15 on.

## The rules, for the closed bar i of a coin

Bars are counted as they come, as in the app; a missing hour is not filled. The bar after i has to follow directly: its open is the price.

- **Usual candle** u: the mean true range of the 14 bars up to and including i. Nothing is looked at when u over the price is below 0.02 % or
  above 10 %, or with fewer than 52 bars.
- **breakout**: the close of i is above the high of the 50 bars before it, and the close of i-1 was not above that of its own 50.
- **level**: the close of i is above yesterday's high (UTC, all 24 hours present), and no earlier close of the day was.
- **move**: the close of i is at least 2.5 usual candles (the 14 before i) away from the close of i-1, and higher.
- **volume**: the volume of i is at least 5 times the median of the 50 before, that of i-1 was not (by its own 50), and the close is higher.
- **trend**: the average (EMA) of 24 hours goes above that of 96 on i, both worked out on the last 344 closed bars (what the app reads first; its later
  readings go on to 399, a difference of well under 1 % of the average's weight). With fewer than 250 closed bars there is none.
- **pattern**: a chart pattern of `lab.chartpatterns` that points up is confirmed on i (the app's program is checked against that code).
  Worked out on the coin's whole past instead of the last 344 bars.

**Coins**: the 60 with the highest quote volume over the 24 hours that end with bar i. As in the app, a coin within 2 % of 1 dollar whose 24 hours
span less than half a cent is not counted.

## The bet

Entry e at the open of bar i+1. Stop e - 4u, target e + 6u. Over the 72 bars' time from i+1 on, hour by hour: low at or below the stop: out at
the stop, or at the open when that is lower (not in the first bar); else high above the target: out at the target. Neither: out at the
last close. A coin whose bars end earlier is closed at its last close, and counted.

**Costs** a side: the app's own for Binance, the cheapest exchange it offers: 10 bps fee and `config/costs.json`'s half spread (its measured one
for 20 coins, 10 bps for all others). Net = exit/entry (1 - c) - (1 + c). Beside it, judging nothing: Kraken's (40 bps and its half spreads), the
app's default. The order in which ideas are chosen depends on the costs, so that reading chooses again.

**By lot**: the mean net of the same bet, at the same moment and by the same rules, on every other coin of the 60 that is looked at. (The app draws one; the mean over
all is what its draw gives on average.) The **lead** is an idea's net less that.

## Seven readings, seven trials

1. **app**: what the page writes down when it is always open. Every hour, among the coins with at least one rule and no idea still running,
   those where the target would pay the costs; the 3 where 2c over 6u/e is lowest, ties by name.
2. to 7. **one rule alone** (pattern, breakout, level, move, volume, trend): every time it fits, no limit of three, unless a bet of the same rule on the coin is
   still running; the target has to pay the costs.

## Judged, each reading by itself, at Binance's costs

1. mean net above 0, with t above 3, the ideas of one week (Monday 00:00 UTC, by the entry) as one cluster
   (`korea_volume_fade.clustered_t`'s formula);
2. mean lead above 0, with t above 3, clustered the same way;
3. mean net and mean lead above 0 both to 2023-12-31 and from 2024-01-01 on;
4. mean net above 0 without its three best weeks (by the sum).

t above 3 instead of 2 because there are seven readings.

**All four hold** for a reading: the page may say that this rule was better than chance in our test, with the numbers, and a paper book is
proposed under its own registration. **One fails**: the page says that it was not, with the numbers. Either way no other stop, target, time, number of
coins or threshold is tried here.

## Beside, judging nothing

Share of targets, stops and time, and the same by lot; the mean before costs; per year; the median; Kraken's costs; ideas a day.

## Checks

- **Leak.** `lab.leak.check` on every rule's signals and the choice of coins, on made-up bars and on a sample of real ones. A leak: the run stops without a number.
- **Tests** on made-up bars: each rule at its edge, the bet's ends (gap, first bar, both in one hour, time, a coin that ends), the choice of three, the coin that
  is still running, by lot, nothing read from 2026-07 on.
- **A second program**: the app's own code (`rules.ts`, `watch.ts`) runs on a stretch of real bars taken from the store and must name the same ideas (without
  patterns) with the same entries, stops and results.

## Trials

Seven, `hand:ideas_rules:app`, `:pattern`, `:breakout`, `:level`, `:move`, `:volume`, `:trend`, family hand, registered in R5 through `metrics.register`
before the first return and declared in `lab.ops.trial_audit` with the code. Kraken's costs, the years and the halves are readings of them.

No number.
