# Stink bids, Upbit fade and m4_hl_small on one Hyperliquid account, before tax

Pre-registered in `results/three_books_capital_prereg.md` (committed first). Code: `lab.experiments.three_books_capital`, a second program
`lab.experiments.three_books_capital_check`, tests `tests/test_three_books_capital.py`. The tables below the marker are generated.

## Reading (written after the run)

**Side income at most, by the registered reading: before tax, all three books at 2x with M4's mean halved need 10,878 EUR at the
lower end for 180 EUR net a month; the bar was 10,000.** The other three conditions hold (no liquidation, worst drop 25.5 %, less
than the best pair). All three series were known: this is arithmetic on old results and no evidence for any of the three edges.

- **The third book moves little once its luck is taken out.** The best pair, stink bids and fade, needs 11,335 EUR; M4 at half its mean
  takes off 457. As stored it would be 6,568, so the answer hangs on which draw of M4 one believes. From the mean the three need
  4,966 EUR halved and 3,810 as stored.
- **The miss is not the draw of the weeks.** With seven other seeds the lower end lies between 10,777 and 11,157 EUR, and the three need
  less than the pair with each of them (looked at after the run).
- **1x is far away**: 16,540 EUR halved, 11,083 as stored.
- **The small drop is partly luck, as in `event_books_capital`.** On 2025-10-10 the DOOD event was open and held the margin, so the bids
  were small and the three stood 23 % below their peak. Without the fade, stink bids and M4 stood **80 %** below it in the same minute, with
  the margin ratio at 11 %. An event is open 31 % of the time. With none open that night the third condition would very likely have failed too.
- **The fade's order size binds first, from 3,143 EUR of equity at 2x.** Up to there the three earn about 114 EUR a month from the mean and 52
  at the lower end in the halved case (148 and 86 as stored), not 180. At 10,878 EUR a leg would be 3,434 USD against a limit of 992, which
  is itself a stand-in: no listing week has been recorded yet.
- **The split does not come out even at 2x.** It asks for N = 29.5 % of the equity, and one event of that size needs 109 % of it, so no event fits in
  full (mean factor 0.67 alone, 0.51 among the three). The fade's own weekly volatility of 2024 is then 1.73 % and not 1.99 %. The rule
  was fixed before this was known and stays; no other split was computed.
- **The stink bids carry little now.** At 20 bps and without the fills Hyperliquid never gave they make 13.3 a year per 100 alone at 2x, and no
  equity is enough at the lower end. Among the three they earn 7.0, because the other two hold half the margin.
- **Coins held twice hardly matter.** 108 of 2,994 fills met a short of M4 and 10 a short of the fade, in 2 % of the hours; netting frees 2 % of the equity
  in the mean and 7 % at most, and moves the lower end from 10,919 to 10,878 EUR. More often the books add up: 653 fills came on top
  of a coin M4 already held long.
- **The books are close to independent**: weekly correlations of 0.00 (bids and fade), -0.10 (bids and M4) and +0.11 (fade and M4).

**Limits.** M4's best draw is halved, not replaced: its weeks, names and worst minute are still those of one fit. The fade's record is
48 events. The lower end draws single weeks, while events last one and M4 holds for several, so it is somewhat too kind. The
maintenance margins are stand-ins.

**Checked**: `event_books_capital`'s cells came back bit for bit before anything was added. The second program, which shares no code with the study,
builds M4's leg from the raw bars, candles and settlements, the split and a plain loop over minutes, and gives the 2x cell of all
three, as stored and halved, within 2e-14 (weeks, lower end, lowest margin ratio, worst drop). It takes over the targets and the paths of the
fills and events. No book, cap, job or bot changed, and nothing here proposes real money.

<!-- generated below by lab.experiments.three_books_capital; edit above this line only -->

Generated 2026-12-28T07:22:07+00:00. **All figures before tax.** Window 2024-01-01 to 2026-06-30, no later price read. Trials: 2, `hand:three_books_capital:L<leverage>`, counted only; R5's pool 8,098. All three series were known: arithmetic, no new evidence.

## Reading: side income at most

All three at 2x, M4's mean halved: **10,878 EUR** at the lower end for 180 EUR net a month; at that equity the size limit of fade binds.

| condition | holds |
|---|---|
| lower end under 10,000 EUR | no |
| no liquidation | yes |
| worst drop at most 50% | yes |
| needs less than the best pair | yes |

Best pair: stink bids and fade, 11,335 EUR.

