# The perps panels read the filled daily bars (pre-registration)

Registered 2026-12-29, committed alone, before the code and before any panel or replay is built on the filled bars. Care,
not a study: no rule, model setting, signal or parameter changes, nothing is searched. Context:
`results/panel_holes.md` (the cause), `results/perp_bar_holes.md` (the repair, and its section "What a switch would
touch"), `results/panel_fingerprint.md`, `results/gate7_perps_prereg.md`, `results/gate7_book_hour_prereg.md`.

Looked at before writing: `reports/um_daily_rest/latest.md` of 2026-12-29 (1,857 symbol days missing, 1,756 filled, 101
unanswered, 0 open, parity equal on 150 of 150 symbol days), the filled bars per day (886 on 2026-10-28, 869 on 10-31, 1 on
10-05, GRTUSDT) and the code of the readers. No panel was built, no return, score, fill or replay on the filled bars seen.

## Which readers switch

Two builders take `lab.collect.um_daily_rest.perp_bars_filled()` instead of the files of `hist/binance_um/klines_1d`:

1. `lab.experiments.xs_daily.perp_daily`, the perp columns of the xs_daily panel.
2. `lab.experiments.picks_ls.perp_panel`, the perps of the sweep panel (`fam_common._perp_daily`: perp_ok and funding;
   `perps_neutral.with_fresh_perps`) and of M2 (`picks.perp_features`, `picks_ls`, `m2_v3`).

Whatever is built from these two follows: m4_ls, m4_perps, m4_hl_small, m4_hl_5x5, funding_carry, perps_neutral, picks_ls,
picks_ls_v2, the M2 v3 shadow and their gate 7 replays. `perp_bars_filled()` learns which data folder to read, so that the
leak harness and the tests, which point the builders at a scratch copy, do not get the real folder's bars. The harness's
own raw perp rows for these builders come from the same loader.

Not switched: the Upbit readers (`upbit_listing_fade.bars`, `upbit_fade_control.quote_volumes`, `paper.upbit_fade`), the
fresher bars of `um-daily-rest` (`klines_1d.parquet` there, its verdict is open), the recorder, `hl_live`, every rule.

The archive's bar stays wherever both have a day. A filled bar enters at its own day, as an archive bar does; its known_us
is not a filter (the panel is by market day, the archive's bars have no known time either). What the paper books could not
have known is said in the write-up.

## Which cells may change

Days are decision days (UTC), both ends included. The holes 10-28 and 10-31 change every perp with a filled bar; GRT is the
one single day (10-05) that was filled, so it alone has an earlier window. `perp_bar_holes.md` lists the first three
columns of the first table; GRT's days are added here from the stored bars and the same arithmetic.

### xs_daily panel

| columns | days, every coin with a perp | GRT besides |
|---|---|---|
| perp, perp_qv, basis, perp_share, fund1, fund_hold, oi_chg1, oi_chg7, ls_top | 10-28, 10-31 | 10-05 |
| fund7 | 10-28 to 11-06 | 10-05 to 10-11 |
| perp_adv28 | 10-28 to 11-27 | 10-05 to 11-01 |
| net3 / net5 / net7 (made from the panel, not stored) | 10-26 / 10-24 / 10-22 to 10-31 | 10-03 / 10-01 / 09-29 to 10-05 |

Nothing else: no row more or less, no price, spot feature, `eligible`, market column or plain label (R1, fwd1, fwd3). The
features are ranks across a day's coins, so on GRT's days the ranked fund1, fund7, basis and perp_share move a little for
every coin; the comparison is on the panel's raw cells.

### Sweep panel (perp_panel)

| columns | days, every perp with a filled bar | GRT besides |
|---|---|---|
| a new row with all columns | 10-28, 10-31 | 10-05 |
| fund_past (3 rows) | 10-28 to 11-02 | 10-05 to 10-07 |
| adv28 (28 rows) | 10-28 to 11-27 | 10-05 to 11-01 |
| fund_fwd (the 7 rows after) | 10-21 to 10-30 | 09-28 to 10-04 |
| fwd (the close 7 calendar days on) | 10-21, 10-24 | 09-28 |

close, qv and funding of a day that had a bar do not change.

**Changed** means by more than 1e-9 relative (`um_daily_rest`'s own tolerance; for the funding columns 1e-12 absolute, the
builder's rounding). A rolling float sum keeps a residue of its past, so later days may differ in the last bits; those cells
are counted and shown as residue, not as a change.

## What stops the switch

Any one of these, and the readers stay on the files, with the write-up saying why:

1. The parity of the filled bars is not "equal".
2. Without a filled file one of the two panels is not equal, bit for bit after sorting by its keys, to the one the code of
   today builds from the same files (on the server's data, and in a test on a small lake).
3. A changed cell outside the lists above.
4. 2026-10-28 or 10-31 has perp rows for less than 95 % of the perps of the day before in the xs_daily panel.
5. `lab.leak` is red on funding_carry, m4_perps, m4_hl_small, the xs_daily builder or picks_ls_v2 with the new panel, and
   not with the old one for the same reason.
6. A replay that runs on the old panel fails on the new one.

## Gate 7, before and after

`review_perps.replay` for m4_perps, funding_carry, perps_neutral and m4_hl_small on the old and on the new panel, both built
from the same stored files on the same day, over the journals as they are, with the line at the book's own run hour; one table
with the return, the correlation and gate 7 of each. picks_ls_v2 is run as well when it fits, because its perps come from
the second builder. These rows are known: they are a description and never judged, whichever way they move, and no return is a
reason for or against the switch. The registered lines and their start dates (rows after 2026-12-26, picks_ls_v2 after
2026-12-28) stay. Past journal rows stay. The report names the first day decided on the new panel.

A replay on the filled bars is closer to the rule and further from what the paper books knew: they decided without them.

## panel-fingerprint

The feeds row will be red once, on the first run after the switch: October is a month that ended more than 10 days ago and
its perp cells change (November's too). That is what the check is for. It is not silenced, no recipe or threshold changes;
the next day compares with the new state.

## Trials

**0 trials.** No configuration is chosen and nothing is searched; the replays run the registered rules again on repaired data.
Declared in `lab.ops.trial_audit`.
