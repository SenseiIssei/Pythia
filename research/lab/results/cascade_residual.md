# After a crash hour, long the coins that fell furthest beyond their beta, against BTC: result

Pre-registered in `results/cascade_residual_prereg.md` (committed first), the events in `results/cascade_residual_events.csv` (committed before the trade's code).
Code: `lab.experiments.cascade_residual`, the second program `lab.experiments.cascade_residual_check`, tests `tests/test_cascade_residual.py`. The tables below the
marker are generated.

## Reading

**Fail on two of six bars, the idea ends.** The rule made +126 bps an event at 40 bps of costs (164 events in 120 weeks), but its t by week is 2.88
where 3 was needed, and its lead over the control, +52 bps, has a t of 1.82 where 2 was needed. Both misses are narrow, and that is what bars
fixed before the run are for: no second threshold, holding time or number of coins is tried.

- **Most of it is not the residual.** The control, coins that fell just as their beta says, makes +74 bps in the same hours (t 2.17), 59 % of the
  rule's result. After a crash hour alts in general rise more than BTC: the control's coins +151 bps, BTC +41. One unit of BTC does not hedge
  coins with a beta above 1, so a good part of the result is a long on the market after a fall. What the rule was built to test, the extra fall
  coming back, is the +52, and that is not shown.
- **It holds in most years, not in the bear market.** 2022 lost 75 bps an event over 28 events; the other years are positive.
- **The losses are the crash going on.** On 2021-05-19 an event lost 23.6 % of one leg in a day, on 2022-05-10 21.6 %, and in both the control
  lost nearly as much. The spread between events is 611 bps, so the mean's standard error is about 44.
- **It is rare lately.** 15 events in 2025 and 3 in the first half of 2026.
- **The count.** Without the 24 hours between events 257 hours on 185 days qualify; the director had 251 on 179 with coins that had a perp file at any time.
- **Limits.** Spot closes stand in for the perps, whose price can be further off in a crash; 30 bps a round trip on the coins is flat, however wild the
  hour. The events of 2020 choose from only 20 to 75 coins, so there the control is often what is left over. Bar 6 rests on 281 picks in 49 events.

**Checked after the run, and one repair.** The second program first gave 161 of 164 events again. The other three hold RAY: the store goes on with
RAYUSDT's settlements after that perp's end, beside RAYSOLUSDT's, so RAY paid its funding twice. Now a settlement counts only while its own perp
trades, in both programs, and the study ran once more (same trial, same events and picks). The mean moved by 0.004 bps, no bar changed, and the second program gives
all 164 events, their picks and control and every net again. The shares, spreads and counts in this reading come from the stored results and decide nothing.

<!-- generated below by lab.experiments.cascade_residual; edit above this line only -->

Generated 2026-12-28T10:28:29+00:00. Binance spot, hourly closes, events 2020-02 to 2026-06; nothing from 2026-07-01 on read.

One trial, `hand:cascade_residual:rule`; R5's pool 8,100.

**Verdict: FAIL** (40 bps an event, bps of one leg's notional, 164 events in 120 weeks).

| bar | value | holds |
|---|---|---|
| 1. mean net above 60 bps an event | +126 bps | yes |
| 2. t clustered by week above 3 | 2.88 | no |
| 3. both halves above 0 | +157 bps / +95 bps | yes |
| 4. difference to the control above 0, t above 2 | +52 bps, t 1.82 | no |
| 5. mean above 0 without the three best events | +95 bps | yes |
| 6. since 2023 with Hyperliquid's coins above 0 | +144 bps, 49 events | yes |

At 60 bps an event (50 on the coins) the mean is +106 bps. 100 of 164 events win, the median is +98. The control makes +74 (t 2.17). DSR of the daily series over the pool 0.000 (higher is better, pass at 0.95). `lab.leak`: clean, 40 runs of the whole choice at 10 cuts and 656 at the 164 events.

## What it is made of (not judged, means an event in bps)

| coins, price | BTC short, price | coins, funding | BTC, funding | costs | net | the control's coins, price |
|---|---|---|---|---|---|---|
| +200 | -41 | +3 | +4 | -40 | +126 | +151 |

In the event's hour the median coin fell 5.5%, BTC 2.9%, and the picks 4.5% more than their beta explains. Of 1,640 picks 0 were not opened, 0 closed before the exit's hour, 0 have no stored settlement. Hyperliquid listed 281 of the 590 picks since 2023.

## Years and windows

|  | events | won | mean net bps | median | t | control | t |
|---|---|---|---|---|---|---|---|
| 2020 | 26 | 21 | +224 | +203 | 2.86 | +72 | 1.56 |
| 2021 | 51 | 33 | +172 | +118 | 1.97 | +149 | 1.73 |
| 2022 | 28 | 14 | -75 | -35 | -0.74 | -29 | -0.48 |
| 2023 | 17 | 7 | +74 | -17 | 0.94 | +65 | 1.26 |
| 2024 | 24 | 15 | +164 | +158 | 1.77 | +78 | 1.05 |
| 2025 | 15 | 8 | +187 | +22 | 0.93 | +27 | 0.21 |
| 2026 | 3 | 2 | +38 | +79 | 0.44 | +41 | 3.35 |
| in sample, to 2023 | 122 | 75 | +113 | +98 | 2.25 | +80 | 1.95 |
| validation, 2024 to 2026-06 | 42 | 25 | +163 | +91 | 1.85 | +57 | 0.93 |

## The five best and worst events

|  | event (UTC) | median coin | BTC | picks | coins | BTC short | net bps | control |
|---|---|---|---|---|---|---|---|---|
| best | 2022-11-09 21:00 | -7.8% | -3.0% | FTT~0 SRM GMT AXS BAND KAVA REEF UNFI MASK CHZ | +34.1% | -12.3% | +2,376 | +809 |
| best | 2025-02-03 00:00 | -4.7% | -1.2% | WIF PEPE HBAR XRP VANA STRK NEIRO TAO ARKM RAY | +25.6% | -8.5% | +1,680 | +927 |
| best | 2024-02-28 17:00 | -4.6% | -1.7% | API3 LUNC SUSHI PEOPLE STORJ ENS SPELL LPT UMA AUCTION | +13.5% | +0.5% | +1,359 | +296 |
| best | 2021-05-23 08:00 | -7.8% | -4.3% | FTM ALPHA RUNE THETA XRP SUSHI MATIC LUNA~0 RLC DGB | +19.2% | -5.8% | +1,303 | +662 |
| best | 2021-07-05 11:00 | -5.6% | -3.2% | STMX KAVA LINA ALICE SAND OMG TOMO ICX DODO STORJ | +15.9% | -2.7% | +1,275 | +278 |
| worst | 2021-05-19 01:00 | -5.2% | -4.1% | ANKR DOGE KNC SKL LUNA~0 ZRX STMX KSM SOL NKN | -29.3% | +5.6% | -2,356 | -2,093 |
| worst | 2022-05-10 14:00 | -4.1% | -2.3% | MTL KNC ONE MATIC XMR GMT DOT APE KAVA ALGO | -22.4% | +1.1% | -2,163 | -1,666 |
| worst | 2022-11-08 17:00 | -5.2% | -5.0% | FTT~0 OCEAN SOL RSR INJ BAND CHZ LINK MATIC ALGO | -26.7% | +10.7% | -1,590 | -524 |
| worst | 2025-05-30 00:00 | -4.6% | -0.6% | OM INIT TURBO NOT NEIRO SATS PEOPLE AIXBT USUAL MUBARAK | -15.2% | +2.1% | -1,352 | -1,238 |
| worst | 2021-06-21 06:00 | -5.5% | -4.8% | TRX STMX 1INCH FIL AXS THETA XEM BTT IOST MTL | -13.2% | +1.1% | -1,242 | -1,106 |

## What follows

A bar fails: the idea ends here. No other threshold, holding time or number of coins is tried.
