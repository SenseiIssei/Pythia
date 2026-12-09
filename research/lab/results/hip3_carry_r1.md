# R1: HIP-3 carry with real stocks, short xyz's stock perp and long the stock

Pre-registered in `results/hip3_carry_r1_prereg.md` (committed first). Code: `lab.experiments.hip3_carry_r1`, data
`lab.collect.hip3_1d` (xyz) and `lab.collect.stocks_1d` (Yahoo), tests `tests/test_hip3_carry_r1.py`. The tables below
the marker are generated.

Run 2026-12-09 on the server in a scratch folder (`/root/r1-run`, mounted as `/free`): `lab.collect.stocks_1d` (88
symbols, 28,160 daily closes, 9 split events, no error, 57 s) and `lab.collect.hip3_1d --until 2026-07-01 --coins <the
88> --hourly-from 2026-05-15` (17,027 daily candles, 150,799 funding settlements, 52,580 hourly closes, 551 s). Public
endpoints only, no key, no account, nothing ordered. Nothing was written to the lab's lake. The trial went into the
run's copy of R5's registry (5,500 lines before, 5,501 after); the server's registry gets it from
`lab.ops.trial_audit --register`. The study ran in 174 MB and 2 s. One round trip checked by hand against the stored
data (GOOGL 2025-11-26 to 12-15: funding +4.8 bps and price +4.9 bps on C, as in the table). The 33 markets left out
had their first xyz candle after the cut; the splits Yahoo reports (NFLX, NOW, XLE, TQQQ and others) fall before the
first perp candle of their market or after 2026-06-30, so none was left out for a split, and no market day shows the
perp and the stock more than 25 % apart.

## Reading

**Not worth it. The carry is real but small for the capital it binds: +5.4 % a year on C against HLP's +12.0 % over
the same days. Nothing is proposed.**

- 38 round trips, 867 pair-days, the 5 slots filled 78 % of the days. Over the 7 months the funding paid +4.53 % of
  C, the price part +0.17 %, the costs -1.06 %; 63 % of the trips won.
- The pair does hedge: the price part is near zero (+0.17 %), and the perp's move between the US close and 00:00 UTC
  averaged -2.0 bps (sd 153, from 2026-05-15 only). The weakness is the level, not the risk: a slot binds two legs
  of C / 10 and only the perp leg earns funding, so 40 % a year on the perp leg is 4 % a year on C for a full slot;
  with all 5 slots full, 8 % a year on C needs a mean funding of 16 % a year on every held perp, after the turns.
- It fails "above 8 % and above HLP" and the bootstrap (5th percentile -1.4 bps a day); both halves are positive
  (+1.7 % and +1.5 %), the largest drawdown -3.3 %. Beside, not judged: in at 10 % +6.8 %, in at 30 % +5.0 %, growth
  mode +6.5 %; none reaches 8 % or HLP.
- Losers came from funding that turned: RIVN, USAR and CRWV entered at 23 to 59 % and left at -4 to -50 % within days.
- The 150 USD account (100 USD in the book at legs of 10 USD) would have ended at 153.28 USD.

## Limits

- Seven months (2025-11-20 to 2026-06-30), and the universe grew over them: most xyz stock perps started in 2026.
- The stock leg is valued on Yahoo's adjusted closes (dividends in); Alpaca's actual fills, fractional-share limits
  and borrow are not modelled. The perp's margin is counted at 1x; a lower margin would raise the return on C but adds
  the liquidation risk on the short leg, a new rule.
- The legs are filled 3 to 4 hours apart; the hourly check covers only the 6 weeks from 2026-05-15.

<!-- generated below by lab.experiments.hip3_carry_r1; edit above this line only -->

Generated 2026-12-09T11:25:56+00:00. Lake `/free`; nothing after 2026-07-01 00:00 UTC read. 55 markets used, 151 signal days. Costs a fill: perp 9 + 3 bps, stock 0 + 2 bps (28 bps of a leg a round trip). Returns on C (5 slots, legs of C / 10). Trials: hand:hip3_carry_r1:carry (counted); pool 7,753.

