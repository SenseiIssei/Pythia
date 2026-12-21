# PNS2B: perps_neutral's step 2 record on the point in time panel and the venue's funding, and its band

Pre-registered in `results/perps_neutral_step2b_prereg.md` (committed first). Code:
`lab.experiments.perps_neutral_step2b`, tests `tests/test_perps_neutral_step2b.py`; the ladder and the forward report
read `results/perps_neutral_step2b.json`. The tables below the marker are generated.

Run 2026-12-01 under the heavy lock, about 11 minutes (reg7n, reg3n and reg5n refit on the point in time panel; a
first attempt was stopped before any trial because LightGBM's 8 threads spun against a loaded host, rerun with
`OMP_WAIT_POLICY=PASSIVE`, which changes scheduling only). 26 trials in R5's registry (hand), written to the run's
copy; T14's merge appends them. Paper only: no book, job, cost model, target or gate changed.

**Restated 2026-12-21** on the clean panel 323ec629e5d4, M4L's frozen cut with xs_daily's fixed perp join
(`results/xs_daily_leak_fix_prereg.md`, comparison in `results/xs_daily_leak_fix.md`). Same rule, costs, venues and
windows; run with `--no-register`: the trials named below the marker are the ones already in R5's registry, counted
once, 0 new. The tables below the marker and the json are the restated record; the reading below is the record of the
first run, kept as it was. The clean panel restores the same five segments as the point in time panel and differs from
it on 8 rows only (BNX's and STRAX's older segment carried after the next listing). Restated: late 1.01 (was 1.10), on
time 1.06 (1.10), PBO 0.76 (0.73), band Sharpe 0.97 (1.01). Still a fail on DSR and PBO; the verdict did not move.

## Reading

**perps_neutral fails step 2 again on the same two rows, deflation and PBO, and stays on step 1. Late and at the costs
of its era it stays positive. The better inputs make it a little weaker, not stronger.**

