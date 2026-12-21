# xs_daily's T1 leak: the cause in build_panel, the fix, and M4S2, FCS2 and PNS2B restated on the clean panel (pre-registration)

Pre-registered 2026-12-21, before the fix is written and before any number on the fixed panel. A repair of data, not
a study: no rule, parameter, universe, cost or window of a book changes. What was looked at before writing: the T1
report `<data>/reports/leak/latest.md` (red since 2026-12-01: "(rows) at 2025-11-27 moves when the data after
2026-04-12 01:05 changes"), `lab.experiments.xs_daily`, `lab.leak.checks.xs_builder`, `results/xs_daily_pit.md` and the
symbols of M4L's frozen panel (`<data>/lab-cache/m4l_panel.parquet`, stamp 36774aa37afa: 13 old segments `X~0`,
4,940 eligible coin-days, none with a perp; BTCUSDT one segment). No return, Sharpe or book value was read.

## The cause, as found in the code

`picks.hourly_segments` starts a new segment after a gap of over three days or a tenfold hour, both judged on bars
before the break. `xs_daily._symbol_frames` then names every segment but the last after its position:

    name = sym if j == len(segs) - 1 else f"{sym}~{j}"

so a segment is called `X` while it is the ticker's last and `X~0` from the day a later segment appears, which is
known only after that day. `build_panel` reads two things from that name:

    btc = p.filter(pl.col("symbol") == "BTCUSDT").select(
        "day", btc_ret="ret", btc_r1="r1", btc_r7="r7", btc_vol28="vol28")
    ...
    btc28 = p.filter(pl.col("symbol") == "BTCUSDT").select("day", _b28="r28")
    ...
    p = (p.with_columns(base=pl.col("symbol").str.strip_suffix("USDT"))
         .join(pf, on=["day", "base"], how="left")

`"XUSDT~0".strip_suffix("USDT")` stays `"XUSDT~0"`, so an old segment joins no perp: no `perp`, funding, basis,
`perp_share`, `perp_adv28`, open interest, and so it is outside every perp book's universe for its whole life. And a
BTC segment renamed `BTCUSDT~0` loses the BTC columns of every coin on its days (`btc_r1`, `btc_r7`, `btc_vol28`,
beta, correlation, residuals, `ivol56`). On a build cut at t the same segment is still `X` and has all of them.

In the harness (`xs_builder`, the newest 500 days of BTC, ETH and three young listings) a missing, shifted or shuffled
hour after t splits BTC's or ETH's segment there, and every row before it changes: a rolling dependency on whatever
data follows, which is why the red row and the data date move one week per run. On the real panel the 13 old
segments are the instances (CVC, LUNA, BNX, FTT and STRAX have a perp; `results/xs_daily_pit.md` named the perp half
of this and restored it in its point in time panel, but the builder kept the join, so T1 stayed red).

## The fix

The segment names stay as they are (every reader that skips `~` is unchanged). What build_panel joins comes from the
ticker, the name before `~`, which a cut build gives the same segment:

- the BTC columns from the rows of ticker BTCUSDT that have a daily return (one a day: two segments of a ticker never
  both have 20 hours of one day);
- the perp join (`xs_daily.perp_join`, the same join and the same basis and `perp_share` as now) on the ticker's base.

A test builds a fixture panel through the harness: red before the fix, green after. `lab.leak.checks.xs_builder` is
then run on the server's raw rows (T1, all its kinds and cuts) and must be green.

picks_ls_v2's red line has the same rule in its own code (`picks.build_raw` and `picks_ls`, which do not call
xs_daily's builder); it is fixed here only if it calls the code changed above. If not, it is named and left.

## The clean panel and the restatement

The clean panel: M4L's frozen panel (stamp 36774aa37afa, cut 2026-06-30) with `xs_daily.clean_panel` applied: the
rows of old segments joined again through `perp_join` to `perp_daily` cut at 2026-06-30, every other row as frozen.
On the frozen panel this is what the fixed builder gives from the same rows (BTC has one segment there, so the BTC
half changes nothing; only rows of `X~j` symbols change their perp columns). A test checks clean_panel of the old
build against the fixed build on a fixture. Unlike xs_daily_pit's panel it also gives the old segments' carried days
after the next listing their perp (as a cut build does), which feeds their last funding-aware labels.

Then, with OMP_WAIT_POLICY=PASSIVE, the registry a copy of `<data>/trials/registry.jsonl`:

- `lab.experiments.m4_step2`: the band check on the frozen panel as before (it proves the code still gives M4L's
  stored series), then every number of M4S2 on the clean panel (reg7n refit walk forward under the clean panel's hash).
- `lab.experiments.funding_carry_step2`: FCS2 on the clean panel (its own check is internal to the panel).
- `lab.experiments.perps_neutral_step2b`: PNS2B on the clean panel in place of its point in time panel; its component
  checks compare against the restated M4S2 and FCS2 series.

`results/xs_daily_leak_fix.md` (and `.json`, which keeps the old numbers) then states old against new per book: late
Sharpe, on-time Sharpe at era costs, DSR over R5 and the family, PBO, the band's median and its edges (FCS2's and
PNS2B's band series, which `lab.paper.forward_report` reads) and every step-2 condition; Gate 7's replay correlation
only if `lab.paper.review_perps` reruns without a refit.

## Decision rule

The restated M4S2, FCS2 and PNS2B records (`results/m4_step2.*`, `results/funding_carry_step2.*`,
`results/perps_neutral_step2b.*`) and their bands replace the old ones; the ladder and the forward report read them
from the same paths. Nothing else is chosen from the result: no rule, parameter, universe or cost changes whatever the
numbers. The result says plainly whether any book's band or step-2 verdict moved. m4_perps' and m4_hl_small's forward
bands come from M4L's export in `<data>/lab-cache`, not from M4S2; they stay until the owner exports again.

The paper books are not changed here. But they read build_panel's cache: from the next rebuild the old segments carry
their perp in the M4 books' training rows, so m4_perps', m4_hl_small's and perps_neutral's targets can change at the
next weekly refit, and funding_carry's universe can hold an old segment's days with a perp.

## Trials

**0 new trials.** A restatement of registered rules on corrected data: the reruns register the same ids as M4S2 (30),
FCS2 (16) and PNS2B (26) in the run's copy of R5's registry, and the first id wins, so N does not grow. Declared in
`lab.ops.trial_audit`.
