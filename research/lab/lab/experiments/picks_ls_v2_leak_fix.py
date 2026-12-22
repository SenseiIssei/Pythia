"""T1's red line in picks_ls_v2 fixed; PLS2 restated (results/picks_ls_v2_leak_fix_prereg.md and its addendum
results/picks_ls_v2_leak_fix_rounding_prereg.md).

    python -m lab.experiments.picks_ls_v2_leak_fix --stage <run dir> <v1 scores> <v2 scores>
        <run dir>/rep/picks_ls_v2_step2/ gets both as PLS2's frozen scores with their stamps; then, per run, with the
        run's code: PYTHIA_REPORTS=<run dir>/rep python -m lab.experiments.picks_ls_v2_step2 --no-register --no-leak
    python -m lab.experiments.picks_ls_v2_leak_fix --compare <runs dir> [<raw old> <raw new>]
        results/picks_ls_v2_leak_fix.json and .md from <runs dir>/<run>/rep/picks_ls_v2_step2/latest.json (RUNS), the
        committed record as "old" (kept in results/picks_ls_v2_leak_fix_old.json before it is replaced) and, given
        M2 v2's raw panels of the old and the fixed build, the older segments' rows that gained the perp features

The cause is xs_daily's (results/xs_daily_leak_fix.md): an older segment of a ticker is named X~j only once a later
listing exists, and picks.build_raw joined the perp features on that name and took BTC's closes from its last segment;
PLS2's frame, picks_ls.main and T1's row joined the score's perp on it. All take the ticker now (picks.ticker_base,
xs_daily.perp_join). Then a second cause the fixed code showed on the server's rows: a rolling float sum of funding that
is exactly 0 leaves a residue whose sign depends on the series' length, which flipped the short filter fund_past >= 0;
fund7 and picks_ls_v2's fund_past are rounded to picks_ls.FUND_DECIMALS right after their sums. The runs differ only in their code and their M2 scores (RUNS); every one is PLS2's own main()
unchanged with --no-register: the trials are the registered ones, 0 new. Nothing a live bot, a wallet or the engine
reads changes; no paper book is touched.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import polars as pl

from . import director_common as dc

NAME = "picks_ls_v2_leak_fix"
PREREG = "results/picks_ls_v2_leak_fix_prereg.md"
ADDENDUM = "results/picks_ls_v2_leak_fix_rounding_prereg.md"     # fund7 and fund_past rounded to exact zero
STEP2 = "picks_ls_v2_step2"
OLD = "picks_ls_v2_leak_fix_old.json"           # PLS2's record before the restatement
RUNS = {                                          # run -> (code, what its scores are): both pre-registrations' tables
    "rebuild_a": ("old", "reports/picks and reports/picks_v2 on disk (M2 v2 of 2026-12-08, the monthly refit)"),
    "rebuild_b": ("old", "M2 v1 and M2 v2 (old code) refit on the run day"),
    "seg_join": ("segment fix", "rebuild B's scores: the score to perp join fixed, no rounding"),
    "seg": ("segment fix", "M2 v1 and M2 v2 (segment fix) refit on the run day"),
    "join_only": ("final", "rebuild B's scores: the join fixed and fund_past rounded"),
    "new": ("final", "M2 v1 and M2 v2 (final code) refit on the run day"),
    "new_refit": ("final", "M2 v2 (final code) refit again from a second build of its panel"),
}
SRC = {"v1": "picks", "v2": "picks_v2"}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def stage(run: Path, v1: Path, v2: Path) -> dict:
    """Both scores as PLS2's frozen ones under run/rep/picks_ls_v2_step2 (frozen_scores reads them and checks the
    hash), each stamped with its source file, rows, days and the file's time."""
    d = run / "rep" / STEP2
    d.mkdir(parents=True, exist_ok=True)
    out = {}
    for v, s in (("v1", v1), ("v2", v2)):
        f = d / f"scores_{SRC[v]}.parquet"
        shutil.copyfile(s, f)
        S = pl.read_parquet(f, columns=["day"])
        st = {"source": str(s), "sha256": sha(f), "rows": S.height,
              "written": datetime.fromtimestamp(s.stat().st_mtime, timezone.utc).strftime("%Y-%m-%d"),
              "first": dc.day_str(int(S["day"].min())), "last": dc.day_str(int(S["day"].max())),
              "frozen": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        (d / f"scores_{SRC[v]}.json").write_text(json.dumps(st, indent=1), encoding="utf-8")
        out[v] = st
    return out


def summary(o: dict | None) -> dict | None:
    """The numbers the result compares from one PLS2 output (its latest.json or results/picks_ls_v2_step2.json)."""
    if not o:
        return None
    b = o.get("book") or (o.get("books") or {}).get("picks_ls_v2")
    if not b:
        return {"stopped": o.get("stopped"), "check": o.get("check")}
    band = o.get("band") or {}
    sc = o.get("scores") or {}
    return {"check": o.get("check"), "late": b["late"]["sharpe"], "late_cagr": b["late"]["cagr"],
            "era": b["era"]["sharpe"], "era_cagr": b["era"]["cagr"], "dsr_all": b["dsr_all"], "dsr_hand": b["dsr_hand"],
            "dsr_small": b["dsr_small"], "pool": b["pool_all"], "pbo": (b.get("pbo") or {}).get("value"),
            "band": (band.get("stats") or {}).get("sharpe"), "band_dd": band.get("max_dd_pct"),
            "passes": all(c.get("ok") for c in (b.get("conditions") or {}).values()) if b.get("conditions") else None,
            "scores": {v: (s.get("sha256") or "")[:12] if isinstance(s, dict) else str(s)[:12]
                       for v, s in (sc.items() if isinstance(sc, dict) else [("v2", sc)])}}


def gained(raw_old: pl.DataFrame, raw_new: pl.DataFrame) -> list[dict]:
    """Per older segment: M2 v2's coin-days without the perp features in the old build and with them in the fixed
    one (fund7 is null without a perp)."""
    a = raw_old.filter(pl.col("symbol").str.contains("~", literal=True) & pl.col("fund7").is_null()).select("day", "symbol")
    b = raw_new.filter(pl.col("fund7").is_not_null()).select("day", "symbol")
    g = (a.join(b, on=["day", "symbol"], how="inner").group_by("symbol")
         .agg(rows=pl.len(), first=pl.col("day").min(), last=pl.col("day").max()).sort("rows", descending=True))
    return [{**r, "first": dc.day_str(r["first"]), "last": dc.day_str(r["last"])} for r in g.to_dicts()]


def same_rest(raw_old: pl.DataFrame, raw_new: pl.DataFrame) -> dict:
    """Whether the two builds agree on every row and column outside the older segments' perp features."""
    k = ["day", "symbol"]
    j = raw_old.join(raw_new, on=k, how="full", suffix="_n", coalesce=True)
    worst, cols = 0.0, []
    seg = pl.col("symbol").str.contains("~", literal=True)
    for c in raw_old.columns:
        if c in k or c + "_n" not in j.columns:
            continue
        x = j.filter(~seg) if c in ("fund7", "basis", "perp_share") else j
        dx = x.select((pl.col(c).cast(pl.Float64) - pl.col(c + "_n").cast(pl.Float64)).abs().max()).item()
        nn = x.select((pl.col(c).is_null() != pl.col(c + "_n").is_null()).sum()).item()
        if (dx or 0) > 0 or nn:
            cols.append(c)
            worst = max(worst, dx or 0.0)
    return {"rows_old": raw_old.height, "rows_new": raw_new.height, "columns_differ": cols, "max_diff": worst}


def keep_old() -> dict:
    """results/picks_ls_v2_step2.json as committed, copied once to OLD (never overwritten)."""
    old = dc.RESULTS / OLD
    if not old.exists():
        shutil.copyfile(dc.RESULTS / f"{STEP2}.json", old)
    return json.loads(old.read_text(encoding="utf-8"))


def compare(runs: Path, raws: tuple[Path, Path] | None = None) -> dict:
    o = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "prereg": PREREG, "addendum": ADDENDUM,
         "old": summary(keep_old()), "runs": {}}
    for r, (code, what) in RUNS.items():
        f = runs / r / "rep" / STEP2 / "latest.json"
        got = summary(json.loads(f.read_text(encoding="utf-8"))) if f.exists() else {"missing": True}
        o["runs"][r] = {"code": code, "scores_are": what, **(got or {})}
    if raws:
        a, b = (pl.read_parquet(p) for p in raws)
        o["gained"] = gained(a, b)
        o["same_rest"] = same_rest(a, b)
    return o


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--stage"]:
        print(json.dumps(stage(Path(argv[1]), Path(argv[2]), Path(argv[3])), indent=1))
        return 0
    if argv[:1] == ["--compare"]:
        o = compare(Path(argv[1]), (Path(argv[2]), Path(argv[3])) if len(argv) >= 4 else None)
        (dc.RESULTS / f"{NAME}.json").write_text(json.dumps(o, indent=1, default=float), encoding="utf-8")
        print(json.dumps(o, indent=1, default=float))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
