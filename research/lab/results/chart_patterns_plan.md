# CP1: chart patterns, the plan

Written 2026-12-23, before any code. The owner asked for the pattern trading of "Das grosse Buch des Pattern
Tradings" (Karin Roller, Stephanie Eismann) and more of the kind, and for Pythia to become better for day trading.
Steps: this plan, the detector in the lab (`lab.chartpatterns`), the Rust port in `pythia-core` with a JSON format
for the chart (`docs/CHART-PATTERNS.md`), a study pre-registered before its first number, the report.

## What the book covers, as far as public sources say

We do not own the book. Nothing below is quoted from it, and no definition in the code is taken from it.

- The title is an edition (Deutscher Wirtschaftsbuch Verlag, ISBN 3690662265) of "Pattern-Trading: Alles ueber
  harmonische Pattern, von Bat bis Shark" (FinanzBuch Verlag, ISBN 978-3-89879-864-8, dealers name 2017/2018 and
  about 330 pages). Sources: vtad.de/buch/pattern-trading, dealer listings.
- Its subject is **harmonic patterns**, not the classic chart formations. The page of the analysts' association VTAD
  names Dow theory, market technique, Fibonacci, support and resistance as its base. (One author page calls an earlier
  form of the title "Alles ueber Chart-Patterns, von A wie Adam und Eva bis Z wie ZigZag".)
- A review with the table of contents (trading-ideen.de, 2018-05-08): four chapters (what to expect, classes of
  patterns, harmonic patterns with about 150 pages, exotic patterns with about 30) and seven appendices (Dow theory,
  Fibonacci ratios, Elliott wave principle, candlesticks, entry variants, "Trader Trick", exits). It names ABCD,
  Gartley, Bat, Butterfly, Crab, and as exotic ones Dragon and Pop Gun; it finds risk and money management too short.
- Not known to us: the book's exact ratios, tolerances, stops, and whether it reports measured hit rates.

So: harmonic patterns get their full family here, Dragon and Pop Gun are in; candlesticks exist (X15). Elliott
waves are left out: two readers count the same chart differently, so there is no rule to test. "Trader Trick" is a
name we could not find a public definition for that is certain to be the same thing.

## The patterns

Definitions are our own, from several public descriptions (StockCharts ChartSchool, HarmonicTrader's pattern pages,
Wikipedia, Lo, Mamaysky and Wang 2000 for the idea of defining a pattern by its last extrema; Topstep, RoboForex and TradingView
descriptions for Dragon and Pop Gun). The sources disagree on many tolerances; ours are fixed once, before any
result, the same for every market and bar size, and not tuned.

| group | names | up | down |
|---|---|---|---|
| reversal | double, triple bottom and top, (inverse) head and shoulders, dragon | x | x |
| two lines | ascending triangle (up), descending triangle (down), falling wedge (up), rising wedge (down) | x | x |
| two lines, either way | symmetrical triangle, rectangle, broadening range | x | x |
| continuation | flag, pennant, cup with handle and its inverse | x | x |
| contraction | volatility contraction (three shrinking pullbacks under a high) | x | |
| levels | break of a level with three touches, bounce at one, break of a trend line with three touches, bounce at one | x | x |
| harmonic | ABCD, Gartley, Bat, Butterfly, Crab, Shark, Cypher | x | x |
| bars | Pop Gun (inside bar, then outside bar, then its break) | x | x |

49 signals (name and direction). Already tested and not repeated: the 74 candlestick patterns (X15), Donchian
breakouts (breakout_study, fam_breakout), opening ranges, spikes and VWAP rules (DT1, EQ2).

## How it stays causal

1. **Swings.** One pass over the closed bars. A high becomes a turning point only on the bar on which the price has
   fallen `scale` average true ranges below it; a low the mirror. Two scales, 2 and 4.
2. **Shapes** are built from confirmed turning points only, on the bar that confirms the last one (`known`).
3. **Trigger**: a later close (or that same bar's) beyond the trigger. The signal is that bar; the earliest entry is
   the next open. Every pattern carries corner points, trigger, invalidation, target and an expiry.
4. **Proof**: the lab's leak check (`lab.leak.check`: every bar after t shuffled, shifted, missing, cut; nothing at
   or before t may move) as a test, and a prefix test bar by bar. The check on the code without step 1's delay has to
   fail, so we know it can.

## The study (own pre-registration, committed before the first number)

Hit rate (target before invalidation) of each signal against random entries on the same bar with the same distances,
and the mean result after real costs; crypto daily, 4 hours and 1 hour, US ETFs and S&P 500 members daily; in sample
first, judged out of sample, corrected for the number of cells. Nothing after 2026-06-30 is read. Minutes only if the
costs are small against the patterns' own stop distance; that ratio is measured first and holds no outcome.
If nothing holds, the patterns stay a display with the measured hit rate next to them.
