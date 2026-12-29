# Long Treasuries in the last three sessions of a month

Pre-registered in `results/treasury_month_end_prereg.md` (committed first). Code: `lab.experiments.treasury_month_end`, tests `tests/test_treasury_month_end.py`. The tables
below the marker are generated.

## Reading (written after the run)

**Pass by the registered rule, all five conditions. That earns the proposal below, nothing else**: no book was started, no money is meant.
TLT made +27.4 bps a month net over its last three sessions (+37.4 before costs), +12.5 on a held session against +0.1 on any other.
**On 1,000 EUR that is 33 EUR a year, at the later block's mean 22.** It is not the goal, at best a small part beside something else.

What the pass does not say:

- **Most of it repeats what was known.** The paper covers the years to about 2018, and IEF's rise on these days stood in `month_end_rebalance` before the
  registration. The one close to unseen test is the block from 2019-07.
- **That block alone does not differ from 0.** +18.6 with t 1.30 over 84 months, 60 % of the +31.0 before it. The condition asked for half and a mean above 0,
  and with an error of 14 bps luck can do that. From 2024 +19.8, t 0.89.
- **The DSR is 0.000** over the registry's 8,109 trials. Step 2 of the readiness ladder wants 0.95, so this rule does not get near real money.
- **Costs matter.** At 10 bps a side +17.4 are left, in the later block 8.6. Cash earns nothing here: with rates near 4 % the four to five days'
  interest given up are another 5 bps a month.

What fits the paper's story:

- The rise grows towards the fixing: +7.0, +12.3 and +18.3 bps on the third last, second last and last session (t 1.35, 2.77, 3.66). The five sessions before show nothing clear.
- Part of it goes back: -22.1 bps over the new month's first three sessions (t -2.1), most of it on the third.
- IEF earns less, +13.0 net, and did not weaken after 2019-06 (+14.1 against +12.5).
- It is not the balanced funds: +26.1 in months in which they buy bonds, +29.7 in months in which they sell them. Quarter ends (+29.4) are like other
  months (+26.4), and it was there with TLT down over the year (+30.6) as with TLT up (+24.3).
- No few months carry it: the three best are 15 % of the sum.

Holding two sessions instead of three, or shorting the new month's start, looks better in the tables. Both were seen after the verdict and are no new rule.

## Proposal: a paper book on Alpaca (the owner decides, nothing runs)

- The rule as registered, one position: TLT bought in the closing auction of the fourth last planned session, sold in that of the last, paper money.
- It needs its own registration before its first order, with the days from the published calendar and no other choice.
- **What it can measure**: the auction's fills against the official close, missed orders, costs against the 5 bps assumed. Twelve months give 24 fills.
- **What it cannot**: show the edge. A month swings by 132 bps in the later block, so telling its mean of +18.6 from 0 (t 2) takes about 200 months, 17 years.
- Recommendation: low priority. It costs next to nothing to run and can only correct the cost figure.

**Limits.** Closes, not fills. Adjusted closes, dividends counted as reinvested, no tax, no currency (TLT is in USD). The second program
(`lab.experiments.treasury_month_end_check`) gives the same 287 months, blocks and Welch t, largest difference 1e-12 bps. Nothing from 2026-07-01
on was read. The trial is in the run's registry copy.

<!-- generated below by lab.experiments.treasury_month_end; edit above this line only -->

Generated 2026-12-29T10:18+00:00. Adjusted closes of TLT, 2002-07-30 to 2026-06-30, 287 months. Bps of the money put in, net at 5 bps a side where nothing else is said. Trial: hand:treasury_month_end:rule. Leak check: no leak, 464 runs at 116 cuts.

## Verdict: PASS

| rule | value | pass |
|---|---|---|
| mean net above 15 bps a month | +27.4 | yes |
| held sessions beat all others, Welch t above 2.5 | 4.03 | yes |
| from 2019-07 above 0 and at least half of the block before | +18.6 against +31.0 | yes |
| above 0 without the three best months | +23.7 | yes |
| IEF above 0 net on the same days | +13.0 | yes |

**On 1,000 EUR this mean is +32.90 EUR a year**, before tax and currency, with the money tied up three sessions a month.

