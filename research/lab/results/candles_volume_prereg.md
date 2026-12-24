# CV1 candles on the hour and volume on the breakout: pre-registration

Written and committed on 2026-12-24 before any outcome below was computed. Nothing here is changed after the first
result; anything added later goes into `candles_volume.md` and says so.

## What is known, and so not run again

- **X15** (`candles.md`): 74 candlestick patterns on crypto daily and 4h, 25 ETFs and S&P 500 stocks, returns after 1 to
  10 bars: none holds. Its daily and 4h candles are not repeated here under another exit.
- **CP1** (`chart_patterns.md`): 49 chart pattern signals: hit rates as at random entries, 5 signals slightly better, none
  tradeable. Its out-of-sample window has been looked at, but never split by volume.
- **The breakout study** (`breakout_study.md`): asking 1.5 times the usual volume of a daily 20-day-high breakout added
  nothing. The expectation for part B is therefore low.

Open are candles on 1 hour bars, the break of an inside bar on any bar size, and whether volume makes the measured
chart patterns better. The definitions are general knowledge in our own words and rules; nothing is taken from a book.

## The trials: 11, fixed

One trial pools the bullish and the bearish form of a kind. No parameter is tuned, there is one version of each.

| part | trial | bars |
|---|---|---|
| A | `pin_bar`: hammer (up), shooting star (down) | C1 |
| A | `engulfing`: bullish, bearish | C1 |
| A | `star`: morning star (up), evening star (down) | C1 |
| A | `three_bars`: three white soldiers (up), three black crows (down) | C1 |
| A | `inside_break`: close beyond the bar that holds an inside bar | C1, C4, CD |
| B | `volume`: the breakout patterns of CP1 with high volume on the breakout bar | C1, C4, CD, SP |

**A.** The first four are `lab.candles.patterns` with its default `Params`, unchanged (reversals ask for the trend before
them: the close against its 20-bar mean). Inside break: a mother bar with a range of at least the mean range of the
10 bars before it; the next bar's high and low lie within it; the first close beyond the mother bar's high (up) or low
(down) within the 3 bars after the inside bar, every close between them inside. With two mother bars the later counts.
Signal at the close of bar t. Invalidation: the lowest low (up) or highest high (down) of the pattern's bars, for the
inside break the mother bar's other end. Target: twice the distance from the signal's close to the invalidation. Length
20 bars.

**B.** Every CP1 trigger that is a close beyond a line: double and triple tops and bottoms, head and shoulders,
triangles, wedges, cup and handle, volatility contraction, Dragon, rectangle, broadening, flags, pennants, level and
trendline breaks (29 signals; bounces, harmonic patterns and Pop Gun are no breakouts). High volume: the breakout bar's
dollar volume is at least 1.5 times the mean of the 20 bars before it (X15's and the breakout study's threshold); all 20
and the bar itself must be there.

## Data, trade, costs

As in CP1 (`chart_patterns_prereg.md`), same code: C1, C4, CD the 50 most liquid coins with a perpetual (twin rank 51 to
120), in sample 2020-08-01 to 2023-12-31, out of sample 2024-01-01 to 2026-06-30; SP point-in-time S&P 500 members, 1998 to
2015 and 2016-01-01 to 2026-06-30. No bar after 2026-06-30 is read. Entry at the next open, left out when target or
invalidation is closer than 0.5 A at that open; exit at invalidation, target or the last bar's close; a bar with both counts
as the invalidation. Ten random entries on the same bar (seed 7) with the same distances in their own A. Crypto 6 bps a
side and real funding, stocks 5 bps and the SEC fee.

## Tests

Two numbers a trial, both against the random entries: **hit** and **money** (result before costs in units of the risk).

- **A**: the mean difference to the random entries, t clustered by week (C1, C4) or month (CD).
- **B**: how much larger that difference is with high volume than without, **within the same signal** (both the
  difference and the volume mark less their mean by signal in the window, then a regression through the origin), same
  clusters (SP month).

1. **Screen, in sample**: at least 100 trades (B: 100 with high volume and 100 without) and t of 2 or more.
2. **Holds**: out of sample at least 50 trades (B: 50 and 50), one-sided p below the Holm threshold over every candidate
   test of A and B together (family 0.05), and for crypto the twin's number above 0.
3. **Tradeable**: holds, and CP1's money gates on the trades (B: those with high volume): net above 0 with t of 2 or more,
   above 0 one bar late, above 0 at double cost, 2 of 3 or 7 of 11 years, DSR 0.95 or more over the registry's pool with this
   study's trials added.

**Check of the machinery** (no gate): CP1's, a random entry in the pattern's place.

## Count

11 trials, family hand, `hand:cv1:<set>:<kind>`, with the book's in-sample Sharpe; one more for each twin of a candidate and
for each late and double-cost number of a trial that holds: at most 11 + 10 + 22 = 43. The split of a trial into its two
directions is shown but not tested. The study does not write the server's registry: it counts its own trials in the pool,
and the lines are entered through `metrics.register` with approval.

## What happens then

- Nothing goes live or to paper. A tradeable trial would be proposed as a paper shadow, nothing more.
- The app: if a volume trial holds, the chart may mark breakouts with high volume and show their hit rate beside the
  random one. Candles are drawn only if a trial of part A holds. If nothing holds, no detection is added and the page
  says in one sentence what was tested and that it brought nothing.
