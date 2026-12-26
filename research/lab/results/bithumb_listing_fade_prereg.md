# Fading Bithumb won listings: the Upbit rule on independent events (pre-registration)

Registered 2026-12-26 and committed alone, before the study's code, its event table and any return. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox
from 2026-07-01, not read), the readiness ladder (`lab.ops.ladder`). Code: `lab.experiments.bithumb_listing_fade`
(written after this file). Event table: `results/bithumb_listing_fade_events.csv` (committed before the run). Result:
`results/bithumb_listing_fade.md` and `.json`. Nothing here may change once a number exists. Paper only: no download,
no account, key, order or book; nothing a live bot, a wallet or the engine reads changes.

## Question

Does the Upbit listing fade hold on Bithumb's won listings that are not near an Upbit listing? A won listing brings
Korean retail buyers, earlier holders sell to them, the first day's buyers pay. The trade is
`lab.experiments.upbit_listing_fade`'s, unchanged; the events are others.

**What was known before writing**
- `results/upbit_listing_fade.md`: 95 events, +631 bps, t 3.10. `results/upbit_fade_control.md`: +712 bps against
  perps of the same size, t 3.40. The rule and its sign come from there.
- `results/coinbase_listing_fade.md`: the same trade on Coinbase's listings failed (+187 bps, clustered t 0.59, GALA
  alone cost 233 % of N). `results/korea_volume_fade.md`: a short after a jump in Upbit's won turnover failed its t of
  3 (2.63).
- `reports/bithumb/latest.md` and its `.json`: 116 independent events with their coins and days, an upper bound.

**How independent.** Other days, another exchange. Not everything is new: a coin may have been an event on Upbit in
another month, and some of these perps served as controls or as Coinbase events in the same weeks.

Looked at on 2026-12-26 before this text: that report's dates and tickers, the first days and names of Bithumb's
markets, Upbit's first days, the first and last days of about 25 perps. No Bithumb price, no price of a perp and no
return.

## Data (all stored, read only)

- **Listing days**: `<data>/free/bithumb/candles_1d.parquet`, `lab.collect.bithumb.listings`: a market's first stored
  day. D is the Korean date. Its candle runs from 15:00 UTC of D - 1 to 15:00 UTC of D.
- **Upbit's listing days**: the first stored day of each won market in `<data>/flow/upbit_krw_1d.parquet`.
- **Perps**: Binance USD-M daily bars and funding, `<data>/hist/binance_um`, delisted perps included. **USD/KRW** and
  the **venues** (`<data>/free/perps_all`) as in the Upbit study.
- Bars and funding from 2026-07-01 00:00 UTC on are cut on loading. Later listings are counted and never traded.

**Bithumb's terms forbid passing its data on.** Its close of D is read in memory for the ticker check and written
nowhere. The event table, the result, its `.json` and the log hold dates, tickers and Binance based returns: no Bithumb
price, volume or price ratio, not even for a market left out as a clash.

## Events

Judged: D from 2021-01-01 to 2026-06-23. A listing is left out for the first of these reasons that applies, and the
table names each one:
1. **near an Upbit listing**: the coin's first won day on Upbit lies 30 days or less from D, before or after. Days
   after D are used here: this chooses the sample and is part of the registered set, never a trade signal.
2. **pegged**, 3. **renamed or migrated**: `upbit_listing_fade`'s lists.
4. **no perp**, 5. **perp under 30 days old**, 6. **perp dead or reused**: its code, unchanged.
7. **ticker clash**: Bithumb's close of D in USD more than 1.5 times above or below the perp's close of D, its check
   unchanged. The two closes lie 9 hours apart here, so a coin that moved that far in those hours is left out too; it
   is known at the entry. By hand as well, as in the Coinbase study: AI is Gensyn, the perp was Sleepless AI's.

