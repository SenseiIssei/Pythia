# The stink bids against Hyperliquid's own daily lows and funding: pre-registration

Registered **2026-12-27** and committed alone, before the code and before any comparison of the two venues. Context:
`results/stinkbid_s1.md`, `results/stinkbid_x17.md` (the fills), `results/stinkbid_capital.md`,
`results/stinkbid_exit_depth.md` (the accounts), `results/upbit_fade_hl_prices.md` (the model for this check),
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's
windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox from 2026-07-01), the readiness ladder
(`lab.ops.ladder`). Code, written after this file: `lab.experiments.stinkbid_hl_lows`, a second program
`lab.experiments.stinkbid_hl_lows_check`. Write-up: `results/stinkbid_hl_lows.md` and `.json`.

**0 trials.** The rule, its fills, both costs and the accounts are fixed elsewhere; nothing is searched or picked. Declared in `lab.ops.trial_audit`.

## Said openly

**This is a measurement on known fills and no new evidence for the edge.** All 4,607 fills and their returns are known (S1
346 at +84.7 bps, X17 4,261 at +55.9, at 9 bps), as are the accounts: at 2x the lowest margin ratio is 18.3 % at 2025-10-10
21:20 UTC. **Looked at before writing**, of Hyperliquid's stored data: names, dates, counts and which volumes are 0, no
price and no rate. The coins' first candle with volume lies between 2023-02-26 (BTC, ETH, ATOM) and 2024-11-23 (XLM), none
has a hole after it. Funding starts 2023-05-12 or with the perp; until 2023-06-07 16:00 UTC it was settled every 8
hours, then hourly with three hours missing (2023-07-02, 2023-08-23, 2024-08-15). **Not known**: any price or low there
beside spot's, any rate, how many fills are covered.

## Questions

1. How many of the stored fills did Hyperliquid's price surely not give?
2. Were its daily lows deeper or shallower than Binance spot's, above all on the days that decide the accounts?
3. Do the 1x and 2x accounts live through its lows?
4. What does its funding cost?

## Steps, fixed now

1. **The stored numbers come back first.** `stinkbid_s1` must give all 346 and 4,261 stored fills again in every field, and
   `stinkbid_capital.account` the stored cells at 1x and 2x (9 and 20 bps). Otherwise the run stops before it reads a
   Hyperliquid price.
2. **Covered fills**: fill minute before 2026-07-01 00:00 UTC, on a UTC day whose Hyperliquid candle has volume above 0
   (`<data>/free/hl_perps_1d/candles.parquet`; the early ones with volume 0 are placeholders). Coverage per coin and year.
3. **The basis adjustment.** R = the open of Hyperliquid's candle over the open of spot's 00:00 minute, per coin and day
   (kPEPE against PEPE, so R is near 1,000 there). The bid at Hyperliquid is the stored bid x R. A day without spot's
   00:00 minute, or with R more than 5 % off 1 (off 1,000 for PEPE), has no basis: left out and listed.
4. **Reached or missed.** Missed: the candle's low is above bid x R x (1 - 0.002), S1's fill rule. A no is certain for that
   scaled bid. **A yes only says that the day's low got there**, not in which hour; the bid stood for one. So
   the **tested** fills are shown apart: those in whose clock hour spot made its own low of the day (its first minute).
   There a miss can hardly hide behind another hour's low, on the other fills it can.
5. **Depth**: low / open - 1 of each venue's day, each on its own open, and Hyperliquid's less spot's (below 0: Hyperliquid
   went deeper). Over all coin days with a basis and at least 1,430 spot minutes; over those with a covered fill; over the 20
   deepest cascades of `stinkbid_capital` (the coin days of a cascade's own fills; one lies in the lockbox and stays
   unread). 2025-10-10 for all 20 coins. Coin days where only Hyperliquid fell 4, 7 or 10 % below its open, and
   where only spot did.
6. **The accounts** at 1x and 2x, 9 and 20 bps, the four years as stored. g = (Hyperliquid's low / open) over (spot's low /
   open) of a coin day. Where g is below 1, the lows at which an open position is marked are multiplied by g; where it
   is above 1, or the day is not covered, nothing changes, so the help is left out. Because the daily low has no hour, two
   versions: **whole day** (every minute of the day x g, never under Hyperliquid's own low, harsher than what happened) and
   **low hour** (only the clock hour of spot's low of the day). Every stored fill stays in. Per cell: lowest margin ratio,
   worst drop, liquidations. 5 % maintenance stays the stand-in it was.
7. **Funding** (`<data>/free/perps_all/hyperliquid/funding`): a long pays each settlement after the start of its fill minute
   up to the end of its exit minute, rate x notional at spot's last close before it over the entry. An hour missing
   since 2023-06-07 17:00 gets the mean of the hold's others and is counted. A covered fill before its coin's first
   settlement has no known funding: it gets the mean of the others and is counted. Nothing from 2026-07-01 on is read.
8. **Change in net bps a fill**, over the covered fills: a reached fill loses its funding, a missed one its whole
   stored net at 9 bps (it makes 0; whether the free slot would have caught another fill is not modelled). Shown in its two parts.
9. **Equity for 180 EUR a month at 20 bps**, as `stinkbid_capital` computes it (mean, and the lower end of the bootstrap by
   week with its seed), at 1x and 2x: as stored; with funding (not covered fills at the covered ones' mean); with
   funding and without the missed fills.
10. **The method's check**, on the full UTC days in `free/hl_candles/m1.parquet` that spot's minutes hold too (BTC, ETH and
    SOL from 2026-11-29, the others from 2026-12-07, to 2026-12-26). The days lie in the lockbox and in F1's and F2's
    forward time: only opens, lows and the reference closes are read and **no return is computed**. S1's rule on spot gives
    the fills; beside them every **touch**, an hour and level whose bid spot's low reached, also with the slot
    taken. Per touch the daily answer (step 4 with the daily candle) against the minutes: did Hyperliquid's low reach the
    scaled bid in that hour, and did it reach a bid set on its own last close, as F1 sets it? And step 5 from the minutes
    against the candles.

## The reading, fixed now

In this order:

- **worse at the venue**, if one holds: surely missed at least **10 %** of the covered fills; or the change in net at or below
  **-10 bps** a fill (about a sixth of the pooled 58); or a **liquidation at 2x**, at 9 or 20 bps, in the low hour version;
- **carries over**, if all hold: surely missed at most **5 %** of the covered fills and at most **10 %** of the tested ones;
  the change above **-5 bps**; no liquidation at 1x or 2x in either version; and the method's check does not speak against
  it: of the touches the daily low calls reached, the minutes deny at most **10 %** (with fewer than 20 such touches the
  check decides nothing, and the result says so);
- **cannot be told from daily lows** otherwise.

The second program, which shares no code with the study, must give the same table (fills covered, missed and tested, depths,
funding, change, the accounts' lowest ratio, worst drop and liquidations; within 1e-9), otherwise there is no result.

## Limits known now

- The basis is taken once a day. What moves between 00:00 and the fill counts as a difference in depth, while the rule at
  Hyperliquid would set its bid on Hyperliquid's own last close. The method's check shows how much that matters.
- Fills only Hyperliquid would have given are not in the stored set; step 5 counts the days they could come from.
- Take profits and exits stay spot's; only entries, lows and funding are measured.
- Candles are trade prices. Hyperliquid liquidates on its mark price and settles funding on its oracle's, built from several venues.
- In 2023 the perps were young and thin: a day's open can be a late first trade, its low a single print.

No reading proposes money, a level or a leverage. F1, F2, C1, their jobs, caps and judging dates stay as they are.
