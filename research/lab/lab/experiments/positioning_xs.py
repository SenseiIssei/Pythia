"""Cross-sectional positioning on perpetuals: crowded against uncrowded, long/short.

    PYTHIA_CACHE=<study folder with the xs_daily panel> python -m lab.experiments.positioning_xs

Pre-registered in results/positioning_xs_prereg.md (committed before the metrics were
downloaded and before this file ran). Binance's daily futures metrics (lab.collect.um_metrics:
top traders' account and position ratios, the taker buy/sell ratio, open interest), each
input a z-score against the perp's own last 90 days; crowding = the mean of five z-scores;
long the least crowded, short the most crowded among the 100 most liquid perps
(xs_daily.book), funding paid and received, Kraken Futures costs, the residual after the
low-vol book and BTC judged from 2024 (funding_carry's machinery, round_two). Writes
results/positioning_xs.md below the marker and <reports>/positioning_xs/latest.*.

Run once, on 2026-12-23, by results/positioning_xs_addendum_prereg.md: the panel stored in PYTHIA_CACHE (never
rebuilt here), decision days to LAST_DAY so nothing from R6's lockbox is read, the coverage printed before any book
and a stop below MIN_SCORED, Kraken's listing as the paper books stored it, the DSR also over today's registry.
Binance has no top-trader ratios for most of 2022 (results/positioning_xs_addendum2_prereg.md): scores start on
SCORED_FROM, the stop guards the judged years, and R with betas fitted from there is shown and judges nothing.
"""

from __future__ import annotations

import json

import numpy as np
import polars as pl

from .. import report
from ..collect import um_metrics
from ..data import ROOT
from . import director_common as dc
from . import round_two as r2
from . import xs_daily as xs

NAME = "positioning_xs"
SEL_FROM, FIT_FROM, FIT_TO = "2022-03-15", "2022-03-15", "2023-12-31"
WINDOW, MIN_OBS, CLIP = 90, 60, 5.0
LAST_DAY = "2026-06-28"          # the last decision day: its holding ends 2026-06-30 01:00, before the lockbox
SCORED_FROM = "2023-02-12"       # the first day with at least 40 of the 100 scored
N_LIQUID, MIN_SCORED = 100, 90   # the run stops when a judged year's median day has fewer of the 100 scored
LISTING = ROOT / "paper" / "funding_carry" / "state.json"
COMPONENTS = ("z_acct", "z_pos", "z_taker", "z_oi3", "z_oi7")
VARIANTS = [(f"crowding · {k}/{k} · " + ("3-day tranches" if h == 3 else "weekly tranches"), "s_crowd", k, h)
            for k in (10, 20) for h in (3, 7)]


