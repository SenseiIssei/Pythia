# Gate 7 gap of m4_hl_small

Pre-registered in `results/gate7_gap_hl_prereg.md` (498839fd, committed first). Code: `lab.paper.gate7_gap --hl` on
`lab.paper.review_perps`' replay; tests `tests/test_gate7_gap.py`. Run once, 2026-12-25, on the journals through 12-25
and the xs_daily panel of 06:15 UTC, with a scratch reports folder: 52 rows, to 2026-12-24. The tables below the marker
are generated. **0 trials.** Gate 7's rule and limits, the book, every cost model and live program are unchanged.

## Reading

**Part of the gap was a hole in the panel, and it has been filled since.** `results/gate7_replay_fix.md` ran on the
panel of 2026-12-23 06:16 UTC, in which the decision day 11-30 had no perp rows. The archive's November files were
written again the same day at 13:08, with that day in them. On today's panel the same 50 rows correlate at **0.721**, not 0.671, and all 52 at **0.729**: with
the booked costs at 1.35x the model, gate 7 would read pass again. Nothing about the book changed in between.

To test this, the replay was run again with the perp volumes of 11-30 blanked. This check was added after the numbers
were seen; it is not registered and not a part of the sum:

| m4_hl_small's replay | corr., 34 old rows | the 16 rows after | all 50 | return, 50 rows | 12-07 | 12-18 | 12-21 |
|---|---|---|---|---|---|---|---|
| `gate7_replay_fix.md`, panel of 12-23 | 0.757 | | 0.671 | +2.8 % | +5.5 % | -2.8 % | -3.2 % |
| today's panel, the hole put back | 0.756 | 0.586 | 0.698 | +2.8 % | +4.5 % | -3.1 % | -3.4 % |
| today's panel | 0.756 | 0.642 | **0.721** | +8.4 % | +2.4 % | -1.1 % | -1.9 % |

On a day without perp rows the replay sells everything and buys a new book the day after; the rank buffer then keeps
that new book for weeks. So a hole on 11-30 shows up in rows from 12-07 on. The rest of the way from 0.698 to 0.671 was
not traced (the filled file also changes the features built on it).

**The 16 rows are still the weaker ones (0.642), and that has these causes**, in the registered order. "Since" is the
18 rows from 2026-12-06, "all" the 52 rows; points of equity, paper minus replay:

| part | since | all | in one sentence |
|---|---|---|---|
| (a) fill time | -1.7 | +1.4 | The replay fills at 01:00, the book at 06:00: one of the two large causes of moving apart (0.42 of the tracking variance in both). With 06:00 fills the correlation is **0.87** since and **0.83** over all rows. |
| (b1) panel hole | 0.0 | +1.7 | One row, 11-02: the replay held nothing after the hole of 10-31. |
| (b2h) after a hole | -1.0 | -2.3 | The new book the replay bought after 10-31 still differs in December. |
| (b2a) signal age | -1.8 | -2.0 | The book decides on bars two days old (48 of 52 runs); that cost it return, but it does not explain the daily wobble (0.86 to 0.84). |
| (b2m) model | 0.0 | 0.0 | Measurable on five rows only, 12-20 to 12-24; there it is at most 0.35 points a row. |
| (b2r) rest of the targets | +7.2 | +3.7 | The book holds other coins than the replay does even on the same signal day; the second large cause (0.43 of the tracking variance since, 0.35 over all). |
| (s) orders not sent | -0.1 | -0.3 | Practically nothing, see below. |
| (c) marks | +1.2 | +0.8 | Almost all INIT, see below. |
| (d) funding | +0.9 | +0.1 | Mostly the last two rows, after INIT broke away. |
| (e) costs | -0.2 | -0.3 | The booked slippage is a little above the replay's model. |
| (u) unexplained | -0.0 | -0.0 | The journal's own rounding. |
| **sum** | **+4.5** | **+2.8** | equal to paper minus replay on every row (largest error 5e-18) |

By the registered rule, since 2026-12-06 only the **fill time** explains (0.68 to 0.87). It explains the wobble, not the
lead: its points have the other sign. The +7.2 points of the rest are 1.6 times the difference, more than the rule
takes (0.5 to 1.5), so by the rule 6.2 points of the lead stay unexplained. Over all rows the fill time (0.73 to 0.83),
the panel hole and the rest of the targets explain.

- **Orders not sent.** From 12-09 the journal shows 12 to 19 skipped orders on 12 of the measured runs. They are trims
  of 0.27 USD on average (0.53 at most): above 250 USD the account is sized on 250, so every position is a touch too large
  and every trim too small to send. All of them together: -0.09 points. The -0.36 of 11-20 and +0.16 of 11-17 are two
  single ZEC orders of 8.79 and 9.41 USD.
