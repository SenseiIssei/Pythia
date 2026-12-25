# Fading Coinbase listings: short the existing perp for a week, hedged with BTC (pre-registration)

Registered 2026-12-25 and committed alone, before the study's code, its event table and any return. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox
from 2026-07-01, not read), the readiness ladder (`lab.ops.ladder`). Code: `lab.experiments.coinbase_listing_fade`
(written after this file). Event table: `results/coinbase_listing_fade_events.csv` (committed before the run). Result:
`results/coinbase_listing_fade.md` and `.json`. Nothing here may change once a number exists. Paper only: no download,
no account, key, order or book; nothing a live bot, a wallet or the engine reads changes.

## Question

Does a coin that already has a perp fall against BTC in the week after Coinbase lists it, by enough to pay for the
trade? It is `lab.experiments.upbit_listing_fade`'s trade, unchanged, on another exchange's listings.

**Why it should exist and who pays.** A listing opens the coin to new retail buyers. Earlier holders sell into that
demand, and the first buyers pay.

**What was known before writing. The sign is no discovery of this study:**
- `results/cb_listing_t7.md` (T7), the same listings: 406 coins fell 8.8 % behind Coinbase's older coins in the 30 days
  from the close of the first full day, 5.5 % in 7 days (t -3.41). It is a filter, most of its coins had no perp.
- `results/listings.md` (W6), family B: buying a coin already on Binance for 30 days, one hour after its Coinbase or
  Kraken listing, lost 3.1 % against BTC in 7 days in sample and 3.4 % out of sample (band -7.4 % to +0.9 %), net of
  70 bps. 141 of its events are Coinbase listings, and most events here are among them. Both had made the sign known.
- `results/upbit_listing_fade.md` and `results/upbit_fade_control.md` passed on 95 Upbit events (+631 bps, t 3.10).

So this is no independent test of whether listed coins fall. **New here**: the short with its funding, the BTC hedge,
the tail, the costs, only coins with a living perp, and the share that Upbit's listings do not explain.

**What a fail would mean.** The Upbit events had a standard error of about 200 bps. With the same scatter t above 3
needs a mean of about 600 bps, while W6 suggests 200 to 300 before funding. An effect of W6's size would most likely
fail: a fail says that this trade is not shown to pay, not that listed coins do not fall.

Looked at on 2026-12-25 before this text: dates, tickers and days without volume only. No return of any event was
computed. While looking for the columns of `cb_listing_t7.json` two of its records were printed with their stored
returns: 00, which has no perp, and 1INCH (L 2021-04-09, an event here: 3.7 % behind the older coins after 7 days, 14 %
ahead of BTC after 30). Nothing below was chosen by them; the other events' stored returns were not looked at.

## Data (all stored, read only)

- **Listings**: coin and L of the 406 events in `results/cb_listing_t7.json`, nothing else of it. Its products were
  fetched on 2026-12-09, delisted ones included; products Coinbase dropped from its list are missing. T7 left out
  stablecoins, gold and wrapped coins, new tickers of a coin already traded there, and listings after 2026-05-30.
- **Perps**: Binance USD-M daily bars and funding, `<data>/hist/binance_um/klines_1d` and `funding`, delisted perps
  included. **Upbit's listing days**: the first stored day of each won market, `<data>/flow/upbit_krw_1d.parquet`.
  **Venues**: `<data>/free/perps_all`, as in the Upbit study.
- Bars and funding from 2026-07-01 00:00 UTC on are cut on loading.

**How L is defined, checked in the code of T7**: the first UTC day whose daily candle has a volume above 0. So at least
one trade lies before the close of L (24:00 UTC), and that close lies after trading opened. It is the entry, as the
close of the listing day was on Upbit. (T7 itself entered a day later, at the close of L + 1.) A listing opens within
the day, so the entry comes 0 to 24 hours after the first trade.

## Events

