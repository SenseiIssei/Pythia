# M4F: a funding filter for M4's legs (m4f_short, m4f_long, m4f_both), a new trial family

Pre-registered in `results/m4f_funding_filter_prereg.md` (committed first). Code: `lab.experiments.m4f_funding_filter`,
tests `tests/test_m4f_funding_filter.py`. The tables below the marker are generated.

Run 2026-12-01 on M4L's frozen panel under the heavy lock (under a minute: reg7n's scores cached), the lockbox not
read. 6 trials in R5's registry (small), written to the run's copy; T14's merge appends them to the server's
registry. Paper only: m4_hl_small's rule, record, band and ladder row are untouched; no book was started.

## Reading

**No variant passes; nothing is proposed. Dropping the shorts that pay funding removes the funding bill, but the
gain does not hold one close late, and the long filter only costs.**

- **The base rule reproduces exactly**: the band to 0, M4S2's stored late series to 5e-11. On these days
  m4_hl_small pays 10.1 % of equity a year in funding (4.4 % on longs, 5.7 % on shorts), late, against a gross of
  50.0 %; the paper book's -38 % a year in November is far outside that, and falls in the lockbox's aftermath,
  which this study does not read.
- **m4f_short** (no short whose 3-day funding is below -40.1 bps, X from 2022 to 2023): the funding turns from
  -10.1 % to +0.1 % a year, and on time the Sharpe rises 1.22 to 1.49 (CAGR 38 % to 49 %). One close late it falls
  1.43 to 0.94 (CAGR 47 % to 27 %): the shorts it drops are also the ones that pay off when the signal is a day
  old, so the gain depends on the hour the book trades. Fails rules 1 and 2.
- **m4f_long** (no long above +9 bps) and **m4f_both**: worse in both cases, turnover doubles (5 % to 11 % a day)
  because names leave and come back as their funding swings.
- **PBO 0.55** over the four: the in-sample best (m4f_short, 1.93 late) is below the median on later days more often
  than not. DSR of every variant 0.000 over 7,489 trials (small 0.016 to 0.035).
- **Small accounts**: at 50 and 100 USD no rule holds a position (an entry is 2.5 or 5 USD, under Hyperliquid's
  10 USD minimum); at 230 USD all hold 19 to 20.
- **What it means for m4_hl_small**: nothing changes. Funding is a real cost of about a fifth of the gross in the
  backtest; a filter on it is not a robust fix on this window. The forward report keeps judging the paper book
  against its band.

<!-- generated below by lab.experiments.m4f_funding_filter; edit above this line only -->

Generated 2026-12-01T11:07:50+00:00. M4L's frozen panel 36774aa37afa (built 2026-11-02), cut at 2026-06-30; validation decision days 2024-01-01 to 2026-06-28; in sample 2022-01-01 to 2023-12-31 on the Binance universe; the lockbox (from 2026-07-01) not read.

Checks (largest daily difference, bar 1e-9): band matches over 910 days (0.0e+00); m4h matches over 910 days (4.4e-16); m4s2 matches over 910 days (5.0e-11) (band: m4h_judged.parquet; m4h: m4h.simulate late at the era's costs; m4s2: M4S2's stored late series).

