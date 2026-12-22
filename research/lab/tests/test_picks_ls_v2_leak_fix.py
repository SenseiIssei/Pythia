"""picks_ls_v2_leak_fix (results/picks_ls_v2_leak_fix_prereg.md): the staging of PLS2's scores, the compared numbers,
the older segments' rows that gain the perp features and the check that nothing else moves."""

import json

import polars as pl

from lab.experiments import picks_ls_v2_leak_fix as fix
from lab.experiments import picks_ls_v2_step2 as s2


def test_staged_scores_are_what_pls2_reads_as_frozen(tmp_path, monkeypatch):
    for n in ("a", "b"):
        pl.DataFrame({"day": [0, 86_400_000_000], "symbol": ["XUSDT", "XUSDT~0"], "score": [1.0, 2.0]}).write_parquet(
            tmp_path / f"{n}.parquet")
    st = fix.stage(tmp_path / "run", tmp_path / "a.parquet", tmp_path / "b.parquet")
    assert st["v1"]["rows"] == 2 and st["v2"]["first"] == "1970-01-01"
    from lab import report
    monkeypatch.setattr(report, "REPORTS", tmp_path / "run" / "rep")
    S, got = s2.frozen_scores("picks_v2", log=lambda s: None)
    assert S.height == 2 and got["sha256"] == st["v2"]["sha256"]


def pls2(late: float, ok: bool = True) -> dict:
    cond = {"late": {"ok": True}, "pbo": {"ok": ok}}
    return {"check": {"ok": True}, "scores": {"v1": {"sha256": "a" * 64}, "v2": {"sha256": "b" * 64}},
            "book": {"late": {"sharpe": late, "cagr": 0.1}, "era": {"sharpe": 0.5, "cagr": 0.05}, "dsr_all": 0.01,
                     "dsr_hand": 0.0, "dsr_small": 0.2, "pool_all": 7000, "pbo": {"value": 0.6}, "conditions": cond},
            "band": {"stats": {"sharpe": 0.8}, "max_dd_pct": 20.0}}


def test_summary_reads_a_run_and_the_committed_record():
    s = fix.summary(pls2(1.1, ok=False))
    assert s["late"] == 1.1 and s["pbo"] == 0.6 and s["band"] == 0.8 and s["passes"] is False
    assert s["scores"] == {"v1": "a" * 12, "v2": "b" * 12}
    committed = json.loads((fix.dc.RESULTS / "picks_ls_v2_step2.json").read_text(encoding="utf-8"))
    assert fix.summary(committed)["late"] > 0 and fix.summary(committed)["pool"] > 0
    assert fix.summary({"stopped": "x", "check": {"ok": False}}) == {"stopped": "x", "check": {"ok": False}}


def test_gained_counts_the_older_segments_rows_that_get_a_perp_and_the_rest_stays():
    old = pl.DataFrame({"day": [0, 1, 0, 1], "symbol": ["XUSDT~0", "XUSDT~0", "YUSDT", "YUSDT"],
                        "r1": [0.1, 0.2, 0.3, 0.4], "fund7": [None, None, 1.0, 2.0]})
    new = old.with_columns(fund7=pl.when(pl.col("symbol") == "XUSDT~0").then(0.5).otherwise(pl.col("fund7")))
    g = fix.gained(old, new)
    assert g == [{"symbol": "XUSDT~0", "rows": 2, "first": "1970-01-01", "last": "1970-01-01"}]
    assert fix.same_rest(old, new)["columns_differ"] == []
    moved = new.with_columns(r1=pl.col("r1") + 1.0)
    assert fix.same_rest(old, moved)["columns_differ"] == ["r1"]
