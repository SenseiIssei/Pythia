# Polymarket coherence gaps: how often and how large (paper only)

Pre-registered in `results/polymarket_coherence_prereg.md` (committed first). Code:
`lab.experiments.polymarket_coherence`, tests `tests/test_polymarket_coherence.py`. The tables below the marker are
generated. Approved by the owner on 2026-12-01 as one trial family; 13 trials `hand:pmcoh:*` (counted only, the run's
registry copy). PAPER ONLY: nothing here signs, holds a key, touches a wallet or sends an order.

## Verdict

**Not worth it at this size, for all four kinds, at 10, 50 and 100 USD.** 43 daily snapshots (2026-10-20 to
2026-12-01, about 05:15 UTC, the 2,000 candidate markets with both books, 15 levels a side), every leg at the
recorded asks, the markets' recorded taker fees, 5 shares and 1 USD a leg, a 1 % settlement haircut:

- **One market, YES and NO**: 77,050 market-days, never a gap at the top of book (median YES ask + NO ask 1.01).
  The CLOB itself merges a YES and a NO sell order that sum under 1, so this gap cannot rest on the book.
- **Exclusive event, every NO**: 7,605 event-days, 91 with a gross gap (median 0.5 cents), none after cost.
- **Nested ladder pair**: 66,206 pair-days, 196 with a gross gap (median 0.2 cents, p90 0.4), none after cost.
- **Exclusive event, every YES**: 5,308 event-days complete as recorded, 196 with a gross gap (median 0.55 cents,
  p90 2 cents). At 50 USD 11 net gaps on 1.7 events a week (bar 3), median net 0.45 USD (bar 5), 9 resolved, all as
  assumed (bar 10). The large ones are not arbitrage but events with missing outcomes: Seoul's and Hong Kong's
  temperature (2 buckets recorded, 24 and 11 cents) and the NBA Cup MVP (3 players recorded, 85 cents, the listed
  234 USD); their other outcomes sit under the snapshot's 1,000 USD liquidity floor. The temperature sets paid by
  luck, not by construction. The rest are two-party races at 1 to 4 cents gross and 0.01 to 1.21 USD net. Only 9 %
  of the net gaps are still there on the next snapshot.
- **The study panel** (history prices to 2026-06-30, no ask): sampled YES prices of a neg_risk event sum above 1 on
  28 % of event-days and ladders are out of order on 8 %. These are inconsistencies of recorded midpoints sampled at
  different times (Y4: a median spread of 90 cents at a 35 to 65 cent mid), not of executable prices. Exclusivity
  holds: of 6,052 resolved neg_risk events none had two sampled winners.

The books show what a daily look can see: the visible gaps are a cent or less and are taken by the next snapshot. A
gap shorter than a day is not in this data.

## The first run (named and replaced)

The first run read `Total Kills Over/Under 27.5` as an "under" (down) ladder and bought the wrong legs. That gave 27
false nested net gaps (median 6 USD at 50 USD, 2 of 27 lost on resolution) on one esports event. `Over/Under` is the
registered `O/U` line spelled out. The parser was fixed with a test and the run repeated. The trial ids are the same
and registered once. The other kinds were unchanged by the fix.

## What a live version would need (not built)

Nothing of this exists in Pythia, and none of it is proposed:
- Polymarket refuses orders from Germany (`lab.polymarket.daily`): the owner cannot trade it, so this stays paper.
- An authenticated CLOB account: an API key derived from a wallet signature, a funded Polygon wallet with USDC,
  EIP-712 order signing, the neg-risk adapter for NO sets.
- Live books by websocket instead of one snapshot a day, and every outcome of an event from the events endpoint (the
  snapshot misses markets under 1,000 USD of liquidity, which made the largest false gaps here).
- Legs filled together: the CLOB has no multi-leg order, so a leg that fills alone is an open bet (leg risk).
- Capital locked to resolution (median 10 days for the net gaps here), a watch of disputes and voided markets (UMA),
  and the fee schedule of every market at the moment of the order.

<!-- generated below by lab.experiments.polymarket_coherence; edit above this line only -->

