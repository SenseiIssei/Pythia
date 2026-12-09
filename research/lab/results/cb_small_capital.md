# cb_small_capital: the slow spot paper books at 50, 100 and 200 USD on Coinbase

Pre-registered in `results/cb_small_capital_prereg.md`. Code: `lab.experiments.cb_small_capital`, tests
`tests/test_cb_small_capital.py`. Paper only: no book, size, executor or key changed, no order sent or previewed. The
part below the marker is generated.

Reading of the run of 2026-12-09 (written after it, not part of any rule):

- Five books fit a small Coinbase account on their whole record: breakout_top10, memes_rotation, memes_tsmom and
  btc_gated from 50 USD, trend4h_pullback from 100 USD. Coinbase's 1 USD minimum is what lets them in; on Hyperliquid
  no book fit 50 or 100 USD (`results/hl_small_capital.md`).
- The plain tsmom books never fit for one coin: TRX, which Coinbase does not list against USD. Without it they would
  hold every position at 100 USD on 32 of 34 rows (tsmom), but the rule hands nothing to the other coins.
- The tranche books split each coin over seven tranches, so their positions are small: 56 to 71 % of their trading at
  100 USD is under the minimum, and the lowkr filter needs 1,111 USD.
- Coinbase's taker cost a year is 0.4 to 5.2 % on every book but memes_rotation (18.2 %, 28.5 turnovers a year, a
  13.6 bps half spread); at maker it is about half. The returns are the record of eight weeks in which BTC fell below
  its 200-day average, annualised simply: btc_gated's -17 % over 52 days reads as -121 % a year. They say what the
  costs take, not what a book earns.
- The three small-account books (small50_tsmom1, its weekly twin, small100_breakout_sol3) held nothing in their
  record, so they are not measured.
- Whether the owner's EU account may trade each product: the read-only connector's product data
  (`products_get`, BONK-USDC checked) carries no per-account flag, only `status` online; it stays for the owner to see
  in the app.

<!-- generated below by lab.experiments.cb_small_capital; edit above this line only -->

Generated 2026-12-09T07:06:29+00:00. Coinbase lists 398 coins against USD today (public `GET /products`, online, not disabled, not cancel only). Holdings, turnover, paper costs and equity from every row of each book's `paper/<book>/journal.csv`; a year = the rows after the first x 365 / (rows - 1), a short record, not a forecast. Fees: the account's taker 0.50 % and maker 0.25 %, plus each book's half spread. No trial.

## Verdict per book

| book | rows | rows held | positions (max) | unlisted on Coinbase | need (USD) | small trades at 100 USD | verdict |
|---|---|---|---|---|---|---|---|
| tsmom | 59 | 34 | 20 | 80.9 % | never | 3 % | never: unlisted (TRX) |
| tsmom_regime | 58 | 30 | 19 | 80.9 % | never | 3 % | never: unlisted (TRX) |
| tsmom_top20 | 58 | 30 | 20 | 66.4 % | never | 6 % | never: unlisted (TRX) |
| breakout_top10 | 58 | 17 | 5 | 0.0 % | 47 | 2 % | fits 50 USD |
| tsmom_tranches | 52 | 31 | 21 | 24.0 % | never | 56 % | never: unlisted (TRX) |
| tsmom_tranches_lowmax | 45 | 22 | 4 | 33.3 % | never | 71 % | never: unlisted (TRX) |
| tsmom_tranches_lowkr | 44 | 23 | 9 | 0.0 % | 1,111 | 67 % | needs 1,111 USD |
| memes_rotation | 56 | 24 | 1 | 0.0 % | 3 | 0 % | fits 50 USD |
| memes_tsmom | 56 | 24 | 5 | 0.0 % | 17 | 2 % | fits 50 USD |
| trend4h_pullback | 56 | 28 | 4 | 0.0 % | 58 | 6 % | fits 100 USD |
| btc_gated | 53 | 26 | 1 | 0.0 % | 1 | 0 % | fits 50 USD |
| small50_tsmom1 | 41 | 0 | 0 | n/a | never | n/a | no holdings in the record |
| small50_tsmom1_wk | 36 | 0 | 0 | n/a | never | n/a | no holdings in the record |
| small100_breakout_sol3 | 41 | 0 | 0 | n/a | never | n/a | no holdings in the record |

## Costs and return a year on the paper record

