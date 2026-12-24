# CV1 candles on the hour and volume on the breakout: results

Run on 2026-12-24 as pre-registered in `candles_volume_prereg.md` (committed before the first number); study
`lab.experiments.candles_volume` on CP1's data, trades and gates. Nothing was changed after the first result.

## In plain words

**Nothing here can be traded.** Of 11 trials 3 hold against the random entries out of sample, by 0.4 to 1.4 points of hit
rate, and none passes the money gates.

- **Candles on 1 hour bars: no better than chance.** Hammer and shooting star reach their target in 30.4 % of the cases, a random
  entry on the same bar in 30.6 %; engulfing 28.1 % against 28.1 %; morning and evening star 24.9 % against 25.4 %; three
  soldiers and crows 16.3 % against 16.3 %. The first three lose 8 to 18 bps a trade after costs. Three soldiers and crows show +58 bps on 522
  trades (t 1.8), but did not pass the in-sample screen and their book lost in sample.
- **The inside bar break holds on paper and is worth nothing**: 1h 20.7 % against 20.2 %, a lead of 0.4 points before
  rounding, and -14.9 bps a trade after costs, below 0 in all three years. On 4h and daily it does not hold.
- **High volume on the breakout helps the hit rate of coins a little, not the money.** CP1's breakouts with high volume reach their target
  1.4 points more often than those without, each against its random entries: on 1h (t 4.1) and 4h (t 2.3), and in the twin
  coins too. In money the difference is nil: 0.011 R on 1h (t 1.4) and 0.013 R on 4h (t 0.8). After costs they make +5.6 bps (t 0.7)
  and +2.0 bps (t 0.1).
- **In S&P 500 stocks it is the other way round**: with high volume 1.8 points fewer hits (t -4.4), at 34.6 % below the random 35.8 %.
  Volume is no general rule.
- **On daily coins** the breakouts with high volume made +236 bps (t 2.3), those without +255 bps: that is the market, not the volume.

| breakouts of CP1, out of sample | high volume: hit | random | net bps | low volume: hit | random | net bps |
|---|---|---|---|---|---|---|
| crypto 1h | 35.5 % | 34.0 % | +5.6 | 27.3 % | 27.1 % | +1.6 |
| crypto 4h | 34.6 % | 32.7 % | +2.0 | 28.1 % | 27.4 % | +67.0 |
| crypto daily | 36.5 % | 30.5 % | +236.3 | 24.3 % | 22.1 % | +255.1 |
| S&P 500 daily | 34.6 % | 35.8 % | -24.8 | 29.9 % | 29.2 % | -23.8 |