- **Marks.** On 12-22 at 06:00 Hyperliquid's INIT perp stood 49 % under Binance's spot price (12-21: 2 %, 12-23:
  37 %, 12-24: 26 %; from the recorded order books). The book was short INIT and earned that; the spot bars and the
  replay do not see it. That is the +2.43 of 12-22 and the -0.40 and -0.61 after it. Before 12-22 the marks since
  12-06 are -0.3 points.
- **What the rest is.** From the paper's own holdings, with the stored fit on today's panel, the rule gives the paper's
  targets exactly (20 of 20 names on all 5 runs with one). There the rest is the book's own past: the buffer keeps
  coins it bought earlier. With rebuilt fits it is 18.5 of 20 on average, and 12 to 14 on four days with 8 to 15 orders
  (11-16, 11-19, 12-09, 12-16); whether the lost fit or the panel of that day did it cannot be told any more.

## The model: what is not stored

Only the fit of 2026-12-18 exists (runs from 12-19; archiving began on 12-24, the file in `lab-cache` is the same fit).
**For the runs from 2026-10-30 to 2026-12-18 no stored model exists**, which includes the rows 12-07 and 12-18. Built
again on today's panel, beside the sum, the seven missing fits make the model part +0.9 points since 12-06 and -3.4
over all rows, taken from the rest; the correlation does not rise (0.84 and 0.81). The rebuilt fit of 12-18 ranks
almost like the stored one (0.986, 91 % of the names at both ends), so this is a fair hint, not a measurement.

## The three named days

- **2026-12-07** (+0.76 % against +2.40 %, once +5.5 %): **fill time**, -1.53 of -1.65 points. About two
  thirds of the way from the replay's +5.5 % down to +2.4 % was the hole of 11-30.
- **2026-12-18** (+0.58 % against -1.13 %, once -2.8 %): **other coins**, +2.64 points against a
  difference of +1.71. The replay was short
  INIT and lost 1.40 points on it; the book did not hold it that day.
- **2026-12-21** (+0.13 % against -1.85 %, once -3.2 %): **several**. Fill time +1.29, the rest +0.78 (ONDO short and
  BLUR long, which only the book held), the hole of 10-31 +0.77, the signal's age -0.71.