## Equity for 180 EUR net a month, EUR, before tax

Lower end: 2.5th percentile of 10,000 draws of whole weeks. Orders: the largest a book sends at the lower end's equity, USD (bid / fade's leg / M4). Binds from: the equity from which the first size limit is reached.

| leverage | books | M4 | net a year per 100 | mean | lower end | orders | limit binds | binds first from |
|---|---|---|---|---|---|---|---|---|
| 1x | stink bids alone | - | 6.9 | 31,363 | none is enough | n/a | none | stink bids, 108,994 |
| 1x | fade alone | - | 17.4 | 12,434 | 34,511 | - / 5,441 / - | fade | fade, 6,293 |
| 1x | M4 alone | stored | 12.8 | 16,866 | 40,945 | - / - / 1,141 | none | M4, 53,810 |
| 1x | stink bids and fade | - | 22.6 | 9,546 | 21,331 | 380 / 3,363 / - | fade | fade, 6,293 |
| 1x | stink bids and M4 | stored | 18.0 | 12,031 | 24,080 | 429 / - / 671 | none | M4, 53,810 |
| 1x | fade and M4 | stored | 30.4 | 7,106 | 13,115 | - / 2,068 / 366 | fade | fade, 6,293 |
| 1x | all three | stored | 34.0 | 6,353 | 11,083 | 198 / 1,747 / 309 | fade | fade, 6,293 |
| 1x | M4 alone | halved | 6.4 | 33,733 | none is enough | n/a | none | M4, 53,810 |
| 1x | stink bids and M4 | halved | 11.5 | 18,747 | 85,306 | 1,521 / - / 2,378 | M4 | M4, 53,810 |
| 1x | fade and M4 | halved | 24.0 | 9,011 | 21,545 | - / 3,397 / 601 | fade | fade, 6,293 |
| 1x | all three | halved | 27.5 | 7,842 | 16,540 | 295 / 2,608 / 461 | fade | fade, 6,293 |
| 2x | stink bids alone | - | 13.3 | 16,220 | none is enough | n/a | none | stink bids, 54,497 |
| 2x | fade alone | - | 32.2 | 6,711 | 17,701 | - / 5,588 / - | fade | fade, 3,143 |
| 2x | M4 alone | stored | 25.6 | 8,426 | 20,452 | - / - / 1,141 | none | M4, 26,875 |
| 2x | stink bids and fade | - | 41.5 | 5,203 | 11,335 | 404 / 3,578 / - | fade | fade, 3,143 |
| 2x | stink bids and M4 | stored | 35.7 | 6,054 | 12,434 | 443 / - / 694 | none | M4, 26,875 |
| 2x | fade and M4 | stored | 49.5 | 4,362 | 7,972 | - / 2,516 / 445 | fade | fade, 3,143 |
| 2x | all three | stored | 56.7 | 3,810 | 6,568 | 234 / 2,073 / 367 | fade | fade, 3,143 |
| 2x | M4 alone | halved | 12.8 | 16,853 | none is enough | n/a | none | M4, 26,875 |
| 2x | stink bids and M4 | halved | 22.7 | 9,496 | 48,023 | 1,713 / - / 2,680 | M4 | M4, 26,875 |
| 2x | fade and M4 | halved | 36.5 | 5,923 | 15,196 | - / 4,797 / 848 | fade | fade, 3,143 |
| 2x | all three | halved | 43.5 | 4,966 | 10,878 | 388 / 3,434 / 607 | fade | fade, 3,143 |

## The account

Drop: the deepest fall of wealth from its peak at the marks, in % of the starting equity. Smaller orders: share shrunk by the free margin (mean factor). Margin ratio: under 5 % is a liquidation.

