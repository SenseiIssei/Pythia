# The perps panels read the filled daily bars

As pre-registered in `results/perp_bars_switch_prereg.md`, 2026-12-29. Care, 0 trials: no rule, setting or signal changed.
**The switch is made, none of the six stops was hit.** `xs_daily.perp_daily` and `picks_ls.perp_panel` take
`um_daily_rest.perp_bars_filled()`: the archive's bar where there is one, else the one asked again from the API.
2026-10-28 and 10-31 have perp rows for 364 of the 364 perps of the day before (they had 0). A month end the recorder
loses is asked again on the second morning at about 03:45 UTC and is in the panel the first M4 book builds at 04:45.

Code: `lab.experiments.perp_bars_switch` (the comparison), tests `tests/test_perp_bars_switch.py`. Both panels were built on
2026-12-29 from the same stored files, the old one by the commit before.

## The six stops

| stop | result |
|---|---|
| 1. parity of the filled bars | equal, 150 of 150 symbol days |
| 2. without a filled file identical | yes: the xs_daily panel (816,021 rows, 68 columns) in every bit; the sweep panel (740,096 rows) in every bit once the funding sums are made exact, see below |
| 3. a cell outside the registered list | none; 35,916 cells of the xs_daily panel (net labels and their funding included) and 44,850 of the sweep panel changed, all inside |
| 4. perp rows on 10-28 and 10-31 | 100 % of the day before, both |
| 5. `lab.leak` on the new panel | clean: funding_carry, m4_perps, m4_hl_small (12 runs each), the xs_daily builder (16), picks_ls_v2 (12) |
| 6. a replay that fails only on the new panel | none: all five books run on both panels, the checks on the frozen series are the same |

**On stop 2, a deviation in how it was shown.** `perp_panel` never gave the same bits twice: it sums a day's funding rates in
whatever order the rows come, so two runs of the old code on the same files already differ in the last digits (about 31,000
funding cells, 300,000 fund_fwd, 370,000 fund_past, by 1e-16 at most). Close, volume, adv28 and fwd were equal in every bit as
they are. For the funding columns old and new code were run once more with the rates rounded to a grid of 2^-40, on which a
sum is exact in any order: every column equal in every bit. The order itself was not touched, it is not this task's.

## What changed, by column group and day

Changed cells per day (more than 1e-9 relative, funding 1e-12 absolute). The last bits of rolling sums also move after the
windows (2,681 cells of perp_adv28 in the xs_daily panel, for example): counted apart, as registered.

xs_daily panel, no row more or less:

| columns | 09-29 to 10-21 (GRT only, one cell a day and column) | 10-22 to 10-27 | 10-28 | 10-29, 10-30 | 10-31 | 11-01 to 11-06 | 11-07 to 11-27 |
|---|---|---|---|---|---|---|---|
| perp, perp_qv, fund1, fund_hold | 10-05 | | 364 each | | 364 each | | |
| basis, perp_share | 10-05 | | 362 each | | 362 each | | |
| oi_chg1, oi_chg7, ls_top | | | 20 each | | 0 | | |
| fund7 | 10-05 to 10-11 | | 364 | 354 | 364 | 351 to 353 | |
| perp_adv28 | 10-05 to 10-21 | GRT, 1 a day | 364 | 355 | 364 | 355 | 352 to 355 |
| net3 (made from the panel) | 10-03 to 10-05 | 352 from 10-26 | 352 | 352 | 352 | | |
| net5 | 10-01 to 10-05 | 352 from 10-24 | 352 | 352 | 352 | | |
| net7 | 09-29 to 10-05 | 352 from 10-22 | 352 | 352 | 352 | | |

Sweep panel, 1,756 rows more (886 on 10-28, 869 on 10-31, GRT on 10-05), the same cells with exact=True:

| columns | GRT only | every other perp, changed cells a day |
|---|---|---|
| close, qv, funding (new rows) | 10-05 | 886 on 10-28, 869 on 10-31 |
| fund_past | 10-05 to 10-07 | 547 to 886, 10-28 to 11-02 |
| adv28 | 10-05 to 10-27 | 733 to 870, 10-28 to 11-27 |
| fund_fwd | 09-28 to 10-05 | 504 to 886, 10-21 to 10-31 |
| fwd | 09-28, 10-05 | 881 on 10-21, 869 on 10-24, and the new rows |

GRT's 10-05 was filled too, which `perp_bar_holes.md` did not list; its days were registered before the build. One thing is
still missing on 10-31: open interest and the long/short ratio of the 20 coins with metrics. Binance's metrics files lack
that day, a hole of its own that no job asks for.

