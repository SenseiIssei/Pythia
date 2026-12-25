# Stink bids and the Upbit fade on one margin account: the equity behind 180 EUR a month, result

Pre-registered in `results/event_books_capital_prereg.md` (committed first). Code: `lab.experiments.event_books_capital`, tests `tests/test_event_books_capital.py`. Generated 2026-12-25T10:10:00+00:00. Window 2024-01-01 to 2026-06-30, no later price read. Trials: 2, `hand:event_books_capital:L<leverage>`, counted only; R5's pool 8,089.

**Reading: a side income at most.** Both sets of returns were known: arithmetic on old results, no new evidence for either edge, no proposal of real money. All figures before tax.

## In words

- 1x, both together: 11,009 EUR from the mean, 21,695 EUR at the lower end (bar: under 10,000), 0 liquidations. The stink bids alone need 20,395 and 77,725, the fade alone 29,943 and 93,295, on the same window.
- 1x, worst minute 2025-10-10 21:20 UTC: 33% of the starting equity below the peak, 49 stink bids open (-30%), KRW-DOOD short (-1%, BTC's long -1%); the lowest margin ratio is 88.6% at 2024-10-24 03:00.
- 1x, partly luck: in that same minute the stink bids alone stand 44% below the peak. With DOOD open the same 49 bids were only 67% as large, because the short held the margin. An event is open 31% of the time; a cascade with none open would have met the bids at full size.
- 1x, order size: the stink bids' size limit binds first, from 5,754 EUR of equity on; the fade's stand-in depth from 10,461. Up to there the pair earns 94 EUR a month from the mean and 48 at the lower end, not 180.
- 2x, both together: 5,842 EUR from the mean, 10,918 EUR at the lower end (bar: under 10,000), 0 liquidations. The stink bids alone need 10,425 and 43,433, the fade alone 26,379 and 82,189, on the same window.
- 2x, worst minute 2025-10-10 21:20 UTC: 43% of the starting equity below the peak, 49 stink bids open (-37%), KRW-DOOD short (-2%, BTC's long -3%); the lowest margin ratio is 52.2% at 2024-01-03 12:10.
- 2x, partly luck: in that same minute the stink bids alone stand 87% below the peak. With DOOD open the same 49 bids were only 42% as large, because the short held the margin. An event is open 31% of the time; a cascade with none open would have met the bids at full size.
- 2x, order size: the stink bids' size limit binds first, from 2,877 EUR of equity on; the fade's stand-in depth from 5,231. Up to there the pair earns 89 EUR a month from the mean and 47 at the lower end, not 180.

## Equity for 180 EUR net a month, before tax

| leverage | book | EUR, mean | order USD, bid / leg | limit binds | EUR, lower end | order USD, bid / leg | limit binds | liquidations |
|---|---|---|---|---|---|---|---|---|
| 1x | stink bids alone | 20,395 | 364 / - | bids | 77,725 | 1,386 / - | bids | 0 |
| 1x | fade alone | 29,943 | - / 1,907 | fade | 93,295 | - / 5,941 | fade | 0 |
| 1x | both together | 11,009 | 196 / 1,044 | bids and fade | 21,695 | 387 / 2,057 | bids and fade | 0 |
| 2x | stink bids alone | 10,425 | 372 / - | bids | 43,433 | 1,549 / - | bids | 0 |
| 2x | fade alone | 26,379 | - / 1,907 | fade | 82,189 | - / 5,941 | fade | 0 |
| 2x | both together | 5,842 | 208 / 1,108 | bids and fade | 10,918 | 389 / 2,071 | bids and fade | 0 |

Lower end: 2.5th percentile of 10,000 draws of whole weeks. EUR/USD 1.0698 (Kraken EUR/USD mid of 2026-12-25T04:25:32+00:00). Two accounts, each earning 90 EUR a month from the mean, would need together: 25,169 EUR at 1x, 18,402 EUR at 2x.

## The account

Net a year per 100 of starting equity. Drop: the deepest fall of wealth from its peak at the marks, in % of the starting equity. Smaller orders: share of fills or events shrunk by the free margin (mean and least factor).

| leverage | book | net a year | lowest margin ratio | at | worst drop | at | at hourly closes | smaller bids | smaller events |
|---|---|---|---|---|---|---|---|---|---|
| 1x | stink bids alone | 10.59 | 111.1% | 2025-02-03 02:07 | 43.9% | 2025-10-10 21:20 | 9.4% | 44% (0.99, 0.93) | - |
| 1x | fade alone | 7.21 | 117.7% | 2024-10-24 13:00 | 4.7% | 2025-11-26 12:00 | 4.0% | - | 0% (1.00, 1.00) |
| 1x | both together | 19.62 | 88.6% | 2024-10-24 03:00 | 32.9% | 2025-10-10 21:20 | 7.7% | 66% (0.86, 0.00) | 4% (0.99, 0.61) |
| 2x | stink bids alone | 20.72 | 18.3% | 2025-10-10 21:20 | 86.6% | 2025-10-10 21:20 | 18.8% | 45% (0.98, 0.55) | - |
| 2x | fade alone | 8.19 | 103.2% | 2024-10-24 13:00 | 5.4% | 2025-11-26 12:00 | 4.6% | - | 0% (1.00, 1.00) |
| 2x | both together | 36.98 | 52.2% | 2024-01-03 12:10 | 43.2% | 2025-10-10 21:20 | 13.5% | 66% (0.76, 0.00) | 27% (0.85, 0.00) |

Size: a bid is L / 60 of the equity; the split rule (equal expected euros: the bids' 3,068 fills sum to +16.09 times an order, the 48 events to +3.03 times N) makes N 8.9% at 1x, 17.7% at 2x; the fade alone has 6.0%, 6.8%. An event was open 31% of the time, at most 3 at once. Earned in the pair, a year per 100: 1x stink bids 9.00, fade 10.62; 2x stink bids 16.01, fade 20.97.

Weekly results of the two books, each alone: 1x correlation +0.05 over 130 weeks, the bids lost in 34, the fade in 25, both in 9; 2x correlation +0.05 over 130 weeks, the bids lost in 34, the fade in 25, both in 9.

### Liquidations

None in any cell.

## Checks

- Rebuilt fills that exit before 2026-07-01: S1 332 and X17 3,944, equal to the stored ones in every field.
- The 49 fades live on Hyperliquid give the stored returns (largest difference 0, mean +660 bps); 48 lie in the window.
- The stink bids alone in the new account from 2022-12-01 give `stinkbid_capital`'s stored weeks, windows and lowest margin ratio: largest difference 4e-16 at 1x, 9e-16 at 2x.
- The fade alone earns its events' stored returns: largest difference 3e-15 at 1x, 3e-15 at 2x.
- 15 events have no usable spot bars and are marked at the perp's daily high: ZETA (no spot bars), ONDO (no spot bars), JUP (no spot bars), BIGTIME (no spot bars), MEW (no spot bars), VIRTUAL (no spot bars), MOODENG (no spot bars), SYRUP (no spot bars), DOOD (no spot bars), ZORA (no spot bars), MON (no spot bars), SKR (no spot bars), CC (no spot bars), VVV (no spot bars), SPX (no spot bars). Hours missing in the others: none.
- The perp's own daily high lies above the marks by at most 0.7% of N (KRW-WLD: +9% against +8%).
- 14 stink bids filled in a coin the fade was short in at the time; Hyperliquid would net them on one account.
- After the run: the plain loop over minutes of the tests, on the same inputs, gives the pair's and the fade's weeks, lowest margin ratio and worst drop again at both leverages (largest difference under 1e-13).

## Order size

Stink bids: 103 USD an order as measured in `stinkbid_capital` (its low days 71, its high days 144). Fade: 992 USD a leg at the 10th percentile, 21,196 at the median. **That is a stand-in**: no listing week has been recorded, so it is the depth within 10 bps of the mid in 23,364 books of 72 coins of similar volume (of 74 recorded), 00:00 to 00:55 UTC, 2026-11-24 to 2026-12-23. 37% of these books end within the 10 bps, there it is a lower bound. 1 of 48 events traded less than the smallest recorded coin, for them it is too kind. BTC's leg: 1,332,798 USD at the 10th percentile.

| leverage | book | bids bind from EUR | fade binds from EUR |
|---|---|---|---|
| 1x | stink bids alone | 5,754 | - |
| 1x | fade alone | - | 15,579 |
| 1x | both together | 5,754 | 10,461 |
| 2x | stink bids alone | 2,877 | - |
| 2x | fade alone | - | 13,724 |
| 2x | both together | 2,877 | 5,231 |

Not in these numbers: tax, funding of the stink bids, the venue's own margin table and outages, a listing week's real book, and whether either edge is real.