Left out: GEV (no perp candles before the cut); IREN (no perp candles before the cut); NET (no perp candles before the cut); CRWD (no perp candles before the cut); RDDT (no perp candles before the cut); AAOI (no perp candles before the cut); MRNA (no perp candles before the cut); BMNR (no perp candles before the cut); CVX (no perp candles before the cut); LRCX (no perp candles before the cut); UMC (no perp candles before the cut); TWST (no perp candles before the cut); GLW (no perp candles before the cut); ACN (no perp candles before the cut); TTWO (no perp candles before the cut); ICE (no perp candles before the cut); MELI (no perp candles before the cut); STX (no perp candles before the cut); PANW (no perp candles before the cut); SNAP (no perp candles before the cut); SNOW (no perp candles before the cut); SMCI (no perp candles before the cut); RBLX (no perp candles before the cut); WULF (no perp candles before the cut); COHR (no perp candles before the cut); APP (no perp candles before the cut); NU (no perp candles before the cut); XBI (no perp candles before the cut); KORU (no perp candles before the cut); MAGS (no perp candles before the cut); SOXL (no perp candles before the cut); SOXS (no perp candles before the cut); TQQQ (no perp candles before the cut).

## The rule

| days | round trips | pair-days | slots filled | a year | HLP | boot 5 % (bps a day) | halves | max DD | verdict |
|---|---|---|---|---|---|---|---|---|---|
| 2025-11-20 to 2026-06-30 | 38 | 867 | 78 % | +5.4 % | +12.0 % | -1.4 | +1.7 % / +1.5 % | -3.3 % | not worth it |

The sums over round trips on C, the trips won, the views beside (a year / round trips) and the DSR:

| funding | price | costs | won | in at 10% | in at 30% | perp growth mode | spreads doubled | DSR all / hand |
|---|---|---|---|---|---|---|---|---|
| +4.53 % | +0.17 % | -1.06 % | 63 % | +6.8 % / 43 | +5.0 % / 32 | +6.5 % / 38 | +4.8 % / 38 | 0.013 / 0.002 |

The short perp's move from the US close to 00:00 UTC (hourly closes, from 2026-05-15 only), in bps of the leg: all -2.0 (sd +153.4, n 1463); entry +13.7 (sd +40.7, n 6); exit +2.9 (sd +68.4, n 11). Market days with the perp's and the stock's returns more than 25 % apart: 0.

A 150 USD account with 100 USD in the book (legs of 10 USD): 153.28 USD at the end.

The round trips (on C, bps):

