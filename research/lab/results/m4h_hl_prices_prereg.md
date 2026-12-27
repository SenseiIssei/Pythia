# m4_hl_small's record at Hyperliquid's own daily closes: pre-registration

Registered **2026-12-27** and committed alone, before the code and before any return of this book on Hyperliquid's
prices. Context: `results/m4h.md` ("Binance prices stand in for Hyperliquid's"), `results/m4_bagged.md`,
`results/lowvol_hl_small.md`, `results/gate7_gap_hl.md`, `results/review_2026-10-27.md` (sections 2 and 3), R5's
registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation
2024-01-01 to 2026-06-30, lockbox from 2026-07-01, not read), the readiness ladder (`lab.ops.ladder`). Code, written
after this file: `lab.experiments.m4h_hl_prices`, a second program `lab.experiments.m4h_hl_prices_check`. Write-up:
`results/m4h_hl_prices.md` and `.json`.

**0 trials.** The model, the targets, the account and the costs are fixed elsewhere; nothing is searched or picked. Declared in `lab.ops.trial_audit`.

## Said openly

**A measurement on known returns and no new evidence for an edge.** The window is the one reg7n was picked and judged
on, the record at Binance's prices is known (late Sharpe 1.75, 56 % a year, drawdown 21 %, `results/m4_bagged.json`),
and a coin's price on two venues is nearly the same number. "Carries over" says that the record does not rest on
Binance's prices, not that the book will earn it.

**Looked at before writing**: which names the book holds, on which days they have a candle, the candles' volume and
turnover, and, for the mapping of names only, the ratio of the two venues' closes. No return on Hyperliquid's prices
and no difference between two returns.

- 20 names on each of the 910 days, 18,200 held coin days in 140 coins. Filled one close late (below) 2 of them end
  without a candle, the days Hyperliquid took OMNI (2025-09-25) and TST (2026-05-25) off its list. No held day has a
  candle without volume, 199 are under 100,000 USD.
- Hyperliquid's close stood between 0.97 and 1.17 times Binance's on every fill, so no held name is another coin there.
- The long runs of candles without volume in the store (ZEC to 2025-10, XMR to 2026-01) are from before those perps
  opened. The book, bound to the listing history, never held one.

## The stored series first, a stop

`lowvol_hl_small`'s step `repro` as it is: reg7n refit on M4L's frozen panel gives the stored band series and M4S2's
late series; the clean panel has its stored hash; the refit on it gives m4_hl_small's stored late series of
`results/m4_bagged.json` (910 days, within 1e-9 a day) and the late Sharpes of the three panels with missing rows. Then
the replay below, at the backtest's own 01:00 prices, must give that series too (1e-9). Otherwise there is no result.
Only the clean panel's single fit is used from there on: 0.1 % of the training rows moves this book's Sharpe by about
0.5, so no number here is compared with another refit.

## The targets: fixed once, the same at every price

- **What is fixed**: for each decision day the coins wanted long and short, as the book's rule picks them (10 and 10 of
  Hyperliquid's coins among the 100 most liquid Binance perps, 50 % rank buffer). They depend on the scores, the
  volumes, the listings and the names held before, on no price of either venue.
- **What follows the prices**: the value of each position, so the account, the order sizes (5 % at entry, cut back at
  10 %), the rounding to Hyperliquid's size decimals, the 10 USD minimum and the notional funding is paid on. An entry
  too small to send is tried again the next day while the coin is still wanted.
- **Known in time: filled one close late.** The stored series ranks on the score of the day before, but takes the 100
  most liquid perps by volumes up to 00:00, one hour before its 01:00 fill. A fill at that 00:00 would be at the very
  close the choice was made on. The judged pair therefore carries out the stored targets of each day at the **next**
  00:00 close, 23 hours after the stored fill: everything that chose the coins was known a full day before. A volume one
  day older instead was not taken: it changes about 8 % of the names held (counted), so they were other targets.

## The series, 230 USD, the targets of the decision days 2024-01-01 to 2026-06-28

| | fill of day d's targets | held to | prices |
|---|---|---|---|
| stored | 01:00 of d + 1 | 01:00 of d + 2 | Binance spot, the backtest's entry price |
| B-early, H-early | 00:00 of d + 1, one hour before it | 00:00 of d + 2 | Binance spot / Hyperliquid |
| **B**, **H** | 00:00 of d + 2, one close late | 00:00 of d + 3 | Binance spot / Hyperliquid |

