# SB2: step 2 of the readiness ladder for S1's stink bids, and the band of F1 and C1

Pre-registered in `results/stinkbid_step2_prereg.md` (committed first). Code: `lab.experiments.stinkbid_step2`,
tests `tests/test_stinkbid_step2.py`; the ladder and the forward report read `results/stinkbid_step2.json`. T1's
weekly leak check gets the book check `stinkbid` (`lab.leak.checks.stinkbid`). The tables below the marker are
generated.

Run 2026-12-07 on the lake's Binance spot minutes cut at 2026-12-01, a few seconds under the heavy lock. 5 trials in
R5's registry (hand), written to the run's copy; T14's merge appends them to the server's registry. Paper only: no
book, job, executor, cost model, target or gate changed.

## Reading

**Step 2 failed, on deflation and on the PBO, which cannot be measured. One bar late and at the costs of its era the
rule stays positive.** The stink bids stay on step 1 of the ladder, which now shows the numbers instead of "no
tested record". F1 and C1 are held against a band for the first time.

- **The rerun is S1.** On time at 9 bps on the same cut it equals `results/stinkbid_s1.json` in its judged result and
  all 1,356 fills.
- **One bar late barely matters**: 343 fills at +83.3 bps net a fill against S1's 346 at +84.7 (both at the era's
  costs: +83.6 on time), CAGR 7.1 % against 7.2 %, drawdown 3.3 %. Late the last year is even better (+39 bps against
  +14, few fills, noise either way): the deep levels fill in cascades that last minutes.
