# Polymarket coherence gaps: how often and how large, on the recorded books. Pre-registration

Registered 2026-12-01 and committed before the study's first number. While scoping I read the columns of one day's
book and live snapshot (`<data>/polymarket/books/`, `<data>/polymarket/live/`: one snapshot a day at about 05:15
UTC, 2,000 candidate markets with both books, 15 levels a side, from 2026-10-20), the panel's columns and decision
times (`<data>/polymarket/cache/panel.parquet`), the resolved set's columns, the keys of
`<data>/polymarket/forecasts/resolved.json`, the fee fields of one day's candidates and the questions of the
multi-market events of one day (to write the ladder rule below); no gap, cost or frequency was computed. Approved by
the owner on 2026-12-01 as one trial family, an exception to the Pflege und Messung rule. Context:
`results/polymarket_study.md` and `results/polymarket.md` (Y4), `results/review_2026-10-27.md` (sections 2 and 3),
R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31,
validation 2024-01-01 to 2026-06-30, lockbox from 2026-07-01; the recorded books are all in the lockbox period: this
study fits nothing and selects no strategy, it counts price inconsistencies on recorded books, as maker_c2 did; the
panel part is cut at 2026-06-30), the readiness ladder (`lab.ops.ladder`). Code: `lab.experiments.polymarket_coherence`
(written after this file). Result: `results/polymarket_coherence.md`. Nothing here may change once a number exists; a
change is a new registration.

PAPER ONLY: no order signing, no wallet, no key, no CLOB authentication, no new endpoint and no download. The study
reads files the lab already records; nothing a live bot, a wallet or the engine reads changes.

## Question

Polymarket's prices must hang together: the YES prices of an event's mutually exclusive outcomes sum to about 1, a
market's YES and NO to about 1, and nested markets ("reach 110k" inside "reach 100k") are ordered. How often, how
large and how lasting are the gaps that survive the cost of taking every leg at the ask, at 10, 50 and 100 USD?

## Data (read only)

- **Books**: `<data>/polymarket/books/<day>.parquet`, every day present at the run (from 2026-10-20), the ask
  levels (price, size) of the YES and of the NO token of each candidate market.
- **Live snapshot** of the same day and the same timestamp: event, neg_risk, question, outcome names, end date, fee
  rate and exponent, minimum size, and the list of the event's open markets with at least 1,000 USD of liquidity.
- **Outcomes**: `<data>/polymarket/forecasts/resolved.json` (markets the daily run forecast or held), else the
  resolved set `<data>/polymarket/resolved/markets/*.parquet`; a market in neither is pending.
- **Panel** (`results/polymarket_study.md`): the daily decision prices of the resolved sample, rows up to
  2026-06-30 only, with the resolved set's questions and outcome names.

## The three gap kinds and their legs

A unit is one structure on one snapshot day; the payoff is per set (one share of every leg).

