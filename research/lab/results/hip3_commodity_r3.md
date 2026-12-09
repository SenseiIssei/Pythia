# R3: the weekend move of HIP-3 commodity perps, faded over the Monday

Pre-registered in `results/hip3_commodity_r3_prereg.md` (committed first). Code: `lab.experiments.hip3_commodity_r3` on
Q1's functions (`lab.experiments.hip3_weekend_q1`), data `lab.collect.hip3_1d`, tests
`tests/test_hip3_commodity_r3.py`. The tables below the marker are generated.

Run 2026-12-09 on the server in a scratch folder (`/root/r3-run`, mounted as `/free`, one CPU and 768 MB at most):
`lab.collect.hip3_1d` once for the 8 markets (2,564 daily candles, 30,503 settlements, no error, 77 s). Nothing was
written to the lake, no running service or job was touched. The trial went into the run's copy of R5's registry (5,504
lines before, 5,505 after); the server's registry does not have it yet (`lab.ops.trial_audit --register`). The study
ran in 151 MB and 2 s. A second calculation apart from the study's code, from the raw candles and settlements, gives
the same 89 positions and the same net for each.

## Reading

**Worth a forward paper book by the registered rules, with the smallest margin: t 2.02 where the bar is 2. It is a
reason to watch the rule forward on paper, not evidence enough for money.**

- **The rule**: 24 weekends, 89 positions, +104.5 bps a weekend after costs, both halves alike (+101.1 and +107.9), 67 %
  of the weekends won. The median weekend is +32.9 bps, a third of the mean.