reg7n's fold of 2026Q4 trains on the same 549,476 rows as before. The books' own weekly fits hold the changed rows
(decision days from 09-29 on), so their next refit differs; by how much is not measured.

## Gate 7, the same replay before and after

`review_perps.replay` on the old and the new panel, journals to 2026-12-29. **Known rows: a description, no verdict and no
reason for the switch.** Return over the rows the replay covers (to 12-27), daily correlation of paper and replay, and
the correlation of the second line (filled at the book's own run hour) over its known rows.

| book | rows | paper | replay before | replay after | correlation | at the run hour | gate 7 |
|---|---|---|---|---|---|---|---|
| m4_perps | 63 | +25.31 % | +13.10 % | +19.47 % | 0.39, then 0.47 | 0.60, then 0.60 | fail, still fail |
| funding_carry | 63 | +22.02 % | +25.34 % | +27.57 % | 0.57, then 0.59 | 0.78, then 0.79 | fail, still fail |
| perps_neutral | 64 | +13.35 % | +14.37 % | +17.54 % | 0.62, then 0.64 | 0.77, then 0.76 | fail, still fail |
| m4_hl_small | 56 | +5.14 % | +1.86 % | +6.42 % | 0.73, then 0.76 | 0.82, then 0.82 | pass, still pass |
| picks_ls_v2 | 82 | +20.61 % | +8.85 % | +8.32 % | 0.52, then 0.53 | not computed | not yet (12 of 30 rebalances), the same |

picks_ls_v2 takes its perps from the second builder; other coins on 3 of its 12 rebalances (11-03, 11-10, 11-17).

- Most of m4_perps' step is three return days: 10-29 (+3.8 points), 11-01 (+1.5) and 10-30 (+1.3). On a hole the replay had
  no liquid perp and gave up its book; now it holds one on the day after. The paper books had kept theirs.
- After that the rank buffer carries another book on: m4_perps differs on 60 of 68 return days, m4_hl_small on all 59,
  funding_carry, whose tranches run out, on 15 and not after 11-12.
- "Panel: no perp row" is no reason for a wide row any more, the replay's list of holes is empty.
- The second line's counted rows (after 2026-12-26) and every start date are as registered.
- `results/gate7_perps.json` was not written here. The weekly job (Sunday 22:30 UTC) computes it on the new panel.

## What the paper books could not have known

The filled bars were read on 2026-12-29 between 03:44 and 03:52 UTC (known_us). No run up to and including that
morning's saw one. The rows whose inputs differ are the runs of 2026-10-30 to 11-29 (decision days 10-28 to 11-27):
26 of m4_perps, 26 of funding_carry, 27 of perps_neutral, 28 of m4_hl_small, 25 of m4_ls, 31 of picks_ls_v2 (one choice a
week). On 10-30 and 11-02 the books decided on the day before the hole (10-27 and 10-30). Their weekly fits since early
November also learned from labels without the holes' funding. So the replay after the switch is closer to the rule and
further from what the books knew; where the two part on these rows, that is a reason and no fault of the book. From now on
a lost day is filled before the first book runs, and this difference does not come back.

The first day decided on the new panel is the decision day of the first run after the deploy: 2026-12-28, in the runs of
2026-12-30 from 04:45 UTC, when it is deployed on 12-29.

## panel-fingerprint is red once

On the first run after the switch (09:10 UTC) the feeds row goes red: 364 coin-months of October (perp and label columns)
and 355 of November (perp) changed, computed with its own comparison on the two builds. That is right: these months ended
over 10 days ago, their rows did change, and the check exists to say so. Prices, features and eligibility do not move. It
is not silenced, and the next day compares with the new state and is green again. Any other group or month in that report
would not be from this switch.

## Found on the way

- The low vol leg of perps_neutral's replay took its perps from `lab-cache/cache/perp_daily.parquet`, which
  `paper-families` writes every morning from the owner's separate live copy of the lab, so without the filled days until
  that copy is renewed. `review_perps.sweep_panel` now builds the perps itself (about half a minute more a week). The live
  copy and what it writes are untouched; the paper books read the perps directly.
- The leak harness reads the perps' bars through the same loader, each known at its close like the archive's: it tests
  the builder, not the archive's delay.
- The Upbit readers, `um-daily-rest`'s fresher bars, the recorder, `hl_live`'s code and every journal row are as they were.
  `hl_live` follows the paper book m4_hl_small, whose next weekly fit sees the filled rows; it sends nothing without the
  owner's setup, and whether that exists cannot be seen from here.