Generated 2026-12-01T15:14:49+00:00. Data `/data/polymarket`: 43 snapshot days, 2026-10-20 to 2026-12-01, one a day; outcomes known for 100,324 markets. Haircut 1 % of the payoff; taker fees of each market's recorded schedule; a leg at least its minimum size and 1 USD. Trials: hand:pmcoh:event_yes:c10, hand:pmcoh:event_yes:c50, hand:pmcoh:event_yes:c100, hand:pmcoh:event_no:c10, hand:pmcoh:event_no:c50, hand:pmcoh:event_no:c100, hand:pmcoh:binary:c10, hand:pmcoh:binary:c50, hand:pmcoh:binary:c100, hand:pmcoh:nested:c10, hand:pmcoh:nested:c50, hand:pmcoh:nested:c100, hand:pmcoh:panel (counted only); pool 7,674.

## Frequency and gross size (top of book)

| kind | units | distinct | units a day | gross > 0 a day | gross > 0 | gross median c | gross p90 c | gross median, all c | resolved | as assumed |
|---|---|---|---|---|---|---|---|---|---|---|
| Exclusive event, every YES | 5308 | 1279 | 123.4 | 4.56 | 196 | 0.55 | 2.00 | -1.40 | 1146 | 100.0 % |
| Exclusive event, every NO | 7605 | 2917 | 176.9 | 2.12 | 91 | 0.50 | 2.40 | -2.00 | 2136 | 100.0 % |
| One market, YES and NO | 77050 | 23903 | 1791.9 | 0.00 | 0 | n/a | n/a | -1.00 | 20732 | 100.0 % |
| Nested ladder pair | 66206 | 20786 | 1539.7 | 4.56 | 196 | 0.20 | 0.40 | -8.00 | 18050 | 100.0 % |

Gross: payoff minus the best asks of a set, cents; units: structure-days; distinct: structures with their legs; as assumed: every distinct unit whose legs all resolved, the set paid at least its assumed payoff.

## After cost, by capital

| kind | C | net gaps | a day (mean / median) | events a week | net USD median / p90 | net a day USD | net / outlay | days to end | depth USD median / p90 | next snapshot | run days median / max | resolved, as assumed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Exclusive event, every YES | 10 USD | 7 | 0.16 / 0.0 | 1.17 | 0.21 / 22.99 | 1.33 | 2.1 % | 7.8 | 612 / 25801 | 0.0 % | 1.0 / 1 | 5, 100.0 % |
| Exclusive event, every YES | 50 USD | 11 | 0.26 / 0.0 | 1.67 | 0.45 / 15.13 | 5.97 | 1.0 % | 10.0 | 313 / 5277 | 9.1 % | 1.0 / 2 | 9, 100.0 % |
| Exclusive event, every YES | 100 USD | 12 | 0.28 / 0.0 | 1.83 | 0.85 / 27.82 | 10.51 | 1.4 % | 8.9 | 283 / 4815 | 8.3 % | 1.0 / 2 | 10, 100.0 % |
| Exclusive event, every NO | 10 USD | 0 | 0.00 / 0.0 | 0.00 | n/a / n/a | 0.00 | n/a | n/a | n/a / n/a | n/a | n/a / n/a | 0, n/a |
| Exclusive event, every NO | 50 USD | 0 | 0.00 / 0.0 | 0.00 | n/a / n/a | 0.00 | n/a | n/a | n/a / n/a | n/a | n/a / n/a | 0, n/a |
| Exclusive event, every NO | 100 USD | 0 | 0.00 / 0.0 | 0.00 | n/a / n/a | 0.00 | n/a | n/a | n/a / n/a | n/a | n/a / n/a | 0, n/a |
| One market, YES and NO | 10 USD | 0 | 0.00 / 0.0 | 0.00 | n/a / n/a | 0.00 | n/a | n/a | n/a / n/a | n/a | n/a / n/a | 0, n/a |
| One market, YES and NO | 50 USD | 0 | 0.00 / 0.0 | 0.00 | n/a / n/a | 0.00 | n/a | n/a | n/a / n/a | n/a | n/a / n/a | 0, n/a |
| One market, YES and NO | 100 USD | 0 | 0.00 / 0.0 | 0.00 | n/a / n/a | 0.00 | n/a | n/a | n/a / n/a | n/a | n/a / n/a | 0, n/a |
| Nested ladder pair | 10 USD | 0 | 0.00 / 0.0 | 0.00 | n/a / n/a | 0.00 | n/a | n/a | n/a / n/a | n/a | n/a / n/a | 0, n/a |
| Nested ladder pair | 50 USD | 0 | 0.00 / 0.0 | 0.00 | n/a / n/a | 0.00 | n/a | n/a | n/a / n/a | n/a | n/a / n/a | 0, n/a |
| Nested ladder pair | 100 USD | 0 | 0.00 / 0.0 | 0.00 | n/a / n/a | 0.00 | n/a | n/a | n/a / n/a | n/a | n/a / n/a | 0, n/a |

