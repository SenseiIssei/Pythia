# Fading Upbit won listings: short the existing perp from the day after, hedged with BTC (pre-registration)

Registered 2026-12-23 and committed alone, before the study's code, its event table and any return. Context:
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox
from 2026-07-01, not read), the readiness ladder (`lab.ops.ladder`). Code: `lab.experiments.upbit_listing_fade`
(written after this file). Event table: `results/upbit_listing_fade_events.csv` (committed before the run). Result:
`results/upbit_listing_fade.md` and `.json`. Nothing here may change once a number exists. Paper only: no download, no
account, key, order or book; nothing a live bot, a wallet or the engine reads changes.

## Question

Does a coin that already has a perp fall against BTC in the week after Upbit opens a won market for it, by enough to
pay for the trade?

**Why it should exist and who pays.** A won listing gives Korean retail buyers access to the coin for the first time.
They buy in the first hours, earlier holders sell into that demand, and the buyers of the first day pay.

**What was known before writing.** This is not an independent idea:
- `results/listings.md` (W6) tested buying after Coinbase and Kraken listings and lost 2.8 % against BTC in 3 days out
  of sample (3.4 % in 7 days, its band up to +0.9 %). It never tested the short and never looked at Upbit. The sign
  here is chosen knowing that.
- `results/hl_listing_short_n3.md` shorted brand new perps and was squeezed (held 7 days: -26 bps). Here the perp must
  be at least 30 days old.
- `results/kr_premium_xs.md` ranks coins by their Korean premium (a high premium goes with lower returns) and has no
  events.

Looked at on 2026-12-23 before this text: dates, tickers and volumes only (first days of the markets and perps, days
without volume, the venues' listing files). No price and no return of any event was computed. The task's own count
found about 89 events from 2021 to 2026-06-20.

## Data (all stored, read only)

- **Listing days**: the first stored day of each market in `<data>/flow/upbit_krw_1d.parquet`. The Upbit day runs
  00:00 to 24:00 UTC, as Binance's.
- **Perps**: Binance USD-M daily bars and funding, `<data>/hist/binance_um/klines_1d` and `funding`, delisted perps
  included.
- **USD/KRW**: `<data>/flow/fx_usdkrw.parquet`, the last ECB rate on or before the day; for the ticker check only.
- **Venues**: `<data>/free/perps_all/hyperliquid/listings.json` (first funding day) and `kraken_futures/listings.json`
  (opening time).
- Bars and funding from 2026-07-01 00:00 UTC on are cut on loading.

Upbit's API lists only today's markets. A coin it removed before 2026-10-21 is missing, a coin it renamed keeps its
history under the new name. Coins that were removed later did badly at some point, so the gap more likely hides wins of
the short than losses; its size is unknown. The store holds won markets only, so a coin that had traded in Upbit's BTC
market before cannot be told from a new one. If that turns out otherwise it is flagged, else the result says it cannot
be shown.

## Events

Listing day d is the first day of the won market, in UTC. The judged window is d from 2021-01-01 (as the task's count)
to 2026-06-23, the last day whose exit lies by 2026-06-30. Later markets are only counted. The four markets of 2020 that
would qualify by their dates (VET, XTZ, LINK, DOT) are shown as a line beside, not judged. That start is not a blind
choice: LINK's rally of August 2020 is public knowledge and would hurt the short.

A market is left out for the first of these reasons that applies, and the table names each one:
1. **pegged**: a stablecoin or gold token (USDT, USDC, USD1, USDE, USDS, XAUT).
2. **renamed or migrated**: the token took over another ticker's market or perp and today's ticker had no perp on day
   d. By hand: POL (MATIC), G (GAL), MANTRA (OM). They are not traded through the old ticker. A coin renamed before
   Upbit listed it stays in when its new perp is old enough (RENDER).
3. **no perp**: no USDT perp of that coin on Binance. Multiplied contracts count (1000PEPE), and three coins under
   another ticker: BEAM as BEAMX, RAY as RAYSOL (RAYUSDT has been dead since 2022), MET2 as MET.
4. **perp under 30 days old**: its first bar is later than d - 30.
5. **perp dead or reused**: a day from d - 30 to d without a bar or without volume, or an open more than 1.5 times above
   or below the close before it (a ticker handed to another coin).
6. **ticker clash**: on day d Upbit's close in USD is more than 1.5 times above or below the perp's close.

These look at d and the 30 days before it, never after. A perp that opened before its token (Binance's pre-market
contracts) counts by its own age like any other.

## The rule (one)

- **Entry** at the daily close of d (24:00 UTC): short the coin's perp, long BTC's perp, equal notional N a leg.
- **Exit** at the close of d + 7, both legs. No stop. If the perp stops trading inside, at its last close with volume,
  BTC on the same day; counted.
- **Return on N**: -(exit / entry - 1) of the coin + (exit / entry - 1) of BTC + the coin's funding received - BTC's
  funding paid - costs.
- **Funding**: every settlement after the entry close up to the exit close, its rate times the last daily close over
  the entry close (the notional moves with the price). Positive rates pay the short.
- **Costs**: 40 bps of N for the round trip of the pair, all four fills together; stress 80 bps.

## What is reported

Mean, median, share won, t (mean over sd / sqrt(n)); the 5 % bound of a bootstrap over calendar months of d (10,000
draws, seed 0, months drawn with replacement, all their events pooled); both halves (events in order of d, cut at half
their number, events of one day kept together in the first); the mean without the three best events; the subset whose
perp was live on Hyperliquid or Kraken Futures at the close of d; the worst event and the highest price against a short
inside the hold; the split into coin, BTC, funding and costs. Beside it, judging nothing: by year, by R6's window, with
the four events of 2020.

## Reading rule

**Pass** only if all hold, at 40 bps unless said otherwise:
1. at least 60 events;
2. mean net above 150 bps;
3. t above 2;
4. the 5 % bound of the month bootstrap above 0;
5. both halves' means above 0;
6. the mean at 80 bps above 0;
7. the reachable subset's mean above 0.

A pass proposes a paper book with its own registration, nothing more; t above 2 is no correction for the registry's
trials, so a pass would be said with the pool's size next to it. A fail ends the idea without a second variant.

## Trials

One trial, `hand:upbit_listing_fade:rule`, family hand, registered in R5 before the numbers (the run's registry copy)
and declared in `lab.ops.trial_audit`. The stress, the halves, the subsets and the views beside are readings of the same
rule and pick nothing.

No number.
