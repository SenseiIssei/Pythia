# S1's stink bids on the other coins Hyperliquid lists, 5 minute bars (pre-registration)

Registered 2026-12-26 and committed alone, before the study's code and before any fill was counted. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's
windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox from 2026-07-01), the readiness ladder
(`lab.ops.ladder`). Code, written after this file: `lab.experiments.stinkbid_breadth`. Result: `results/stinkbid_breadth.md`
and `.json`. Nothing here may change once a number exists. Paper only: no download, key, order or book; nothing a live bot,
a wallet or the engine reads changes. F1, F2 and C1, their jobs and their judging dates stay as they are.

## Question

S1's rule passed on 3 coins and X17's 17 (`results/stinkbid_s1.md`, `results/stinkbid_x17.md`), but
`results/stinkbid_capital.md` finds it too small for the goal. Does the unchanged rule earn on coins it never saw, and does
the wider book need less equity for the same income?

**Who pays.** Forced sellers in a liquidation cascade pay the resting bid; thinner coins fall further through it. **Why it may
fail.** A wider book fills in the same crash, and small coins may not bounce.

**Closest.** X17 (17 large coins) and `results/stinkbid_vol.md` (scaled distances, failed). New here: unseen coins, no change
to the levels.

## Said openly

- **How the store's coins were chosen.** `hist/binance_spot/klines_5m` was fetched once, on 2026-10-15, for W15
  (`results/fast_maker.md`, `lab.experiments.vision`): the 36 USDT pairs of the coins Alpaca listed then, and the 197 pairs that
  were on at least one day from 2024-01-01 to 2026-10-14 among the 33 with the highest 28 day quote volume ("the twin", dead
  coins included). Rebuilt on today's panel, the two lists give the store's 205 pairs exactly; 8 are there for Alpaca alone.
- **What this does to survivorship.** Dead coins are in it (FTM, MATIC, OM, TON, EOS), so it is not a list of survivors. But it
  is chosen with hindsight in another way: **a coin is in it because its volume was very large at some time up to 2026-10**, and
  its bars before that day are in it too. Of the 33,565 coin days that count under the rule below, 4,080 (12 %) lie before the
  coin's first day in that top 33. And coins that count but were never that large are missing: 48 of Hyperliquid's coins have
  Binance spot bars in the 1 hour archive and none here, with 3,280 coin days that would count, 9 % of all (W, MANTA, MINA, CYBER
  and AIXBT the most). A boom to come may flatter the early fills. So the result shows apart, judging nothing, the fills
  before and after the coin's first day in the top 33.
- **Not testable at all:** coins of Hyperliquid's list without Binance spot (KAS, POPCAT, FARTCOIN and others).
- **Spot bars stand in for Hyperliquid's perps.** A perp can fall further than spot in a cascade, or its book can be empty; no
  minute of these perps from this window is stored. Funding is left out, as in S1.
- **The coins are new to S1's rule, not to the lab.** W15 ran dip buying with limit orders on this store (out of sample Sharpe
  -0.39), daily and hourly studies used these coins. The window was read for the 20 known coins by X17, `stinkbid_capital` and
  `stinkbid_vol`, so its big crash days are known, 2025-10-10 above all. No fresh time, only fresh coins.
- **Looked at before writing:** file names, columns, listing dates and daily quote volumes (for the counts here). No price, low
  or fill of a new coin.

## Coins

A symbol of the store outside S1's 3 and X17's 17 whose name is the base of a Hyperliquid perp
(`free/perps_all/hyperliquid/listings.json`; kBONK is BONK and so on). It **counts on a UTC day D** when all hold:
- D is at least 30 days after the perp's first day;
- D lies before the perp's last day, if it was delisted (that last day is announced ahead);
- all 30 days before D (D - 30 to D - 1) have bars and the median of their daily `quote_volume` is at least 10 M USD.

Left out: pegged, wrapped and stock tokens; in this store that is PAXG. 97 symbols count on at least one day, 33,171 coin
days, a median of 35 coins a day, the most 65 (2024-12-08), 6 at the least (2026). A renamed coin (MATIC and POL, RNDR and RENDER, FTM
and S) is one coin where coins are counted (conditions 1 and 5), its two symbols trade apart.