1. **Exclusive event** (neg_risk events only, Polymarket's mutually exclusive kind), two directions:
   - **event_yes**: buy YES on every market of the event; payoff 1. Only events complete as recorded: at least 2
     markets and every market of the event in that day's live snapshot has a YES ask that day. A market under the
     snapshot's 1,000 USD liquidity floor cannot be seen; the resolution check shows how often the winner was outside.
   - **event_no**: buy NO on every recorded market of the event (k at least 2, any subset of the outcomes); payoff
     at least k - 1 whichever outcome wins (at most one wins). Adding a leg only adds 1 - ask, so all recorded
     markets are taken, no subset is searched.
2. **binary**: buy YES and NO of one market; payoff 1.
3. **nested**: two markets of one event whose questions are equal but for one number preceded by a direction phrase
   (and the same first outcome name): up phrases `reach`, `above`, `over`, `more than`, `greater than`, `at least`,
   `hit`, `exceed`, an `O/U` line whose first outcome is `Over`, a `Spread:` line (the value is minus the signed
   handicap); down phrases `dip to`, `below`, `under`, `less than`, `fall to`, `drop to`. Up: YES of the higher
   value implies YES of the lower one, so buy YES of the lower and NO of the higher; down: YES of the lower implies
   YES of the higher, buy YES of the higher and NO of the lower; payoff at least 1. Every pair of a ladder is a unit;
   date ladders ("by March", "by June") are not parsed.

## Executable price and cost

- **Price**: the asks of each leg from the recorded book, level by level. The fill of n sets walks every leg's asks
  at once; a set is bought while its marginal cost (the legs' current ask plus fee) is below the payoff after the
  haircut and the outlay stays within the capital C in {10, 50, 100} USD. Depth that runs out ends the walk.
- **Fees**: taker only, per leg and level `shares x rate x (p x (1 - p)) ^ exponent`, the market's fee schedule as
  Gamma gave it on the snapshot day (recorded in the live file), else the published category table
  (docs.polymarket.com, "Fees", read 2026-10, `lab.polymarket.markets.FEE_RATE`; geopolitics free). Makers pay
  none; no rebate is counted.
- **Minimum order**: every leg at least the market's minimum size (5 shares on every recorded candidate) and at
  least 1 USD (the CLOB refuses a marketable order under 1 USD, `lab.polymarket.book.MIN_USD`). When the walk stops
  below that, the smallest allowed n is filled through the whole walk; executable only when it fits C and the depth.
- **Settlement risk**: a haircut of 1 % of the gross payoff (a disputed or voided market resolves 50-50 or late;
  0.5 % of the 1,089,674 closed markets of Y4's universe did not resolve to one side). No interest on the capital
  held to the end is charged; the days to the end are shown.
- **Gross gap**: payoff minus the sum of the best asks of a set, in cents. **Net**: n x payoff x 0.99 minus the
  outlay (prices and fees), USD at C; positive and executable is a net gap.

## Measures (per kind, per C)

1. **Frequency**: units with a gross gap above 0 and with a net gap, per snapshot day (mean and median), and the
   distinct events with a net gap per week (calendar weeks from Monday, weeks with at least 5 snapshot days).
2. **Size**: the gross gap in cents (median, 90th percentile) and the net USD at C (median, 90th percentile, sum
   per day), and the net as a share of the outlay; the days to the end of the gap units.
3. **Duration**: snapshot to snapshot (a day apart): the share of a day's net gaps present on the next snapshot, the
   run length in snapshot days (median, max); a gap shorter than a day is seen once at most (stated).
4. **Depth**: the outlay a unit can take while the marginal set still pays (no capital limit, 15 levels), median
   and 90th percentile over the net gaps.
5. **Resolution**: for units whose legs all resolved, the share whose realised payoff per set is at least the
   payoff assumed (event_yes: one bought market won; event_no: at most one won; nested: not lower NO and higher YES
   both lost), over the net gaps and over every unit of the kind (the assumption itself).
6. **Panel** (descriptive, no ask so no cost): on the daily decision prices to 2026-06-30, the share of neg_risk
   event-days (at least 2 sampled markets) whose YES prices sum above 1 (impossible for a subset) and the share of
   ladder pair-days in the wrong order, with the size in cents; and among resolved neg_risk events the share with at
   most one sampled winner.

## Reading rule

Per kind at C = 50 USD (10 and 100 USD reported by the same rule):
- **worth a forward look** when (a) net gaps occur on at least 3 distinct events a week on average over the
  recorded weeks, (b) their median net is at least 5 USD at 50 USD capital (the owner's example), (c) at least 95 %
  of the resolved net gaps (at least 10) paid as assumed;
- else **not worth it at this size**, each missing condition named.
A "worth a forward look" proposes only more book snapshots a day for the kind (a record, no order, no wallet).
What a live version would need is written in the result and not built.

## Trials

13 in R5's registry (the run's copy of it), family hand, counted only (no Sharpe): `hand:pmcoh:<kind>:c<C>` for the
kinds event_yes, event_no, binary, nested and C in {10, 50, 100}, and `hand:pmcoh:panel`. Declared in
`lab.ops.trial_audit`. No strategy variant or parameter search beyond these: the kinds, phrases, sizes, fees,
haircut and the rule are fixed above.