- **The components are the stored ones.** On the frozen panel, m4_perps' late case equals M4S2's stored series and
  carry's equals FCS2's (largest difference 5e-11, the json's rounding); M4S2's perps_neutral rebuilt with today's
  sweep panel equals its stored series too, so LowVol has not moved. The point in time panel restores exactly
  xs_daily_pit's five segments (1,870 eligible days).
- **Late Sharpe 1.23 to 1.10** (CAGR 23.2 to 20.1 %, drawdown 19.1 to 23.2 %), **on time 1.04 to 1.10**. The late
  advantage M4S2 saw is gone: on the point in time panel late and on time are the same. 2026 is weak in both (0.20
  late, 0.51 on time).
- **Kraken's funding changes little**: it covers 3.3 % of carry's held gross (10 % in 2026) and pays the book less than
  Binance's there (1.2 against 1.9 % a year), as FCS2 found for funding_carry alone.
- **DSR 0.000** over 7,457 trials and over the hand family's 2,348 (M4S2: 0.002 and 0.000).
- **PBO 0.73** (perps_neutral's six candidates; M4S2 0.67), reg7n's family 0.51 (M4S2 0.58). Picking ERC over the
  three books and over EW and IV is still worse than a coin flip out of sample.
- **The band for gate 7** (the paper rule: on time, 10 bps, Binance's funding): Sharpe 1.01, CAGR 18.6 %, worst dip
  25.6 %. The forward report now holds the paper record against it: +12.2 % after 41 days lies inside (band -7.9 to
  +12.4 %), at its upper edge.

**Can it ever pass the DSR bar? No, not at today's N with this Sharpe, and no length of history changes that.** The
DSR asks whether the true Sharpe beats the best of N noise trials; today that bar is 3.27 a year over all 7,457 trials
(3.95 over hand). perps_neutral's 1.10 is below it, so every added day makes the DSR smaller, not larger. Over its 910
days it would need a Sharpe of 4.37 a year (5.06 over hand). What could pass is a forward record judged as one
pre-registered test (N = 1, no deflation, the record's days never used to pick anything): at a Sharpe of 1.10 with
this skew and kurtosis that takes about 823 days, 2.3 years of paper (from 2026-10-21, so not before early 2029), and
proportionally longer if the forward Sharpe is lower. The ladder's DSR rows as written cannot be met by this book; a
forward-only rule for step 2 would be the owner's decision, not this study's.

The point in time panel's hash moves between builds (here f32e44e1bb69): `xs_daily.perp_daily` sums the funding in
another order each time, at most 7e-18 on a few hundred cells, the rounding xs_daily_pit described. The stored series
come from this run's build.

<!-- generated below by lab.experiments.perps_neutral_step2b; edit above this line only -->

Generated 2026-12-21T06:22:34+00:00. M4L's frozen panel 36774aa37afa (built 2026-11-02) made point in time (323ec629e5d4), cut at 2026-06-30; judged return days 2024-01-02 to 2026-06-29 (decision days 2024-01-01 to 2026-06-28); in sample 2022-03-01 to 2023-12-31 on the Binance universe; nothing from 2026-07-01 read.

Check 1 (the point in time panel restores xs_daily_pit's segments): yes, CVCUSDT~0 729, LUNAUSDT~0 465, BNXUSDT~0 301, FTTUSDT~0 214, STRAXUSDT~0 161 (1870 days).
Check 2 (on the frozen panel against the stored series): m4_perps late matches over 910 days (largest difference 5.0e-11); funding_carry late matches over 910 days (largest difference 5.0e-11).
Information: M4S2's perps_neutral rebuilt on the frozen panel with today's sweep panel against results/m4_step2.json: matches over 910 days (largest difference 5.0e-11).

26 trials in R5's registry (hand, with their in-sample Sharpes, before any judged number); pool 7,769 (hand 2,647), noise bar 3.35 a year.

## Step 2, one row per requirement

| requirement | result | number |
|---|---|---|
| leak check passed (T1) | the ladder's | T1's weekly row `perps_neutral lowvol` |
| one close late still positive | pass | late CAGR 18.0 % a year, Sharpe 1.01, drawdown 21.7 % |
| costs of their era | pass | on time at the era's costs CAGR 19.6 %, Sharpe 1.06; Kraken's 5 bps taker for the whole window (no dated schedule); T4's depth (Binance's book standing in for the venue's) on 99 % of the judged turnover, the proxy on the rest (2024 1 %, 2025 1 %, 2026 4 %); Kraken's own funding on 3.3 % of carry's held gross (2024 0 %, 2025 3 %, 2026 10 %) and on M4's coin-days it covers, Binance's on the rest and on low vol |
| DSR over R5 >= 0.95 | fail | 0.000 over 7,769 trials |
| DSR over its family >= 0.95 | fail | 0.000 over the hand family's 2,647 |
| PBO < 0.2 | fail | 0.76 (the highest of: reg7n's family 0.27 over 18; perps_neutral's pick 0.76 over 6) |

## The cases

| case | Sharpe | CAGR | max DD | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|
| one close late, era costs, venue's funding (tested) | 1.01 | 18.0 % | 21.7 % | 0.73 | 1.70 | 0.09 |
| on time, era costs, venue's funding | 1.06 | 19.6 % | 23.8 % | 0.66 | 1.75 | 0.46 |
| M4S2: one close late, era costs, frozen panel, Binance's funding | 1.23 | 23.2 % | 19.1 % | 1.04 | 1.70 | 0.61 |
| M4S2: on time, era costs, frozen panel, Binance's funding | 1.04 | 19.7 % | 23.6 % | 0.62 | 1.99 | -0.00 |
| the band: on time, 10 bps, Binance's funding (as the paper book books it) | 0.97 | 17.6 % | 24.5 % | 0.54 | 1.68 | 0.37 |

DSR of the late case (higher is better): all 0.000, hand 0.000, small 0.040 (M4S2: all 0.002, hand 0.000).

## Costs and funding (on time)

T4's depth prices 98.7 % of the judged turnover (0.2 % beyond the hour's depth), the proxy the rest: 2024 0.6 %, 2025 0.8 %, 2026 3.9 %.

Kraken's own funding stands for 3.3 % of carry's held gross over the judged days (2024 0.0 %, 2025 3.1 %, 2026 10.4 %); over the 251 days Kraken covers (from 2025-10-15) carry received 1.2 % a year on those coins at Kraken's rates against 1.9 % at Binance's.

## PBO (CSCV, 16 blocks, every split, in sample and judged days together, the point in time panel)

| family | PBO | candidates | splits | days | median logit |
|---|---|---|---|---|---|
| reg7n's family: m4_funding's 18 funding-aware books (Binance's universe, 15 bps) | 0.27 | 18 | 12,870 | 1640 | 1.03 |
| perps_neutral's pick: M4, Carry, LowVol, EW, IV and ERC, late at the era's costs | 0.76 | 6 | 12,870 | 1580 | -0.92 |

## Can it ever pass the DSR bar?

The tested series: 910 days, Sharpe 1.01 a year, skew -0.15, kurtosis 6.9.

| pool | trials | noise bar a year | Sharpe needed over these days | days at its own Sharpe |
|---|---|---|---|---|
| all | 7,769 | 3.35 | 4.45 | never (its Sharpe is below the bar) |
| hand | 2,647 | 4.12 | 5.24 | never (its Sharpe is below the bar) |

Against N = 1 (a single pre-registered forward test, no deflation) a record at its Sharpe reaches 0.95 after 985 days (about 2.7 years).

## The band for gate 7

PNS2B: perps_neutral's paper rule on the point in time panel (Kraken's coins, 10 bps, Binance's funding, as the paper book books it): 910 days 2024-01-02 to 2026-06-29, Sharpe 0.97, CAGR 17.6 %, worst dip 24.5 %. The forward report bootstraps it when reports/forward/backtest/perps_neutral.json is absent.