d = L. A listing is left out for the first of these reasons that applies; the table names each one:
1. **pegged**, 2. **renamed or migrated**: `upbit_listing_fade`'s lists.
3. **ticker clash**: the perp of that name follows something else. No Coinbase price is stored, so the Upbit study's
   check on the price of d is not possible. By hand instead, from what the tickers stand for: META (MetaDAO; the perp is
   the stock of Meta Platforms) and AI (Gensyn; the perp was Sleepless AI's, Gensyn's is AIGENSYN).
4. **no perp**: none of that coin among the stored USDT perps (`upbit_listing_fade.symbols_of`: multiplied contracts and
   its three other tickers). Coinbase trades three coins under a name of its own: JUPITER is JUP, COSMOSDYDX is DYDX
   (both from `m4_coinbase.BINANCE`), ZETACHAIN is ZETA. WLUNA, a wrapped coin, is not traded through LUNA's perp.
5. **perp under 30 days old**: its first bar is later than d - 30.
6. **perp dead or reused**: `upbit_listing_fade.broken`, a day from d - 30 to d without a bar or volume, or an open more
   than 1.5 times away from the close before. The store lacks 2022-04-01 and 04-02 for many perps, which costs ROSE and
   GMT; the rule stays as it is and nothing is fetched.

These look at d and before. By dates 104 events should remain, on more than 80 days.

**Beside Upbit.** The table holds each coin's first won day on Upbit (POL's for MATIC). An event is **apart from Upbit**
if that day is missing or more than 30 days before or after d. Days after d are used here: this sorts events for one
condition and never decides a trade. Markets Upbit removed before 2026-10-21 cannot be seen.

## The rule (one)

`lab.experiments.upbit_listing_fade.trade`, imported:
- **Entry** at the daily close of d: short the coin's perp, long BTC's perp, equal notional N a leg.
- **Exit** at the close of d + 7, both legs, or at the perp's last close with volume, BTC on the same day. No stop.
- **Return on N**: -(coin's return) + BTC's return + the coin's funding received - BTC's funding paid - costs, every
  settlement after the entry up to the exit on the last daily close over the entry close.
- **Costs**: 40 bps of N for the round trip of the pair; stress 80 bps. If a perp of an event has no funding at all the
  run stops.

## Reading rule

**Pass** only if all hold, at 40 bps unless said otherwise:
1. at least 60 events;
2. mean net above 150 bps;
3. t above 3, the events of one day as one cluster (`korea_volume_fade.clustered_t`);
4. the 5 % bound of the bootstrap over calendar months of d above 0 (10,000 draws, seed 0, the Upbit study's);
5. both halves' means above 0 (in order of d, cut at half the number, one day's events together in the first);
6. the mean at 80 bps above 0;
7. the mean of the events apart from Upbit above 0, their count shown.

A pass proposes a paper registration to the owner, nothing more, and is said with the pool's size next to it. A fail
ends the idea: no other holding time, no other venue, no second variant.

## Beside, judging nothing

- **Matched controls**: `upbit_fade_control`'s A (the 5 perps closest in median volume over d - 30 to d - 1) and B (on
  the return of day d too), its candidates and tie rule, traded as the event. A candidate's coin has no listing on
  Upbit **or Coinbase** within 30 days either side of d. Event minus control for all events.
- Each year; R6's windows; without the three best; without funding; the events near an Upbit listing.
- The coins whose perp was live on Hyperliquid or Kraken Futures at the close of d.
- The worst event, the highest price against the short, the split into coin, BTC, funding and costs, perps that
  stopped trading, days held without a stored settlement.

## Checks after the run

A second small program recomputes every trade, the mean and the clustered t from the raw files without importing the
study. It also compares the perp's return from the close of L + 1 to L + 31 with the coin's own
Coinbase return stored by T7: a large gap would show a perp of another coin. Such an event is named, with the result
without it beside; the verdict stays that of the registered table.

## Trials

One trial, `hand:coinbase_listing_fade:rule`, family hand, registered in R5 before the numbers (the run's registry copy)
and declared in `lab.ops.trial_audit`. The stress, the halves, the subsets, the controls and the views beside are
readings of the same rule and pick nothing.

No number.
