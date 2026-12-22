# T1's red line in picks_ls_v2 fixed, PLS2 restated: pre-registration

Pre-registered 2026-12-22, before the fix is committed and before any run that makes a performance number. The same
cause and the same fix as `results/xs_daily_leak_fix_first_prereg.md`, now in picks_ls_v2's own code. Paper only:
nothing a live bot, a wallet or the engine reads changes; the running paper book's code, state, journal and models are
not touched (its model is refit from `picks.build` on every rebalance, see "After a deploy").

## Why

T1's check after the deploy of 2026-12-22 16:46 UTC has `xs_daily.build_panel` green and `picks_ls_v2` red: "(rows) at
2026-01-16 moves when the data after 2026-06-03 06:00 changes (nan, shift, shuffle)". PLS2's own run of the row
(`results/picks_ls_v2_step2.json`, 2026-12-01) had it red the same way. `results/xs_daily_leak_fix.md` left this copy
of the rule for its own task.

## The cause, as found in code

`picks.build_raw` names a ticker's older segment X~j only once a later segment exists (`picks.hourly_segments`: a gap
of over three days or a tenfold hour), and then

- joins the perp features (fund7, basis, perp_share) on `symbol.str.strip_suffix("USDT")`: "XUSDT~0" joins no perp, so
  an older segment loses them in every build after the next listing, and had them in every build before;
- takes BTC's close from `daily_bars("BTCUSDT")`, the last segment only: once BTC breaks after t, every coin's
  `btc_r28` and `resid28` before the break are null and `drop_nulls(FEATURES)` drops the rows.

The score to perp join takes the base from the segment's name in the same way in `lab.leak.checks.pls_decisions` (T1's
row), `picks_ls_v2_step2.frame` (PLS2) and `picks_ls.main` (the selection study whose `--v2` table picked the rule): an
older segment's score joins no perp.

Known before any number (server hist, 2026-12-22): 720 spot tickers, 14 with an older segment (BNX, BTCST, COCOS, CVC,
DREP, FTT, KEY, LUNA, NBT, QUICK, STRAX, SUN, USDS, VIDT), BTC one segment. So on disk the BTC half changes no row, and
M2 v1's panel (no perp features) is the same under the fix; M2 v2's panel gains the perp features of the older
segments that had a perp, and PLS2's frames gain the older segments' scores for days their ticker's perp traded.

## The fix

Nothing in picks_ls_v2's build or selection joins on a segment's name any more; the ticker is the name up to "~":

- `picks.build_raw` joins the perp features with `xs_daily.perp_join` (the same function as the M4 panel, no second
  copy) and drops what picks did not keep (`perp_qv`, `base`);
- BTC's daily bars come from all its segments;
- the three score joins take the base from one helper for the ticker's base, which `xs_daily.perp_join` uses as well.

Names stay as they are (X~j), so segments stay apart in the rolling features and the ranking. The rule, its parameters,
costs, windows, cut (2026-06-30), trial ids and the decision rule below do not change.

Other places in the lab with the same rule are listed in the result, changed only where they belong to picks_ls_v2.
`lab.paper.picks_ls.pick_book` joins today's scores on `strip_suffix("USDT")` too; today's rows are always the last
segment, named as the ticker, so that line cannot leak and is left as it is (the book's code is not touched).

## Checks

1. Tests: on PLS2's harness fixture (`tests/test_picks_ls_v2_step2.py`) a coin listed again later and BTC listed again
   later are red before the fix (the test that asserts red today) and green after; every kind (nan, shift, shuffle) at
   two cuts green after. New tests fail on the old code.
2. T1 on the server's rows (`lab.leak.checks.picks_ls_v2`, its 25 coins and newest 400 days) green with the fixed code.

## What is recomputed

All in a scratch folder on the server with the data mounted read only, under the heavy lock for the fits; nothing under
`/srv/pythia-data` or `/opt/pythia-lab` is written. M2's walk-forward (`python -m lab.experiments.picks`, with and
without `--perp-features`) on the server's hist as it stands on the run day:

- M2 v1 once (its panel is the same under both codes: checked by comparing the two builds' raw panels);
- M2 v2 with the old code (rebuild) and with the fixed code (new), and the fixed code a second time from a second
  build of its panel (how far a refit alone moves the scores).

Then PLS2 (`picks_ls_v2_step2 --no-register --no-leak`, rule unchanged) with each set frozen as its scores:

| run | code | M2 v1 scores | M2 v2 scores |
|---|---|---|---|
| old | committed `results/picks_ls_v2_step2.json` (2026-12-01) | as frozen then | 7b5b39d8b3ca of 2026-11-10 |
| rebuild A | old | `reports/picks` on disk | `reports/picks_v2` on disk (2026-12-08, the monthly refit, old code) |
| rebuild B | old | v1 of the run day | v2 old code of the run day |
| join only | fixed | as rebuild B | as rebuild B |
| new | fixed | v1 of the run day | v2 fixed code of the run day |
| new, refit | fixed | v1 of the run day | v2 fixed code, second build |

Each row: the replay check, late Sharpe and CAGR, on time at the era's costs, DSR over R5 (all, hand, small) at the
run's registry, PBO over the 16 variants, the band (10 bps) Sharpe. new minus rebuild B is the fix; rebuild B minus old
and new, refit minus new are what a rebuild alone does. If the fix moves a number by less than a rebuild does, the
result says so. The committed run's frozen scores are no longer on the server or the PC (the 2026-12-01 task folder
is gone, `reports/picks_v2` was refit on 2026-12-08), so "old" cannot be rerun from its inputs; that is stated.

Also from the same fits, stated in the result and not written to `reports/`: M2 v2's out of sample rank IC (old code,
fixed code) and `picks_ls.main --v2`'s 16 variant table on the new scores.

## Decision rule

PLS2's conditions as registered (`results/picks_ls_v2_retro_prereg.md`): one close late and on time at the era's costs
must make money, DSR over R5 and over the family at least 0.95, PBO under 0.2; step 2 passes only if all five pass.
The "new" run replaces `results/picks_ls_v2_step2.json` and `.md` (its band is what the forward report reads after a
deploy) if its replay check passes; the replaced records are kept in `results/picks_ls_v2_leak_fix_old.json`. If the
check fails nothing is replaced and the result says why.

**0 new trials.** A restatement of a registered rule on corrected data: PLS2's 19 trial ids and its 139 development
trials, nothing registered again (`--no-register`), declared with 0 in `lab.ops.trial_audit`.

## After a deploy

`lab.paper.picks_ls --v2` refits M2 v2 on `picks.build(with_perp=True)` on every rebalance (every 7 days, due 6 hours
early). With the fixed code its training rows gain the older segments' perp features, so its targets can change from
its first rebalance after the deploy; today's rows (the last segment of each ticker) are the same. The result names
that day and whether today's targets would differ (the book's choice on today's data with both codes, computed in the
scratch folder, not traded).
