"""Gate 7 for the perps books (results/gate7_perps_prereg.md): the verdict, paper against the stored replay, both cost
ratios, the return at C2's cost, the widest rows and their reasons, the replay's pieces; review.py's tsmom rows
unchanged with the perps rows beside them."""

from __future__ import annotations

import csv
import json

import numpy as np
import pytest

from lab import report
from lab.paper import review, review_perps as rp

FIELDS = ["date", "equity", "gross_ret_pct", "funding_pct", "paper_cost_bps", "model_cost_bps", "turnover"]


def _journal(root, book, rows, fields=FIELDS):
    p = root / "paper" / book / "journal.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def _days(first: str, n: int) -> list[str]:
    return [rp.dstr(rp.dnum(first) + i) for i in range(n)]


def _book(root, book, n=35, seed=3, turnover=0.2, cost_bps=1.2, model_bps=2.0, noise=0.0005):
    """n daily rows from 10,000 and a replay whose day d is the paper's row d+1 plus noise."""
    rng = np.random.default_rng(seed)
    ret = rng.normal(0.002, 0.01, n)
    ret[0] = -cost_bps / 1e4
    eq = 10_000 * np.cumprod(1 + ret)
    dates = _days("2026-10-21", n)
    rows = [{"date": d, "equity": f"{e:.2f}", "gross_ret_pct": "0", "funding_pct": "0.01",
             "paper_cost_bps": cost_bps, "model_cost_bps": model_bps, "turnover": turnover} for d, e in zip(dates, eq)]
    _journal(root, book, rows)
    rdays = dates[:-1]
    r = list(ret[1:] + rng.normal(0, noise, n - 1))
    return rows, {"source": "test", "days": rdays, "ret": r, "fund": [0.0001] * (n - 1), "cost": [0.0001] * (n - 1)}


def test_the_verdict_is_review_pys_rule():
    assert rp.verdict(29, 40, 0.9, 1.0) == "not yet: 29/30 days, 40/30 rebalances"
    assert rp.verdict(40, 29, 0.9, 1.0).startswith("not yet: 40/30 days, 29/30")
    assert rp.verdict(40, 40, None, 1.0) == "not yet: no replay over enough rows"
    assert rp.verdict(40, 40, 0.7, 1.5) == "pass"                                  # both bounds inclusive
    assert rp.verdict(40, 40, 0.69, 1.0) == "fail: correlation 0.69"
    assert rp.verdict(40, 40, 0.9, 1.51) == "fail: costs 1.51x the model"
    assert rp.verdict(40, 40, 0.5, 2.0) == "fail: costs 2.00x the model, correlation 0.50"
    assert (rp.MIN_DAYS, rp.MIN_REBALANCES) == (review.MIN_DAYS, review.MIN_REBALANCES)


def test_a_book_that_tracks_its_replay_passes_and_c2_restates_its_costs(tmp_path):
    rows, rep = _book(tmp_path, "funding_carry")
    r = rp.book_review("funding_carry", rp.journal("funding_carry", tmp_path), {"books": {"funding_carry": rep}})
    assert r["days"] == 35 and r["rebalances"] == 35 and r["rows_compared"] == 34
    assert r["daily_corr"] > 0.95 and r["gate7"] == "pass"
    assert r["cost_ratio"] == pytest.approx(1.2 / 2.0)
    # C2: turnover x (Kraken's 5 bps taker + 6.6 bps) a row, over the same model
    assert r["cost_ratio_c2"] == pytest.approx(0.2 * 11.6 / 2.0)
    eq = float(rows[-1]["equity"])
    k = ((1 - 0.2 * 11.6 / 1e4) / (1 - 1.2 / 1e4)) ** 35
    assert r["paper_return_c2_pct"] == pytest.approx((eq * k / 10_000 - 1) * 100, rel=1e-9)
    assert r["paper_return_c2_pct"] < r["paper_return_pct"]
    assert r["backtest_return_pct"] == pytest.approx((np.prod(1 + np.array(rep["ret"])) - 1) * 100)
    assert len(r["widest"]) == rp.WIDEST and r["capital"]["kind"] in ("cap", "none")