| book | from | to | turnover a year | half spread (bps) | paper cost | Coinbase taker | Coinbase maker | paper return | return at taker | return at maker |
|---|---|---|---|---|---|---|---|---|---|---|
| tsmom | 2026-10-06 | 2026-12-09 | 9.8 | 3.2 | 1.2 % | 5.2 % | 2.7 % | -42.6 % | -46.6 % | -44.1 % |
| tsmom_regime | 2026-10-07 | 2026-12-09 | 8.9 | 3.0 | 1.1 % | 4.7 % | 2.5 % | -31.1 % | -34.8 % | -32.6 % |
| tsmom_top20 | 2026-10-07 | 2026-12-09 | 9.4 | 3.1 | 1.1 % | 5.0 % | 2.6 % | -32.6 % | -36.4 % | -34.1 % |
| breakout_top10 | 2026-10-07 | 2026-12-09 | 3.8 | 1.7 | 0.4 % | 2.0 % | 1.0 % | -11.6 % | -13.1 % | -12.2 % |
| tsmom_tranches | 2026-10-13 | 2026-12-09 | 3.8 | 2.9 | 0.4 % | 2.0 % | 1.1 % | -22.1 % | -23.6 % | -22.7 % |
| tsmom_tranches_lowmax | 2026-10-21 | 2026-12-09 | 0.8 | 8.3 | 0.1 % | 0.4 % | 0.3 % | -7.5 % | -7.9 % | -7.7 % |
| tsmom_tranches_lowkr | 2026-10-21 | 2026-12-09 | 1.1 | 6.3 | 0.2 % | 0.6 % | 0.3 % | -14.0 % | -14.4 % | -14.2 % |
| memes_rotation | 2026-10-15 | 2026-12-09 | 28.5 | 13.6 | 10.4 % | 18.2 % | 11.0 % | -6.6 % | -14.3 % | -7.2 % |
| memes_tsmom | 2026-10-15 | 2026-12-09 | 6.9 | 13.0 | 2.4 % | 4.4 % | 2.6 % | -2.0 % | -3.9 % | -2.2 % |
| trend4h_pullback | 2026-10-15 | 2026-12-09 | 7.9 | 6.0 | 1.4 % | 4.4 % | 2.4 % | -27.0 % | -30.0 % | -28.0 % |
| btc_gated | 2026-10-20 | 2026-12-09 | 7.0 | 0.0 | 1.8 % | 3.5 % | 1.8 % | -120.9 % | -122.6 % | -120.8 % |
| small50_tsmom1 | 2026-10-24 | 2026-12-09 | 0.0 | n/a | 0.0 % | 0.0 % | 0.0 % | 1.9 % | 1.9 % | 1.9 % |
| small50_tsmom1_wk | 2026-10-29 | 2026-12-09 | 0.0 | n/a | 0.0 % | 0.0 % | 0.0 % | 2.1 % | 2.1 % | 2.1 % |
| small100_breakout_sol3 | 2026-10-24 | 2026-12-09 | 0.0 | n/a | 0.0 % | 0.0 % | 0.0 % | 1.8 % | 1.8 % | 1.8 % |

## Per capital

