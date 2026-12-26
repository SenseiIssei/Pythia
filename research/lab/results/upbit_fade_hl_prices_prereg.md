# The Upbit fade's Hyperliquid events at the venue's own prices and funding: pre-registration

Registered **2026-12-26** and committed alone, before the code and before any return of these events on Hyperliquid's
prices. Context: `results/upbit_listing_fade.md` (95 events at Binance's prices, +631 bps, t 3.10),
`results/upbit_fade_prereg.md` (the paper book `lab.paper.upbit_fade`), `results/review_2026-10-27.md` (sections 2 and 3),
R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation
2024-01-01 to 2026-06-30, lockbox from 2026-07-01), the readiness ladder (`lab.ops.ladder`). Code, written after this
file: `lab.experiments.upbit_fade_hl_prices`, a second program `lab.experiments.upbit_fade_hl_prices_check`. Write-up:
`results/upbit_fade_hl_prices.md` and `.json`.

**0 trials.** The rule, its 7 days, the events and both cost levels are fixed elsewhere; nothing is searched or picked. Declared in `lab.ops.trial_audit`.

## Said openly

**This is a measurement and no new evidence.** The 49 events and their Binance returns are known (+660 bps at 40 bps,
t 3.17, worst BIGTIME -38.2 %), and a perp's price on two venues is nearly the same number. A mean above 0 here says
that the study's return was there on the venue the book trades, not that the rule has an edge. The t is a description.

**Looked at before writing**: of Hyperliquid's stored data only names, dates and counts, no price and no rate. All 49
coins have a perp in the store, with a candle and volume on each of the 7 days held and 168 of 168 hourly settlements;
Bitcoin's settlements lack at least one hour somewhere since 2023-10. By volume two events will drop out: MINA (volume
on 1 of its 31 days) and SYRUP (30 of 31). Whether the price rules drop more is not known.

## Data

- **Events**: the rows of `results/upbit_listing_fade_events.csv` with status `event` and `hyperliquid` yes, 49. The 53
  markets with status `unread` are not read, here or on Hyperliquid.
- **Prices**: `<data>/free/hl_perps_1d/candles.parquet` (daily, UTC), the event coins and BTC only. The coin's name maps
  as the book does it (`upbit_fade.hl_of`: kPEPE for PEPE, MET for MET2).
- **Funding**: `<data>/free/perps_all/hyperliquid/funding/<coin>.parquet`, hourly.
- Nothing from 2026-07-01 00:00 UTC on is read; the last event (2026-06-16) exits at the close of 2026-06-23.

## Steps, fixed now

1. **The Binance returns come back first.** `upbit_listing_fade.trade` on the 49 events must give each stored field of
   `results/upbit_listing_fade.json` again (within 1e-12, a double's rounding). Otherwise the run stops before it reads
   a Hyperliquid price.
2. **Eligibility** as `results/upbit_fade_prereg.md` section 1 states it, on Hyperliquid's candles: a candle with volume
   above 0 on each of the 31 days d - 30 to d, and no open more than 1.5 times above or below the close before it. The
   ticker clash too: Upbit's close of d in USD (the event table's ratio) against Hyperliquid's close of d, for the mark
   at the entry, more than 1.5 times apart leaves it out. The other rules of that section (not pegged, not renamed, a
   Binance perp 30 days old) hold for every event of the table. Each event that drops out is listed with its reason
   and gets no return.
3. **The trade**: short the coin, long BTC, N each, from the close of d to the close of d + 7, both on Hyperliquid's
   daily closes. A perp without volume before d + 7 ends at its last close with volume, as in the study.
4. **Funding** of both legs: every hourly settlement after the close of d up to and with the close of d + 7, each rate on the
   leg's moving notional, N times the last daily close before the settlement over the entry's (the study's
   convention; the store has no hourly candles of these days). A missing settlement is filled with the mean of the
   ones there and counted (the book's rule). Beside it, not judged: the same sum on the close of the settlement's own
   day, which shows how much the daily steps can matter.
5. **Costs**, flat on N: **40 bps** (the study's, judged) and **26 bps**, the upper end of the 22 to 26 bps a round trip of
   the pair that `results/upbit_fade_prereg.md` section 1 measured (4 fills at 4.5 bps, plus the walk of 50 USD
   through the recorded books of 71 Hyperliquid perps, 2026-12-18 to 12-24). At 22 bps every number is 4 bps higher.
6. **The margin of 3.2 N**: for each day held, high / entry - 1, plus the most funding the short had paid net at any hour up to the
   end of that day, plus the maintenance margin at the smallest leverage limit, 3 (high / entry / 6; the
   limits of those days are not stored, a higher one needs less). At or above 3.2 on any day: a liquidation was
   possible. Daily highs say whether, not at which hour. Such an event is named and its return stays as computed.
7. **The difference to Binance**, per event at 40 bps: coin price, BTC price, the coin's funding and BTC's funding,
   which add up to it exactly. For the means: the used events' mean on Hyperliquid less the Binance mean of all 49
   is those four parts' means plus the missing events' part (the Binance mean of the used events less that of
   all 49, split over the missing ones). The **five largest differences** by absolute size are named with their largest part.
8. **A reference for the forward report**, in the json only: at 26 bps (the book's net has measured costs) and at
   40 bps (the book's flat line beside it) the mean, the standard deviation, and for 5, 10, 20 and 40 events the 5 and 95 %
   points of their mean, by a bootstrap over the calendar months of d: 10,000 draws, seed 0; a draw starts at an event
   drawn at random, takes the rest of its month in order and then whole months drawn at random until k events are
   there, so every position has the events' own mean. The book and its judging rule do not change, and a forward
   mean inside or outside the range decides nothing.

## The reading, fixed now

On the used events at 40 bps, M the mean on Hyperliquid and B the Binance mean **of the same events**:

- **carries over**: M above 150 bps and at most 200 bps away from B, in either direction;
- **weaker on the venue**: M above 0, but one of the two fails (if only because M is more than 200 bps *higher*, the
  text says so; the label stays);
- **does not carry over**: M at 0 or below. Then the result proposes that the owner reconsiders the book. It changes
  nothing itself.

The second program, which does not import the study, must give the same events, returns and margin peaks (within
1e-9); otherwise there is no result.

## Limits known now

- Candles are **trade prices, not marks**. Hyperliquid liquidates and settles funding on its mark and oracle prices.
- The book enters at **00:30 UTC on d + 1** and leaves at 00:30 on d + 8, this measurement at 00:00.
- On quiet days a candle rests on few trades: its close can be hours old, its high a single print.
- The costs are flat and measured in December 2026, not in the days after these listings.
- The events are survivors of Upbit's market list of 2026-10-21, as in the study.

Nothing a live bot, a wallet, the engine or the paper book reads changes: not `lab/paper/upbit_fade.py`, no job, no
catalog entry.
