# The stink bids on Hyperliquid's own hours

**For the owner: hourly candles are too coarse to say what the stink bids earn at Hyperliquid. They find the right fills but misjudge the exits by 34 bps a fill, so the study stopped, as fixed before, without looking at Hyperliquid's prices. The -11.2 bps of `stinkbid_hl_lows` stay the correction to use, unchecked.**

Pre-registered in `results/stinkbid_hl_hours_prereg.md` (committed first). Code: `lab.experiments.stinkbid_hl_hours`, a second program
`lab.experiments.stinkbid_hl_hours_check`, tests `tests/test_stinkbid_hl_hours.py`. The tables below the marker are generated.

## Reading (written after the run)

**Cannot be told.** On Binance alone the low bound on hours lies 33.6 bps a fill under the minutes (band by day -52.4 to -18.1); the
registered limit was 10. So steps 5 to 7 were not made: there is no table of shared and one-sided fills, no income of both
versions and no list of hours in which only Hyperliquid fell. 0 trials.

- **Entries are not the problem.** Binance's hours give the same 416 fills as its minutes, coin, level and hour; an hour's low
  decides a fill exactly, as the task assumed.
- **Exits are.** 26.5 of the 33.6 bps come from the 245 fills without a target: S1 leaves at one minute of the sixth hour after, the
  low bound takes the lower of the two closes around it, which costs these fills 45 bps each. The 47 targets reached inside
  the fill's own hour and the 13 around the sixth hour add 3.6 and 3.5.
- **The high bound says nothing**, as registered before the run: it is the full target on all 416 fills.
- **What that would have hidden.** The effect looked for is about 11 bps a fill; a method that is off by three times as much on known
  data cannot show it. The two venues' hours share this lean, so part of it might cancel in their difference; how much was not
  tested, and the rule fixed before does not ask.

**The sentence about -11.2 bps:** they still stand as the correction to use, unchecked by this study and with their known lean to the bad
side, because the fills only Hyperliquid would have given are still not counted.

**What could answer it, not run here**: each a study of its own with its own registration. A count of the bids each venue's hours reach needs no
exit, so the hours would do; it gives numbers of fills, no return. The return needs Hyperliquid's minutes, which are stored from
2026-11-29 (BTC, ETH, SOL) and 2026-12-07 (the others) on; F1 and F2 already run on them.

**Checked**: the window's 416 stored fills came back in every field before anything else. The second program, which shares no code
with the study, gives the same minute fills, the same fills on hours with both bounds and the same error (largest difference
3e-15). Its first run differed on one fill (UNI, 1.1 bps): it capped every exit after six hours at the target, S1 caps it only
when the minute ran 0.2 % through; the second program was wrong and is repaired, the study's numbers did not change. That
fill is also the one whose minutes lie above the high bound, which the registration capped at the target. F1, F2 and C1, their bands, jobs and
judging dates stay as they are.

<!-- generated below by lab.experiments.stinkbid_hl_hours; edit above this line only -->

Generated 2026-12-29T07:10:58+00:00. 0 trials. Fills from 2026-06-02 to 2026-11-30, 182 days; the 416 stored ones came back equal in every field first.

## Reading: cannot be told

`stinkbid_hl_lows`' -11.2 bps: stands unchecked.

## The method's error, Binance alone

Hours, low bound, less minutes: **-33.6 bps a fill** (band by day -52.4 to -18.1, t -3.7, 71 days); the limit is 10: stop, no price of Hyperliquid was read.

| Binance | fills | net bps at 9 | t by day | days | coins |
|---|---|---|---|---|---|
| minutes, the stored fills | 416 | +64.5 | 2.30 | 71 | 20 |
| hours, low bound | 416 | +30.9 | 1.02 | 71 | 20 |
| hours, high bound | 416 | +291.0 | n/a | 71 | 20 |
| only on hours, low bound | 0 | n/a | n/a | 0 | 0 |
| only on minutes | 0 | n/a | n/a | 0 | 0 |

Where it comes from, the 416 fills both have (adds: summed difference over the 416 fills):

| in the minutes | fills | minutes, net bps | hours, net bps | adds bps |
|---|---|---|---|---|
| target in the fill's hour | 47 | +291.0 | +259.3 | -3.58 |
| target in between | 111 | +291.0 | +291.0 | +0.00 |
| target in the sixth hour after | 13 | +291.0 | +177.9 | -3.53 |
| no target in the minutes | 245 | -93.5 | -138.5 | -26.50 |

The minutes' result lies between the bounds on 349 of the 416, under the low one on 66. The high bound is the full target on 416 of 416 fills.

Income a month on the 510 plus 90 USD book from the minutes: 4.49 USD at 9 bps, 3.72 USD at 20 bps.