**Names.** Four coins have another ticker on Upbit: MET is MET2, CLEAR is CPOOL, UP is UP2, WAXL is AXL. The collector
compares tickers, so it counts MET as independent though Upbit opened MET2 the same day. Two have another ticker as a
perp: RON is RONIN, WAXL is AXL (its perp opened later). The collector's count misses RON. This says which coin it is
and is no new exclusion. The Upbit study's own other tickers (BEAM, RAY) stay.

Bithumb's API lists today's markets only: coins it removed before 2026-12-24 are missing, and a coin Upbit removed
before 2026-10-21 looks independent and may not be. The store lacks 2022-04-01 and 04-02 for many perps, which can cost
an event of April 2022; nothing is fetched.

## The rule (one)

`upbit_listing_fade.trade`, imported:
- **Entry** at the UTC close of D, 9 hours after Bithumb's day D ended, so no look-ahead: short the coin's perp, long
  BTC's perp, equal notional N a leg.
- **Exit** at the close of D + 7, both legs, or at the perp's last close with volume, BTC on the same day. No stop.
- **Return on N**: -(coin's return) + BTC's return + the coin's funding received - BTC's funding paid - costs.
- **Costs**: 40 bps of N for the round trip of the pair, stress 80 bps. If a perp of an event has no funding at all the
  run stops.

## Controls

`upbit_fade_control`'s control A: the 5 perps closest in median quote volume over D - 30 to D - 1, its candidates, tie
rule and trade. A candidate's coin has no won listing on **either exchange** within 30 days before or after D. For
events of June 2026 that uses listing days of July, days only, as the Upbit control did: they keep a coin out of the
controls and nothing else. With fewer than 5 candidates for any event the run stops.

## Reading rule

**Pass** only if all hold, at 40 bps unless said otherwise:
1. at least 60 events;
2. mean net above 150 bps;
3. t above 2, the events of one day as one cluster (`korea_volume_fade.clustered_t`);
4. the 5 % bound of the bootstrap over calendar months of D above 0 (10,000 draws, seed 0);
5. both halves' means above 0 (in order of D, cut at half the number, one day's events together in the first);
6. the mean at 80 bps above 0;
7. the mean above the controls' mean (over events, each the mean of its five).

**Why 2 and not 3.** The Coinbase and turnover studies asked for 3 because they carried the idea to something new. Here
one rule, fixed and passed earlier, is tested once on new events, its sign given: nothing is chosen, so the usual bound
of a single test applies. It is no correction for the registry's trials, and a pass is said with the pool's size.

**Power.** With the Upbit events' scatter (sd about 1,988 bps) 110 events give a standard error near 190 bps. t above 2
then needs a mean of about 380 bps: a true effect of that size passes about every second time, a smaller one mostly
fails, one like Upbit's +631 passes about nine times in ten. One squeeze like GALA's costs more than 200 bps of the
mean. A fail says that the trade is not shown to pay here, not that these coins do not fall.

**What follows.** A pass proposes, and does not build, a separately registered extension of the forward book
`lab.paper.upbit_fade` to Bithumb events. A fail ends the idea: no other holding time, no other subset, no second
variant. The running Upbit book stays unchanged either way.

## Reported, judging nothing

- Mean, median, share won, t; the split into coin, BTC, funding and costs, and funding's share of the price gain; the
  worst event, the highest price against the short; without the three best events; without funding.
- Both halves, each year, R6's windows; event minus control A.
- The events whose perp was live on **Hyperliquid** at the close of D, and how many of them a year there were, by year
  and on average from 2024-01-01 to 2026-06-23.
- The events whose coin had been on Upbit for more than 30 days (won access was not new) and the others.
- Perps that stopped trading, days held without a stored settlement, the later listings as a count.

## Check after the run

A second program that does not import the study recomputes every event and control trade, the means, the clustered t and
each event's distance to Upbit's listing day from the raw files. A difference above 1e-9 is explained before anything is
said about the result.

## Trials

One trial, `hand:bithumb_listing_fade:rule`, family hand, registered in R5 before the numbers (the run's registry copy)
and declared in `lab.ops.trial_audit`. The stress, the halves, the subsets, the controls and the views beside are
readings of the same rule and pick nothing.

No number.
