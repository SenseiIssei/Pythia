# Upbit listing fade: matched control group and a late entry (pre-registration)

Registered 2026-12-24 and committed alone, before the study's code and before any return of a control. Context:
`results/upbit_listing_fade.md` (passed its seven rules, names two open holes: no control, an ideal entry),
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox
from 2026-07-01, not read), the readiness ladder (`lab.ops.ladder`). Code: `lab.experiments.upbit_fade_control`
(written after this file). Result: `results/upbit_fade_control.md` and `.json`. Nothing here may change once a number
exists. Paper only: no download, no account, key, order or book; nothing a live bot, a wallet or the engine reads
changes. No new rule for the short.

## Question

Is the fall after an Upbit won listing the listing's, or do coins of the same size fall against BTC in any week?

**What is known before writing.** The 95 event returns are known, one by one (mean +631 bps of N, t 3.10, funding
-294 bps for the coin, F at -9,591 and SENT at -7,920). **No return of any control is known.** The bar below was set
knowing the events, not the controls. With the events' own scatter (one standard error is about 200 bps) a difference
needs about +410 bps to reach t 2, so a true effect of 200 or 300 bps would most likely fail here: a fail says that
nothing is shown, not that nothing is there.

Looked at on 2026-12-24 before this text: the 95 stored returns computed again (equal to the stored ones), and dates,
tickers and volumes only: 80 to over 400 candidates an event, the fifth closest within a factor of 1.04 in volume at
the median and of 3.0 at worst (GMT, SOL and PEPE, listed at the top of the volume table); 73 events with a stored
spot bar at the close of d; weekend against weekday volume, to tell perps of stocks and metals from coins.

## Data (all stored, read only)

Events: `results/upbit_listing_fade_events.csv` as committed, status event, 95. Costs (40 bps of N), funding, the hold
of 7 days, the exit of a perp that stops trading and the BTC leg are `lab.experiments.upbit_listing_fade`'s, imported.
Bars and funding: `<data>/hist/binance_um` (daily, delisted perps included). Late entry: `<data>/hist/binance_spot/
klines_1h`. Everything from 2026-07-01 00:00 UTC on is cut on loading. The 53 later markets stay unread: only their
listing days, already in the committed table, are used, to keep their coins out of the controls.

## Candidates (both controls)

For an event of day d, every stored Binance USDT perp that
1. passes the events' own check at d: first bar on or before d - 30, a bar with volume on every day from d - 30 to d,
   no open more than 1.5 times above or below the close before it (`upbit_listing_fade.broken`);
2. has a stored funding settlement within day d;
3. belongs to no coin whose won market opened from d - 30 to d + 30, both ends included (every row of the table,
   left out and later ones too; the renamed coins' old tickers MATIC, GAL and OM with them). This keeps out the event's
   own coin and the other events of the same days;
4. is not pegged: `universe.NOT_COINS` and the first study's list;
5. is BTC's perp (the other leg) in no case, and no index or perp of a stock, fund, metal or energy, which follow a
   price outside crypto. By hand, those old enough by 2026-06-16: BTCDOM, DEFI, FOOTBALL, BLUEBIRD; XAU, XAG, XPT, XPD,
   COPPER, BZ, CL, NATGAS; TSLA, INTC, HOOD, PLTR, COIN, CRCL, MSTR, AMZN, EWY, EWJ, PAYP, NVDA, GOOGL, META, TSM, AAPL,
   QQQ, SPY, MU, SNDK, AVGO, BABA, MSFT, AMD, USAR, QCOM, MRVL, LITE, DIS, CSCO, ORCL, UBER, HD, SOXL.

**Look-ahead, in the sample choice only.** Point 3 uses listing days up to 30 days after d, which nobody knew at d. It
decides which coins serve as a control, never a trade; a coin about to be listed is no clean control. Everything else
looks at d and before. Coins Upbit removed before 2026-10-21 are missing from its list, so a few controls may have had
a won listing nobody can see here. Coins already in Upbit for longer stay in: the question is the opening.

## Control A (judged)

The 5 candidates whose median daily quote volume over d - 30 to d - 1 is closest to the event perp's, by the absolute
log of the ratio. **Ties**: the ticker first in the alphabet. Nothing is drawn at random in the choice; the only seed is
the month bootstrap's, 0. Each is traded as the event: short from the close of d to the close of d + 7, long BTC, 40 bps,
its own funding. The mean of the five nets is the event's control. The number per event is **event net minus control
net**; costs and the BTC leg cancel unless a perp stops trading. A control may serve several events. With fewer than 5
candidates for any event the run stops.

## Control B (reported, not judged)

The same candidates, matched also on the return of day d (close over the close before, minus BTC's): the 5 with the
smallest sqrt(x^2 + y^2), x the log volume ratio and y the difference of those returns, each over its standard deviation
across the event's candidates; same tie rule. It shows whether any coin that jumped that day falls as much, that is,
whether the listing or the jump pays. How close the match is (day d's return of events and controls) stands beside it:
where no other coin jumped as far, B is matched too low and says less.

## Late entry (reported)

The events whose coin has a stored Binance spot 1h bar with volume for 23:00 to 24:00 of d and for 00:00 to 01:00 of
d + 1, and whose spot close at the end of d lies within 1.5 times the perp's (multiplied contracts converted). Short the
coin and long BTC at spot prices from the close of the 00:00 to 01:00 hour, against the same events from the daily close,
also at spot prices; both out at the spot close of d + 7 (the last hour with volume if it stops). Funding is the perps',
settlements after each entry, on the spot's last daily close over the entry; 40 bps. Every event left out is named with
its reason. F had no spot market on Binance on its day, so the worst event is not in this subset; its level says
little, only the difference between the two entries counts.

## What is reported

First the check: all 95 events within 1e-9 of the stored returns, or the run stops before any control. Then the
difference event minus control A: mean, median, share above 0, t, the 5 % bound of the bootstrap over calendar months of
d (10,000 draws, seed 0), both halves (as in the first study), the reachable subset, without the three best events (the
three largest differences). Funding apart: event, control and difference split into coin, BTC, funding and costs, and the
difference without funding. The same table for B. Controls that stopped trading, that opened more than 1.5 times away
from the close before inside the hold (a ticker handed over; they stay in, with a line without them), and days of a hold
without a settlement are counted. Beside it, judging nothing: by year and R6's window.

## Reading rule

**Pass** only if, for event minus control A over all 95 events, all hold:
1. mean above 150 bps;
2. t above 2;
3. the 5 % bound of the month bootstrap above 0;
4. both halves' means above 0.

On a pass the report lists what a paper book's own registration must fix (venue prices, the margin for a tripling, the
entry time) for the owner's yes or no; no book is built here. On a fail the listing adds nothing shown, and the idea
ends. Control B and the late entry change the verdict in neither direction.

## Trials

One trial, `hand:upbit_fade_control:diff`, family hand, registered in R5 before the numbers (the run's registry copy)
and declared in `lab.ops.trial_audit`. Control B, the late entry, the halves and the subsets are readings of the same
rule and pick nothing.

No number.