- **The slope**: Monday took back 0.46 of the weekend move over all 151 market-weekends (Q1's equities: 0.37). Its t of
  -6.29 counts markets that move together as if they were apart and is too large.
- **Costs do not decide it**: with the wide spread it is still +82.5 bps, but with a t of 1.60.
- **Luck is not ruled out**: the DSR is 0.139 over the whole registry and 0.020 in the hand family.
- **Q1 failed** with the same rule on equities (-10.7 bps a weekend, t -0.20). Two tries of one idea, one pass at the
  bar.

Checked after the result was known, so it changes no verdict and is no new trial:

- **A few oil weekends carry it.** Without the best weekend (2026-03-07, +856.1 bps) the mean is +71.8 bps and t 1.72,
  below the bar; without the best three +32.5 bps and t 0.93. The four weekends of March 2026 made +353.1 bps on
  average, the other twenty +54.8 bps (t 1.30). Five of the 89 positions, four of them oil, made half of the sum. On
  2026-03-07 CL's perp had moved +19.5 % over the weekend and gave back 18.2 % on the Monday.
- **It does not hang on the first minute.** On the 7 weekends with hourly candles (from 2026-05-15, 22 positions) an
  entry 1, 2 or 6 hours later gives +114.6, +120.2 and +123.8 bps against +118.5 at once.

## Limits

- 24 weekends of one half year with extraordinary moves in oil. The metals alone have a t of 0.97, energy alone 1.61.
- Single losses are large too: NATGAS on 2026-01-31 fell 17.3 % over the weekend and 11.7 % more on the
  Monday, -1,182.7 bps on one position. The rule has no stop, and a forward book has to state its largest loss.
- Entry at Sunday's last trade with a flat 3 bps half spread. On a weekend with a 19 % move the real spread is wider;
  the study has no order books.
- The delisted commodities (TTF, URANIUM, ALUMINIUM, CORN, WHEAT) are missing.
- The half year from 2026-07-01 is the lockbox and was not read. A forward book starts with the weekends after its own
  registration.

<!-- generated below by lab.experiments.hip3_commodity_r3; edit above this line only -->

Generated 2026-12-09T20:23:01+00:00. Lake `/free`; nothing after 2026-07-01 00:00 UTC read. First daily candles: GOLD 2025-12-22, SILVER 2025-12-26, COPPER 2026-01-14, PLATINUM 2026-01-27, PALLADIUM 2026-03-04, CL 2026-01-06, BRENTOIL 2026-03-04, NATGAS 2026-01-21. 24 weekends in range from 2026-01-10, 151 market-weekends with 1M USD on the Friday. Judged costs 24 bps a round trip. Trial: hand:hip3_commodity_r3:fade (counted); pool 7,757.

## The rule

Per weekend in bps (the mean of its positions, net of costs and funding):

|  | weekends | positions | mean | t | boot 5 % | half 1 / half 2 | a position | won | median | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| fade, \|w\| at least 1 % | 24 | 89 | +104.5 | 2.02 | +27.6 | +101.1 / +107.9 | +139.2 | 67% | +32.9 | worth a forward paper book |

Per position in bps: price +163.7, funding -0.5, costs -24.0; positions without funding rows: 0.

Monday's move on the weekend move over all market-weekends: slope -0.456 (t -6.29, correlation -0.458, n 151).

The 150 USD account (each weekend the 5 largest moves at 10 USD): 160.72 USD at the end, +16.1 % a year, drawdown -1.3 %, DSR all / hand 0.139 / 0.020.

## Beside, not judged

|  | weekends | positions | mean | t | boot 5 % | half 1 / half 2 | a position |
|---|---|---|---|---|---|---|---|
| mirror (follow) | 24 | 89 | -152.5 | -2.95 | -239.5 | -149.1 / -155.9 | -187.2 |
| \|w\| at least 0 | 24 | 151 | +85.4 | 2.09 | +28.0 | +87.5 / +83.3 | +98.9 |
| \|w\| at least 2 % | 17 | 46 | +129.0 | 1.77 | +24.1 | +150.5 / +109.9 | +190.2 |
| today's fee modes | 24 | 89 | +119.1 | 2.30 | +42.4 | +115.0 / +123.3 | +153.4 |
| wide 9 + 14 | 24 | 89 | +82.5 | 1.60 | +5.6 | +79.1 / +85.9 | +117.2 |
| metals | 19 | 44 | +47.6 | 0.97 | -29.6 | +24.8 / +68.2 | +101.5 |
| energy | 22 | 45 | +145.2 | 1.61 | +7.4 | +210.8 / +79.6 | +176.2 |

## Markets (fade, bps a position)

| market | positions | net |
|---|---|---|
| NATGAS | 19 | +42.7 |
| CL | 16 | +253.6 |
| SILVER | 15 | +68.9 |
| GOLD | 11 | +32.8 |
| PLATINUM | 11 | +215.9 |
| BRENTOIL | 10 | +305.8 |
| COPPER | 6 | +89.6 |
| PALLADIUM | 1 | +158.5 |

## Weekends (fade, by the Saturday)

| weekend | positions | net bps |
|---|---|---|
| 2026-01-10 | 1 | -372.6 |
| 2026-01-17 | 2 | -28.7 |
| 2026-01-24 | 2 | -24.2 |
| 2026-01-31 | 6 | -131.9 |
| 2026-02-07 | 5 | -70.2 |
| 2026-02-14 | 2 | +37.9 |
| 2026-02-21 | 4 | +112.8 |
| 2026-02-28 | 4 | +277.7 |
| 2026-03-07 | 7 | +856.1 |
| 2026-03-14 | 2 | +31.2 |
| 2026-03-21 | 4 | +514.2 |
| 2026-03-28 | 5 | +11.0 |
| 2026-04-11 | 7 | +350.5 |
| 2026-04-18 | 6 | +135.4 |
| 2026-04-25 | 3 | -16.2 |
| 2026-05-02 | 3 | +167.9 |
| 2026-05-09 | 4 | -152.0 |
| 2026-05-16 | 3 | +10.7 |
| 2026-05-23 | 7 | -42.9 |
| 2026-05-30 | 1 | +455.2 |
| 2026-06-06 | 3 | +34.6 |
| 2026-06-13 | 5 | +42.2 |
| 2026-06-20 | 2 | +284.9 |
| 2026-06-27 | 1 | +25.1 |

## Verdict by the registered rules

- **fade: worth a forward paper book**.
