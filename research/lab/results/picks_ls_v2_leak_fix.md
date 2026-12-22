# picks_ls_v2_leak_fix: T1's red picks_ls_v2 row fixed, PLS2 restated

Run 2026-12-22 on the server's hist (read only, scratch folder, the heavy lock for the fits), as pre-registered in
`results/picks_ls_v2_leak_fix_prereg.md` (f806c60, committed before the fix and before any number) and its addendum
`results/picks_ls_v2_leak_fix_rounding_prereg.md` (e4c2fa2, committed after the segment fix showed a second cause on
the server's rows and before any number of the fixed code; it lists what was known then). Numbers in
`results/picks_ls_v2_leak_fix.json`; PLS2's record before the restatement in `results/picks_ls_v2_leak_fix_old.json`.
0 new trials (`--no-register`, both texts declared with 0 in `lab.ops.trial_audit`).

## What was wrong, what changed

1. **The segment rule** (as in `results/xs_daily_leak_fix.md`): an older segment of a ticker is X~j only once a later
   listing exists. `picks.build_raw` joined the perp features on that name and took BTC's closes from its last segment;
   PLS2's frame, `picks_ls.main` and T1's row joined the score's perp on it. All take the ticker now:
   `picks.ticker_base` (which `xs_daily.perp_join` uses too) and `xs_daily.perp_join` in `build_raw`, BTC from all its
   segments.
2. **Funding sums at exactly zero** (the addendum): rates are multiples of 1e-8, but a rolling float sum of them that
   is exactly 0 comes out up to +-7e-18, its sign set by the series' length. That flipped picks_ls_v2's short filter
   (`fund_past >= 0`) between a full and a cut build (BNBUSDT on 2026-11-18, -24, -25). `fund7` (M2 v2's feature) and
   picks_ls_v2's `fund_past` are rounded to 12 decimals right after their sums (smallest real sum 1e-8). `fund_past`
   only where picks_ls_v2 reads it (`perp_panel(exact=True)`: PLS2, T1's row, the forward report's replay, the paper
   book with `--v2`); the v1 paper book `picks_ls`, `picks_ls.main`, `fam_common`, `m2_v3` and `paper/perps_neutral`
   keep the unrounded sum.

## Checks

| check | old code | segment fix | final |
|---|---|---|---|
| fixture: a coin and BTC listed again later, every kind at two cuts | red (4 tests) | green | green |
| fixture: three days of exactly zero funding, full and cut alike, zero is "not negative" | red | red (6 to 8 shorts instead of 10) | green |
| T1 on the server's rows (25 coins, 400 days) | red: "(rows) at 2026-01-16 ... after 2026-06-03 06:00 (nan, shift, shuffle)" | red: "(rows) at 2026-11-18 ... after 2026-11-30 20:00 (recursive)" | **green, 12 runs at 2026-06-03, 2026-09-01, 2026-11-30** |

On disk 14 of 720 spot tickers have an older segment; BTC has one, so M2 v1's raw panel is the same under both codes
(593,797 rows, equal). M2 v2's raw panel gains the perp features on 1,870 coin-days of five older segments (CVC 729,
LUNA 465, BNX 301, FTT 214, STRAX 161, all before 2024-03-20) and differs elsewhere only in `fund7` by at most 2.2e-16.

## PLS2, restated

Every run PLS2's own main() with the rule, costs, windows and cut unchanged; the replay check passes in all (234
weeks, 16 variants, at most 7.6e-16). M2 v1's scores of the run day in all but rebuild A.

| run | code | M2 v2 scores | late Sharpe (CAGR) | on time, era costs | DSR all | PBO | band Sharpe | step 2 |
|---|---|---|---|---|---|---|---|---|
| old (2026-12-01) | old | 7b5b39d8b3ca of 2026-11-10 | 1.13 (32.8 %) | 0.94 | 0.000 | 0.61 | 0.89 | fails |
| rebuild A | old | 66db2514c0de of 2026-12-08 (on disk) | 1.25 (37.6 %) | 1.25 | 0.001 | 0.29 | 1.20 | fails |
| rebuild B | old | 578d415e6928, refit on the run day | 1.25 (38.3 %) | 1.05 | 0.001 | 0.46 | 1.00 | fails |
| segment fix, join only | segment | rebuild B's | 1.25 (38.3 %) | 1.05 | 0.001 | 0.47 | 1.00 | fails |
| segment fix | segment | 9aac5e167c98, refit | 1.37 (42.0 %) | 1.46 | 0.001 | 0.16 | 1.41 | fails |
| final, join and filter only | final | rebuild B's | 1.25 (38.3 %) | 1.05 | 0.001 | 0.47 | 1.00 | fails |
| **new (final)** | final | c0f49be76f8c, refit | **1.33 (40.2 %)** | **1.41** | **0.001** | **0.22** | **1.35** | **fails** |
| new, refit | final | ce260bd35747, second build | 1.33 (40.2 %) | 1.41 | 0.001 | 0.22 | 1.35 | fails |