Stored to B-early to B is the **clock** (an hour earlier, then a day later), B to H is the **venue**. Only B to H is
judged. B-early to H-early shows whether the venue's part depends on the clock; it judges nothing, because of the volume.

- The backtest's price is the **spot** price, so B's is too: the last hourly close of the day, the clean panel's `close`;
  where a day has none (fewer than 20 hourly bars, or a coin gone from Binance) the panel's own entry price of that
  row, which carries the last one on. Every held coin day has one.
- Funding in both: Hyperliquid's hourly rates of the holding day (00:00 to 00:00, times stamped as in M4H), Binance's
  where Hyperliquid has none, on the position's value at its fill. Costs in both: M4S2's costs of the era, the same rate
  per coin and day of the fill, on each account's own orders.
- Nothing from 2026-07-01 on is read: the last holding ends with the close of 2026-06-30. The funding settlement stamped
  2026-07-01 00:00 is therefore missing, one hour, in both.

## Names, and coins without a candle

- **Mapping**: M4H's (`m4h.hl_coins`): the panel coin's Binance perp, `1000X` is Hyperliquid's `kX`, else the same
  ticker. A k coin's price is that of 1,000 units; returns do not see it, the rounding of sizes does.
- **Reused ticker**: Hyperliquid's close over Binance's (both per size unit). Its median over the 30 days to a fill
  outside 1/2 to 2 means the name is another coin there. A real gap like INIT's in December 2026 passes for days, not
  for a median month, and stays in.
- **No usable candle**: a held coin day whose fill or whose end has no candle, or whose name is another coin. It is
  valued at **Binance's** return in H as well, so it adds no difference, and it is counted. It is not dropped: that
  would change the targets.
- **Dead candle** (volume 0) and **thin candle** (under 100,000 USD, volume times close): the close stands as it is. The
  count of held coin days, by the candle of the day held and by the candle of the fill for orders, with the coins and
  years, is reported: there the paper fill is doubtful.

## The split

- H less B, day by day, is the sum over coins of what each added to the account's return (price, funding, costs).
  Reported by coin, by side, by year, and in two parts: the price difference at B's weights, and the rest (weights
  that drifted apart, sizes, funding, costs).
- **The ten held coin days with the largest gap** between the coin's returns on the two venues are named, each with
  its candle's turnover, the ratio of the closes before and after, Binance's **perp** return of the same day (is it the
  venue or spot against perp?) and one of: reused ticker, dead candle, thin candle, real price gap.

## The reading, fixed now

From H less B on the 910 days:

1. **not comparable**: more than **2 %** of the held coin days have no usable candle, or more than **5 %** have none
   or a dead one. Nothing else is read then.
2. **carries over**: all four hold:
   - the yearly return (mean daily return times 365) is at most **5 points** lower;
   - the Sharpe is at most **0.20** lower;
   - the worst drawdown is at most **3 points** deeper;
   - the lower end of the band is above **-10 points** a year.
3. **worse at the venue**: anything else. If only the band fails, the text says so; the label stays.

The band: the 5 and 95 % points of the mean daily difference times 365 under the stationary bootstrap
(`metrics.stationary_bootstrap`, mean block 20 days, 4,000 draws, the lab's seed). A record that is **better** at the
venue by more than 5 points carries over by this rule; the text then names where it comes from, and it is no
improvement of the book.

The second program does not import the study. It takes the fixed targets, the cost rates and the size decimals, builds
prices, funding and both accounts again from the raw hourly bars, candles and settlements, and must give B and H
within 1e-9 a day; otherwise there is no result. A day where the raw bars were changed after the panel was frozen is
named, not smoothed over.

## Limits known now

- Daily closes are the last **trade**, not a mark and not a price one can fill at; on a quiet coin it can be hours old.
- 00:00 is one of two clocks nobody trades at: the paper book fills about 06:00 UTC.
- The costs are the era's estimates from Binance's depth in both series. That Hyperliquid's books are thinner is
  outside this comparison; the thin candle count is the hint for it.
- The coins are chosen on Binance's volumes and features in both series.

Nothing changes in the paper book, gate 7, a job, the catalog, a live bot, a wallet or the engine.