| book | USD | rows with every position | kept share (mean) | kept share (lowest) | trades under the minimum | fits |
|---|---|---|---|---|---|---|
| tsmom | 50 | 0 of 34 | 36 % | 0 % | 28 % | no |
| tsmom | 100 | 32 of 34 | 97 % | 19 % | 3 % | no |
| tsmom | 200 | 32 of 34 | 97 % | 19 % | 3 % | no |
| tsmom_regime | 50 | 0 of 30 | 39 % | 0 % | 27 % | no |
| tsmom_regime | 100 | 29 of 30 | 97 % | 19 % | 3 % | no |
| tsmom_regime | 200 | 29 of 30 | 97 % | 19 % | 3 % | no |
| tsmom_top20 | 50 | 1 of 30 | 41 % | 0 % | 32 % | no |
| tsmom_top20 | 100 | 7 of 30 | 90 % | 23 % | 6 % | no |
| tsmom_top20 | 200 | 29 of 30 | 98 % | 34 % | 4 % | no |
| breakout_top10 | 50 | 17 of 17 | 100 % | 100 % | 2 % | yes |
| breakout_top10 | 100 | 17 of 17 | 100 % | 100 % | 2 % | yes |
| breakout_top10 | 200 | 17 of 17 | 100 % | 100 % | 1 % | yes |
| tsmom_tranches | 50 | 0 of 31 | 30 % | 0 % | 66 % | no |
| tsmom_tranches | 100 | 2 of 31 | 64 % | 0 % | 56 % | no |
| tsmom_tranches | 200 | 7 of 31 | 82 % | 0 % | 40 % | no |
| tsmom_tranches_lowmax | 50 | 0 of 22 | 21 % | 0 % | 83 % | no |
| tsmom_tranches_lowmax | 100 | 3 of 22 | 60 % | 0 % | 71 % | no |
| tsmom_tranches_lowmax | 200 | 4 of 22 | 74 % | 0 % | 67 % | no |
| tsmom_tranches_lowkr | 50 | 0 of 23 | 22 % | 0 % | 91 % | no |
| tsmom_tranches_lowkr | 100 | 2 of 23 | 61 % | 0 % | 67 % | no |
| tsmom_tranches_lowkr | 200 | 7 of 23 | 84 % | 0 % | 62 % | no |
| memes_rotation | 50 | 24 of 24 | 100 % | 100 % | 1 % | yes |
| memes_rotation | 100 | 24 of 24 | 100 % | 100 % | 0 % | yes |
| memes_rotation | 200 | 24 of 24 | 100 % | 100 % | 0 % | yes |
| memes_tsmom | 50 | 24 of 24 | 100 % | 100 % | 3 % | yes |
| memes_tsmom | 100 | 24 of 24 | 100 % | 100 % | 2 % | yes |
| memes_tsmom | 200 | 24 of 24 | 100 % | 100 % | 1 % | yes |
| trend4h_pullback | 50 | 23 of 28 | 93 % | 0 % | 8 % | no |
| trend4h_pullback | 100 | 28 of 28 | 100 % | 100 % | 6 % | yes |
| trend4h_pullback | 200 | 28 of 28 | 100 % | 100 % | 6 % | yes |
| btc_gated | 50 | 26 of 26 | 100 % | 100 % | 0 % | yes |
| btc_gated | 100 | 26 of 26 | 100 % | 100 % | 0 % | yes |
| btc_gated | 200 | 26 of 26 | 100 % | 100 % | 0 % | yes |
| small50_tsmom1 | 50 | 0 of 0 | n/a | n/a | n/a | no |
| small50_tsmom1 | 100 | 0 of 0 | n/a | n/a | n/a | no |
| small50_tsmom1 | 200 | 0 of 0 | n/a | n/a | n/a | no |
| small50_tsmom1_wk | 50 | 0 of 0 | n/a | n/a | n/a | no |
| small50_tsmom1_wk | 100 | 0 of 0 | n/a | n/a | n/a | no |
| small50_tsmom1_wk | 200 | 0 of 0 | n/a | n/a | n/a | no |
| small100_breakout_sol3 | 50 | 0 of 0 | n/a | n/a | n/a | no |
| small100_breakout_sol3 | 100 | 0 of 0 | n/a | n/a | n/a | no |
| small100_breakout_sol3 | 200 | 0 of 0 | n/a | n/a | n/a | no |

## The coins the books held

| coin | listed | minimum (USD) | half spread (bps) |
|---|---|---|---|
| AAVE | yes | 1 | 2.3 |
| ADA | yes | 1 | 1.2 |
| ARB | yes | 1 | 6.9 |
| ATOM | yes | 1 | 7.5 |
| AVAX | yes | 1 | 1.8 |
| BAT | yes | 1 | 13.0 |
| BCH | yes | 1 | 2.2 |
| BNB | yes | 1 | 2.1 |
| BONK | yes | 1 | 26.5 |
| BTC | yes | 1 | 0.0 |
| CRV | yes | 1 | 7.8 |
| DOGE | yes | 1 | 2.1 |
| DOT | yes | 1 | 4.9 |
| ENA | yes | 1 | 2.9 |
| ETH | yes | 1 | 0.6 |
| FIL | yes | 1 | 3.9 |
| LINK | yes | 1 | 1.4 |
| LTC | yes | 1 | 1.4 |
| NEAR | yes | 1 | 3.2 |
| ONDO | yes | 1 | 1.8 |
| PAXG | yes | 1 | 2.5 |
| PEPE | yes | 1 | 13.6 |
| POL | yes | 1 | 4.1 |
| PUMP | yes | 1 | 8.5 |
| QNT | yes | 1 | 4.7 |
| RENDER | yes | 1 | 4.2 |
| SHIB | yes | 1 | 15.2 |
| SOL | yes | 1 | 0.8 |
| STRK | yes | 1 | 4.5 |
| SUI | yes | 1 | 1.7 |
| TAO | yes | 1 | 1.4 |
| TRX | no |  | n/a |
| UNI | yes | 1 | 2.2 |
| WIF | yes | 1 | 5.1 |
| WLD | yes | 1 | 7.5 |
| XLM | yes | 1 | 4.2 |
| XRP | yes | 1 | 0.6 |
| XTZ | yes | 1 | 12.9 |
| ZEC | yes | 1 | 0.9 |

Trades under the minimum are approximated from the change of the end of day weights (rule 5); they could not be placed, so a real account drifts from the paper there. Whether the owner's EU account may trade each product is not in the public list. Nothing is decided here; the owner decides.