X from the in-sample candidates (Binance's 3-day funding): X_short 40.10 bps (q10 -40.10 bps over 7,300 short candidates, 10.0 % beyond), X_long 9.00 bps (q90 9.00 bps over 7,300 long candidates, 8.5 % beyond).

Signal from Hyperliquid's record on the validation days (share of the 100 most liquid listed coin-days): 2024 99.9 %, 2025 100.0 %, 2026 100.0 %; Binance's on the rest.

6 trials in R5's registry (small, with their in-sample Sharpes, before any validation number); pool 7,489 (small 1,936), noise bar 3.27 a year.

## Each rule on the validation days, at the era's costs

| rule | case | Sharpe | CAGR | max DD | gross | funding | of it long / short | cost | net | turnover a day | held | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| m4_hl_small's rule (base) | one close late | 1.43 | 47.2 % | 19.6 % | 50.0 % | -10.1 % | -4.4 % / -5.7 % | -1.5 % | 38.3 % | 5.0 % | 20.0 | 1.27 | 1.75 | 1.06 |
| m4_hl_small's rule (base) | on time | 1.22 | 38.2 % | 28.2 % | 43.1 % | -10.1 % | -4.7 % / -5.4 % | -1.1 % | 31.9 % | 5.0 % | 20.0 | 1.02 | 1.26 | 1.75 |
| m4f_short | one close late | 0.94 | 27.3 % | 28.1 % | 25.1 % | 0.1 % | -5.1 % / 5.1 % | -1.6 % | 23.5 % | 5.9 % | 20.0 | 1.03 | 0.93 | 0.75 |
| m4f_short | on time | 1.49 | 49.4 % | 19.9 % | 38.8 % | 0.2 % | -4.4 % / 4.7 % | -1.4 % | 37.6 % | 5.7 % | 20.0 | 1.66 | 1.45 | 1.20 |
| m4f_long | one close late | 0.92 | 27.3 % | 31.9 % | 33.3 % | -5.2 % | -0.8 % / -4.4 % | -3.1 % | 25.0 % | 10.5 % | 18.6 | 0.69 | 1.12 | 1.17 |
| m4f_long | on time | 0.82 | 24.4 % | 25.6 % | 31.2 % | -6.2 % | -0.9 % / -5.2 % | -2.5 % | 22.6 % | 11.2 % | 19.1 | 0.51 | 0.90 | 1.79 |
| m4f_both | one close late | 0.74 | 20.6 % | 32.5 % | 17.3 % | 4.2 % | -0.9 % / 5.1 % | -3.2 % | 18.4 % | 11.6 % | 18.9 | 0.88 | 0.53 | 0.94 |
| m4f_both | on time | 0.96 | 30.5 % | 31.4 % | 25.1 % | 4.7 % | -0.8 % / 5.5 % | -2.7 % | 27.1 % | 11.6 % | 18.8 | 0.85 | 0.96 | 1.43 |

Gross, funding (received positive, paid negative), cost and net are a year as a share of equity (arithmetic); CAGR compounds the daily net.

## Deflation, PBO and the pass rule

| rule | in-sample late Sharpe | DSR all | DSR small | Sharpe late > base | ... on time | CAGR both > base | less funding | PBO < 0.2 | pass |
|---|---|---|---|---|---|---|---|---|---|
| m4_hl_small's rule (base) | 1.07 | 0.002 | 0.138 |  | | | | | |
| m4f_short | 1.93 | 0.000 | 0.035 | no | yes | no | yes | no | **fail** |
| m4f_long | 0.85 | 0.000 | 0.029 | no | no | no | yes | no | **fail** |
| m4f_both | 1.83 | 0.000 | 0.016 | no | no | no | yes | no | **fail** |

PBO (CSCV, 16 blocks, every split, in sample and validation days together, the four late series): 0.55 over 4 (12,870 splits, 1640 days, median logit -0.41).

## What survives on a small account (on time, positions only; no return computed for a result)

| rule | held at 50 USD | entries sent | held at 100 USD | entries sent | held at 230 USD |
|---|---|---|---|---|---|
| m4_hl_small's rule (base) | 0.0 | 0.0 % | 0.0 | 0.0 % | 20.0 |
| m4f_short | 0.0 | 0.0 % | 0.0 | 0.0 % | 20.0 |
| m4f_long | 0.0 | 0.0 % | 0.0 | 0.0 % | 19.1 |
| m4f_both | 0.0 | 0.0 % | 0.0 | 0.0 % | 18.8 |

**Proposal**: none; no variant passes the pre-registered rule.
