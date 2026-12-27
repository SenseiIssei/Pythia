# m4_hl_small's record at Hyperliquid's own daily closes

Pre-registered in `results/m4h_hl_prices_prereg.md` (committed first). Code: `lab.experiments.m4h_hl_prices`, a second
program `lab.experiments.m4h_hl_prices_check`, tests `tests/test_m4h_hl_prices.py`. The tables below the marker are
generated.

## Reading (written after the run)

**Carries over, by the registered reading.** The same targets, filled one close late at Hyperliquid's own daily closes,
make 0.42 points a year less than at Binance's (51.0 against 51.4 %, band -0.89 to +0.03), a Sharpe of 1.90 against
1.92 and the same worst drawdown (22.2 %). `results/m4h.md`'s caveat "Binance prices stand in for Hyperliquid's" costs
the record under half a point a year on daily closes. This is a measurement of known returns: it says nothing new about
whether the book has an edge, and the DSR of 0.024 in `results/m4h.md` stands.

- **The clock matters more than the venue.** The stored series (01:00) has 48.7 % and 1.75; an hour earlier it is 49.2 %
  and 1.82, a day later 51.4 % and 1.92. The day later is no better rule: 2024 gains (57 against 38 %), 2026 loses (15
  against 22 %). Shifting the clock by a day already moves the book's numbers that far; it was not judged.
- **Where the 0.42 points come from**: 0.37 are prices, almost all on the short side (-0.32), and half of it is one coin,
  OMNI (-0.20 a year). The rest, sizes and rounding, is 0.05. By the year of the decision: 2024 -0.18, 2025 -0.28,
  2026 +0.04. The usual gap is small: 5 bps on the median held coin day, 48 bps on one in a hundred.
- **The ten widest coin days, each checked.** None is a reused ticker and none a dead candle.
  - TST, 2026-05-15 to 05-18 (four of the ten): Hyperliquid's price ran to 17 % over Binance's on 5,000 to 28,000 USD a
    day and came back by 05-18, a week before the venue delisted it. The book was short: -0.56 points of the account on
    the worst day, +0.31 and +0.38 on the way back, +0.03 over all its days.
  - OMNI, 2025-09-25: its last day on Hyperliquid. The venue's price stayed (-1.1 %) while spot fell 8.3 %; Binance's own
    perp had not traded since 09-22. The short missed 0.44 points of the account.
  - FLOKI, 2024-08-29 and 08-30: a real gap at 11 and 6 million USD, Hyperliquid 3.3 % under spot for a day. Binance's
    perp went part of the way.
  - BERA, TNSR and AXS: Hyperliquid moved with Binance's **perp** (within 0.6 points), spot moved 2 points more. That is
    spot against perp, not one venue against the other.
- **Delistings are the case to know**: five of the ten widest days, with the two largest losses against Binance among
  them, belong to two coins about to leave the venue.
- **Doubtful fills**: no held candle was dead; 199 of 18,200 held coin days (1.1 %) turned over less than 100,000 USD, and
  21 of 1,000 orders were filled at the close of such a candle. Most in HMSTR, PEOPLE, ORDI and TST.
- **Coins without a candle**: two held days, OMNI and TST on the day after they left the venue. They are valued at
  Binance's return in both series; on the venue the position would have been closed. Together they gave H 0.13 points
  over the whole window (looked up after the run).

**Limits.** Daily closes are last trades, not prices one can fill at, and 00:00 is not the paper book's hour (about 06:00
UTC). Both series pay the same costs, estimated on Binance's depth, so what thinner books at Hyperliquid cost is not in
the 0.42 points. INIT's 49 % of 2026-12-22 (`results/gate7_gap_hl.md`) is outside this window: such a gap can come again,
in either direction, and nothing here bounds it.

**Checked**: m4_hl_small's stored series came back on a refit (5e-11 a day) and from the replay used here. The second
program, which shares no code with the study, gives both series again from the raw hourly bars, candles and settlements
within 5e-14 a day; it takes over the targets, cost rates and size decimals. The paper book, gate 7, every job and the
trial registry are unchanged.

<!-- generated below by lab.experiments.m4h_hl_prices; edit above this line only -->

Generated 2026-12-27T09:05:46+00:00. The targets of 2024-01-01 to 2026-06-28 (910 days), 230 USD at the start, era's costs, Hyperliquid's funding. Clean panel 796dcc6ca1d8. Nothing from 2026-07-01 read. 0 trials.

Reproduction: the stored late series within 5.0e-11 a day on a refit, and the replay used here at the backtest's 01:00 prices within 5.0e-11.

## Reading: carries over

| H less B | value | bar | holds |
|---|---|---|---|
| yearly return, points | -0.42 | at least -5 | yes |
| Sharpe | -0.015 | at least -0.20 | yes |
| worst drawdown, points deeper | +0.05 | at most 3 | yes |
| band 5 to 95 %, points a year | -0.89 to +0.03 | lower end above -10 | yes |
| held coin days without a usable candle / with a dead one | 0.011% / 0.000% | at most 2% / together 5% | yes |

The two daily series correlate 0.9994; the widest day is 0.55 points (targets of 2026-05-14).

## The series