- **The era's costs change little**: only the window's first five months pay Binance spot's 23 bps a round trip;
  Hyperliquid's base tier after it costs 7 to 9 bps, at or under S1's 9. Hyperliquid's maker fee before 2026 is a
  proxy (today's 1.5 bps).
- **Deflation fails by far**: the Sharpe per fill is 0.27 on 227 effective fills (343 fills on 168 UTC days); the
  bar the best of 7,682 noise trials reaches on the same clock is 0.44 (hand's 2,561: 0.55). DSR 0.022 over all,
  0.001 over hand. The book's daily Sharpe of about 2.1 sounds large, but the registry's bar is about 3.3 a year.
- **PBO is not measurable**: the nine cells are legs of one book, none was picked over another. By the ladder's rule
  that fails closed, so the stink bids cannot reach step 2 whatever the other numbers are.
- **Leak**: S1's rule passed T1's harness on the newest 90 days (16 runs, no leak); the ladder counts it once T1's
  weekly report has the row. A rule that peeks at the hour's own close is caught (tested).
- **The bands** (S1's judged years, weekly blocks): F1 at 9 bps expects 6 fills a month (0 to 17) and 90.40 USD after
  30 days (89.48 to 91.97). F1's paper record on the run day, 91.92 USD after 15 fills in 6 days, runs well ahead of
  that: early December brought more fills than an average month. C1 on `intro` (its default) expects a loss: a median
  of -47 bps a fill and 88.98 USD after 90 days (84.85 to 91.13); `eu_entry` +40 bps and 90.69, `mid` +13 bps and
  90.22. Over the four years `intro` would have fallen 21.9 % at its worst.
- **Also reading the band**: T8's power check (`lab.paper.power`) now finds F1's series (cut at 2026-06-30 as for
  every book); C1's band is read by its schedule only, so T8 still has none for C1.
- **What would change it**: no number this window can give. A PBO needs a family of real alternatives, and the DSR
  needs a far longer record; the forward books keep running on paper, judged against their bands.

<!-- generated below by lab.experiments.stinkbid_step2; edit above this line only -->

Generated 2026-12-07T06:58:41+00:00. S1's rule on Binance spot 1 minute candles of BTC, ETH, SOL, minutes open before 2026-12-01; judged fills 2022-12-01 to 2026-11-30.

Check (on time at 9 bps against results/stinkbid_s1.json): result equal, fills equal (1356 of 1356).

5 trials in R5's registry (hand, with their in-sample Sharpes over S1's before period, before any judged number); pool 7,682 (hand 2,561).

**Step 2: failed.**

## Step 2, one row per requirement

| requirement | result | number |
|---|---|---|
| leak check passed (T1) | pass | no leak (16 runs at 2026-10-23, 2026-11-05 12:00, 2026-11-19, 2026-12-02 12:00) (this run; the ladder reads T1's weekly row `stinkbid`) |
| one bar late still positive | pass | late CAGR 7.1 % a year, Sharpe 2.11, 343 fills at +83.3 bps net, drawdown 3.3 % |
| costs of their era | pass | on time at the era's costs CAGR 7.2 %, Sharpe 2.21, 346 fills at +83.6 bps net; Binance spot 10 / 10 bps maker / taker to 2023-05-11, Hyperliquid's base tier after (taker 2.5, 3.5, 4.5 bps, switch dates assumed to the quarter; maker 1.5 bps throughout, today's tier 0 as a proxy), plus S1's 3 bps adverse selection |
| DSR over R5 >= 0.95 | fail | 0.022 per fill over 7,682 trials, Sharpe per fill 0.268 against the bar 0.443, 227 effective fills of 343 on 168 days |
| DSR over its family >= 0.95 | fail | 0.001 per fill over 2,561 hand trials, Sharpe per fill 0.268 against the bar 0.545, 227 effective fills of 343 on 168 days |
| PBO < 0.2 | fail | not measurable: S1's nine coin and level cells are not variants, the book holds all nine at once, one trial judged once on the pooled grid; no cell was picked over another, and the cells are too sparse to rank |

## The cases (judged years, 90 USD book by day)

| case | fills | net bps a fill | CAGR | Sharpe | max DD | end USD | Y1 | Y2 | Y3 | Y4 |
|---|---|---|---|---|---|---|---|---|---|---|
| one bar late, era costs (tested) | 343 | +83.3 | 7.1 % | 2.11 | 3.3 % | 118.59 | +121.3 | +84.2 | +66.1 | +39.0 |
| on time, era costs | 346 | +83.6 | 7.2 % | 2.21 | 2.7 % | 118.94 | +118.5 | +91.0 | +72.7 | +14.2 |
| on time, S1's 9 bps (S1 itself, F1's band) | 346 | +84.7 | 7.3 % | 2.24 | 2.7 % | 119.32 | +124.7 | +89.9 | +72.0 | +14.2 |

Years in net bps a fill. Fees: Binance spot 10 / 10 bps to 2023-05-11, Hyperliquid's taker 2.5 bps to 2024-01-01, 3.5 bps to 2025-05-01, 4.5 bps after, maker 1.5 bps, plus 3 bps adverse selection a round trip.

## The bands (on time, judged years, 7 day blocks, 4,000 draws, 5 % to 95 %)

| book | days | equity USD of 90 | worst dip (95 %) | fills | net bps a fill |
|---|---|---|---|---|---|
| stinkbid | 30 | 89.48 / 90.40 / 91.97 | 1.2 % | 0 / 6 / 17 | -130 / +100 / +280 |
| stinkbid | 60 | 89.24 / 90.98 / 93.07 | 2.1 % | 3 / 13 / 28 | -80 / +99 / +218 |
| stinkbid | 90 | 89.26 / 91.52 / 93.97 | 2.5 % | 8 / 21 / 38 | -48 / +94 / +191 |
| stinkbid_cb:eu_entry | 30 | 88.91 / 90.17 / 91.51 | 1.8 % | 0 / 6 / 17 | -192 / +44 / +233 |
| stinkbid_cb:eu_entry | 60 | 88.22 / 90.45 / 92.33 | 3.0 % | 3 / 13 / 28 | -140 / +44 / +168 |
| stinkbid_cb:eu_entry | 90 | 87.92 / 90.69 / 92.92 | 3.4 % | 8 / 21 / 38 | -104 / +40 / +140 |
| stinkbid_cb:mid | 30 | 88.59 / 90.04 / 91.26 | 2.1 % | 0 / 6 / 17 | -218 / +17 / +204 |
| stinkbid_cb:mid | 60 | 87.61 / 90.17 / 91.89 | 3.5 % | 3 / 13 / 28 | -166 / +17 / +139 |
| stinkbid_cb:mid | 90 | 87.14 / 90.22 / 92.26 | 4.1 % | 8 / 21 / 38 | -131 / +13 / +112 |
| stinkbid_cb:intro | 30 | 87.52 / 89.77 / 90.80 | 3.3 % | 0 / 6 / 17 | -289 / -47 / +159 |
| stinkbid_cb:intro | 60 | 85.85 / 89.42 / 91.09 | 5.1 % | 3 / 13 / 28 | -234 / -46 / +87 |
| stinkbid_cb:intro | 90 | 84.85 / 88.98 / 91.13 | 6.1 % | 8 / 21 / 38 | -198 / -49 / +58 |

Low / median / high. Fills a month: the 30 day rows. The forward report holds F1 against `stinkbid` and C1 against the band of the schedule its latest.json names default.