## Rule

`lab.experiments.stinkbid_s1`, unchanged: at each full hour bids 4, 7 and 10 % below the last close before it, standing for that
hour, filled at the bid when a low is 0.2 % through it, out at +3 % (0.2 % through) or at the close 6 hours after the fill, one position per
coin and level, 10 USD an order. A bid is placed only in hours of a day on which the coin counts; a position from
such a day runs to its own exit. On 5 minute bars the bar that fills never also takes profit (S1's code looks from the next bar on),
and the 6 hours run from the end of the bar that filled.

Window: bids from 2023-10-01 to 2026-06-30. Only month files up to 2026-06 are opened; a position open at the end closes at the
last close. Costs 9 and 20 bps a round trip; **the new coins are judged at 20**.

## Calibration first, the 20 known coins only

Their 1 minute bars, same window, no filter by listing or volume (as S1 and X17 ran them), through S1's code twice: as they are,
and put together to 5 minute bars. **The study goes on only if the 5 minute mean net a fill is at most 10 bps above the 1 minute
mean.** Otherwise it stops, with no number for the new coins, and the trial is spent. Beside it: how many of the built bars equal the
store's own 5 minute bars of these coins.

## The account

`stinkbid_capital.account`, unchanged, at 2x with 5 % maintenance, income out monthly, marked at the 5 minute lows: a bar's low
holds for each of its five minutes, for all coins at once. Two accounts, same window, same code:
- **the 20 coins alone**: 60 slots;
- **all coins together**: 20 plus the most new coins that count on one day, 3 levels each: (20 + 65) x 3 = 255 slots. So
  all resting bids together are at most 2x the starting equity, as in `stinkbid_capital`, and a delisted coin holds no share.

Cost: 9 bps for the known coins (what they were judged at) and 20 for the new ones, in both accounts; the account takes one
cost, so the 11 bps more come off at the exit. Equity for 180 EUR a month: 2,160 EUR over the 2.5th percentile of the net a
year, weeks drawn with replacement (`stinkbid_capital.lower_year`, 10,000 draws, seed 0, the same weeks for both). At or below 0
no equity is enough.

## Judged (all needed; new coins only unless said, 20 bps)

1. at least 500 fills in at least 40 coins;
2. mean net above 40 bps a fill;
3. t of that mean above 3, the fills of one UTC day (of the fill) as one cluster (`korea_volume_fade.clustered_t`);
4. mean net above 0 in each of three parts: 2023-10 to 2024-08, 2024-09 to 2025-07, 2025-08 to 2026-06;
5. at least 60 % of the coins with 10 or more fills with a summed net above 0;
6. the account of all coins is not liquidated, and its equity for 180 EUR a month at the lower end is below that of the 20
   coins alone.

**A pass** proposes minute recording for these coins on Hyperliquid and later a forward book, each separately registered.
**A fail ends the idea**: no other coin list, volume limit, level or leverage is tried.

## Beside, judging nothing

- The same at 9 bps; per level, per coin, per part.
- The share of fills on the ten busiest days, 2025-10-10 by itself, the largest number open at once (new coins, and all).
- Fills before and after the coin's first day in the top 33 (above).
- Both accounts with one cost for all, 9 and 20 bps, and the wide account with a slot for every coin that ever counts.
- The known 20 coins' own fills on the same bars.

## Checks

- **Leak**: tests change volumes and prices from a day on; no earlier day's count and no earlier fill may move.
- A second program that shares no code with the study (`lab.experiments.stinkbid_breadth_check`) walks the bars one by one and must give the same fills.
- Tests on synthetic bars: the 5 minute build, the count's edges, the fill bar without a take profit, each condition at its edge.

## Trials

One trial, `hand:stinkbid_breadth:rule`, family hand, registered in R5 before the numbers (the run's registry copy) and
declared in `lab.ops.trial_audit`. The calibration, the costs and both accounts are readings of the same rule and pick nothing.

No number.