A net gap: executable at the minimums and positive after fees and the haircut. Events a week: distinct events with a net gap, mean over calendar weeks with at least 5 snapshot days. Depth: what the unit takes while the marginal set still pays, no capital limit, 15 levels. Next snapshot: the share of a day's net gaps present the next day.

## Reading (pre-registered rule; judged at 50 USD)

- Exclusive event, every YES, 10 USD (reported): not worth it at this size: net gaps on 1.2 events a week (bar 3); median net 0.21 USD (bar 5); 5 resolved, 100.0 % as assumed (bar 10 and 95 %).
- Exclusive event, every YES, 50 USD: **not worth it at this size**: net gaps on 1.7 events a week (bar 3); median net 0.45 USD (bar 5); 9 resolved, 100.0 % as assumed (bar 10 and 95 %).
- Exclusive event, every YES, 100 USD (reported): not worth it at this size: net gaps on 1.8 events a week (bar 3); median net 0.85 USD (bar 5).
- Exclusive event, every NO, 10 USD (reported): not worth it at this size: net gaps on 0.0 events a week (bar 3); median net n/a USD (bar 5); 0 resolved, n/a as assumed (bar 10 and 95 %).
- Exclusive event, every NO, 50 USD: **not worth it at this size**: net gaps on 0.0 events a week (bar 3); median net n/a USD (bar 5); 0 resolved, n/a as assumed (bar 10 and 95 %).
- Exclusive event, every NO, 100 USD (reported): not worth it at this size: net gaps on 0.0 events a week (bar 3); median net n/a USD (bar 5); 0 resolved, n/a as assumed (bar 10 and 95 %).
- One market, YES and NO, 10 USD (reported): not worth it at this size: net gaps on 0.0 events a week (bar 3); median net n/a USD (bar 5); 0 resolved, n/a as assumed (bar 10 and 95 %).
- One market, YES and NO, 50 USD: **not worth it at this size**: net gaps on 0.0 events a week (bar 3); median net n/a USD (bar 5); 0 resolved, n/a as assumed (bar 10 and 95 %).
- One market, YES and NO, 100 USD (reported): not worth it at this size: net gaps on 0.0 events a week (bar 3); median net n/a USD (bar 5); 0 resolved, n/a as assumed (bar 10 and 95 %).
- Nested ladder pair, 10 USD (reported): not worth it at this size: net gaps on 0.0 events a week (bar 3); median net n/a USD (bar 5); 0 resolved, n/a as assumed (bar 10 and 95 %).
- Nested ladder pair, 50 USD: **not worth it at this size**: net gaps on 0.0 events a week (bar 3); median net n/a USD (bar 5); 0 resolved, n/a as assumed (bar 10 and 95 %).
- Nested ladder pair, 100 USD (reported): not worth it at this size: net gaps on 0.0 events a week (bar 3); median net n/a USD (bar 5); 0 resolved, n/a as assumed (bar 10 and 95 %).

## The largest net gaps at 50 USD

| kind | day | unit | gross c | net USD | outlay USD | days to end | depth USD |
|---|---|---|---|---|---|---|---|
| Exclusive event, every YES | 2026-11-10 | event_yes:1308956 | 85.00 | 234.51 | 50.00 | 32.0 | 5277 |
| Exclusive event, every YES | 2026-10-22 | event_yes:1227832 | 24.00 | 15.13 | 50.00 | 1.3 | 56586 |
| Exclusive event, every YES | 2026-11-04 | event_yes:1306076 | 11.00 | 3.64 | 50.00 | 1.3 | 612 |
| Exclusive event, every YES | 2026-11-22 | event_yes:848479 | 8.10 | 1.21 | 34.09 | 7.0 | 34 |
| Exclusive event, every YES | 2026-10-29 | event_yes:1064603 | 3.00 | 1.03 | 50.00 | 5.8 | 662 |

## The study panel to 2026-06-30 (descriptive: a history price, no ask, no cost)

- 195,682 neg_risk event-days with at least 2 sampled markets: the YES prices sum above 1 on 28.3 % (above 1.05 on 12.0 %), by 3.2 cents median, 88.5 at the 90th percentile.
- 153,806 ladder pair-days: in the wrong order on 8.1 %, by 3.0 cents median, 33.5 at the 90th percentile.
- 6,052 resolved neg_risk events with at least 2 sampled markets: 100.0 % with at most one sampled winner.