def test_no_replay_is_not_yet_and_a_short_record_counts_its_days(tmp_path):
    _book(tmp_path, "m4_hl_small", n=12)
    r = rp.book_review("m4_hl_small", rp.journal("m4_hl_small", tmp_path), None)
    assert r["daily_corr"] is None and r["backtest_return_pct"] is None
    assert r["gate7"] == "not yet: 12/30 days, 12/30 rebalances"
    assert r["capital"] == {"kind": "short", "days": 12}
    assert "paper_return_c2_dear_pct" in r                    # Hyperliquid's dear reading beside it
    assert rp.book_review("m4_perps", [], None) is None


def test_a_re_run_on_the_same_date_is_one_day_and_m4_perps_model_is_restated(tmp_path):
    rows = [{"date": "2026-10-21", "equity": "10000", "paper_cost_bps": "0", "model_cost_bps": "0", "turnover": "0"},
            {"date": "2026-10-21", "equity": "9994.35", "paper_cost_bps": "5.65", "model_cost_bps": "41.0",
             "turnover": "1.0"},
            {"date": "2026-10-22", "equity": "10070.87", "paper_cost_bps": "0", "model_cost_bps": "0",
             "turnover": "0"}]
    _journal(tmp_path, "m4_perps", rows, ["date", "equity", "paper_cost_bps", "model_cost_bps", "turnover"])
    j = rp.journal("m4_perps", tmp_path)
    assert [x["date"] for x in j] == ["2026-10-21", "2026-10-22"] and j[0]["equity"] == "9994.35"
    r = rp.book_review("m4_perps", j, None)
    assert r["days"] == 2 and r["rebalances"] == 1
    assert r["cost_ratio"] == pytest.approx(5.65 / 8.8)      # 41 bps booked, the band's 8.8 counted
    assert r["paper_return_pct"] == pytest.approx(0.7087)


def test_the_reasons_in_the_registered_order():
    span = [rp.dnum("2026-10-29"), rp.dnum("2026-10-30")]
    rep = {"fund": {d: 0.0 for d in span}, "cost": {d: 0.0 for d in span}}
    r = {"funding_pct": "-0.9", "paper_cost_bps": "60"}
    out = rp.reasons("m4_perps", r, span, -1.5, rep, {rp.dnum("2026-10-28")})
    assert out[0] == "panel: no perp row on 2026-10-28"
    assert out[1] == "gap: 2 days in one row"
    assert out[2].startswith("funding: paper -0.900, replay +0.000")
    assert out[3].startswith("costs: paper 0.600, replay 0.000")
    assert rp.reasons("m4_perps", {"funding_pct": "0", "paper_cost_bps": "0"}, span[:1], 2.0, rep, set()) == \
        ["none visible (marks, timing, targets)"]
    legs = {"legs": {g: {span[0]: 0.0} for g in rp.LEGS}}
    pn = {"ret_M4_pct": "0.1", "ret_Carry_pct": "-2.0", "ret_LowVol_pct": "0.5"}
    assert rp.reasons("perps_neutral", pn, span[:1], -0.7, legs, set()) == \
        ["legs: Carry -0.76 points at its start weight"]


def test_neutral_holds_the_start_weights_and_resets_them_each_month():
    from lab.paper.perps_neutral import START_WEIGHTS
    days = ["2026-10-30", "2026-10-31", "2026-11-01", "2026-11-02"]
    legs = {"M4": np.array([0.10, 0.0, 0.0, 0.0]), "Carry": np.zeros(4), "LowVol": np.array([0.0, 0.0, np.nan, 0.0])}
    x = rp.neutral(legs, days)
    w0 = np.array([START_WEIGHTS[g] for g in rp.LEGS])
    assert x[0] == pytest.approx(0.30 * 0.10 - 0.0010 * w0.sum())            # the first day buys the start weights
    assert x[1] == pytest.approx(0.0) and np.isnan(x[2])                      # a day without a leg is no day
    w = w0 * np.array([1.10, 1, 1]) / (1 + 0.03)
    w = w / w.sum()
    assert x[3] == pytest.approx(-0.0010 * np.abs(w0 - w).sum())              # 11-02 books the reweight missed on 11-01


