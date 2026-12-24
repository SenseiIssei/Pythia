# Fading a Korean turnover spike: short the perp for a week, hedged with BTC (pre-registration)

Registered 2026-12-24 and committed alone, before the study's code, its event table and any forward return. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox
from 2026-07-01, not read), the readiness ladder (`lab.ops.ladder`). Code: `lab.experiments.korea_volume_fade`
(written after this file). Event table: `results/korea_volume_fade_events.csv` (committed before the run). Result:
`results/korea_volume_fade.md` and `.json`. Nothing here may change once a number exists. Paper only: no download, no
account, key, order or book; nothing a live bot, a wallet or the engine reads changes.

## Question

Does a coin fall against BTC in the week after its won turnover on Upbit exploded and rivalled the turnover of its
Binance perp, by enough to pay for the trade, and by more than any coin that rose as much?

**Why it should exist and who pays.** When Upbit's turnover in a coin rivals its perp's, late Korean retail buyers set
the price. Earlier holders sell to them, and those late buyers pay over the following week.

**What was known before writing.** This is not an independent idea:
- `results/upbit_listing_fade.md` and `results/upbit_fade_control.md` are the same story at its strongest moment and
  passed (95 events, +631 bps, t 3.10; against controls +712, t 3.40). The sign, the hold, the costs and the hedge here
  are chosen knowing that.
- **`results/kr_premium_xs.md` makes a failure likely.** It ranks coins by their Korean premium: rank IC t -2.66, but
  its long/short on perps lost 14 % a year out of sample. An effect that ranks coins and still does not pay for its
  trades is the expected outcome here too.
- `taker_imbalance_xs` uses the perps' taker flow, `attention_wiki` page views. None uses Korean turnover or single
  events.
- Shorting a coin that has just jumped is the trade in which one squeeze eats many wins: in the listing study F
  tripled inside the hold.

Looked at before this text: turnover, tickers and prices up to day d only. The director counted about 400 events in 55
months at these limits; a count for this text (stored won rate, the rules below without the ticker clash) gives 391 in
126 coins, on 286 days in 55 months: 86 in 2021, 18 in 2022, 27 in 2023, 81 in 2024, 90 in 2025, 89 in 2026. The
control pool was counted the same way: at least 137 coin-days a quarter, and at the median the five nearest lie within
0.03 points of the event's gain. No price after d and no return of any event or control was computed.

## Data (all stored, read only)

- **Won turnover and close**: `<data>/flow/upbit_krw_1d.parquet` (`value_krw`). The Upbit day runs 00:00 to 24:00 UTC,
  as Binance's.
- **USD/KRW**: `<data>/flow/fx_usdkrw.parquet`, the last ECB rate on or before the day.
- **Perps**: Binance USD-M daily bars and funding, `<data>/hist/binance_um/klines_1d` and `funding`, delisted perps
  included. Their quote volume is taken as USD.
- **Venues**: `<data>/free/perps_all`, as in the listing study. **Listing days**: the committed
  `results/upbit_listing_fade_events.csv`.
- Everything from 2026-07-01 00:00 UTC on is cut on loading.

**Survivor bias.** Upbit serves only the markets it lists today. A coin it removed before 2026-10-21 is missing from the
events, however large its turnover was; it can also stand among the controls as not listed. Removed coins did badly at
some point, so the gap more likely hides wins of the short than losses; its size is unknown.

## Events

Day d (UTC) from 2021-01-01 to 2026-06-23, the last day whose exit lies by 2026-06-30. A market is an event on d if all
hold:
1. its first stored Upbit day is on or before d - 60, its perp's first bar on or before d - 30;
2. won turnover of d at least 5 billion KRW;
3. at least 5 times the median of its won turnover over d - 30 to d - 1;
4. won turnover in USD at least 0.5 times the perp's quote volume of d;
5. the perp's return of d (close over the close before) minus BTC's at least +10 points;
6. the ticker checks of `lab.experiments.upbit_listing_fade`, its functions: not pegged, not BTC, not one of the three
   renamed coins (POL, G, MANTRA), its own table of perp tickers and multiplied contracts, no day from d - 30 to d
   without a bar or volume, no open more than 1.5 times away from the close before it, Upbit's close in USD within 1.5
   times the perp's;