DSR 0.000 over all 8,109 trials (0.000 over the hand family's 2,985); the book's Sharpe is 0.66 a year over 6,016 sessions.

## Judged

| set | months | mean | t | median | won |
|---|---|---|---|---|---|
| all | 287 | +27.4 | 3.54 | +33.8 | 60% |
| to 2019-06 | 203 | +31.0 | 3.37 | +43.0 | 62% |
| from 2019-07 | 84 | +18.6 | 1.30 | +14.6 | 56% |
| without the three best | 284 | +23.7 | 3.15 | +32.2 | 60% |
| IEF, same days | 287 | +13.0 | 3.34 | +10.8 | 58% |

A held session made +12.5 bps before costs (859 sessions), any other +0.1 (5,157), Welch t 4.03.

## Beside, judging nothing

| set | months | mean | t | median | won |
|---|---|---|---|---|---|
| before costs | 287 | +37.4 | 4.83 | +43.8 | 63% |
| 2 bps a side | 287 | +33.4 | 4.31 | +39.8 | 62% |
| 10 bps a side | 287 | +17.4 | 2.25 | +23.8 | 57% |
| IEF before costs | 287 | +23.0 | 5.91 | +20.8 | 63% |
| IEF to 2019-06 | 203 | +12.5 | 2.71 | +13.8 | 59% |
| IEF from 2019-07 | 84 | +14.1 | 1.95 | +9.3 | 57% |
| in sample, to 2023-12 | 257 | +28.3 | 3.43 | +31.2 | 60% |
| validation, from 2024-01 | 30 | +19.8 | 0.89 | +45.5 | 67% |
| quarter ends | 96 | +29.4 | 2.33 | +34.9 | 58% |
| other months | 191 | +26.4 | 2.70 | +32.3 | 61% |
| TLT down over the year | 98 | +30.6 | 2.60 | +40.3 | 62% |
| TLT up over the year | 177 | +24.3 | 2.30 | +19.4 | 58% |
| stocks were ahead, balanced funds buy bonds | 183 | +26.1 | 2.94 | +18.5 | 59% |
| bonds were ahead, they sell | 104 | +29.7 | 2.03 | +48.8 | 62% |
| the new month's first three sessions, before costs | 286 | -22.1 | -2.13 | -28.3 | 42% |

## Session by session, TLT before costs

Counted from the turn: -1 is the month's last session, +1 the new month's first. The rule holds -3 to -1.

| session | sessions | mean | t | median | won |
|---|---|---|---|---|---|
| -8 | 287 | +5.8 | 1.06 | +10.5 | 57% |
| -7 | 287 | -0.2 | -0.05 | +1.7 | 51% |
| -6 | 287 | +5.1 | 1.02 | +10.0 | 53% |
| -5 | 287 | +7.2 | 1.52 | +16.0 | 57% |
| -4 | 287 | -0.9 | -0.17 | +3.3 | 51% |
| -3 | 286 | +7.0 | 1.35 | +8.9 | 55% |
| -2 | 286 | +12.3 | 2.77 | +14.5 | 57% |
| -1 | 287 | +18.3 | 3.66 | +21.4 | 61% |
| +1 | 285 | -3.0 | -0.48 | -4.4 | 48% |
| +2 | 286 | -3.4 | -0.61 | +5.0 | 52% |
| +3 | 285 | -16.0 | -2.93 | -13.8 | 44% |

## Years

| year | months | mean |
|---|---|---|
| 2002 | 5 | +95.2 |
| 2003 | 12 | +1.0 |
| 2004 | 12 | -7.8 |
| 2005 | 12 | +34.2 |
| 2006 | 12 | -1.8 |
| 2007 | 12 | +54.3 |
| 2008 | 12 | +54.0 |
| 2009 | 12 | -1.0 |
| 2010 | 12 | +90.6 |
| 2011 | 12 | +44.2 |
| 2012 | 12 | +31.9 |
| 2013 | 12 | +3.7 |
| 2014 | 12 | +43.6 |
| 2015 | 12 | +11.0 |
| 2016 | 12 | +38.1 |
| 2017 | 12 | +15.5 |
| 2018 | 12 | +44.6 |
| 2019 | 12 | +55.6 |
| 2020 | 12 | +12.4 |
| 2021 | 12 | +21.9 |
| 2022 | 12 | +10.5 |
| 2023 | 12 | +10.0 |
| 2024 | 12 | +32.0 |
| 2025 | 12 | +23.4 |
| 2026 | 6 | -12.0 |

## The five best and the five worst months

| month | TLT | IEF | net |
|---|---|---|---|
| 2008-11 | +435 | +254 | +425 |
| 2009-07 | +396 | +148 | +386 |
| 2008-02 | +342 | +250 | +332 |
| 2012-05 | +340 | +126 | +330 |
| 2007-12 | +329 | +195 | +319 |
| 2008-10 | -268 | -82 | -278 |
| 2009-02 | -276 | -124 | -286 |
| 2024-06 | -288 | -91 | -298 |
| 2009-04 | -289 | -119 | -299 |
| 2009-01 | -504 | -198 | -514 |
