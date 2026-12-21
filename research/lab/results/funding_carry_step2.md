# FCS2: step 2 of the readiness ladder for funding_carry, and its backtest band

Pre-registered in `results/funding_carry_step2_prereg.md` (committed first). Code: `lab.experiments.funding_carry_step2`,
tests `tests/test_funding_carry_step2.py`; the ladder and the forward report read `results/funding_carry_step2.json`.
The tables below the marker are generated.

Run 2026-11-30 on M4L's frozen panel, the lockbox not read: under half a minute under the heavy lock. 16 trials in
R5's registry (hand), written to the run's copy; T14's merge appends them to the server's registry. Paper only: no
book, job, cost model, target or gate changed.

**Restated 2026-12-21** on the clean panel 323ec629e5d4, M4L's frozen cut with xs_daily's fixed perp join
(`results/xs_daily_leak_fix_prereg.md`, comparison in `results/xs_daily_leak_fix.md`). Same rule, costs, venues and
windows; run with `--no-register`: the trials named below the marker are the ones already in R5's registry, counted
once, 0 new. The tables below the marker and the json are the restated record; the reading below is the record of the
first run, kept as it was. funding_carry's series and band are unchanged (late 0.73, on time 0.75, band 0.63); its
family's PBO 0.28 (was 0.24), still a fail. The verdict did not move.

## Reading

**funding_carry fails step 2, on deflation and PBO. Late and at the costs of its era, on Kraken's funding where the
lab has it, it stays positive.** It stays on step 1 of the ladder, which now shows the numbers instead of "no tested
record". The forward report holds its paper record against a band for the first time.

- **The rebuild is funding_carry's own rule.** On Binance's universe at 10 bps it equals funding_carry's code on the
  same panel over all 2,158 days (largest difference 7e-18); the in-sample F7 book makes 2.14 there (2.17 in
  `results/funding_carry.md` on its own panel).
- **One close late does not hurt**: 0.73 against 0.75 on time (both at the era's costs), CAGR 14.2 % and 14.8 %.
  On Kraken's coins 2024 is negative in every case (-0.31 late, -0.25 on time); 2025 carries it (1.9 to 2.2).
- **The era's costs are not the problem.** T4's 1k depth prices 98 % of the turnover and costs less than the study's
  5 bps half-spread: on time at the era's costs 0.75 against 0.63 at the paper book's flat 10 bps.
- **Kraken's own funding changes little, because the lab has little of it**: 31 coins from 2025-10-15, 3 % of the
  held gross over the judged days (10 % in 2026). Where it has it, the book received 1.2 % of capital a year at
  Kraken's rates against 1.9 % at Binance's on the same coin-days: lower, as `results/kraken_funding_gap.md` said.
  Most of the window still runs on Binance's funding, a proxy that flatters the book.
- **Deflation fails by far**: DSR 0.000 over 7,431 trials and over the hand family's 2,322 (the bar is a Sharpe of
  about 3.2 a year; this makes 0.73 on its own holdout).
- **PBO 0.24, just above the 0.2 bar.** Of funding_carry's 12 books the in-sample best lands below the median out of
  sample in a quarter of the splits; better than the M4 families (0.58 to 0.67), still a fail.
- **The band** (the paper rule as the paper book books it: Kraken's coins, 10 bps, Binance's funding): Sharpe 0.63,
  CAGR 11.9 %, worst dip 36.5 % over 910 days. The paper record (+10.4 % after 40 days on the run day) lies inside
  its 40-day band (about -10 % to +13 %).
- **What would change it**: nothing this window can give, as for the M4 books. The book keeps running on paper as an
  experiment, now judged against its band.

<!-- generated below by lab.experiments.funding_carry_step2; edit above this line only -->

Generated 2026-12-21T06:32:10+00:00. M4L's frozen panel 323ec629e5d4 (built 2026-11-02), cut at 2026-06-30; judged decision days 2024-01-01 to 2026-06-28; in sample 2020-08-01 to 2023-12-31 on the Binance universe; nothing from 2026-07-01 read.

Check (the rebuild on Binance's universe at 10 bps against funding_carry's own code): matches over 2158 days (largest difference 6.9e-18).

16 trials in R5's registry (hand, with their in-sample Sharpes, before any judged number); pool 7,769 (hand 2,647), noise bar 3.35 a year.

## Step 2, one row per requirement

| requirement | result | number |
|---|---|---|
| leak check passed (T1) | the ladder's | T1's weekly row `funding_carry` (lab/leak/__main__.py) |
| one close late still positive | pass | late CAGR 14.2 % a year, Sharpe 0.73, drawdown 35.9 % |
| costs of their era | pass | on time at the era's costs CAGR 14.8 %, Sharpe 0.75; Kraken's 5 bps taker for the whole window (no dated schedule); T4's depth (Binance's book standing in for the venue's) on 98 % of the judged turnover, the proxy on the rest (2024 1 %, 2025 1 %, 2026 5 %); Kraken's own funding on 3.3 % of the held gross (2024 0 %, 2025 3 %, 2026 10 %), Binance's on the rest |
| DSR over R5 >= 0.95 | fail | 0.000 over 7,769 trials |
| DSR over its family >= 0.95 | fail | 0.000 over the hand family's 2,647 |
| PBO < 0.2 | fail | 0.28 over funding_carry's 12 books |

## The cases

| case | Sharpe | CAGR | max DD | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|
| one close late, era costs, venue's funding (tested) | 0.73 | 14.2 % | 35.9 % | -0.31 | 1.91 | 0.78 |
| on time, era costs, venue's funding | 0.75 | 14.8 % | 35.8 % | -0.25 | 2.19 | 0.23 |
| on time, era costs, Binance's funding (information) | 0.75 | 15.0 % | 35.8 % | -0.25 | 2.21 | 0.25 |
| the band: on time, 10 bps, Binance's funding (as the paper book books it) | 0.63 | 11.9 % | 36.5 % | -0.42 | 2.10 | 0.16 |

DSR of the late case (higher is better): all 0.000, hand 0.000, small 0.014.

## Costs and funding (on time)

T4's depth prices 98.2 % of the judged turnover (0.2 % beyond the hour's depth), the proxy the rest: 2024 1.0 %, 2025 1.2 %, 2026 5.0 %.

Kraken's own funding stands for 3.3 % of the held gross over the judged days (2024 0.0 %, 2025 3.1 %, 2026 10.4 %). Over the 251 days Kraken covers (from 2025-10-15) the book received 1.2 % of capital a year in funding on those coins at Kraken's rates against 1.9 % at Binance's.

## PBO (CSCV, 16 blocks, every split, in sample and judged days together)

| family | PBO | candidates | splits | days | median logit |
|---|---|---|---|---|---|
| funding_carry's 12 books (F1, F7, F28 x 10/20 x 3-day or weekly tranches; Binance's universe, 10 bps) | 0.28 | 12 | 12,870 | 2158 | 0.47 |

## The band for gate 7

FCS2: funding_carry's paper rule on M4L's frozen panel (Kraken's coins, 10 bps, Binance's funding, as the paper book books it): 910 days 2024-01-01 to 2026-06-28, Sharpe 0.63, CAGR 11.9 %, worst dip 36.5 %. The forward report bootstraps it when reports/forward/backtest/funding_carry.json is absent.