| leverage | books | M4 | liquidations | lowest margin ratio | at | worst drop | at | drop on 2025-10-10 | at hourly closes | smaller bids | smaller events |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1x | stink bids alone | - | 0 | 111.0% | 2025-02-03 02:07 | 46.0% | 2025-10-10 21:20 | 46.0% | 10.0% | 55% (0.99) | - |
| 1x | fade alone | - | 0 | 82.1% | 2025-05-11 00:00 | 8.3% | 2024-10-05 03:00 | 5.6% | 8.1% | - | 27% (0.87) |
| 1x | M4 alone | stored | 0 | 78.5% | 2024-03-09 23:00 | 6.8% | 2025-10-10 21:00 | 6.8% | 5.8% | - | - |
| 1x | stink bids and fade | - | 0 | 82.2% | 2025-05-11 00:00 | 26.3% | 2025-10-10 21:20 | 26.3% | 7.7% | 69% (0.77) | 27% (0.87) |
| 1x | stink bids and M4 | stored | 0 | 61.2% | 2025-10-10 21:20 | 40.2% | 2025-10-10 21:20 | 40.2% | 7.6% | 100% (0.75) | - |
| 1x | fade and M4 | stored | 0 | 49.4% | 2025-05-12 07:00 | 12.3% | 2025-10-10 21:00 | 12.3% | 9.2% | - | 27% (0.77) |
| 1x | all three | stored | 0 | 49.4% | 2025-05-12 07:00 | 20.0% | 2025-10-10 21:20 | 20.0% | 8.9% | 100% (0.54) | 27% (0.77) |
| 1x | M4 alone | halved | 0 | 77.9% | 2024-03-09 23:00 | 6.9% | 2025-10-10 21:00 | 6.9% | 6.4% | - | - |
| 1x | stink bids and M4 | halved | 0 | 61.1% | 2025-10-10 21:20 | 40.2% | 2025-10-10 21:20 | 40.2% | 8.5% | 100% (0.75) | - |
| 1x | fade and M4 | halved | 0 | 49.2% | 2025-05-12 07:00 | 12.3% | 2025-10-10 21:00 | 12.3% | 10.2% | - | 27% (0.77) |
| 1x | all three | halved | 0 | 49.3% | 2025-05-12 07:00 | 19.9% | 2025-10-10 21:20 | 19.9% | 9.8% | 100% (0.53) | 27% (0.77) |
| 2x | stink bids alone | - | 0 | 13.4% | 2025-10-10 21:20 | 90.8% | 2025-10-10 21:20 | 90.8% | 20.1% | 56% (0.98) | - |
| 2x | fade alone | - | 0 | 56.8% | 2024-09-12 00:00 | 15.8% | 2024-10-05 03:00 | 11.2% | 15.4% | - | 96% (0.67) |
| 2x | M4 alone | stored | 0 | 37.0% | 2024-03-09 23:00 | 13.6% | 2025-10-10 21:00 | 13.6% | 11.6% | - | - |
| 2x | stink bids and fade | - | 0 | 49.8% | 2024-01-03 12:10 | 27.5% | 2024-01-03 12:10 | 12.1% | 16.6% | 70% (0.65) | 94% (0.67) |
| 2x | stink bids and M4 | stored | 0 | 11.0% | 2025-10-10 21:20 | 80.1% | 2025-10-10 21:20 | 80.1% | 15.7% | 100% (0.76) | - |
| 2x | fade and M4 | stored | 0 | 28.2% | 2025-05-12 07:00 | 21.4% | 2025-10-10 21:00 | 21.4% | 14.2% | - | 100% (0.51) |
| 2x | all three | stored | 0 | 28.4% | 2025-05-12 07:00 | 25.5% | 2024-01-03 12:10 | 23.0% | 13.9% | 100% (0.51) | 100% (0.51) |
| 2x | M4 alone | halved | 0 | 36.4% | 2024-03-09 23:00 | 13.8% | 2025-10-10 21:00 | 13.8% | 12.8% | - | - |
| 2x | stink bids and M4 | halved | 0 | 11.0% | 2025-10-10 21:20 | 80.0% | 2025-10-10 21:20 | 80.0% | 17.4% | 100% (0.75) | - |
| 2x | fade and M4 | halved | 0 | 28.0% | 2025-05-12 07:00 | 21.4% | 2025-10-10 21:00 | 21.4% | 16.1% | - | 100% (0.50) |
| 2x | all three | halved | 0 | 28.1% | 2025-05-12 07:00 | 25.5% | 2024-01-03 12:10 | 23.0% | 15.9% | 100% (0.50) | 100% (0.51) |

The worst minute of all three, open P&L in % of the starting equity:

| leverage | M4 | minute (UTC) | drop | bids open | bids | events | their shorts | BTC's longs | M4's longs | M4's shorts |
|---|---|---|---|---|---|---|---|---|---|---|
| 1x | stored | 2025-10-10 21:20 | 20.0% | 49 | -7.7% | KRW-DOOD | -1.9% | -2.3% | -7.6% | +1.0% |
| 1x | halved | 2025-10-10 21:20 | 19.9% | 49 | -7.7% | KRW-DOOD | -1.9% | -2.3% | -7.6% | +1.0% |
| 2x | stored | 2024-01-03 12:10 | 25.5% | 52 | -20.7% | none | +0.0% | +0.0% | -4.5% | +0.1% |
| 2x | halved | 2024-01-03 12:10 | 25.5% | 52 | -20.7% | none | +0.0% | +0.0% | -4.5% | +0.1% |

