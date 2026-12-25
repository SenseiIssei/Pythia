# Stink bids at levels that follow each coin's volatility (pre-registration)

Registered 2026-12-25 and committed alone, before the study's code, before any sigma or k and before any fill of the new
rule. Context: `results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`,
`<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox
from 2026-07-01), the readiness ladder (`lab.ops.ladder`). Code: `lab.experiments.stinkbid_vol` (written after this
file). The multiples: `results/stinkbid_vol_k.json` (committed before the run). Result: `results/stinkbid_vol.md` and
`.json`. Nothing here may change once a number exists. Paper only: no download, key, order or book; nothing a live bot,
a wallet or the engine reads changes. F1, F2 and C1, their jobs and their judging dates stay as they are.

## Question

Do S1's stink bids earn as much, on more days, when their distance follows the coin's recent volatility? The fixed
levels fill only in big cascades: F2 has 3 fills in 17 days, F1 none since 2026-12-05
(`results/stinkbid_f2_fillgap.md`), and T8 needs 474 days (F1) and 595 (F2) or more to judge them.

**Who pays.** Traders who are liquidated sell at any price while market makers step back; the resting bid earns the
premium for buying then. A 3 % drop in a calm week can be as forced as a 7 % drop in a wild one. **Why it may fail.**
Small drops may be news and not forced selling, and the target (+3 %) and the 6 hours stay fixed while the drop shrinks.

**What is known before writing.**
- `results/stinkbid_s1.md` (346 fills, +84.7 bps) and `results/stinkbid_x17.md` (4,261 fills, +55.9 bps): by level the
  4 % bids make +16.5 bps a fill in X17 (+50.4 in S1), 7 % +146.6, 10 % +248.1. X17's terciles by the coin's 30 day
  volatility: +27.3, +60.8 and +86.3 bps a fill from calm to wild. Both say that shallow bids and calm coins earn
  least, which is where this rule adds fills.
- `results/fast_maker.md`: resting buys after drops measured in units of the coin's volatility (holds of 1 to 12 hours,
  Alpaca's fees) failed. `results/stinkbid_step2.md`: S1 fails the ladder's step 2 on deflation.
  `results/cb_stinkbid_t6.md`: S1 on Coinbase fails on its last year. `results/stinkbid_capital.md`: 2025-10-10 is the
  deepest cascade.
- Counted from the stored fills of the fixed rule for this text: 4,276 of the 4,607 fall before 2026-07-01, on 561 of
  the window's 1,308 UTC days. So condition 5 asks for at least 842 days and can be met.
- Of the stored minutes, only first and last minute, count and gaps were looked at: no gap over 6 hours, none in PEPE
  and SUI, which start in 2023-05.
- **Not known:** any sigma, any k, any fill or result of the new rule.

**No fresh evidence.** S1 and X17 were judged on these coins and years, so a pass would say that the scaling did not
break a known effect in a known window, not that it is proven. Expected beforehand: more fill days, and a mean pulled
towards that of the shallow bids, so a fail on condition 1 is the likelier outcome.

## Data

`<data>/hist/binance_spot/klines_1m`, the 20 coins of S1 (BTC, ETH, SOL) and X17 (AAVE, ADA, ATOM, AVAX, BCH, DOGE, DOT,
FIL, LINK, LTC, NEAR, PEPE, SUI, TRX, UNI, XLM, XRP), pooled.

**First the rebuild.** S1's rule on the minutes before 2026-12-01 must give the 346 and 4,261 judged fills stored in
`stinkbid_s1.json` and `stinkbid_x17.json` in every field, checked by `stinkbid_capital.same_as_stored`; otherwise the
run stops before any number.

**Then the cut.** Both rules are run on minutes open before 2026-07-01 00:00 UTC only. The new rule never reads a minute of
R6's lockbox. A position open at the cut closes at the last close (S1's exit `end`), in both rules.

## The rule

- **Sigma** of a coin at a full UTC hour H: the standard deviation (n - 1) of the 168 hourly log returns up to H, from
  the closes of the last stored minute before each full hour, from H - 168 h to H. This is X17's volatility at the fill
  (`stinkbid_x17.vol_at`) with 7 days in place of 30 and not annualised; a gap carries the last close. Hourly
  closes and not squared 1 minute returns: a coarse price step and the bid-ask bounce would push single coins' levels
  out. With less than 168 hours of history there is no sigma and no bid.
- **k1, k2, k3** = 0.04, 0.07 and 0.10 divided by the median sigma: the median over all coin-hours, pooled, that start
  before 2022-12-01 and have both a reference close and a sigma (18 coins; PEPE and SUI start later). Computed once, by a
  command that counts no fill, written to `results/stinkbid_vol_k.json` and committed with the code. The run recomputes
  them and stops if they differ.
- **Distance** of level i in hour H: d = max(k_i x sigma(H), 0.015). No upper bound; from 100 % on there is no bid.
  Where the floor holds two or three levels, they rest at the same price as separate orders.
- **Everything else is S1's code** (`stinkbid_s1.simulate`): the bid at (1 - d) x the last close before H, standing for
  that hour, filled at the bid when a minute's low is 0.2 % through it, out at +3 % (0.2 % through) from the next minute
  or at the close after 6 hours, one position per coin and level, the next bid at the first full hour after the exit,
  10 USD an order, 9 bps a round trip.

## Judged: 2022-12-01 to 2026-06-30 (fill minute), 20 coins and 3 levels pooled, 9 bps

**Pass** only if all hold:
1. mean net above 40 bps a fill;
2. summed net above 0 in each full year (2022-12 to 2023-11, 2023-12 to 2024-11, 2024-12 to 2025-11) and in the last
   part (2025-12 to 2026-06, 7 months);
3. drawdown of the book under 15 %: S1's hourly book (`stinkbid_s1.book`) with the same cash per order, 600 USD for 60
   slots of 10 USD;
4. at least 60 % of the coins with a summed net above 0: at least 12 of 20, a coin without a fill counts as not
   positive;
5. UTC days with at least one fill (any coin and level, by the fill minute) at least 1.5 times the fixed levels' days
   on the same minutes.

A pass proposes a separate paper book to the owner, nothing more. A fail ends the idea: no second scale, window or
floor, no level or coin picked.

## Beside, judging nothing

- The fixed levels on the same minutes, in every table.
- Both rules at 20 bps a round trip.
- The result per level, with the median distance of its fills and the share of fills on the floor.
- The days T8's fixed sample would need for each rule: `lab.paper.power`'s `fills_val` and `fill_rhos` on the summed
  net per UTC day of the fill, all 1,308 days, days without a fill as 0 (5 % one-sided, 80 % power).
- The deepest cascade of 2025-10-10 for each rule: `stinkbid_capital.concurrency` (10 USD an order, marked at the
  minute's low), the deepest run of minutes that touches that UTC day.
- The coins, and the fixed rule's fills in hours in which the new rule has no sigma.

## Checks

- **Leak**: a test changes every minute from H on and sigma(H) must not move, then the last minute before H and it
  must. In the run itself, sigma at five hours a coin is computed again from the minutes before that hour alone and
  must be equal, otherwise the run stops.
- Tests on hand-built minutes: sigma by hand, the floor, no bid without history, the scaled bid's fill and exit, equal
  distances giving S1's own fills, each condition at its edge.

## Trials

One trial, `hand:stinkbid_vol:rule`, family hand, registered in R5 before the numbers (the run's registry copy) and
declared in `lab.ops.trial_audit`. The costs, levels, coins, T8's days and the cascade are readings of the same rule and
pick nothing.

No number.