DSR over the family (hand) is 0.000 in every run, over small 0.06 to 0.12; the pool is today's 7,769 (7,661 on
2026-12-01). M2 v2's out of sample rank IC: old code 0.137, segment fix 0.138, final 0.136 (0.172, 0.173, 0.170 among
the 50 most liquid).

**No verdict moves: picks_ls_v2 fails step 2 in every run, on DSR (0.001 against 0.95) and, in all but one, on PBO.**
"new" replaces `results/picks_ls_v2_step2.json` and `.md` (its band, Sharpe 1.35 over 903 days, is what the forward
report reads after a deploy).

What moves what, honestly:

- The score to perp join alone moves nothing measurable (join only = rebuild B but PBO 0.46 to 0.47): four of the
  five older segments end before the judged window (2024-01-01), STRAX's on 2024-03-19.
- The perp features in M2 v2's training move the scores of every coin-day (refit), and with them the book: segment fix
  over rebuild B late 1.25 to 1.37, on time 1.05 to 1.46, PBO 0.46 to 0.16, band 1.00 to 1.41.
- The rounding moves `fund7` by at most 2.2e-16 outside exact zeros, yet the refit moves all scores again (by up to
  1.47) and the book with them: late 1.37 to 1.33, on time 1.46 to 1.41, PBO 0.16 to 0.22, band 1.41 to 1.35.
- Rebuilding alone (old code, newer data) moved the old record as much: late 1.13 to 1.25, on time 0.94 to 1.05 or
  1.25, PBO 0.61 to 0.29 or 0.46, band 0.89 to 1.00 or 1.20.
- A second build and refit on the same data gives the same scores (largest difference 2.2e-16) and the same numbers:
  M2's fit is deterministic, but chaotic in its input; differences of rounding size in one feature move the book's
  Sharpe by about 0.05 and its PBO across the 0.2 bar.

So the fix's effect on PLS2 is not separable from what any rebuild does: the PLS2 Sharpes and PBO are one draw of
M2's refit, with a spread of about 0.5 Sharpe (on time and band) and 0.45 PBO across the runs here. The old scores frozen on 2026-12-01
are no longer on the server or the PC, so "old" could not be rerun from its inputs.

## The paper book after a deploy

`lab.paper.picks_ls --v2` refits M2 v2 on every rebalance (every 7 days, due 6 hours early; the last 2026-12-16
05:31 UTC, so the next is the run of 2026-12-23 around 05:30 UTC, the old code if not deployed by then). With the fixed
code its training gains the older segments' perp features and the rounded `fund7`, and its short filter reads the
rounded `fund_past`. Its choice on today's data (2026-12-22, read only, the live list replaced by the perps with a bar
that day): 18 of 20 names the same; long LINK becomes SOL, short ARB becomes UNI. The book's stored choices (11
rebalances, 2026-10-07 to 2026-12-16) were never decided by the rounding: on 2026-12-02, -09 and -16 one perp among
the 50 most liquid had exactly zero 3-day funding and a negative residue (ANTUSDT), but its spot pair ended in 2024
and it was never scored. The restated PLS2's frozen scores are in the scratch folder only (`/tmp/plsfix/runs/new/rep/
picks_ls_v2_step2/`); the forward report's replay freezes whatever `reports/picks_v2` holds when it first runs.

## Other places with the same rule, not changed

- `m2_v3` (`lab.experiments.m2_v3`, M2 v3): its own segment names, `strip_suffix("USDT")` for the perp base and BTC
  from `picks.daily_bars` (last segment).
- `picks.main`: the BTC benchmark row (`sy_o == "BTCUSDT"`) and the regime filter (`daily_bars("BTCUSDT")`); BTC has
  one segment.
- `fam_common` (`ni["BTCUSDT"]`) and `fam_breakout`, `fam_funding`, `blend_study` (`P.col("BTCUSDT")`): BTC's column by
  name in panels with segment names; BTC has one segment.
- `lab.paper.picks_ls.pick_book` joins today's scores on `strip_suffix("USDT")`: today's rows are each ticker's last
  segment, named as the ticker, so it cannot leak; left as it is.

xs_daily has the same zero noise, reported only: in the stored panel `fund7` is a residue (0 < |x| < 1e-12, up to
7.8e-18) on 3,150 rows (1,492 negative; 965 of them eligible) against 3,870 exact zeros, `fund1` on 1 row and
`fund_hold` on 3. Its books rank on `fund7` (carry F7, M4's feature), where a residue can reorder coins tied at zero.