7. the coin's last event lies more than 14 days before d. Only events count for this, not days that failed a rule.

Everything looks at d and before and is known at the close of d. The table names every market-day that met 1 to 5 and
fell to 6 or 7, with the reason.

## The rule (one)

`lab.experiments.upbit_listing_fade`'s functions, unchanged:
- **Entry** at the daily close of d (24:00 UTC): short the coin's perp, long BTC's perp, equal notional N a leg.
- **Exit** at the close of d + 7, both legs. No stop. A perp that stops trading inside leaves at its last close with
  volume, BTC on the same day; counted.
- **Return on N**: -(coin's return) + BTC's return + the coin's funding received - BTC's funding paid - costs.
- **Costs**: 40 bps of N for the round trip of the pair; stress 80 bps.

## Control

It separates "Korea" from "any pump reverts". A control is a coin-day (s, c) with
1. c in the same calendar quarter as d, by 2026-06-23; the perp's return of c minus BTC's at least +10 points;
2. `lab.experiments.upbit_fade_control.candidates` on day c, unchanged: perp at least 30 days old and unbroken, a
   funding settlement within c, not BTC, not pegged, no perp of a stock, metal, energy or index, no won listing of the
   coin from c - 30 to c + 30;
3. Upbit does not list the coin on c, or its won turnover in USD is under 0.1 times the perp's quote volume of c. The
   renamed coins' old perps belong to their market. A coin whose Upbit close is more than 1.5 times away from the
   perp's is left out;
4. another coin than the event's.

The event's control is the **5** nearest by the absolute difference of those returns, at most one day a coin (its
nearest), ties by the earlier day, then by ticker; five as in `upbit_fade_control`. Each is traded from its own day c by
the same rule; the mean of the five nets is the control. A coin-day may serve several events. With fewer than 5 for any
event the run stops.

**Look-ahead, in the sample choice only.** A quarter reaches past d, and listing days up to 30 days after c are used.
Both decide which coin-days serve as a control, never a trade.

## What is reported

Mean, median, share won; **t with days clustered**: the mean over sqrt(G / (G - 1) x sum over days of (sum of the day's
deviations from the mean)^2) / n, G the number of days with an event; the 5 % bound of the listing study's bootstrap
over calendar months of d (10,000 draws, seed 0); both halves (events in order of d, cut at half their number, events of
one day kept together in the first); by year and R6's window; funding apart (coin, BTC, both fundings, costs, and the
mean without funding); the worst event and the highest price against a short inside the hold; without the three best;
the subset whose perp was live on Hyperliquid or Kraken Futures at the close of d. The same for the control and for
event minus control, its days and months the event's. How close the gains match, and controls that stopped trading.

Overlap with the 95 listing events: a market is at least 60 days old here, so no event is one of them. Counted are
events in the same coins and events whose hold overlaps in time with the hold of any of the 95, each with the mean of
the rest.

Holds of 7 days overlap across days, which the clustering by day does not see; the bootstrap over months is the check
for that.

## Reading rule

**Pass** only if all hold, at 40 bps unless said otherwise:
1. at least 200 events;
2. mean net above 100 bps;
3. t with days clustered above 3 (the registry holds over 8,000 trials);
4. the 5 % bound of the month bootstrap above 0;
5. both halves' means above 0;
6. the mean at 80 bps above 0;
7. the mean of event minus control above 0, and the 5 % bound of its month bootstrap above 0.

A pass only proposes a registration for a paper book. A fail ends the idea with no second threshold, hold or control.

## Trials

One trial, `hand:korea_volume_fade:rule`, family hand, registered in R5 before the numbers (the run's registry copy)
and declared in `lab.ops.trial_audit`. No grid. The stress, the control, the halves and the subsets are readings of the
same rule and pick nothing.

No number.
