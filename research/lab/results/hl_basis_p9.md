# P9: spot long against perp short on Hyperliquid itself

Pre-registered in `results/hl_basis_p9_prereg.md` (committed first). Code: `lab.experiments.hl_basis_p9`, data
`lab.collect.hl_spot`, tests `tests/test_hl_basis_p9.py`. The tables below the marker are generated.

Run 2026-12-09 on the server in a scratch folder (`/root/p9-run`, mounted as `/free`): the collector's first run
(22 candidate pairs, 27,997 daily candles, no error) and copies of the 20 perps' funding files from
`<data>/free/perps_all/hyperliquid`. Nothing was written to the lab's lake. The two trials went into the run's copy
of R5's registry (5,475 lines before, 5,477 after); the server's registry gets them from the merge or from
`lab.ops.trial_audit --register`. No account, key, order or book.

## Reading

**Not worth it: every rule holds except the fifth. The carry was real, but HLP paid more over the same days.
Nothing is proposed.**

- always at 150 USD: +12.2 % a year from 2024-12-09 to 2026-06-30, daily Sharpe 4.40, worst 7 days -0.3 %, largest
  drawdown -0.9 %, both halves positive. HLP made +18.2 % a year over the same days. carry_on: +12.9 %, Sharpe 4.16,
  the same verdict.
- The return is the funding: +13.7 % a year on capital, against basis -0.7 %, fees -0.8 % and spreads -0.6 %
  (always, 150). BTC's median hourly funding is 0.125 bps, Hyperliquid's interest part (about 11 % a year).
- **It is fading.** The first half (2024-12-09 to 2025-09-30) made +17.0 %, the second (2025-10-01 to 2026-06-30)
  +2.3 % in nine months. T11 saw the same on Hyperliquid's funding against Binance.
- Half the P&L is PURR and a quarter HYPE, Hyperliquid's own coins; UBTC, UETH and USOL together about 12 %. On the
  majors alone the carry is small.
- The 10 USD minimum does not decide it: at 50 USD (at most 3 pairs) +11.7 % a year. Maker fees (+12.7 %) and three
  times the spreads (+10.8 %) change little.
- DSR 0.924 over all 7,684 trials, 0.657 in the hand family; the bar is 0.95.

## Limits

- Daily closes only: a basis blowout or a liquidation of the short inside a day is not seen. The margin guard acts on
  the daily high (19 resizes at 150 USD over 82 fills).
- Today's spreads stand for the whole history, while the Unit tokens' books were thinner in their first months.
- Unit's bridged tokens carry a custody risk that prices only show once it happens (as basis).
- In the Manual account mode the spot gain and the short's margin sit in separate balances: the guard assumes a free
  class transfer on the same day, which someone or something has to make.
- Spot pairs that no longer exist cannot be seen. Six candidates were dropped: four old namesakes (spot TRUMP, PUMP,
  BERA and MON do not track their perps) and two pairs without spot candles.

<!-- generated below by lab.experiments.hl_basis_p9; edit above this line only -->

Generated 2026-12-09T07:18:29+00:00. Lake `/free`; nothing at or after 2026-07-01 00:00 UTC read. Window 2024-12-09 (the first fill) to 2026-06-30. Fees a side: spot 7.0, perp 4.5 bps taker (judged); maker 4.0 and 1.5 beside. Half spreads: 3 l2Book snapshots 5 minutes apart, taken 2026-12-09T07:29:07+00:00. Trials: hand:hl_basis_p9:always, hand:hl_basis_p9:carry_on (counted); pool 7,684.

## Checks

| check | value | ok |
|---|---|---|
| BTC median |hourly funding| in bps between 0.01 and 10 | 0.1250 | yes |
| UBTC against BTC passes the mapping check | 0.0009 | yes |
| newest candle close and funding settlement read at or before 2026-07-01 00:00 UTC | 2026-07-01 00:00:00 | yes |

## Universe

22 candidate pairs; kept by the mapping check 16, dropped 6; ever eligible 11: PURR (PURR), HYPE (HYPE), UBTC (BTC), UETH (ETH), USOL (SOL), UFART (FARTCOIN), UPUMP (PUMP), UUUSPX (SPX), UXPL (XPL), UMON (MON), UZEC (ZEC).

| pair | token | perp | median |spot / perp - 1| | why |
|---|---|---|---|---|
| @9 | TRUMP | TRUMP | 99.99 % | spot does not track |
| @20 | PUMP | PUMP | 95.43 % | spot does not track |
| @117 | BERA | BERA | 99.85 % | spot does not track |
| @129 | MON | MON | 74.74 % | spot does not track |
| @224 | UWLD | WLD | n/a | no spot candles |
| @257 | UMEGA | MEGA | n/a | no spot candles |