def test_series_books_the_decision_day_on_the_next_day_and_constants_come_back():
    s = rp.series(np.array([rp.dnum("2026-10-20") * rp.DAY_US]), ret=np.array([0.01]), fund=np.array([np.nan]))
    assert s == {"days": ["2026-10-21"], "ret": [0.01], "fund": [None]}

    class M:
        CUT = "2026-06-30"
    with rp.constants(M, CUT="2026-12-06"):
        assert M.CUT == "2026-12-06"
    assert M.CUT == "2026-06-30"


def test_review_writes_the_results_part_below_the_marker(tmp_path):
    _book(tmp_path, "perps_neutral")
    (tmp_path / "results").mkdir()
    rows, lines = rp.review(tmp_path, tmp_path / "results")
    assert [r["book"] for r in rows] == ["perps_neutral"] and lines[0].startswith("- **perps_neutral**")
    p = rp.write_results(rows, None, tmp_path / "results")
    p.write_text(p.read_text(encoding="utf-8").replace("# Gate 7", "# Gate 7 (by hand)"), encoding="utf-8")
    rp.write_results(rows, None, tmp_path / "results")
    text = p.read_text(encoding="utf-8")
    assert text.startswith("# Gate 7 (by hand)") and text.count(rp.MARKER) == 1 and "replay not run yet" in text
    assert "\u2014" not in text


def _tsmom_setup(tmp_path, monkeypatch):
    n = 300
    days = (np.arange(n) + 20_000) * 86_400_000_000
    rng = np.random.default_rng(5)
    close = np.cumprod(1 + rng.normal(0.001, 0.02, (n, 3)), axis=0)
    rv = np.full((n, 3), 4e-4)
    net = rng.normal(0.0, 0.01, n)
    monkeypatch.setattr(review, "daily_matrix", lambda: (days, close, rv, ["BTC", "ETH", "SOL"]))
    monkeypatch.setattr(review, "run", lambda c, fn, a, b: (None, None, net, None))
    monkeypatch.setattr(review, "BOOKS", {"tsmom": {"variant": "v", "lookbacks": (28,), "target": 0.4,
                                                    "regime": False}})
    jd = [rp.dstr(int(d // 86_400_000_000)) for d in days[-25:]]
    rows = [{"date": d, "equity": f"{10_000 * (1 + 0.001 * i):.2f}", "turnover": "0.5" if i % 2 else "0",
             "paper_cost_bps": "1", "model_cost_bps": "2"} for i, d in enumerate(jd)]
    monkeypatch.setattr(review, "journal", lambda b: rows if b == "tsmom" else [])
    monkeypatch.setattr(report, "REPORTS", tmp_path / "reports")


def test_the_tsmom_rows_are_unchanged_with_the_perps_rows_beside_them(tmp_path, monkeypatch):
    _tsmom_setup(tmp_path, monkeypatch)
    monkeypatch.setattr(rp, "review", lambda: ([], []))
    review.main()
    alone = json.loads((tmp_path / "reports" / "paper_review" / "latest.json").read_text(encoding="utf-8"))
    md_alone = (tmp_path / "reports" / "paper_review" / "latest.md").read_text(encoding="utf-8")
    perps = {"book": "funding_carry", "since": "2026-10-21", "days": 40, "rebalances": 40}
    monkeypatch.setattr(rp, "review", lambda: ([perps], ["- **funding_carry** line"]))
    review.main()
    both = json.loads((tmp_path / "reports" / "paper_review" / "latest.json").read_text(encoding="utf-8"))
    md = (tmp_path / "reports" / "paper_review" / "latest.md").read_text(encoding="utf-8")
    assert both["books"][:1] == alone["books"] and both["books"][1]["book"] == "funding_carry"
    assert md.startswith(md_alone) and "- **funding_carry** line" in md
    t = alone["books"][0]
    assert list(t) == ["book", "since", "days", "rebalances", "paper_return_pct", "backtest_return_pct",
                       "daily_corr", "cost_ratio", "gate7"]
    assert t["days"] == 25 and t["rebalances"] == 12 and t["cost_ratio"] == pytest.approx(0.5)
    assert t["gate7"] == "25/30 days, 12/30 rebalances"

    def boom():
        raise OSError("no journal")
    monkeypatch.setattr(rp, "review", boom)
    review.main()                                             # the perps books failing leave the tsmom rows alone
    again = json.loads((tmp_path / "reports" / "paper_review" / "latest.json").read_text(encoding="utf-8"))
    assert again["books"] == alone["books"]