They are no longer the widest three since 12-06: today those are 12-09 (+2.51, other coins), 12-21 (+1.99) and 12-22
(+1.79, INIT's marks).

## Checks

- The other three books: the code before and after this change on the same panel and journals gives the same results to
  the digit (every field but the two time stamps).
- The units summed from the orders files equal `state.json`, the number of coins equals the journal on all 54 rows.
- The exposure's largest difference (0.064) is the run of 12-25, whose hour had no bar yet; no row uses it. Among the
  runs used it is 0.024, INIT short on 12-22.
- The stored replay differs by up to 4.9 points a day: `gate7_perps.json` in the repository is still that of 12-07.

## Proposal (not applied)

**Change the replay, not the book and not the limit of 0.70.** For a new registration, before it is computed as a gate:

1. The replay fills m4_hl_small at the hour the book really runs (06:00 UTC), not at 01:00. The gate asks whether the
   book does what the backtest does; five hours of price movement are neither the book's mistake nor its merit.
2. On a decision day without perp rows the replay keeps its book, as the paper book does, instead of selling all.
3. The signal's age stays in the comparison: it is a real weakness of the book, and leaving it out would hide it.

Since this makes the gate easier to pass (about 0.83 instead of 0.73 on the rows known today), it should count only for
rows after its registration, with today's reading shown beside it. Until then a verdict within a few hundredths of 0.70
should not be acted on in either direction: one late archive file moved it from fail to pass.

<!-- generated below by lab.paper.gate7_gap; edit above this line only -->

Generated 2026-12-25T06:31:21+00:00. Replay generated 2026-12-25T06:30:43+00:00, panel's last day 2026-12-24, decision days without perp rows: 2026-10-28, 2026-10-31.

## Checks

| check | result |
|---|---|
| frozen panel, largest difference | 0.0 over 910 days |
| kept weights, largest difference | 0.0e+00 |
| parts against paper minus replay, largest difference of a row | 4.8e-18 |
| units summed from the orders equal state.json's | yes |
| rows whose number of coins is not the journal's | none |
| long and short exposure against the journal's, largest difference | 0.0639 |
| stored replay, largest daily difference | 4.9e-02 over 37 days |

## The book's fits

| fit of | runs | stored | training rows (the stored fit's) | rank correlation, rebuilt against stored | shared names of both ends |
|---|---|---|---|---|---|
| 2026-10-29 | 7 | no | 555,914 |  |  |
| 2026-11-06 | 5 | no | 557,719 |  |  |
| 2026-11-13 | 7 | no | 559,195 |  |  |
| 2026-11-20 | 7 | no | 560,508 |  |  |
| 2026-11-27 | 7 | no | 561,695 |  |  |
| 2026-12-04 | 7 | no | 562,823 |  |  |
| 2026-12-11 | 7 | no | 563,994 |  |  |
| 2026-12-18 | 7 | yes | 565,196 (565,196) | 0.986 | 0.91 |

Runs without a stored fit: 2026-10-30, 2026-10-31, 2026-11-01, 2026-11-02, 2026-11-03, 2026-11-04, 2026-11-05, 2026-11-07, 2026-11-10, 2026-11-11, 2026-11-12, 2026-11-13, 2026-11-14, 2026-11-15, 2026-11-16, 2026-11-17, 2026-11-18, 2026-11-19, 2026-11-20, 2026-11-21, 2026-11-22, 2026-11-23, 2026-11-24, 2026-11-25, 2026-11-26, 2026-11-27, 2026-11-28, 2026-11-29, 2026-11-30, 2026-12-01, 2026-12-02, 2026-12-03, 2026-12-04, 2026-12-05, 2026-12-06, 2026-12-07, 2026-12-08, 2026-12-09, 2026-12-10, 2026-12-11, 2026-12-12, 2026-12-13, 2026-12-14, 2026-12-15, 2026-12-16, 2026-12-17, 2026-12-18.

## All rows

**m4_hl_small**: paper +8.3 % against the replay's +5.5 % over 52 rows (2026-10-31 to 2026-12-24), +2.8 points summed row by row. Its lead is timing (fill time, +0.49 of the difference, correlation +0.73 to +0.83) and a data hole (panel hole, +0.59 of the difference, correlation +0.83 to +0.84) and targets (rest of the targets, +1.30 of the difference, correlation +0.84 to +0.95); the rest, -3.9 points (-1.38), no part explains: unexplained (its largest part after a hole, -2.3 points). With the fill time aligned the replay makes +7.0 %: the paper's lead survives (a).

| part | points | share of the difference | share of the tracking variance | correlation after |
|---|---|---|---|---|
| replay | +5.48 % compounded | | | +0.73 |
| (a) fill time | +1.395 | +0.49 | +0.42 | +0.83 |
| (b1) panel hole | +1.681 | +0.59 | +0.04 | +0.84 |
| (b2h) after a hole | -2.256 | -0.79 | +0.04 | +0.82 |
| (b2a) signal age | -2.035 | -0.71 | +0.03 | +0.84 |
| (b2m) model | +0.022 | +0.01 | +0.00 | +0.84 |
| (b2r) rest of the targets | +3.713 | +1.30 | +0.35 | +0.95 |
| (s) orders not sent | -0.283 | -0.10 | -0.00 | +0.95 |
| (c) marks | +0.780 | +0.27 | +0.11 | +1.00 |
| (d) funding | +0.124 | +0.04 | +0.01 | +1.00 |
| (e) costs | -0.294 | -0.10 | -0.00 | +1.00 |
| (u) unexplained | -0.000 | -0.00 | +0.00 | 1.00 (paper) |
| paper minus replay | +2.847 | 1.00 | 1.00 | |

Beside the sum, with the missing fits rebuilt: (b2m) -3.375 points (-0.00 of the tracking variance, correlation +0.81 after it), (b2r) +7.110 (+0.36). Coins on the same side as the paper's, mean of the rows: replay 13.2, after (b2h) 13.4, (b2a) 13.8, (b2m) 13.8, with rebuilt fits 14.0, of 20.0.

Costs at C2's recorded books instead of booked: (e) +0.218 points against -0.294 booked. Weight priced on the panel for want of a bar: replay 0.0 %, paper 0.0 %. Run times: 52 from the run log. Rows touching a panel hole: 2026-11-02.

The ten largest rows:

| row | days | paper | replay | difference | (a) | (b1) | (b2h) | (b2a) | (b2m) | (b2r) | (s) | (c) | (d) | (e) | (u) | reason | skipped | same side as the replay |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-10-31 | 2026-10-30 to 2026-10-30 | +0.23 | -3.53 | +3.77 | +3.96 | +0.00 | +0.00 | -0.25 | +0.00 | +0.06 | +0.00 | +0.01 | -0.04 | +0.03 | +0.00 | fill time | 0 | 14 of 20 |
| 2026-12-09 | 2026-12-08 to 2026-12-08 | +3.41 | +0.89 | +2.51 | +0.90 | +0.00 | +0.06 | -0.46 | +0.00 | +2.02 | +0.00 | +0.02 | +0.04 | -0.06 | -0.00 | rest of the targets | 0 | 14 of 20 |
| 2026-11-10 | 2026-11-07 to 2026-11-09 | -3.49 | -1.16 | -2.33 | -0.66 | +0.00 | -0.10 | -0.50 | +0.00 | -1.32 | +0.00 | +0.37 | -0.12 | -0.00 | -0.00 | rest of the targets | 0 | 15 of 20 |
| 2026-11-28 | 2026-11-27 to 2026-11-27 | +4.50 | +2.47 | +2.03 | -0.06 | +0.00 | -0.17 | +2.13 | +0.00 | +0.18 | +0.00 | +0.07 | -0.11 | -0.02 | +0.00 | signal age | 0 | 15 of 20 |
| 2026-11-26 | 2026-11-25 to 2026-11-25 | -1.80 | +0.20 | -2.00 | +0.57 | +0.00 | -1.17 | +1.10 | +0.00 | -1.59 | +0.00 | -0.85 | -0.05 | -0.02 | +0.00 | rest of the targets | 0 | 12 of 20 |
| 2026-12-21 | 2026-12-20 to 2026-12-20 | +0.13 | -1.85 | +1.99 | +1.29 | +0.00 | +0.77 | -0.71 | +0.00 | +0.78 | +0.00 | -0.18 | +0.04 | +0.01 | -0.00 | fill time | 0 | 13 of 20 |
| 2026-12-22 | 2026-12-21 to 2026-12-21 | +3.94 | +2.14 | +1.79 | -0.96 | +0.00 | -0.02 | +0.58 | -0.01 | -0.14 | +0.00 | +2.43 | -0.07 | -0.01 | -0.00 | marks | 0 | 12 of 20 |
| 2026-11-02 | 2026-11-01 to 2026-11-01 | +1.70 | -0.07 | +1.77 | +0.00 | +1.68 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.02 | +0.00 | +0.07 | +0.00 | panel hole | 0 | 0 of 20 |
| 2026-12-18 | 2026-12-17 to 2026-12-17 | +0.58 | -1.13 | +1.71 | +0.03 | +0.00 | -0.21 | -0.76 | +0.00 | +2.64 | +0.00 | +0.03 | +0.00 | -0.03 | -0.00 | rest of the targets | 17 | 12 of 20 |
| 2026-12-07 | 2026-12-06 to 2026-12-06 | +0.76 | +2.40 | -1.65 | -1.53 | +0.00 | +0.08 | -0.36 | +0.00 | +0.27 | +0.00 | -0.17 | +0.08 | -0.01 | +0.00 | fill time | 0 | 14 of 20 |

## The rows from 2026-12-06

**m4_hl_small**: paper +2.9 % against the replay's -1.5 % over 18 rows (2026-12-07 to 2026-12-24), +4.5 points summed row by row. Its lead is timing (fill time, -0.39 of the difference, correlation +0.68 to +0.87); the rest, +6.2 points (1.39), no part explains: unexplained (its largest part rest of the targets, +7.2 points). With the fill time aligned the replay makes -3.2 %: the paper's lead survives (a).

| part | points | share of the difference | share of the tracking variance | correlation after |
|---|---|---|---|---|
| replay | -1.48 % compounded | | | +0.68 |
| (a) fill time | -1.735 | -0.39 | +0.42 | +0.87 |
| (b1) panel hole | +0.000 | +0.00 | +0.00 | +0.87 |
| (b2h) after a hole | -1.028 | -0.23 | +0.07 | +0.86 |
| (b2a) signal age | -1.751 | -0.39 | -0.08 | +0.84 |
| (b2m) model | +0.022 | +0.00 | +0.01 | +0.85 |
| (b2r) rest of the targets | +7.210 | +1.60 | +0.43 | +0.95 |
| (s) orders not sent | -0.088 | -0.02 | +0.01 | +0.95 |
| (c) marks | +1.169 | +0.26 | +0.16 | +1.00 |
| (d) funding | +0.862 | +0.19 | -0.02 | +1.00 |
| (e) costs | -0.157 | -0.03 | -0.01 | +1.00 |
| (u) unexplained | -0.000 | -0.00 | -0.00 | 1.00 (paper) |
| paper minus replay | +4.503 | 1.00 | 1.00 | |

Beside the sum, with the missing fits rebuilt: (b2m) +0.906 points (+0.11 of the tracking variance, correlation +0.84 after it), (b2r) +6.325 (+0.33). Coins on the same side as the paper's, mean of the rows: replay 13.0, after (b2h) 12.2, (b2a) 12.8, (b2m) 12.9, with rebuilt fits 14.6, of 20.0.

Costs at C2's recorded books instead of booked: (e) +0.011 points against -0.157 booked. Weight priced on the panel for want of a bar: replay 0.0 %, paper 0.0 %. Run times: 18 from the run log. Rows touching a panel hole: none.

The ten largest rows:

| row | days | paper | replay | difference | (a) | (b1) | (b2h) | (b2a) | (b2m) | (b2r) | (s) | (c) | (d) | (e) | (u) | reason | skipped | same side as the replay |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-09 | 2026-12-08 to 2026-12-08 | +3.41 | +0.89 | +2.51 | +0.90 | +0.00 | +0.06 | -0.46 | +0.00 | +2.02 | +0.00 | +0.02 | +0.04 | -0.06 | -0.00 | rest of the targets | 0 | 14 of 20 |
| 2026-12-21 | 2026-12-20 to 2026-12-20 | +0.13 | -1.85 | +1.99 | +1.29 | +0.00 | +0.77 | -0.71 | +0.00 | +0.78 | +0.00 | -0.18 | +0.04 | +0.01 | -0.00 | fill time | 0 | 13 of 20 |
| 2026-12-22 | 2026-12-21 to 2026-12-21 | +3.94 | +2.14 | +1.79 | -0.96 | +0.00 | -0.02 | +0.58 | -0.01 | -0.14 | +0.00 | +2.43 | -0.07 | -0.01 | -0.00 | marks | 0 | 12 of 20 |
| 2026-12-18 | 2026-12-17 to 2026-12-17 | +0.58 | -1.13 | +1.71 | +0.03 | +0.00 | -0.21 | -0.76 | +0.00 | +2.64 | +0.00 | +0.03 | +0.00 | -0.03 | -0.00 | rest of the targets | 17 | 12 of 20 |
| 2026-12-07 | 2026-12-06 to 2026-12-06 | +0.76 | +2.40 | -1.65 | -1.53 | +0.00 | +0.08 | -0.36 | +0.00 | +0.27 | +0.00 | -0.17 | +0.08 | -0.01 | +0.00 | fill time | 0 | 14 of 20 |
| 2026-12-19 | 2026-12-18 to 2026-12-18 | -3.08 | -1.50 | -1.58 | -0.28 | +0.00 | -0.31 | +0.21 | +0.00 | -1.21 | -0.03 | +0.01 | +0.03 | -0.00 | -0.00 | rest of the targets | 16 | 13 of 20 |
| 2026-12-15 | 2026-12-14 to 2026-12-14 | -1.86 | -0.68 | -1.17 | -1.58 | +0.00 | -0.04 | +0.29 | +0.00 | +0.26 | -0.09 | -0.01 | -0.00 | +0.00 | +0.00 | fill time | 19 | 14 of 20 |
| 2026-12-14 | 2026-12-13 to 2026-12-13 | +1.01 | -0.13 | +1.14 | +0.98 | +0.00 | +0.11 | -0.35 | +0.00 | +0.41 | +0.02 | -0.04 | -0.01 | +0.03 | +0.00 | fill time | 14 | 14 of 20 |
| 2026-12-10 | 2026-12-09 to 2026-12-09 | +1.26 | +0.22 | +1.04 | +0.21 | +0.00 | +0.19 | -0.18 | +0.00 | +0.88 | +0.01 | -0.04 | -0.00 | -0.03 | +0.00 | rest of the targets | 12 | 12 of 20 |
| 2026-12-12 | 2026-12-11 to 2026-12-11 | -0.58 | +0.29 | -0.87 | -0.84 | +0.00 | +0.27 | -0.58 | +0.00 | +0.16 | +0.00 | +0.06 | +0.02 | +0.03 | +0.00 | fill time | 15 | 15 of 20 |

## Every row from 2026-12-06

| row | days | paper | replay | difference | (a) | (b1) | (b2h) | (b2a) | (b2m) | (b2r) | (s) | (c) | (d) | (e) | (u) | reason | skipped | same side as the replay |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-07 | 2026-12-06 to 2026-12-06 | +0.76 | +2.40 | -1.65 | -1.53 | +0.00 | +0.08 | -0.36 | +0.00 | +0.27 | +0.00 | -0.17 | +0.08 | -0.01 | +0.00 | fill time | 0 | 14 of 20 |
| 2026-12-08 | 2026-12-07 to 2026-12-07 | +0.04 | +0.82 | -0.78 | -0.54 | +0.00 | -0.61 | +0.16 | +0.00 | +0.17 | +0.00 | +0.03 | +0.03 | -0.01 | +0.00 | after a hole | 0 | 13 of 20 |
| 2026-12-09 | 2026-12-08 to 2026-12-08 | +3.41 | +0.89 | +2.51 | +0.90 | +0.00 | +0.06 | -0.46 | +0.00 | +2.02 | +0.00 | +0.02 | +0.04 | -0.06 | -0.00 | rest of the targets | 0 | 14 of 20 |
| 2026-12-10 | 2026-12-09 to 2026-12-09 | +1.26 | +0.22 | +1.04 | +0.21 | +0.00 | +0.19 | -0.18 | +0.00 | +0.88 | +0.01 | -0.04 | -0.00 | -0.03 | +0.00 | rest of the targets | 12 | 12 of 20 |
| 2026-12-11 | 2026-12-10 to 2026-12-10 | +0.60 | +0.61 | -0.01 | -0.01 | +0.00 | -0.31 | +0.34 | +0.00 | +0.05 | -0.00 | -0.02 | -0.04 | -0.02 | -0.00 | signal age | 13 | 14 of 20 |
| 2026-12-12 | 2026-12-11 to 2026-12-11 | -0.58 | +0.29 | -0.87 | -0.84 | +0.00 | +0.27 | -0.58 | +0.00 | +0.16 | +0.00 | +0.06 | +0.02 | +0.03 | +0.00 | fill time | 15 | 15 of 20 |
| 2026-12-13 | 2026-12-12 to 2026-12-12 | +0.91 | +0.43 | +0.48 | +0.36 | +0.00 | -0.14 | +0.10 | +0.00 | +0.16 | +0.02 | -0.03 | +0.01 | -0.01 | +0.00 | fill time | 18 | 13 of 20 |
| 2026-12-14 | 2026-12-13 to 2026-12-13 | +1.01 | -0.13 | +1.14 | +0.98 | +0.00 | +0.11 | -0.35 | +0.00 | +0.41 | +0.02 | -0.04 | -0.01 | +0.03 | +0.00 | fill time | 14 | 14 of 20 |
| 2026-12-15 | 2026-12-14 to 2026-12-14 | -1.86 | -0.68 | -1.17 | -1.58 | +0.00 | -0.04 | +0.29 | +0.00 | +0.26 | -0.09 | -0.01 | -0.00 | +0.00 | +0.00 | fill time | 19 | 14 of 20 |
| 2026-12-16 | 2026-12-15 to 2026-12-15 | -0.05 | -0.19 | +0.14 | +0.04 | +0.00 | -0.29 | +0.65 | +0.00 | -0.20 | -0.01 | -0.01 | -0.02 | -0.02 | +0.00 | signal age | 18 | 14 of 20 |
| 2026-12-17 | 2026-12-16 to 2026-12-16 | -0.07 | -0.09 | +0.02 | -0.19 | +0.00 | -0.19 | -0.37 | +0.00 | +0.70 | +0.01 | -0.02 | +0.09 | -0.01 | -0.00 | rest of the targets | 15 | 10 of 20 |
| 2026-12-18 | 2026-12-17 to 2026-12-17 | +0.58 | -1.13 | +1.71 | +0.03 | +0.00 | -0.21 | -0.76 | +0.00 | +2.64 | +0.00 | +0.03 | +0.00 | -0.03 | -0.00 | rest of the targets | 17 | 12 of 20 |
| 2026-12-19 | 2026-12-18 to 2026-12-18 | -3.08 | -1.50 | -1.58 | -0.28 | +0.00 | -0.31 | +0.21 | +0.00 | -1.21 | -0.03 | +0.01 | +0.03 | -0.00 | -0.00 | rest of the targets | 16 | 13 of 20 |
| 2026-12-20 | 2026-12-19 to 2026-12-19 | -0.74 | -0.88 | +0.14 | +0.14 | +0.00 | -0.23 | +0.01 | +0.00 | +0.12 | +0.00 | +0.10 | +0.01 | -0.00 | +0.00 | after a hole | 0 | 13 of 20 |
| 2026-12-21 | 2026-12-20 to 2026-12-20 | +0.13 | -1.85 | +1.99 | +1.29 | +0.00 | +0.77 | -0.71 | +0.00 | +0.78 | +0.00 | -0.18 | +0.04 | +0.01 | -0.00 | fill time | 0 | 13 of 20 |
| 2026-12-22 | 2026-12-21 to 2026-12-21 | +3.94 | +2.14 | +1.79 | -0.96 | +0.00 | -0.02 | +0.58 | -0.01 | -0.14 | +0.00 | +2.43 | -0.07 | -0.01 | -0.00 | marks | 0 | 12 of 20 |
| 2026-12-23 | 2026-12-22 to 2026-12-22 | -1.19 | -1.64 | +0.45 | +0.37 | +0.00 | -0.50 | +0.02 | +0.35 | +0.21 | +0.01 | -0.40 | +0.39 | -0.00 | -0.00 | after a hole | 19 | 12 of 20 |
| 2026-12-24 | 2026-12-23 to 2026-12-23 | -1.92 | -1.07 | -0.85 | -0.12 | +0.00 | +0.34 | -0.35 | -0.31 | -0.05 | -0.02 | -0.61 | +0.27 | -0.01 | -0.00 | marks | 16 | 12 of 20 |

## The named days

**2026-12-07** (run of 2026-12-06): paper +0.76 %, replay +2.40 %, 14 of 20 coins on the same side. With rebuilt fits (b2m) +1.05, (b2r) -0.78.

| coin | paper's weight | replay's weight | paper, points | replay, points |
|---|---|---|---|---|
| MET | +0.050 | +0.000 | +0.83 | +0.00 |
| STRK | -0.079 | -0.050 | -0.05 | +0.76 |
| TIA | +0.000 | +0.050 | +0.00 | +0.43 |
| INJ | -0.036 | +0.000 | -0.36 | +0.00 |
| XLM | +0.047 | +0.000 | +0.32 | +0.00 |
| VIRTUAL | +0.050 | +0.000 | +0.27 | +0.00 |

**2026-12-18** (run of 2026-12-17): paper +0.58 %, replay -1.13 %, 12 of 20 coins on the same side. With rebuilt fits (b2m) +0.84, (b2r) +1.80.

| coin | paper's weight | replay's weight | paper, points | replay, points |
|---|---|---|---|---|
| INIT | +0.000 | -0.042 | +0.00 | -1.40 |
| ENA | -0.057 | -0.051 | -0.39 | -0.80 |
| STRK | -0.049 | -0.028 | -0.55 | -0.21 |
| TIA | +0.044 | +0.045 | +0.18 | +0.52 |
| LDO | +0.048 | +0.000 | +0.33 | +0.00 |
| CRV | +0.035 | +0.047 | +0.07 | +0.36 |

**2026-12-21** (run of 2026-12-20): paper +0.13 %, replay -1.85 %, 13 of 20 coins on the same side. With rebuilt fits (b2m) -0.56, (b2r) +1.34.

| coin | paper's weight | replay's weight | paper, points | replay, points |
|---|---|---|---|---|
| ONDO | -0.056 | +0.000 | +0.83 | +0.00 |
| INIT | -0.061 | -0.067 | -0.62 | -1.07 |
| BLUR | +0.050 | +0.000 | +0.44 | +0.00 |
| BIGTIME | +0.050 | +0.052 | +0.48 | +0.18 |
| ENA | -0.071 | -0.069 | +0.23 | +0.47 |
| TIA | +0.048 | +0.054 | -0.08 | -0.28 |

## One step of the rule from the paper's own holdings

| run | decided on | age, days | fit of | stored | target names given again |
|---|---|---|---|---|---|
| 2026-10-30 | 2026-10-27 | 3 | 2026-10-29 | no | 16 of 20 |
| 2026-10-31 | 2026-10-29 | 2 | 2026-10-29 | no | 18 of 20 |
| 2026-11-01 | 2026-10-30 | 2 | 2026-10-29 | no | 20 of 20 |
| 2026-11-02 | 2026-10-30 | 3 | 2026-10-29 | no | 20 of 20 |
| 2026-11-03 | 2026-11-01 | 2 | 2026-10-29 | no | 20 of 20 |
| 2026-11-04 | 2026-11-02 | 2 | 2026-10-29 | no | 20 of 20 |
| 2026-11-05 | 2026-11-03 | 2 | 2026-10-29 | no | 20 of 20 |
| 2026-11-07 | 2026-11-05 | 2 | 2026-11-06 | no | 19 of 20 |
| 2026-11-10 | 2026-11-09 | 1 | 2026-11-06 | no | 20 of 20 |
| 2026-11-11 | 2026-11-09 | 2 | 2026-11-06 | no | 20 of 20 |
| 2026-11-12 | 2026-11-10 | 2 | 2026-11-06 | no | 20 of 20 |
| 2026-11-13 | 2026-11-11 | 2 | 2026-11-06 | no | 18 of 20 |
| 2026-11-14 | 2026-11-12 | 2 | 2026-11-13 | no | 20 of 20 |
| 2026-11-15 | 2026-11-13 | 2 | 2026-11-13 | no | 20 of 20 |
| 2026-11-16 | 2026-11-14 | 2 | 2026-11-13 | no | 13 of 20 |
| 2026-11-17 | 2026-11-15 | 2 | 2026-11-13 | no | 20 of 20 |
| 2026-11-18 | 2026-11-16 | 2 | 2026-11-13 | no | 20 of 20 |
| 2026-11-19 | 2026-11-17 | 2 | 2026-11-13 | no | 12 of 20 |
| 2026-11-20 | 2026-11-18 | 2 | 2026-11-13 | no | 19 of 20 |
| 2026-11-21 | 2026-11-19 | 2 | 2026-11-20 | no | 20 of 20 |
| 2026-11-22 | 2026-11-20 | 2 | 2026-11-20 | no | 19 of 20 |
| 2026-11-23 | 2026-11-21 | 2 | 2026-11-20 | no | 20 of 20 |
| 2026-11-24 | 2026-11-22 | 2 | 2026-11-20 | no | 15 of 20 |
| 2026-11-25 | 2026-11-23 | 2 | 2026-11-20 | no | 19 of 20 |
| 2026-11-26 | 2026-11-24 | 2 | 2026-11-20 | no | 19 of 20 |
| 2026-11-27 | 2026-11-25 | 2 | 2026-11-20 | no | 18 of 20 |
| 2026-11-28 | 2026-11-26 | 2 | 2026-11-27 | no | 19 of 20 |
| 2026-11-29 | 2026-11-27 | 2 | 2026-11-27 | no | 19 of 20 |
| 2026-11-30 | 2026-11-28 | 2 | 2026-11-27 | no | 20 of 20 |
| 2026-12-01 | 2026-11-29 | 2 | 2026-11-27 | no | 20 of 20 |
| 2026-12-02 | 2026-11-29 | 3 | 2026-11-27 | no | 20 of 20 |
| 2026-12-03 | 2026-12-01 | 2 | 2026-11-27 | no | 19 of 20 |
| 2026-12-04 | 2026-12-02 | 2 | 2026-11-27 | no | 17 of 20 |
| 2026-12-05 | 2026-12-03 | 2 | 2026-12-04 | no | 19 of 20 |
| 2026-12-06 | 2026-12-04 | 2 | 2026-12-04 | no | 17 of 20 |
| 2026-12-07 | 2026-12-05 | 2 | 2026-12-04 | no | 18 of 20 |
| 2026-12-08 | 2026-12-06 | 2 | 2026-12-04 | no | 19 of 20 |
| 2026-12-09 | 2026-12-07 | 2 | 2026-12-04 | no | 14 of 20 |
| 2026-12-10 | 2026-12-08 | 2 | 2026-12-04 | no | 19 of 20 |
| 2026-12-11 | 2026-12-09 | 2 | 2026-12-04 | no | 18 of 20 |
| 2026-12-12 | 2026-12-10 | 2 | 2026-12-11 | no | 19 of 20 |
| 2026-12-13 | 2026-12-11 | 2 | 2026-12-11 | no | 18 of 20 |
| 2026-12-14 | 2026-12-12 | 2 | 2026-12-11 | no | 20 of 20 |
| 2026-12-15 | 2026-12-13 | 2 | 2026-12-11 | no | 19 of 20 |
| 2026-12-16 | 2026-12-14 | 2 | 2026-12-11 | no | 14 of 20 |
| 2026-12-17 | 2026-12-15 | 2 | 2026-12-11 | no | 19 of 20 |
| 2026-12-18 | 2026-12-16 | 2 | 2026-12-11 | no | 19 of 20 |
| 2026-12-19 | 2026-12-17 | 2 | 2026-12-18 | yes | 20 of 20 |
| 2026-12-20 | 2026-12-18 | 2 | 2026-12-18 | yes | 20 of 20 |
| 2026-12-21 | 2026-12-19 | 2 | 2026-12-18 | yes | 20 of 20 |
| 2026-12-22 | 2026-12-20 | 2 | 2026-12-18 | yes | 20 of 20 |
| 2026-12-23 | 2026-12-21 | 2 | 2026-12-18 | yes | 20 of 20 |