def signals(arrs: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """The five z-scores and the composite for one perp on a gap-free calendar."""
    lo = np.log(np.where(arrs["oi"] > 0, arrs["oi"], np.nan))
    g3, g7 = np.full_like(lo, np.nan), np.full_like(lo, np.nan)
    g3[3:], g7[7:] = lo[3:] - lo[:-3], lo[7:] - lo[:-7]
    z = {"z_acct": r2.zscore_own(arrs["top_acct"], WINDOW, MIN_OBS),
         "z_pos": r2.zscore_own(arrs["top_pos"], WINDOW, MIN_OBS),
         "z_taker": r2.zscore_own(arrs["taker"], WINDOW, MIN_OBS),
         "z_oi3": r2.zscore_own(g3, WINDOW, MIN_OBS),
         "z_oi7": r2.zscore_own(g7, WINDOW, MIN_OBS)}
    Z = np.clip(np.column_stack([z[c][:, 0] for c in COMPONENTS]), -CLIP, CLIP)
    crowd = np.where(np.isfinite(Z).all(1), Z.mean(1), np.nan)
    out = {f"s_{c[2:]}": -z[c][:, 0] for c in COMPONENTS}          # contrarian sign
    out["s_crowd"] = -crowd
    return out


def signal_frame() -> pl.DataFrame:
    m = um_metrics.load()
    if m.is_empty():
        raise SystemExit("no metrics stored: run python -m lab.collect.um_metrics first")
    return r2.per_perp(m.rename({"day_us": "day"}), ["oi", "top_acct", "top_pos", "taker"], signals)


def cut(P: pl.DataFrame) -> pl.DataFrame:
    """The panel to LAST_DAY; a net label whose window (the entry of d to the entry of d+h) runs past the last
    holding's end is null."""
    last = dc.us(LAST_DAY)
    return P.filter(pl.col("day") <= last).with_columns(
        **{f"net{h}": pl.when(pl.col("day") <= last - (h - 1) * xs.DAY_US).then(pl.col(f"net{h}")) for h in (3, 7)})


def coverage(panel: pl.DataFrame, sig: pl.DataFrame, last: pl.DataFrame) -> dict:
    """What the books can see, from SEL_FROM to LAST_DAY, no return read. `panel`: day, perp, eligible, perp_adv28;
    `last`: (perp, last), each perp's last day with metrics. Per year how many of the day's N_LIQUID most liquid
    eligible perps have a score (days with fewer than N_LIQUID perps count as they are), and the perps still among
    them after their metrics ended or without any."""
    e = (panel.filter(pl.col("eligible") & pl.col("perp").is_not_null() & pl.col("perp_adv28").is_not_null()
                      & pl.col("day").is_between(dc.us(SEL_FROM), dc.us(LAST_DAY)))
         .with_columns(rk=pl.col("perp_adv28").rank("ordinal", descending=True).over("day"))
         .join(sig.select("day", "perp", "s_crowd"), on=["day", "perp"], how="left").join(last, on="perp", how="left"))
    top = e.filter(pl.col("rk") <= N_LIQUID).with_columns(
        ok=pl.col("s_crowd").is_not_null() & pl.col("s_crowd").is_not_nan())
    d = top.group_by("day").agg(n=pl.col("ok").sum()).with_columns(year=pl.from_epoch("day", "us").dt.year())
    years = d.group_by("year").agg(days=pl.len(), median_scored=pl.col("n").median(), min_scored=pl.col("n").min(),
                                   days_under_90=(pl.col("n") < MIN_SCORED).sum()).sort("year").to_dicts()
    ended = e.filter(pl.col("last").is_not_null() & (pl.col("day") > pl.col("last")))
    gone = (top.filter(pl.col("last").is_null() | (pl.col("day") > pl.col("last"))).group_by("perp", "last")
            .agg(days=pl.len(), a=pl.col("day").min(), b=pl.col("day").max()).sort(["days", "perp"], descending=[True, False]))
    return {"years": years, "ended_perps": int(ended["perp"].n_unique()), "ended_days": ended.height,
            "ended_days_top": ended.filter(pl.col("rk") <= N_LIQUID).height,
            "early": [{"perp": r["perp"], "metrics_to": dc.day_str(r["last"]) if r["last"] is not None else "no file",
                       "days_in_top_100_after": r["days"], "from": dc.day_str(r["a"]), "to": dc.day_str(r["b"])}
                      for r in gone.iter_rows(named=True)]}


def stored_listing() -> dict[str, str]:
    """{coin: symbol} Kraken Futures lists, as the funding_carry paper book stored it; {} without its state."""
    try:
        return dict(json.loads(LISTING.read_text(encoding="utf-8"))["kraken_listing"]["symbols"])
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def by_year(res: dict) -> list[dict]:
    """The pick, its low-vol book, BTC and R (frozen betas, intercept kept) per year at 10 bps."""
    d, j = res["daily"], res["by_cost"][r2.JUDGED]
    p, lv, btc = (np.array(d[c]) for c in ("pick", "lowvol", "btc"))
    R, y = p - j["b_lowvol"] * lv - j["b_btc"] * btc, np.array([int(x[:4]) for x in d["day"]])
    return [{"year": int(v), "days": int((y == v).sum()), "pick": dc.sharpe(p[y == v]),
             "pick_ret_pct": float(np.prod(1 + p[y == v]) - 1) * 100, "lowvol": dc.sharpe(lv[y == v]),
             "btc": dc.sharpe(btc[y == v]), "R": dc.sharpe(R[y == v])} for v in np.unique(y)]


def refit(res: dict) -> dict:
    """R's holdout Sharpe at 10 bps with the pick's betas fitted from SCORED_FROM (the empty days left out); judges
    nothing."""
    from .m4_residual import ols
    d = res["daily"]
    day, p, lv, btc = (np.array(d[c]) for c in ("day", "pick", "lowvol", "btc"))
    fit, X = (day >= SCORED_FROM) & (day <= FIT_TO), np.column_stack([lv, btc])
    coef, r2_ = ols(p[fit], X[fit])
    R = p - X @ coef[1:]
    return {"days": int(fit.sum()), "b_lowvol": float(coef[1]), "b_btc": float(coef[2]), "r2_fit": float(r2_),
            "R_hold": dc.sharpe(R[day >= res["hold_from"]])}


def registry_dsr(res: dict) -> dict:
    """The DSR of R and of the pick in the holdout over today's registry of all (R5), these 5 trials in it."""
    d, j = res["daily"], res["by_cost"][r2.JUDGED]
    h = np.array(d["day"]) >= res["hold_from"]
    p, lv, btc = (np.array(d[c])[h] for c in ("pick", "lowvol", "btc"))
    pl_ = dc.pool([r["hold_10bps"] for r in res["rows"]] + [j["R_hold"]])
    return {**pl_, "R": dc.deflated(p - j["b_lowvol"] * lv - j["b_btc"] * btc, pl_), "pick": dc.deflated(p, pl_)}


def main() -> None:
    path = xs.CACHE / "xs_daily_panel.parquet"
    if not path.exists():
        raise SystemExit(f"no stored panel at {path}: the addendum reads one and builds none")
    sig = signal_frame()
    last = um_metrics.load().group_by("perp").agg(last=pl.col("day_us").max())
    cov = coverage(pl.read_parquet(path, columns=["day", "perp", "eligible", "perp_adv28"]), sig, last)
    print(json.dumps(cov, indent=1), flush=True)
    if min(r["median_scored"] for r in cov["years"] if r["year"] in r2.YEARS_OOS) < MIN_SCORED:
        raise SystemExit(f"a judged year's median day has fewer than {MIN_SCORED} scored perps: stopped before any return")
    cols = ["s_crowd"] + [f"s_{c[2:]}" for c in COMPONENTS]
    M, fund_end = r2.load_matrices(sig, cols, cut)
    print("matrices ready", flush=True)
    res = r2.perp_study(M, min(fund_end, dc.us(LAST_DAY)), VARIANTS, SEL_FROM, FIT_FROM, FIT_TO,
                        {c: M[c] for c in cols}, stored_listing())
    res["perps_with_metrics"] = int(sig["perp"].n_unique())
    res["cover"], res["by_year"], res["registry"], res["refit"] = cov, by_year(res), registry_dsr(res), refit(res)
    write(res)


def write(res: dict) -> None:
    intro = (f"Positioning from Binance's daily futures metrics ({res['perps_with_metrics']} perps, "
             "`lab.collect.um_metrics`), each of five inputs (top-trader account and position ratio, taker buy/sell "
             "ratio, open-interest growth over 3 and 7 days in contracts) a z-score against the perp's own previous 90 "
             "days; score = minus their mean (long the least crowded). Scores `s_acct` to `s_oi7` in the IC table are "
             "the single components with the same contrarian sign.")
    text = r2.perp_markdown("Cross-sectional positioning on perpetuals", "positioning_xs_prereg.md", intro, res)
    c, g, f, j = res["cover"], res["registry"], res["refit"], res["by_cost"][r2.JUDGED]
    text += "\n".join([
        "\n## By year at 10 bps (2022 and 2023: selection window)\n",
        dc.table(res["by_year"], ["year", "days", "pick", "pick_ret_pct", "lowvol", "btc", "R"]),
        "\nSharpes, and the pick's return in the year's days; R with the frozen betas.\n",
        "\n## R with the betas of the scored days (judges nothing)\n",
        f"Fitted {SCORED_FROM} to {FIT_TO} ({f['days']} days) instead of the registered window with its empty days: "
        f"betas {f['b_lowvol']:+.2f} on low vol and {f['b_btc']:+.2f} on BTC (registered {j['b_lowvol']:+.2f} and "
        f"{j['b_btc']:+.2f}), R {f['R_hold']:.2f} in the holdout (registered {j['R_hold']:.2f}).\n",
        "\n## The DSR against today's registry\n",
        f"R {g['R']:.4f}, the pick {g['pick']:.4f} (higher is better, pass at 0.95) over {g['n_total']:,} trials of all "
        f"families, the 5 of this study in them; the best noise trial sits at {g['sr0_annual']:.2f} a year.\n",
        "\n## Coverage (before any book)\n",
        f"How many of the day's {N_LIQUID} most liquid eligible perps have all five z-scores:\n",
        dc.table(c["years"], ["year", "days", "median_scored", "min_scored", "days_under_90"]),
        f"\n{c['ended_perps']} perps were still eligible after their metrics ended ({c['ended_days']:,} days, "
        f"{c['ended_days_top']} of them among the {N_LIQUID}): the collector stops at a perp's last day in the top 120. "
        "Among the 100 without a file or after its end:\n",
        dc.table(c["early"], ["perp", "metrics_to", "days_in_top_100_after", "from", "to"])]) + "\n"
    dc.write_results(NAME, text)
    report.write(NAME, text, res)


if __name__ == "__main__":
    main()
