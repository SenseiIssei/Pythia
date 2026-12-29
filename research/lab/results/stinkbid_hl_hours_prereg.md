# The stink bids on Hyperliquid's own hours, the fills it denies and the fills only it gives: pre-registration

Registered **2026-12-29** and committed alone, before the code and before any of its numbers. Context: `results/stinkbid_s1.md`,
`results/stinkbid_x17.md` (the fills), `results/stinkbid_hl_lows.md` (what is corrected here), `results/stinkbid_capital.md`
(the book), `results/hl_perps_1h_job_prereg.md` (the candles), `results/review_2026-10-27.md` (sections 2 and 3), R5's registry
(`metrics.trial_pool`, `<data>/trials/registry.jsonl`), R6's windows (in sample to 2023-12-31, validation 2024-01-01 to
2026-06-30, lockbox from 2026-07-01), the readiness ladder (`lab.ops.ladder`). Code, written after this file:
`lab.experiments.stinkbid_hl_hours`, a second program `lab.experiments.stinkbid_hl_hours_check`. Write-up:
`results/stinkbid_hl_hours.md` and `.json`.

**0 trials.** A measurement on a known window; no level, target, hold time, coin or cost is varied and nothing is picked. Declared in `lab.ops.trial_audit`.

## Said openly

**No new evidence for the edge.** The window, 2026-06-02 to 2026-11-30, lies inside the cut S1 and X17 were judged on, one month
of it in R6's validation and five in its lockbox, which both studies have read for this rule. Known: every stored fill and
its return, the published tables. **Looked at before writing**: that the window holds 416 stored fills (17 of S1, 399 of X17);
of the two stores only times, counts and zero volumes. Binance has every minute from 2026-06-01 on for all 20 coins.
Hyperliquid's hours start 2026-06-01 18:00 or 19:00 UTC, none is missing to 2026-11-30 23:00 and none has volume 0. **Not
known**: any price of Hyperliquid's hours, any result of the rule on hours at either venue, how large the method's error is.

Nothing after 2026-11-30 is read: that is F1's and F2's forward record. A fill of the last hours ends at the last close
before 2026-12-01 00:00, as S1 ends it.

## Question

`stinkbid_hl_lows` took away the fills Hyperliquid's low of the day never reached (-11.2 bps a fill) and could not count the fills
only Hyperliquid would have given. What do both directions make together?

## Steps, fixed now

1. **The stored fills come back first.** `stinkbid_s1` on Binance's minutes before 2026-12-01 must give the window's 416 stored
   fills again in every field. Otherwise the run stops.
2. **The rule on hours.** One function for both venues, on hourly high, low and close; a venue sets its bids on its own last
   close. Per coin and level (4, 7, 10 %):
   - bid = close of the hour before x (1 - level); filled in hour H when H's low is at or under bid x (1 - 0.002);
   - target = bid x 1.03, reached when an hour's high is at or over target x 1.002. S1 holds 360 minutes from the fill minute,
     so hours H+1 to H+5 lie wholly inside the hold whatever the minute: a target reached there is certain and counts in both
     bounds;
   - **low bound**: the target is not reached in H nor in H+6; time exit at the lower of the closes of H+5 and H+6 (S1's exit
     minute lies in H+6), at most the target;
   - **high bound**: the target is reached if H's or H+6's high got there; else the higher of the two closes, at most the target;
   - one position per coin and level. The slot follows the low bound: after a target in H+k the next bid is H+k+1's, after a
     time exit H+7's.
   Warm-up: both venues bid from the second stored Hyperliquid hour of the coin on (2026-06-01), fills count from 2026-06-02 00:00.
   A missing hour in either store stops the run.
3. **Two things that follow from the arithmetic, before any number.** The target lies under the hour's reference close at all
   three levels, so H's own high nearly always stands over it: the high bound is nearly always the full target and says little. The
   low bound denies every bounce inside the fill hour, so it leans down. It is also no strict bound: S1's exit minute can close
   under both hourly closes. That is why step 4 decides whether hours are good enough.
4. **The method's error**, on Binance alone and before a price of Hyperliquid is read: mean net a fill at 9 bps of the low bound on
   Binance's hours (its minutes put together: highest high, lowest low, last close) less the mean of the 416 minute fills.
   With its band, and where it comes from: fills whose minutes reached the target in H, in H+6, fills in only one of the
   two sets; the share of shared fills whose minute result lies between the bounds.
   **Over 10 bps a fill, up or down, the study stops with "cannot be told"**: the point estimate decides, not the band.
   Hyperliquid's candles are then not opened, no table of the two venues is made, and no other bound or method is tried here.
5. **The two venues**, only if step 4 lets it: fills are the same when coin, level and hour are. Three groups, shared, only
   Binance, only Hyperliquid, each with count, net at 9 and 20 bps (low and high bound; shared ones at both venues), UTC days, coins, t.
   For the one-sided ones also why: the other venue's low did not reach its own bid, or its slot was taken.
6. **Income a month** on `stinkbid_capital`'s book, 510 USD for X17's coins plus 90 for S1's, 10 USD an order, full cash behind every
   bid: 10 USD x the sum of the net over the window's 182 days, times 30.4375 / 182. At 9 and 20 bps, for the minutes and both venues' hours.
7. **The hours in which only Hyperliquid fell** (only its low reached its own bid) by name: coin, level, both venues' lows under
   their own reference close, and what followed: **the bounce** when the low bound's net at 9 bps is above 0, **the loss** when
   the high bound without a target inside H is at or under 0, else **not told by hours**.

**Judged on the low bound at 9 bps**, Hyperliquid's hours less Binance's hours: (a) the net change a fill, each venue's mean over its
own fills; (b) the change in monthly income. Every t and band is clustered by the UTC day of the fill's hour: t from the day
sums of the residuals; bands are the 2.5th and 97.5th percentile of 10,000 draws of the window's 182 days with
replacement, both venues on the same days, seed 20261229.

## The reading, fixed now

- **cannot be told**: step 4 stops the study.
- **the venue costs**: the monthly income falls by more than **10 %** of Binance's hours' income (of its absolute value) and
  the band of the change lies wholly under 0.
- **the venue pays**: the mirror, up by more than 10 % and the band wholly over 0.
- **no difference shown**: everything else.

**The sentence about -11.2 bps.** Its like here is the change per Binance fill: the summed net of Hyperliquid's hours less that of
Binance's, over Binance's fills, in three parts (only Binance's lost, only Hyperliquid's gained, shared ones changed). If its band
holds -11.2, the -11.2 still stand as the correction to use; if not, this number takes their place, for this window's months. On
"cannot be told" the -11.2 stand unchecked, with their known lean to the bad side.

The second program shares no code with the study and must give the same fills (coin, level, hour, entry, both bounds), the same minute
fills, the same method's error and, if step 5 is made, the same groups and income, within 1e-9. Otherwise there is no result.

## Limits known now

- Six months and 416 fills on few days, most of them in cascades: the band will be wide.
- Funding is left out (0.4 bps a hold in `stinkbid_hl_lows`). Candles are trades, one print can fill a bid that a queue would not.
- Binance is spot, Hyperliquid a perp: a difference is venue and instrument together.

No reading proposes money, a level or a venue. F1, F2, C1, their bands, jobs and judging dates stay as they are.