| market | entry | exit | days | g in | g out | why | funding | price | costs | net |
|---|---|---|---|---|---|---|---|---|---|---|
| GOOGL | 2025-11-26 | 2025-12-15 | 19 | 57 % | 2 % | signal | +4.8 | +4.9 | -2.8 | +6.9 |
| HOOD | 2025-12-04 | 2025-12-15 | 11 | 24 % | 0 % | signal | +0.3 | +2.7 | -2.8 | +0.3 |
| NVDA | 2025-11-20 | 2025-12-16 | 26 | 69 % | 4 % | signal | +9.1 | +3.8 | -2.8 | +10.0 |
| MSFT | 2025-12-01 | 2025-12-16 | 15 | 20 % | 5 % | signal | +2.4 | +2.6 | -2.8 | +2.2 |
| TSLA | 2025-11-21 | 2026-01-20 | 60 | 22 % | 4 % | signal | +26.7 | +7.9 | -2.8 | +31.8 |
| INTC | 2025-12-15 | 2026-01-20 | 36 | 31 % | 5 % | signal | +40.7 | -5.8 | -2.8 | +32.2 |
| MSTR | 2025-12-29 | 2026-01-20 | 22 | 22 % | 2 % | signal | +18.2 | +11.5 | -2.8 | +26.9 |
| AMZN | 2025-12-30 | 2026-01-20 | 21 | 25 % | 4 % | signal | +7.0 | -0.6 | -2.8 | +3.6 |
| ORCL | 2025-12-24 | 2026-01-21 | 28 | 21 % | 1 % | signal | +7.4 | -9.0 | -2.8 | -4.4 |
| INTC | 2026-01-29 | 2026-02-17 | 19 | 26 % | 5 % | signal | +4.8 | -3.4 | -2.8 | -1.5 |
| RIVN | 2026-02-06 | 2026-02-18 | 12 | 33 % | -15 % | signal | -1.7 | +3.8 | -2.8 | -0.6 |
| USAR | 2026-02-17 | 2026-02-23 | 6 | 41 % | -50 % | signal | -11.8 | -0.3 | -2.8 | -14.9 |
| SNDK | 2026-01-26 | 2026-03-09 | 42 | 28 % | 2 % | signal | +34.8 | -1.4 | -2.8 | +30.6 |
| GOOGL | 2026-02-04 | 2026-03-09 | 33 | 20 % | 4 % | signal | +9.1 | -7.1 | -2.8 | -0.8 |
| MU | 2026-01-29 | 2026-03-10 | 40 | 21 % | 2 % | signal | +15.9 | +20.5 | -2.8 | +33.6 |
| BABA | 2026-02-18 | 2026-03-12 | 22 | 22 % | 4 % | signal | +7.7 | +2.5 | -2.8 | +7.4 |
| RIVN | 2026-03-13 | 2026-03-16 | 3 | 23 % | -7 % | signal | -7.4 | +6.6 | -2.8 | -3.6 |
| URNM | 2026-02-24 | 2026-03-19 | 23 | 132 % | 3 % | signal | +18.3 | +2.0 | -2.8 | +17.5 |
| USAR | 2026-03-09 | 2026-03-23 | 14 | 59 % | -15 % | signal | +0.7 | -7.1 | -2.8 | -9.2 |
| CRWV | 2026-03-16 | 2026-03-23 | 7 | 24 % | -34 % | signal | -7.3 | -1.8 | -2.8 | -12.0 |
| EWY | 2026-03-10 | 2026-03-24 | 14 | 46 % | -2 % | signal | +3.5 | -3.5 | -2.8 | -2.8 |
| SNDK | 2026-03-19 | 2026-04-02 | 14 | 23 % | 3 % | signal | +1.5 | +10.8 | -2.8 | +9.5 |
| RIVN | 2026-03-30 | 2026-04-06 | 7 | 29 % | -4 % | signal | -0.6 | -3.0 | -2.8 | -6.4 |
| CRCL | 2026-03-16 | 2026-04-13 | 28 | 27 % | 5 % | signal | +5.2 | +3.8 | -2.8 | +6.3 |
| MU | 2026-03-30 | 2026-04-13 | 14 | 23 % | 4 % | signal | +4.9 | -42.8 | -2.8 | -40.6 |
| USAR | 2026-04-27 | 2026-05-04 | 7 | 55 % | -11 % | signal | -5.5 | +2.5 | -2.8 | -5.8 |
| COST | 2026-04-27 | 2026-05-11 | 14 | 46 % | 4 % | signal | +11.6 | +4.4 | -2.8 | +13.2 |
| CRWV | 2026-04-27 | 2026-05-18 | 21 | 58 % | 2 % | signal | +18.2 | -7.8 | -2.8 | +7.6 |
| RIVN | 2026-05-04 | 2026-05-18 | 14 | 49 % | 3 % | signal | +5.0 | -1.0 | -2.8 | +1.2 |
| LLY | 2026-04-27 | 2026-05-29 | 32 | 53 % | 4 % | signal | +28.7 | +12.8 | -2.8 | +38.7 |
| HIMS | 2026-04-16 | 2026-06-02 | 47 | 62 % | 4 % | signal | +51.6 | +2.9 | -2.8 | +51.6 |
| USAR | 2026-05-11 | 2026-06-22 | 42 | 36 % | -1 % | signal | +17.0 | +9.1 | -2.8 | +23.2 |
| LITE | 2026-05-29 | 2026-06-26 | 28 | 38 % | 3 % | signal | +14.7 | +0.5 | -2.8 | +12.4 |
| GME | 2026-05-18 | 2026-06-30 | 43 | 66 % | 28 % | end | +74.6 | -0.5 | -2.8 | +71.4 |
| RKLB | 2026-05-18 | 2026-06-30 | 43 | 62 % | 17 % | end | +19.9 | +1.0 | -2.8 | +18.1 |
| CRWV | 2026-06-02 | 2026-06-30 | 28 | 42 % | 15 % | end | +10.7 | -13.8 | -2.8 | -5.9 |
| BB | 2026-06-22 | 2026-06-30 | 8 | 39 % | 43 % | end | +9.7 | +15.2 | -2.8 | +22.1 |
| NOK | 2026-06-26 | 2026-06-30 | 4 | 45 % | 24 % | end | +2.2 | -6.4 | -2.8 | -7.1 |

## Reading

- **carry: not worth it**: fails above 8 % a year and above HLP over the same days; 7-day block bootstrap 5th percentile above 0.