The jump from 27 % to 35 % on 1h is what a chart user sees and takes for the effect of volume. Most of it is not: after a bar of high volume
the target lies closer for the risk taken (1.3 times the stop's distance against 1.7), and the random entry with the same
distances jumps as well.

## What follows

- No detection of candles or of volume is added to the engine or the chart. The registration allowed it for the trials that
  hold; at 0.4 and 1.4 points without money a mark would promise more than it gives. The page says in two sentences what was tested.
- No paper shadow, no change to a running book.

## Can the numbers be trusted?

- The lab's leak check is clean on the candles, the inside bar break and the volume mark.
- An independent plain loop over 15 coins of the 4h set finds the same inside bar breaks but for 13 of 2,048. The 12 of them
  looked at one by one are exact ties (the mother bar's range equals the mean range and rounding decides). The volume mark has no difference.
- A random entry in the pattern's place never gives t of 2 or more (0 of 44).
- The out-of-sample window was used by CP1 for the same breakouts, without a look at volume; for the candles on 1h it is new.
- Limits: those of CP1. High volume is 1.5 times the mean of 20 bars, one threshold and no other; on 1h bars it also marks the busy hours of the day.

Added after the first result, descriptive only: the reward to risk of the two groups and how the trades end. With high volume on 1h
35.5 % end at the target (random 34.0 %), 37.9 % at the stop (37.9 %), the rest run out of time (26.5 % against 28.1 %): the extra hits come from
trades that would have run out of time, not from fewer stops.

**Trials**: 21 (11 trials, 4 twins, 6 late and double-cost numbers), family hand. In the server's registry since
2026-12-24 (through `metrics.register`, approved); with them it holds 8,084 trials, the noise bar is 3.57 as counted above.
**Cost of the run**: about 3 minutes on the server for all four sets.

<!-- generated below by lab.experiments.candles_volume; edit above this line only -->

Generated 2026-12-24 07:34 UTC. 11 trials, 21 with the twins and gates (family hand); pool with them 8,084, noise bar 3.57 a year. No bar after 2026-06-30 read.

## A. Candles

| set | kind | IS n | IS hit | random | hit t | money t | OOS n | OOS hit | random | hit t | money t | gross bps | net bps | net t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C1 | pin_bar | 26,427 | 30.1 % | 30.5 % | -1.5 | -1.3 | 18,876 | 30.4 % | 30.6 % | -0.9 | -0.9 | -6.0 | -18.1 | -4.8 |
| C1 | engulfing | 151,521 | 28.0 % | 28.3 % | -2.3 | -0.9 | 111,575 | 28.1 % | 28.1 % | -0.1 | 0.7 | 2.3 | -9.7 | -4.0 |
| C1 | star | 7,684 | 25.7 % | 26.5 % | -1.7 | -1.1 | 5,698 | 24.9 % | 25.4 % | -0.9 | -1.2 | 4.3 | -7.7 | -1.0 |
| C1 | three_bars | 750 | 14.9 % | 15.1 % | -0.2 | 0.0 | 522 | 16.3 % | 16.3 % | -0.0 | 1.6 | 70.3 | 58.3 | 1.8 |
| C1 | inside_break | 94,463 | 20.3 % | 19.9 % | 3.0 | -0.5 | 67,248 | 20.7 % | 20.2 % | 3.0 | 1.5 | -2.4 | -14.9 | -3.8 |
| C4 | inside_break | 24,444 | 21.1 % | 20.2 % | 4.0 | 2.6 | 17,254 | 21.1 % | 20.7 % | 1.8 | 0.9 | 7.0 | -7.2 | -0.4 |
| CD | inside_break | 3,730 | 21.8 % | 21.2 % | 1.1 | -0.1 | 2,634 | 19.4 % | 18.3 % | 1.8 | 0.8 | 41.3 | 12.0 | 0.3 |

By direction, out of sample (shown, not tested):

| set | kind | up n | hit | random | net bps | down n | hit | random | net bps |
|---|---|---|---|---|---|---|---|---|---|
| C1 | pin_bar | 10,168 | 28.9 % | 29.1 % | -23.0 | 8,708 | 32.2 % | 32.5 % | -12.3 |
| C1 | engulfing | 57,562 | 27.0 % | 26.8 % | -16.0 | 54,013 | 29.2 % | 29.5 % | -3.1 |
| C1 | star | 2,971 | 24.8 % | 24.7 % | -8.7 | 2,727 | 25.0 % | 26.1 % | -6.5 |
| C1 | three_bars | 277 | 17.3 % | 13.7 % | 61.6 | 245 | 15.1 % | 19.3 % | 54.7 |
| C1 | inside_break | 32,172 | 20.9 % | 19.5 % | -20.5 | 35,076 | 20.4 % | 20.9 % | -9.8 |
| C4 | inside_break | 7,998 | 21.5 % | 19.9 % | -39.0 | 9,256 | 20.8 % | 21.5 % | 20.3 |
| CD | inside_break | 1,259 | 21.5 % | 18.3 % | -160.2 | 1,375 | 17.5 % | 18.4 % | 169.6 |

## B. High volume on the breakout

The effect is the difference to the random entries with high volume less the one without, within the same signal.

| set | window | high n | hit | random | net bps | net t | low n | hit | random | net bps | effect on hit | t | effect on money (R) | t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| C1 | IS | 45,939 | 36.0 % | 34.3 % | 7.9 | 1.1 | 48,620 | 27.8 % | 26.9 % | 12.2 | 0.8 % | 3.0 | -0.012 | -1.8 |
| C1 | OOS | 32,224 | 35.5 % | 34.0 % | 5.6 | 0.7 | 37,151 | 27.3 % | 27.1 % | 1.6 | 1.4 % | 4.1 | 0.011 | 1.4 |
| C4 | IS | 10,318 | 37.2 % | 34.3 % | 101.6 | 3.7 | 12,028 | 26.9 % | 25.4 % | 37.6 | 1.3 % | 2.2 | 0.010 | 0.6 |
| C4 | OOS | 7,374 | 34.6 % | 32.7 % | 2.0 | 0.1 | 9,418 | 28.1 % | 27.4 % | 67.0 | 1.4 % | 2.3 | 0.013 | 0.8 |
| CD | IS | 1,232 | 36.8 % | 34.8 % | 164.0 | 1.0 | 1,988 | 24.8 % | 23.9 % | 214.3 | -0.2 % | -0.1 | -0.053 | -1.1 |
| CD | OOS | 916 | 36.5 % | 30.5 % | 236.3 | 2.3 | 1,484 | 24.3 % | 22.1 % | 255.1 | 3.4 % | 1.5 | 0.014 | 0.4 |
| SP | IS | 34,234 | 35.1 % | 34.6 % | 25.2 | 1.8 | 86,471 | 29.0 % | 27.9 % | -14.9 | -0.4 % | -1.3 | 0.013 | 1.6 |
| SP | OOS | 22,811 | 34.6 % | 35.8 % | -24.8 | -1.2 | 63,788 | 29.9 % | 29.2 % | -23.8 | -1.8 % | -4.4 | -0.005 | -0.5 |

## Candidates of the in-sample screen

| set | trial | test | IS t | OOS value | OOS t | p | twin | holds |
|---|---|---|---|---|---|---|---|---|
| C1 | volume | hit | 3.0 | 1.4 % | 4.1 | 0.0000 | 1.4 % | yes |
| C1 | inside_break | hit | 3.0 | 0.4 % | 3.0 | 0.0014 | 0.2 % | yes |
| C4 | volume | hit | 2.2 | 1.4 % | 2.3 | 0.0116 | 1.5 % | yes |
| C4 | inside_break | hit | 4.0 | 0.4 % | 1.8 | 0.0404 | 0.4 % | no |
| C4 | inside_break | money | 2.6 | 0.005 | 0.9 | 0.1981 | -0.004 | no |

## Those that hold: the money gates

| set | trial | net bps | net t | one bar late bps | costs doubled bps | years | DSR | tradeable |
|---|---|---|---|---|---|---|---|---|
| C1 | inside_break | -14.9 | -3.8 | -15.1 | -26.9 | 0 of 3 | 0.000 | no |
| C1 | volume | 5.6 | 0.7 | 1.5 | -6.4 | 2 of 3 | 0.000 | no |
| C4 | volume | 2.0 | 0.1 | -4.4 | -10.0 | 1 of 3 | 0.000 | no |

Machinery check: a random entry in the pattern's place gives t of 2 or more in 0 of 44 tests and -2 or less in 0 (about 2.5 % each expected).
