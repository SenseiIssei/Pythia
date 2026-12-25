# A plain low volatility rule in place of the M4 model on Hyperliquid (lowvol_hl_small)

Pre-registered in `results/lowvol_hl_small_prereg.md` (4d0eae98, committed first; the code in 3c86d4de before any number
of the rule). Code: `lab.experiments.lowvol_hl_small`, tests `tests/test_lowvol_hl_small.py`. The tables below the
marker are generated. Run once on 2026-12-25 under the heavy lock. Paper only: no book built, changed or switched on.

## Reading

**Fail. The idea ends here: no other window, count, filter or account is tried and no paper twin is proposed.** Two of
the four conditions do not hold.

- **Late Sharpe 0.85, 1.23 was needed.** It is below every one of the model's four panels (1.23 to 1.75).
- **2024 lost 9.3 %.** 2025 made 75.1 %, the first half of 2026 7.7 %: nearly all of the return is one year. In sample
  (2022 and 2023) the rule makes 0.23, as weak as `m4_residual` had found its low volatility book there.
- The other two hold: +25.1 % a year at 20 bps (it trades a third as much as M4, 0.017 against 0.053 a day), and 22 days
  in a row under 200 USD at most (30 allowed).

**So a pass was expected and did not come.** The low volatility book that made 1.81 in `results/m4_residual.md` had 100
Binance perps, fills on time, an ideal account and another end date. In m4_hl_small's own shape the same ranking makes
less than half of that. Which of the differences costs how much was not registered and is not measured.

**What it says about M4.** The two books are related, not the same: 10 of 20 names in common, almost never opposite
sides, daily returns correlating 0.70. In this shape low volatility alone does not replace the model's score. That is no
proof that M4 has an edge: over 910 days a Sharpe has a standard error of about 0.6 and the difference of two series
this alike about 0.5 (rough, normal returns), so 0.85 against 1.23 to 1.75 is about one to two of those; the model's
rule was picked by many trials and this one was not; both DSR are at most 0.003 (bar 0.95).

**What the rule does better** is what was expected of it: with 0.1 % of the rows missing it keeps 20 of 20 names at the
median (mean 19.7), M4 16 (15.6). Steady names did not make a better return.

**The account's size bites here too.** It fell to 173 USD at the lowest and was under 200 USD on 45 days, where a new
position is under the 10 USD minimum: 51 of 219 wanted entries were not sent (M4 on the same panel: 1 of 505). Part of the
low Sharpe may come from that; it is how the rule trades at 230 USD and is judged as registered.

**After BTC** the rule keeps 31.7 % a year with a standard error of 18.1 points: it leans short (beta -0.25) and what is
left is not told apart from 0 at two standard errors. Funding costs it 6.9 % a year, fees and spread 0.4 %.

One row added to the registry copy (`hand:lowvol_hl_small:vol28`, in sample 0.23).

<!-- generated below by lab.experiments.lowvol_hl_small; edit above this line only -->

Generated 2026-12-25T07:02:26+00:00. Judged days 2024-01-01 to 2026-06-28 (910), one close late, 230 USD at the start. Clean panel 796dcc6ca1d8, last day 2026-06-30. Verdict: **fail**.

Reproduction: the frozen panel's four stored series, the clean panel's hash and m4_hl_small's stored late series on it (largest daily difference 5.0e-11); the four late Sharpes within 0.0e+00. Leak check on the score: 12 runs at 2023-04-02, 2024-09-16, 2026-03-04, no leak; the rebuilt vol28 equals the panel's within 0.0e+00.

## The rule

| condition | value | bar | holds |
|---|---|---|---|
| late Sharpe, era's costs | 0.85 | at least 1.23 | no |
| mean return a year at 20 bps a side | 25.1% | above 0 | yes |
| return 2024 / 2025 / 2026 to June 28 | -9.3% / 75.1% / 7.7% | each above 0 | no |
| longest run of days under 200 USD | 22 | at most 30 | yes |

## Beside it, judging nothing

| | low vol | single M4, same panel |
|---|---|---|
| late Sharpe | 0.85 | 1.75 |
| Sharpe 2024 / 2025 / 2026 | -0.10 / 2.14 / 0.71 | 1.23 / 2.27 / 1.94 |
| return 2024 / 2025 / 2026 | -9.3% / 75.1% / 7.7% | 38.3% / 81.3% / 21.8% |
| a year, era's costs | 24.0% | 56.5% |
| a year / Sharpe at 20 bps | 22.5% / 0.81 | 52.2% / 1.65 |
| worst drawdown | 33.1% | 21.3% |
| account lowest / at the end, USD | 173 / 393 | 196 / 702 |
| days under 200 USD, in all / in a row | 45 / 22 | 1 / 1 |
| turnover a day | 0.017 | 0.053 |
| fees and spread a year | 0.4% | 1.2% |
| funding a year (plus is paid) | +6.9% | +5.1% |
| entries wanted / sent / under the minimum | 219 / 168 / 51 | 505 / 504 / 1 |
| beta to BTC (standard error) | -0.245 (0.020) | -0.163 (0.019) |
| left after BTC a year (standard error) | 31.7% (18.1%) | 52.3% (16.9%) |
| Sharpe after BTC | 1.11 | 1.96 |
| DSR, all / hand (bar 0.95) | 0.000 / 0.000 | 0.002 / 0.000 |

In sample (2022 to 2023, all coins, Binance's funding, late) the low vol rule makes 0.23. R5: 8,085 trials, noise bar 3.57 a year; 1 row added by this run. The two daily series correlate 0.70.

## Names (ideal accounts)

| overlap of the 20 names, same side | median | mean | 10th percentile |
|---|---|---|---|
| low vol against M4's panel 0 | 10 | 9.9 | 7 |
| low vol against M4's panel 1 | 10 | 10.2 | 8 |
| low vol against M4's panel 2 | 10 | 9.8 | 7 |
| low vol against M4's panel 3 | 9 | 9.4 | 7 |
| low vol, 0.1 % of the rows missing, panel against panel | 20 | 19.7 | 19 |
| M4, 0.1 % of the rows missing, panel against panel | 16 | 15.6 | 14 |

Held on opposite sides by both: 0.1 names a day on average.
Most held long: BNB 100%, BTC 100%, ETH 100%, LTC 100%, ATOM 86%, TRX 77%, BCH 65%, ETC 58% of the days.
Most held short: WIF 51%, PEOPLE 45%, PEPE 41%, ENA 40%, ZEC 29%, WLD 28%, ZEN 26%, PNUT 24% of the days.
