# E4: the earnings announcement premium at HIP-3 costs (pre-registration)

Pre-registered 2026-12-01, before this study's code and before any number of it. Idea 4 of
`proposals/2026-12-01-new-edge-ideas-round2.md`. `earnings_premium` (`results/earnings_premium.md`, study 1 of
`results/survey_equities_prereg.md`) found the premium before costs and was killed by them (5 bps a side on the name
and on the basket it financed from); its own note: "a cost below about 2 bps a side on both legs" would change it.
HIP-3 perps on single US stocks cost about 1 to 4 bps a side. This study re-prices the same events at HIP-3 costs.

**Known before writing, and the trap it sets.** The old study's numbers are known: all six trials positive before
costs out of sample (IR 0.24 to 0.79), the plain "5 before, 1 after" the best out of sample. Picking that one now
would be a choice made on out-of-sample numbers. So: the main variant is the one the old pre-registration's own rule
picked on its selection window 2005 to 2015, **entry 5 sessions before, exit 1 after, with the volume filter**, and
all six old variants are re-run and counted. Also looked at before writing: the HIP-3 listing today (`perpDexs`,
`meta` per dex: names, `growthMode`, `deployerFeeScale`; about 150 markets on `xyz`, others on `para` and `io`, most
in growth mode, `xyz:SP500` in growth mode). No return of any kind was computed.

## Events, windows, data (unchanged from `earnings_premium`)

The point-in-time S&P 500 panel and the EDGAR 8-K item 2.02 events through `lab.experiments.survey_equities`
(`load_ctx`, `ep_events`, `ep_candidates`, `ep_volume_score`, used as they are, not changed). Expected date E = last
year's 8-K plus 364 days, with that study's rules; eligibility `ctx.ok` and a CIK on the decision day. Entry at the
open of session E - e, exit at the open of E + x (next-open fills, so an announcement after the close is held into
the next open, as on HIP-3 where the deployer's oracle prices the hours between). Variants: e in {5, 2} x x in {1, 3},
and with the volume filter e = 5 x x in {1, 3}: six.

## Per event, not a book

Each event is one trade: long the name, short the S&P 500 perp for the same dollars over the same sessions. Return
= the name's open-to-open return over [E - e, E + x) minus SPY's over the same sessions (SPY stands in for
`xyz:SP500`). Costs per event, in bps of the long's dollars:
- trading: two sides on each leg, each side the HIP-3 taker fee (4.5 bps x 2 for HIP-3, x `deployerFeeScale`, cut
  90 % in growth mode, as `hip3_spread_d2`; the name's own listing today, `xyz:SP500`'s for the hedge) plus a fixed
  3 bps half spread;
- funding on the long: 10 % a year for the calendar days from entry to exit (5 % reported); the short hedge's
  funding counted as 0 (not credited).
Capacity (the idea's two events at a time) is not modelled; events per year are reported.

## Universe

**Main**: names in the panel whose ticker equals the part after `dex:` of a market listed and not delisted on any
HIP-3 dex at the run (the listing is fetched once and stored with the result). This uses today's listing for past
years (look-ahead in the universe, reported as such). Reported, not judged: the full old universe at the same costs
(fee for names not listed: the full 9 bps).

## Periods

Out of sample from 2016-01-01 to the panel's last day (as the old study). Halves: 2016 to 2020 and 2021 on. Reported:
the last three years alone, and 2005 to 2015.

## The pass (the main variant, main universe, out of sample; all must hold)

1. mean net return per event above 20 bps;
2. its t statistic (mean over standard error across events) above 2;
3. both halves' mean net above 0;
4. mean net above 0 with trading costs doubled (funding at 10 %).
The other five variants are reported with the same numbers; one of them passing alone is no finding.

## Trials

Seven: the six variants on the main universe (`hand:earnings_hip3_e4:<variant>`) and the main variant on the full
old universe (`hand:earnings_hip3_e4:full`). Registered in R5 before the numbers (the run's registry copy) and
declared in trial_audit.

No number.
