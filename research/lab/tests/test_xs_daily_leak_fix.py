"""xs_daily_leak_fix (results/xs_daily_leak_fix_first_prereg.md): the clean panel and the comparison, on synthetic rows."""

import json

import numpy as np
import polars as pl

from lab.experiments import xs_daily as xs
from lab.experiments import xs_daily_leak_fix as lf

DAY = xs.DAY_US
H = xs.HOLDOUT


def frozen() -> pl.DataFrame:
    """Two days of an old segment AAAUSDT~0 (no perp, as the old builder joined it), its new segment and BBB."""
    days = [H - DAY, H, H - DAY, H, H - DAY, H]
    sym = ["AAAUSDT~0", "AAAUSDT~0", "AAAUSDT", "AAAUSDT", "BBBUSDT", "BBBUSDT"]
    return pl.DataFrame({"day": days, "symbol": sym, "close": [1.0, 1.1, 5.0, 5.1, 2.0, 2.1], "qv": [10.0] * 6,
                         "eligible": [True, True, False, True, True, True],
                         "base": ["AAAUSDT~0", "AAAUSDT~0", "AAA", "AAA", "BBB", "BBB"],
                         "perp": [None, None, "AAAUSDT", "AAAUSDT", "BBBUSDT", "BBBUSDT"],
                         "perp_qv": [None, None, 9.0, 9.0, 9.0, 9.0], "fund1": [None, None, 1e-4, 1e-4, 2e-4, 2e-4],
                         "basis": [None, None, 0.0, 0.0, 0.0, 0.0], "perp_share": [None, None, 0.0, 0.0, 0.0, 0.0]})


def perps() -> pl.DataFrame:
    return pl.DataFrame({"day": [H - DAY, H, H - DAY, H], "base": ["AAA", "AAA", "BBB", "BBB"],
                         "perp": ["AAAUSDT", "AAAUSDT", "BBBUSDT", "BBBUSDT"], "perp_close": [1.0, 1.1, 2.0, 2.1],
                         "perp_qv": [9.0] * 4, "fund1": [3e-4, 3e-4, 2e-4, 2e-4]})


def test_the_clean_panel_gives_the_old_segment_its_perp_and_leaves_the_rest():
    P = frozen()
    Q = lf.clean_panel(P, perps())
    assert Q.columns == P.columns and Q.height == P.height
    old = Q.filter(pl.col("symbol") == "AAAUSDT~0")
    assert old["perp"].to_list() == ["AAAUSDT"] * 2 and old["base"].to_list() == ["AAA"] * 2
    assert old["fund1"].to_list() == [3e-4] * 2 and np.allclose(old["basis"].to_numpy(), 0.0)
    rest = lambda f: f.filter(~pl.col("symbol").str.contains("~", literal=True)).sort(["symbol", "day"])  # noqa: E731
    assert rest(Q).equals(rest(P))
    ch = lf.changed(P, Q)
    assert len(ch) == 1 and ch[0]["symbol"] == "AAAUSDT~0" and ch[0]["eligible"] == 2 and ch[0]["holdout"] == 1


def row(late: float, cagr: float, dsr: float, pbo: float) -> dict:
    x = list(np.random.default_rng(abs(int(late * 100))).normal(late / 365, 0.01, 200))
    return {"late": {"sharpe": late, "cagr": cagr}, "era": {"sharpe": late - 0.1, "cagr": cagr}, "dsr_all": dsr,
            "pool_all": 100, "pbo": {"value": pbo}, "oos_returns": x,
            "conditions": {"late": {"ok": cagr > 0}, "era": {"ok": cagr > 0}, "dsr_all": {"ok": dsr >= 0.95},
                           "dsr_family": {"ok": dsr >= 0.95}, "pbo": {"ok": pbo < 0.2}}}


def test_the_comparison_says_whether_the_verdict_and_the_band_moved():
    pool = {"n_trials": 100, "var": 1e-4}
    b = np.random.default_rng(1).normal(5e-4, 0.01, 400)
    same = lf.book_cmp(row(1.0, 0.2, 0.01, 0.5), row(1.1, 0.22, 0.01, 0.4), pool, b, b * 1.01)
    assert same["verdict_moved"] is False and same["band_median_outside_old"] is False
    assert same["new"]["verdict"] == "fail: dsr_all, dsr_family, pbo"
    assert same["old"]["band"]["low_pct"] < same["old"]["band"]["median_pct"] < same["old"]["band"]["high_pct"]
    moved = lf.book_cmp(row(1.0, 0.2, 0.01, 0.5), row(-0.5, -0.1, 0.0, 0.5), pool, b, b - 0.004)
    assert moved["verdict_moved"] is True and moved["band_median_outside_old"] is True
    assert lf.book_cmp(None, row(1.0, 0.2, 0.0, 0.5), pool, None, b)["verdict_moved"] is None


def test_old_records_are_kept_once_and_the_report_renders(tmp_path, monkeypatch):
    from lab import report
    monkeypatch.setattr(report, "REPORTS", tmp_path / "reports")
    res = tmp_path / "results"
    res.mkdir()
    monkeypatch.setattr(lf.dc, "RESULTS", res)
    for s in lf.STUDIES:
        (res / f"{s}.json").write_text(json.dumps({"v": 1}))
    assert lf.keep_old()["m4_step2"] == {"v": 1}
    (res / "m4_step2.json").write_text(json.dumps({"v": 2}))
    assert lf.keep_old()["m4_step2"] == {"v": 1}                   # a rerun compares with the first records
    assert json.loads((res / lf.OLD).read_text())["funding_carry_step2"] == {"v": 1}
    pool = {"n_trials": 100, "var": 1e-4}
    b = np.random.default_rng(1).normal(5e-4, 0.01, 400)
    c = lf.book_cmp(row(1.0, 0.2, 0.01, 0.5), row(1.1, 0.22, 0.01, 0.4), pool, b, b)
    o = {"generated": "2026-12-21T00:00:00+00:00", "frozen": {"sha256": "36774aa37afa", "built": "2026-11-02",
                                                               "cut": "2026-06-30"},
         "clean": {"sha256": "abcdef123456", "segments": [{"symbol": "LUNAUSDT~0", "perp": "LUNAUSDT", "rows": 9,
                                                           "eligible": 5, "holdout": 0, "first": "2021-01-01",
                                                           "last": "2022-05-01"}]},
         "t1": {"ok": True, "why": "no leak"}, "pool": {"n_trials": 7769, "sr0_annual": 3.35},
         "rows": {"m4_step2:m4_perps": {"study": "m4_step2", "book": "m4_perps", **c}}}
    md = lf.markdown(o)
    assert "**green**" in md and "| LUNAUSDT~0 | LUNAUSDT | 9 | 5 |" in md and "| M4S2 new | m4_perps | 1.10 |" in md
    assert "\u2014" not in md