No book at the run, filled with the kind's 90th percentile: perp:AVAX, perp:AZTEC, perp:ENA, perp:STABLE, perp:VIRTUAL, spot:@206, spot:@258, spot:@285, spot:@290, spot:@306.

Half spreads at the run (bps): perp:BTC 0.10, perp:ETH 0.35, perp:FARTCOIN 2.57, perp:HYPE 0.17, perp:MON 2.06, perp:PUMP 2.09, perp:PURR 11.05, perp:SOL 0.08, perp:SPX 5.34, perp:XPL 0.84, perp:ZEC 0.07, spot:@107 0.08, spot:@142 0.31, spot:@151 0.70, spot:@156 0.75, spot:@162 5.26, spot:@188 3.56, spot:@193 8.30, spot:@210 2.30, spot:@243 27.75, spot:@272 4.23, spot:PURR/USDC 6.63.

## Books

HLP over the same days: +18.2 % a year (H1's points interpolated).

| rule | C | a year | Sharpe | worst 7 d | max DD | half 1 / half 2 | pairs (mean) | days flat | guards | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| always | 150 | +12.2 % | 4.40 | -0.3 % | -0.9 % | +17.0 % / +2.3 % | 5.2 | 0 | 19 | not worth it (judged) |
| always | 50 | +11.7 % | 4.38 | -0.5 % | -0.9 % | +15.9 % / +2.5 % | 2.8 | 0 | 10 | not worth it |
| carry_on | 150 | +12.9 % | 4.16 | -0.4 % | -0.9 % | +17.3 % / +3.0 % | 3.9 | 0 | 18 | not worth it (judged) |
| carry_on | 50 | +12.3 % | 4.11 | -0.4 % | -0.9 % | +16.1 % / +3.1 % | 2.4 | 21 | 11 | not worth it |

A year on capital, the parts (simple sums of the daily shares over the years):

| rule | C | funding | basis | fees | spreads | maker: a year / Sharpe | 3x spreads: a year / Sharpe | DSR all / hand |
|---|---|---|---|---|---|---|---|---|
| always | 150 | +13.7 % | -0.7 % | -0.8 % | -0.6 % | +12.7 % / 4.58 | +10.8 % / 3.81 | 0.924 / 0.657 |
| always | 50 | +12.8 % | -0.6 % | -0.7 % | -0.4 % | +12.1 % / 4.54 | +10.8 % / 3.94 | 0.919 / 0.645 |
| carry_on | 150 | +14.9 % | -0.6 % | -1.3 % | -0.8 % | +13.6 % / 4.42 | +11.0 % / 3.48 | 0.859 / 0.532 |
| carry_on | 50 | +14.0 % | -0.5 % | -1.2 % | -0.7 % | +13.0 % / 4.35 | +10.7 % / 3.50 | 0.842 / 0.502 |

## Reading (C = 150, taker)

- **always: not worth it**: fails above HLP over the same days.
- **carry_on: not worth it**: fails above HLP over the same days.

Per coin (judged books): share of the P&L and of held days with negative funding:


always:

| token | pair | share of P&L | held days with negative funding |
|---|---|---|---|
| PURR | PURR/USDC | 51 % | 2 % |
| HYPE | @107 | 24 % | 5 % |
| UFART | @162 | 7 % | 1 % |
| UBTC | @142 | 6 % | 14 % |
| UETH | @151 | 5 % | 15 % |
| UPUMP | @188 | 4 % | 5 % |
| UXPL | @210 | 1 % | 4 % |
| USOL | @156 | 1 % | 37 % |
| UZEC | @272 | 0 % | 23 % |
| UUUSPX | @193 | 0 % | 0 % |
| UMON | @243 | -0 % | 14 % |

carry_on:

| token | pair | share of P&L | held days with negative funding |
|---|---|---|---|
| PURR | PURR/USDC | 50 % | 2 % |
| HYPE | @107 | 26 % | 4 % |
| UFART | @162 | 7 % | 1 % |
| UBTC | @142 | 5 % | 5 % |
| UPUMP | @188 | 4 % | 5 % |
| UETH | @151 | 4 % | 11 % |
| UZEC | @272 | 2 % | 16 % |
| USOL | @156 | 1 % | 8 % |
| UXPL | @210 | 1 % | 4 % |
| UUUSPX | @193 | 0 % | 0 % |
| UMON | @243 | -0 % | 14 % |
