# R3: the weekend move of HIP-3 commodity perps, faded over the Monday (pre-registration)

Registered 2026-12-09 and committed before the study's first number. Proposed in the Hyperliquid lane on 2026-12-09
(round 3, R3, with the advice to rather not) and approved by the owner the same day. Context:
`results/hip3_weekend_q1.md` (Q1), `results/hip3_gold_q3.md` (Q3), R5's registry (`metrics.trial_pool`), R6's windows
(lockbox from 2026-07-01, not read). Code: `lab.collect.hip3_1d` (Q1's collector, the commodities' funding added) and
`lab.experiments.hip3_commodity_r3`, which uses Q1's functions (both after this file). Result:
`results/hip3_commodity_r3.md` and `.json`. Nothing here may change once a number exists; a change is a new
registration. Data and study only: no account, key, order or book.

**This is a close relative of a study that failed.** Q1 tested the same rule on xyz's equity perps and left the
commodities out on purpose. Its fade was not worth it (25 weekends, -10.7 bps a weekend, t -0.20), although Monday took
back 0.37 of the weekend move over all market-weekends, in clumps. R3 is a new trial on other markets with its own
line in the registry. It does not change or rescue Q1's verdict, and a pass here would have to be read with Q1's fail
beside it.

**What was seen before writing.** Q1's result as above. Q3's: PAXG against xyz:GOLD earned nothing after costs, and
most of its carry's net (a loss) came from pairs entered around the weekend. On 2026-12-09, dates and fields only: the
first daily candles and funding below, and the fee fields of xyz's meta. No weekend move, Monday move or volume of a
commodity perp was computed. The large moves of gold, silver and oil in 2026 are not known to this lane beyond what Q3
read of gold.

## Question

Commodity futures stop on Friday evening and reopen on Sunday evening (CME: Friday 21:00 or 22:00 UTC to Sunday 22:00
or 23:00 UTC), while xyz's perps trade on. Does the perp overshoot on the weekend, so that a position against its
weekend move earns on the Monday after costs?

## Data

- **Markets, a fixed list of 8**: GOLD (first daily candle 2025-12-22), SILVER (2025-12-26), CL (2026-01-06), COPPER
  (2026-01-14), NATGAS (2026-01-21), PLATINUM (2026-01-27), BRENTOIL and PALLADIUM (2026-03-04). Left out: HO (from
  2026-10-01, after the cut) and TTF, URANIUM, ALUMINIUM, CORN and WHEAT (delisted, the API gives no candles; a
  survivorship gap that cannot be closed).
- **Daily candles** (00:00 to 24:00 UTC) and **hourly funding** from `lab.collect.hip3_1d`, run once in a scratch
  folder. Every candle closing after 2026-07-01 00:00 UTC and every settlement after it is cut before anything is
  computed.

## The rule (one trial)

- **A weekend** counts when the futures trade on its Friday and its Monday. In the range only Good Friday (2026-04-03)
  fails that; the US holidays on Mondays (2026-01-19, 02-16, 05-25) and Juneteenth (Friday 2026-06-19) are shortened
  CME sessions and stay in.
- **A market** counts on a weekend with candles on Friday, Saturday, Sunday and Monday and at least 1M USD of notional
  on the Friday. Weekends from the first with at least 3 such markets to the one ending 2026-06-28.
- **w** = Sunday's close / Friday's close - 1. Sunday's close (Monday 00:00 UTC) already holds the first one or two
  hours of the reopened futures; hourly candles to avoid that reach back to 2026-05-15 only.
- **fade**: when |w| >= 1 %, a position against w from Monday 00:00 UTC to Monday's close (24:00 UTC), funding
  received or paid.
- **Costs**: two taker fills at 9 bps plus 3 bps half spread each, 24 bps a round trip, as in Q1 and in the proposal.
- **A weekend's return** is the equal-weight mean of its positions (the commodities move together, so the weekend is
  the unit, not the position).

## Reading rule

**Worth a forward paper book** when all hold:
1. at least 20 weekends with a position and at least 60 positions;
2. the mean weekend net above 20 bps;
3. t over weekends above 2 and the 5th percentile of a bootstrap over weekends (2,000 draws, seed 0) above 0;
4. the mean above 0 in both halves of the weekends (split by count).
Else **not worth it**, each failed rule named.

Rules 2 to 4 are Q1's. Rule 1 is lower than Q1's 25 weekends and 150 positions, because the calendar allows at most
24 weekends and about 170 market-weekends here. That is set now, from dates alone, and it makes a pass weaker evidence
than one in Q1 would have been.

Reported, not judged: the mirror (follow) as a view of the same positions; |w| thresholds 0 and 2 %; the costs with
today's fee modes (GOLD 9 bps, the other seven 0.9 bps in growth mode, plus 3) and a wide spread (9 plus 14); metals
(GOLD, SILVER, COPPER, PLATINUM, PALLADIUM) and energy (CL, BRENTOIL, NATGAS) apart; each market; the slope of
Monday's move on w over all market-weekends; every weekend; a 150 USD account (the 5 largest moves at 10 USD each);
DSR over R5 and the hand family.

A "worth" proposes a forward paper book under its own pre-registration; no money, no order.

## Expected weaknesses

At most 24 weekends and, with the metals and the two oils each moving together, only two to four separate bets a
weekend: a true effect of moderate size would not pass. Half a year of one market phase. Today's growth mode may not
have held on every past day, so the cheaper costs are only a view.

## Trials

1 trial, family hand: `hand:hip3_commodity_r3:fade`, registered in R5 before the numbers (the run's registry copy). The
mirror, the thresholds, the costs and the groups beside are views of the same rule. Declared in `lab.ops.trial_audit`.

No number.
