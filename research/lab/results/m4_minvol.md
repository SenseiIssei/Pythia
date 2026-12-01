# M4MV: a minimum volume filter for M4's thin shorts

Pre-registered in `results/m4_minvol_prereg.md` (committed first). Code: `lab.experiments.m4_minvol`, tests
`tests/test_m4_minvol.py`. The tables below the marker are generated. Paper only: no book, universe, cost model, bot
or wallet changed.

## Reading (2026-12-01)

- **No threshold passes; nothing is proposed.** On the backtest (910 judged days, one close late, era costs) every
  variant reads **unclear**: at 25 and 50 M the Sharpe difference's 90 % band straddles 0, at 10 M the book is
  unchanged. Short only at 50 M is the
  best number (+3.3 points a year, Sharpe 1.62 against 1.43, drawdown 16.4 % against 19.6 %), band -0.26 to +0.66;
  both legs at 25 M the worst (-1.5 points).
- **The thin names cost little in the backtest and the net is all return.** The whole book pays 1.54 % of equity a
  year in costs; removing the thin names saves at most 0.13 points (both 25 M) and short only makes it dearer (-0.02
  to -0.31: the replacements turn over more, 5.8 % a day at 50 M against 5.0). What moves the net is the price and
  funding of the names swapped, not the cost. T4's 1k depth is Binance's book: it understates a thin coin on
  Hyperliquid, so the saving is a lower bound.