| series | Sharpe | mean a year | CAGR | worst drawdown | 230 USD became | 2024 / 2025 / 2026 | costs | funding | entries wanted / sent | cuts under 10 USD |
|---|---|---|---|---|---|---|---|---|---|---|
| stored, 01:00, Binance | 1.75 | 48.7% | 56.5% | 21.3% | 702 | 38.3% / 81.3% / 21.8% | 1.1% | +5.1% | 505 / 504 | 96 |
| B-early, 00:00 an hour before, Binance | 1.82 | 49.2% | 57.7% | 21.4% | 716 | 40.8% / 82.8% / 20.9% | 1.1% | +5.1% | 506 / 504 | 85 |
| H-early, the same, Hyperliquid | 1.80 | 48.7% | 56.9% | 21.3% | 707 | 40.6% / 81.1% / 20.7% | 1.1% | +5.1% | 506 / 504 | 86 |
| **B**, 00:00 one close late, Binance | 1.92 | 51.4% | 61.2% | 22.2% | 756 | 57.3% / 82.6% / 14.5% | 1.2% | +5.0% | 508 / 505 | 94 |
| **H**, the same, Hyperliquid | 1.90 | 51.0% | 60.5% | 22.2% | 748 | 56.5% / 81.4% / 14.6% | 1.2% | +5.0% | 508 / 505 | 91 |

H-early less B-early, not judged: -0.49 points a year (band -0.96 to -0.06), Sharpe -0.020, drawdown -0.05.

## Where H less B comes from, points a year

| part | all | price at B's weights | the rest |
|---|---|---|---|
| **all** | -0.42 | -0.37 | -0.05 |
| long | -0.16 | -0.04 | -0.12 |
| short | -0.26 | -0.32 | +0.06 |
| decided in 2024 | -0.18 | -0.06 | -0.11 |
| decided in 2025 | -0.28 | -0.29 | +0.01 |
| decided in 2026 | +0.04 | -0.01 | +0.05 |

By coin, 140 coins, the median one moves it 0.004 points:

| coin | days held | all | price | the rest |
|---|---|---|---|---|
| OMNI | 37 | -0.20 | -0.21 | +0.01 |
| LINK | 388 | -0.07 | +0.01 | -0.07 |
| SAGA | 186 | -0.05 | -0.01 | -0.04 |
| PEPE | 171 | -0.04 | -0.02 | -0.02 |
| FET | 244 | -0.03 | -0.03 | +0.00 |
| BIO | 114 | -0.02 | -0.02 | -0.00 |
| LTC | 170 | +0.01 | +0.01 | +0.00 |
| TST | 78 | +0.01 | -0.03 | +0.05 |
| MEME | 169 | +0.01 | +0.02 | -0.00 |
| IO | 100 | +0.02 | +0.01 | +0.01 |
| BLUR | 65 | +0.02 | +0.02 | +0.00 |
| ZEC | 46 | +0.04 | -0.00 | +0.04 |

## The ten widest held coin days

The day is the one held (00:00 to 00:00). Ratio: Hyperliquid's close over Binance's spot, before and after.

| coin | day | side | Hyperliquid | Binance spot | Binance perp | ratio | turnover, USD | points of the day | what it is |
|---|---|---|---|---|---|---|---|---|---|
| TST | 2026-05-16 | short | +6.41% | -6.55% | -6.68% | 1.0275 to 1.1700 | 11,049 | -0.56 | thin candle |
| TST | 2026-05-18 | short | -15.75% | -7.05% | -7.00% | 1.0949 to 0.9924 | 2,083,842 | +0.38 | thin candle |
| OMNI | 2025-09-25 | short | -1.06% | -8.29% | +0.00% | 1.0038 to 1.0831 | 91,640 | -0.44 | thin candle |
| TST | 2026-05-17 | short | -8.43% | -2.15% | -2.08% | 1.1700 to 1.0949 | 4,585 | +0.31 | thin candle |
| FLOKI | 2024-08-30 | short | -2.98% | -6.05% | -4.77% | 0.9670 to 0.9986 | 6,463,783 | -0.13 | real price gap |
| BERA | 2026-02-06 | short | +38.06% | +40.37% | +38.60% | 0.9976 to 0.9812 | 12,058,001 | +0.05 | real price gap |
| FLOKI | 2024-08-29 | short | -15.22% | -12.95% | -13.84% | 0.9928 to 0.9670 | 10,814,682 | +0.12 | real price gap |
| TNSR | 2025-11-30 | short | +19.33% | +21.31% | +19.12% | 0.9999 to 0.9836 | 5,055,406 | +0.07 | real price gap |
| TST | 2026-05-15 | short | -1.08% | -3.05% | -2.93% | 1.0070 to 1.0275 | 27,650 | -0.09 | thin candle |
| AXS | 2026-01-26 | short | +20.08% | +21.86% | +20.33% | 0.9926 to 0.9780 | 37,040,034 | +0.07 | real price gap |

## Where a paper fill is doubtful

Of 18,200 held coin days 0 had a candle without volume and 199 one under 100,000 USD (1.1%); by year 2024 34, 2025 95, 2026 70; most: HMSTR 22, PEOPLE 22, ORDI 20, TST 17, NOT 11, ARK 9, REZ 9, TNSR 9. The median held candle turned over 3,286,303 USD. Of 1,000 orders 0 were filled at a close of a dead candle and 21 at one of a thin candle.

Held days without a candle, at Binance's return in both: OMNI 2025-09-26, TST 2026-05-26. Reused tickers: none. Held days without a Binance close: 0, without Hyperliquid's funding: 2.