Liquidations: none in any cell.

## The split: equal weekly volatility on 2024

A bid is L / 60 of the equity, the anchor. M4's capital and the fade's N follow.

| leverage | weekly volatility each | a bid | fade's N | M4's capital | its gross, mean / most | its USD at 10,000 EUR | M4 a year on its capital | Sharpe | costs a year | orders sent / under 10 USD | a new position is 10 USD from |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1x | 0.99% | 1.7% | 14.7% | 26.1% | 0.99 / 1.37 | 2,788 | 49.2% | 1.88 | 2.0% | 1,024 / 37 | 717 EUR |
| 2x | 1.99% | 3.3% | 29.5% | 52.2% | 0.99 / 1.37 | 5,581 | 49.2% | 1.88 | 2.0% | 1,032 / 23 | 358 EUR |

Earned a year per 100 of equity by book, all three: 1x stored stink bids 3.6, fade 17.6, M4 12.8; 1x halved stink bids 3.5, fade 17.6, M4 6.4; 2x stored stink bids 7.2, fade 23.9, M4 25.6; 2x halved stink bids 7.0, fade 23.7, M4 12.8.

## The books against each other

Weekly results, each book alone, M4 as stored:

| leverage | weeks | stink bids / fade | stink bids / M4 | fade / M4 | weeks lost: bids / fade / M4 | all three lost |
|---|---|---|---|---|---|---|
| 1x | 130 | +0.03 | -0.10 | +0.11 | 41 / 24 / 51 | 2 |
| 2x | 130 | +0.00 | -0.10 | +0.11 | 41 / 22 / 51 | 2 |

## Coins held by two books at once

Of 2,994 fills and 48 events. Freed: initial margin in % of the starting equity, while there is any. In brackets the same account without netting.

| leverage | M4 | bids against M4's short | bids against the fade's short | events against an M4 long or a bid | BTC's long against M4's short | bids on top of an M4 long | hours with one | freed, mean / most | lowest margin ratio | mean factor of a bid | EUR, lower end | days M4's margin is not covered |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1x | stored | 172 | 12 | 2 | 0 | 731 | 2.5% | 1.71% / 6.81% | 49.4% (49.4%) | 0.535 (0.533) | 11,083 (11,088) | 0 |
| 1x | halved | 165 | 12 | 2 | 0 | 731 | 2.4% | 1.73% / 6.78% | 49.3% (49.3%) | 0.532 (0.529) | 16,540 (16,594) | 0 |
| 2x | stored | 108 | 10 | 2 | 0 | 653 | 2.0% | 2.09% / 6.79% | 28.4% (28.1%) | 0.508 (0.506) | 6,568 (6,578) | 0 |
| 2x | halved | 108 | 10 | 2 | 0 | 653 | 2.0% | 2.06% / 6.73% | 28.1% (28.1%) | 0.501 (0.499) | 10,878 (10,919) | 0 |

Beside, deciding nothing: with M4 marked at the bars' closes instead of its longs' lows and shorts' highs the worst drop of all three is 12.0% (1x stored, 2025-10-10 21:20), 11.9% (1x halved, 2025-10-10 21:20), 20.7% (2x stored, 2024-01-03 12:10), 20.7% (2x halved, 2024-01-03 12:10).

## Checks

- `event_books_capital`'s stored cells at 1x and 2x came back first (largest relative difference 0), its 4,276 fills equal in every field.
- `stinkbid_hl_lows`' 151 missed fills and 0.38 bps of funding a hold came back; 74 of the window's 3,068 fills are dropped, 52 have no Hyperliquid candle and stay as on spot.
- m4_hl_small's series at Hyperliquid's closes came back within 5e-14 a day. 0 of its coin days have too few spot bars and are marked at Hyperliquid's daily low or high.
- In every cell without a liquidation the books' own results add up to the account's.

Size limits, USD an order: bids 1,943, fade 992 (a stand-in), M4 1,500 (the largest measured, a lower bound). EUR/USD 1.0698, as in `event_books_capital`. Not in these numbers: tax, outages, thinner books in a crash, the venue's own margin table, and whether any of the three edges is real.