- **10 M never binds** in 2024 to mid 2026 (the listed set's names stand above it); 25 M removes 4.9 of 73 names a
  day, 50 M 20.1 (23 % of the book's short position days).
- **Forward (110 orders since 2026-10-30): the thin shorts earned.** The removed shorts' price P&L was +15 to +22
  USD on a 230 USD book (short only 25 and 50 M), against 0.05 to 0.12 USD of cost saved on the 5 to 13 orders C2
  could price (8 bps a side, inside the model's 8.9). One month, no funding, no replacements: it decides nothing
  alone, but it points the same way as the backtest. INIT and SOPH's 50 bps of 2026-11-17 were the paper walk's cap
  (`results/m4_fill_c2.md`), and INIT trades 124 M a day on Binance: a volume rule does not catch it.
- **Positions at 50 and 100 USD**: with the 10 USD minimum k 10 holds nothing at 50 or 100 USD and k 5 nothing at
  50; k 5 at 100 USD holds 5 / 5 with or without a filter. The filter does not change what a small account can hold.
- **Trials**: 6 small (`small:m4_minvol:<short|both>:<10m|25m|50m>`) in the run's registry copy with their in-sample
  Sharpes; pool 7,495 (small 1,942). DSR 0.002 to 0.005 over all.

<!-- generated below by lab.experiments.m4_minvol; edit above this line only -->

Generated 2026-12-01T11:32:15+00:00. M4L's frozen panel 36774aa37afa; m4_hl_small's rule (reg7n 10/10, 100 most liquid listed on Hyperliquid, buffer 50 %, 230 USD, 10 USD minimum), one close late, costs of their era (Hyperliquid's taker of the period plus T4's 1k depth on Binance's book, DT1's proxy without a file). Filter on Binance's perp_adv28 of the decision row.

Check: the unfiltered run against M4S2's stored late series over 910 days, largest difference 5.0e-11: match.

## Backtest, judged decision days 2024-01-01 to 2026-06-28

Trials: small:m4_minvol:short:10m, small:m4_minvol:both:10m, small:m4_minvol:short:25m, small:m4_minvol:both:25m, small:m4_minvol:short:50m, small:m4_minvol:both:50m (small, in-sample Sharpes registered first); pool 7,495, small 1,942. % of equity a year.

| rule | names under / set | held under (long / short) | turnover a day | cost | cost saved | gross | return lost | net | net vs unfiltered | Sharpe [diff 5 %, 95 %] | CAGR | max DD | DSR all / small | reading |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| unfiltered |  |  | 5.0 % | 1.54 % |  | 44.80 % |  | 43.26 % |  | 1.43 | 47.2 % | 19.6 % | 0.002 / 0.139 |  |
| short 10 M | 0.0 / 73.1 | 0 % / 0 % | 5.0 % | 1.54 % | 0.00 % | 44.80 % | 0.00 % | 43.26 % | **0.00 %** | 1.43 [0.00, 0.00] | 47.2 % | 19.6 % | 0.002 / 0.139 | unclear |
| both 10 M | 0.0 / 73.1 | 0 % / 0 % | 5.0 % | 1.54 % | 0.00 % | 44.80 % | 0.00 % | 43.26 % | **0.00 %** | 1.43 [0.00, 0.00] | 47.2 % | 19.6 % | 0.002 / 0.139 | unclear |
| short 25 M | 4.9 / 73.1 | 1 % / 5 % | 5.1 % | 1.56 % | -0.02 % | 45.52 % | -0.72 % | 43.95 % | **0.69 %** | 1.46 [-0.19, 0.24] | 48.3 % | 20.4 % | 0.002 / 0.149 | unclear |
| both 25 M | 4.9 / 73.1 | 1 % / 5 % | 5.0 % | 1.41 % | 0.13 % | 43.17 % | 1.62 % | 41.76 % | **-1.50 %** | 1.37 [-0.28, 0.18] | 44.9 % | 20.7 % | 0.002 / 0.120 | unclear |
| short 50 M | 20.1 / 73.1 | 9 % / 23 % | 5.8 % | 1.85 % | -0.31 % | 48.37 % | -3.57 % | 46.52 % | **3.26 %** | 1.62 [-0.26, 0.66] | 52.8 % | 16.4 % | 0.005 / 0.217 | unclear |
| both 50 M | 20.1 / 73.1 | 9 % / 23 % | 5.2 % | 1.87 % | -0.33 % | 45.11 % | -0.31 % | 43.24 % | **-0.02 %** | 1.53 [-0.35, 0.58] | 48.1 % | 17.4 % | 0.003 / 0.178 | unclear |

Names under / set: the liquid listed set's names under the threshold and the set, a day. Held under: the unfiltered book's held position days in those names. Cost saved = unfiltered cost less filtered; return lost = unfiltered gross (price and funding) less filtered; net vs unfiltered = cost saved less return lost. The Sharpe's bracket: the stationary bootstrap of the difference to the unfiltered book.

Positions that remain (mean held a day, long / short), size decimals and the 10 USD minimum:

| rule | k10:50 | k10:100 | k5:50 | k5:100 |
|---|---|---|---|---|
| unfiltered | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 5.0 / 5.0 |
| short 10 M | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 5.0 / 5.0 |
| both 10 M | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 5.0 / 5.0 |
| short 25 M | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 5.0 / 5.0 |
| both 25 M | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 5.0 / 5.0 |
| short 50 M | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 5.0 / 5.0 |
| both 50 M | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 5.0 / 5.0 |

k10:50 is k 10 at 50 USD (m4_hl_small's rule), k5 the pilot's (m4_hl_5x5).

## Forward, m4_hl_small's dry-run orders 2026-10-30 to 2026-12-01

110 orders on 30 order days, 28 priced on C2's Hyperliquid books (from 2026-11-24, rebalance snapshot, plus the 4.5 bps taker); volume from the paper jobs' panel built 2026-12-01; coins without a volume (kept): none. Median depth within 25 bps of the priced orders' books: 43,537 USD. Return given up: the removed positions' price P&L (Binance's 01:00 price), funding and the names that would have entered left out.

| rule | orders removed (USD) | priced (USD) | cost bps | cost saved USD | P&L given up USD | net USD | net % of start | depth 25 bps median | coins |
|---|---|---|---|---|---|---|---|---|---|
| short 10 M | 9 (106) | 0 (0) | n/a | 0.00 | -2.86 | **2.86** | 1.24 % | n/a | ACE, BLUR, COMP, SAGA, kLUNC |
| both 10 M | 9 (106) | 0 (0) | n/a | 0.00 | -2.86 | **2.86** | 1.24 % | n/a | ACE, BLUR, COMP, SAGA, kLUNC |
| short 25 M | 30 (343) | 5 (58) | 8.3 | 0.05 | 15.24 | **-15.19** | -6.60 % | 23,487 | ACE, ALT, BLUR, COMP, ETHFI, ICP, INIT, MEGA, MET, NIL, RENDER, RSR, RUNE, SAGA, SEI, SOPH, STX, kLUNC |
| both 25 M | 37 (427) | 10 (118) | 32.0 | 0.38 | 15.16 | **-14.78** | -6.43 % | 14,777 | ACE, ALGO, ALT, BLUR, COMP, CRV, ETHFI, ICP, INIT, MEGA, MET, NIL, RENDER, RSR, RUNE, SAGA, SAND, SEI, SOPH, STX, kLUNC |
| short 50 M | 57 (642) | 13 (151) | 7.9 | 0.12 | 22.25 | **-22.13** | -9.62 % | 37,927 | ACE, ALT, BLUR, CHIP, COMP, DASH, ETHFI, ICP, INIT, MEGA, MET, NIL, RENDER, RSR, RUNE, SAGA, SEI, SOPH, STRK, STX, WLFI, XPL, ZRO, kLUNC |
| both 50 M | 70 (793) | 19 (224) | 20.3 | 0.45 | 17.04 | **-16.58** | -7.21 % | 35,812 | ACE, ALGO, ALT, BLUR, CHIP, COMP, CRV, DASH, DOT, ETHFI, ICP, INIT, MEGA, MET, NIL, OP, RENDER, RSR, RUNE, SAGA, SAND, SEI, SOPH, STRK, STX, TRX, WLFI, XLM, XPL, ZRO, kLUNC |

## Proposal

No variant saves on the backtest with a forward net not below 0: no variant is proposed.
