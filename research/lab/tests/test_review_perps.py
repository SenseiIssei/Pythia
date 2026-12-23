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


# ---------------------------------------------------------------- the replay's end and a failing book
# results/gate7_replay_fix_prereg.md. The heavy pieces are small stand-ins; replay() and main() run as they are.

LAST = "2026-12-20"                       # the last living bar of the fixture


def _panel(perps_to: str = LAST):
    """Three living coins with bars to LAST and a dead one whose last bar is 12-15, carried to 12-26 as xs_daily does.
    The living coins' last two rows have no next return yet, as the panel's always do."""
    import polars as pl
    first, last, dead, end = (rp.dnum(d) for d in ("2026-10-15", LAST, "2026-12-15", "2026-12-26"))
    rows = []
    for s in ("AAAUSDT", "BBBUSDT", "CCCUSDT", "PNUTUSDT"):
        gone = s == "PNUTUSDT"
        for d in range(first, (end if gone else last) + 1):
            bar = d <= (dead if gone else last)
            perp = bar and d <= rp.dnum(perps_to)
            rows.append({"day": d * rp.DAY_US, "symbol": s, "close": 1.0 if bar else None, "P": 1.0,
                         "R1": (0.0 if d < end else None) if gone else (0.01 if d < last - 1 else None),
                         "perp": s if perp else None, "perp_qv": 1e6 if perp else None,
                         "fund_hold": 1e-4 if perp else None, "fwd3": 0.0})
    return pl.DataFrame(rows, schema_overrides={"close": pl.Float64, "R1": pl.Float64, "fund_hold": pl.Float64,
                                                "perp": pl.String, "perp_qv": pl.Float64})


def _replay_setup(tmp_path, monkeypatch, panel=None):
    import polars as pl

    from lab.experiments import daytrade_dt1 as dt, m4_step2 as s2, m4h
    (tmp_path / "lab-cache").mkdir()
    (tmp_path / "results").mkdir()
    (_panel() if panel is None else panel).write_parquet(tmp_path / "lab-cache" / "xs_daily_panel.parquet")
    for b in rp.BOOKS:
        _book(tmp_path, b, n=62)                                     # rows 2026-10-21 to 12-21
    seen = {"tags": [], "lowvol_to": []}

    def matrix(P, col):
        days = np.sort(P["day"].unique().to_numpy())
        syms = sorted(P["symbol"].unique().to_list())
        m = np.full((len(days), len(syms)), np.nan)
        for d, s, v in P.select("day", "symbol", col).drop_nulls().iter_rows():
            m[np.searchsorted(days, d), syms.index(s)] = v
        return days, syms, m

    def build(log, P, tag):
        seen["tags"].append(tag)
        days, syms, R = matrix(P, "R1")
        liq = matrix(P, "perp_qv")[2]
        return {"days": days, "perp": syms, "R": R, "liq": liq, "listed": np.ones(R.shape, bool)}

    def carry_matrices(P):
        days, _, R = matrix(P, "R1")
        return {"days": days, "R": R}

    def m4_replay(X, t0, t1, book, listed, costs=True):
        n = t1 - t0 + 1
        return {"ret": 0.01 * np.sin(np.arange(n)), "fund": np.zeros(n)}

    def carry_replay(F, rows):
        d = F["days"][rows]
        return {"days": d, "net": 0.01 * np.sin(np.arange(len(d))), "fund": np.zeros(len(d)), "cost": np.zeros(len(d))}

    def lowvol_leg(first_decision, last_us, log=print):
        seen["lowvol_to"].append(rp.dstr(last_us // rp.DAY_US))
        d = np.arange(rp.dnum(first_decision) + 1, last_us // rp.DAY_US + 1) * rp.DAY_US
        return d, 0.01 * np.sin(np.arange(len(d)))

    ok = {"ok": True, "max_diff": 0.0, "days": 910}
    monkeypatch.setattr(rp, "ROOT", tmp_path)
    monkeypatch.setattr(rp, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(report, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(rp, "check", lambda log=print: {b: dict(ok) for b in ("m4_perps", "m4_hl_small",
                                                                              "funding_carry")})
    monkeypatch.setattr(rp, "quarter_scores", lambda P, first, log=print: pl.DataFrame({"day": [0]}))
    for mod, name, f in ((m4h, "build", build), (m4h, "CACHE", tmp_path / "m4h"),
                         (m4h, "listed_matrix", lambda days, perp, lst: None), (dt, "kf_listings", dict),
                         (s2, "carry_matrices", carry_matrices),
                         (s2, "m4_run", lambda X, t0, t1, *a: {"ret": 0.01 * np.sin(np.arange(t1 - t0 + 1))}),
                         (rp, "m4_replay", m4_replay), (rp, "carry_replay", carry_replay),
                         (rp, "lowvol_leg", lowvol_leg)):
        monkeypatch.setattr(mod, name, f)
    return seen


def _stored(tmp_path) -> dict:
    return json.loads((tmp_path / "results" / "gate7_perps.json").read_text(encoding="utf-8"))


def test_a_dead_coins_carried_rows_do_not_move_the_replays_end(tmp_path, monkeypatch):
    seen = _replay_setup(tmp_path, monkeypatch)
    assert rp.main(["--replay"]) == 0
    rep = _stored(tmp_path)
    assert rep["panel_last"] == LAST                                       # not 12-26, the dead coin's last carried row
    assert set(rep["books"]) == set(rp.BOOKS)
    for b in rep["books"].values():                                        # 12-18 decides last, booked on 12-19
        assert b["days"][0] == "2026-10-21" and b["days"][-1] == "2026-12-19" and len(b["days"]) == 60
    assert rep["last_decision"] == "2026-12-18" and seen["lowvol_to"] == ["2026-12-19"]
    why = {x["day"]: x["why"] for x in rep["left_out"]}
    assert "no next return yet" in why["2026-12-19"] and "no next return yet" in why[LAST]
    assert why["2026-12-21"] == why["2026-12-26"] == "carried rows only: PNUTUSDT" and len(why) == 8
    text = (tmp_path / "results" / "gate7_perps.md").read_text(encoding="utf-8")
    assert "Last decision day replayed: 2026-12-18" in text and "carried rows only: PNUTUSDT" in text


def test_the_score_cache_is_named_by_the_real_day_and_the_panels_rows(tmp_path, monkeypatch):
    import polars as pl
    seen = _replay_setup(tmp_path, monkeypatch)
    cache = tmp_path / "reports" / "paper_review" / "replay_cache"
    cache.mkdir(parents=True)
    rp.main(["--replay"])
    P = _panel().with_columns(P=pl.when(pl.col("symbol") == "AAAUSDT").then(1.5).otherwise(pl.col("P")))
    P.write_parquet(tmp_path / "lab-cache" / "xs_daily_panel.parquet")     # rebuilt: the same last day, other values
    rp.main(["--replay"])
    assert all(t.startswith(f"_paper_{LAST}_") for t in seen["tags"])
    assert len(set(seen["tags"])) == 2 and len(list(cache.glob("reg7n_scores_paper_*"))) == 2


def test_the_replay_ends_where_the_perp_rows_do(tmp_path, monkeypatch):
    _replay_setup(tmp_path, monkeypatch, _panel(perps_to="2026-12-16"))    # Binance's perps archive four days late
    assert rp.main(["--replay"]) == 0
    rep = _stored(tmp_path)
    assert rep["last_decision"] == "2026-12-15"                            # 12-16's funding is not complete yet
    why = {x["day"]: x["why"] for x in rep["left_out"]}
    assert why["2026-12-16"] == "funding incomplete" and why["2026-12-17"] == "no perp rows, funding incomplete"


@pytest.mark.parametrize("bad", ["perps_neutral", "m4_hl_small", "funding_carry"])
def test_a_failing_book_is_named_and_the_others_are_written(tmp_path, monkeypatch, capsys, bad):
    _replay_setup(tmp_path, monkeypatch)
    m4, carry = rp.m4_replay, rp.carry_replay

    def boom(*a, **k):
        raise IndexError("index 2476 is out of bounds")
    if bad == "perps_neutral":
        monkeypatch.setattr(rp, "lowvol_leg", boom)
    elif bad == "m4_hl_small":
        monkeypatch.setattr(rp, "m4_replay", lambda X, t0, t1, book, *a, **k:
                            boom() if book == bad else m4(X, t0, t1, book, *a, **k))
    else:
        n = []                                                             # the first call is funding_carry's own
        monkeypatch.setattr(rp, "carry_replay", lambda F, rows: carry(F, rows) if n else (n.append(1), boom()))
    assert rp.main(["--replay"]) == 1
    rep = _stored(tmp_path)
    assert set(rep["books"]) == set(rp.BOOKS) - {bad}
    assert rep["errors"] == {bad: "IndexError: index 2476 is out of bounds"}
    assert f"1 of 4 books without a replay: {bad}" in capsys.readouterr().out
    rows, lines = rp.review(tmp_path, tmp_path / "results")
    by = {r["book"]: r for r in rows}
    assert by[bad]["gate7"] == "not yet: no replay over enough rows" and by[bad]["rows_compared"] == 0
    assert all(r["rows_compared"] > 50 and "replay_error" not in r for b, r in by.items() if b != bad)
    assert any(f"**{bad}**" in x and "its last run failed (IndexError" in x for x in lines)
    assert f"**Failed, no replay:** {bad} (" in (tmp_path / "results" / "gate7_perps.md").read_text(encoding="utf-8")


def test_what_the_m4_books_share_failing_leaves_funding_carry(tmp_path, monkeypatch):
    from lab.experiments import m4h
    _replay_setup(tmp_path, monkeypatch)

    def boom(*a):
        raise OSError("no hourly bars")
    monkeypatch.setattr(m4h, "build", boom)
    assert rp.main(["--replay"]) == 1
    rep = _stored(tmp_path)
    assert set(rep["books"]) == {"funding_carry"} and set(rep["errors"]) == set(rp.BOOKS) - {"funding_carry"}


def test_a_failed_check_is_named_and_gives_no_replay(tmp_path, monkeypatch):
    _replay_setup(tmp_path, monkeypatch)
    monkeypatch.setattr(rp, "check", lambda log=print: {
        "m4_perps": {"ok": True}, "m4_hl_small": {"ok": False, "error": "OSError: gone"},
        "funding_carry": {"ok": False, "max_diff": 0.0039, "days": 910}})
    assert rp.main(["--replay"]) == 1
    rep = _stored(tmp_path)
    assert set(rep["books"]) == {"m4_perps", "perps_neutral"}
    assert rep["errors"]["funding_carry"] == "check on M4L's frozen panel failed: largest difference 0.0039"
    assert rep["errors"]["m4_hl_small"].endswith("OSError: gone")


def test_no_complete_day_or_no_panel_keeps_the_stored_replay(tmp_path, monkeypatch):
    import polars as pl
    _replay_setup(tmp_path, monkeypatch, _panel().with_columns(R1=pl.lit(None, pl.Float64)))
    (tmp_path / "results" / "gate7_perps.json").write_text('{"books": {}}', encoding="utf-8")
    with pytest.raises(ValueError, match="no complete decision day"):
        rp.main(["--replay"])
    assert _stored(tmp_path) == {"books": {}}


def test_the_low_vol_leg_reads_a_copy_of_the_paper_jobs_panel(tmp_path, monkeypatch):
    from lab.experiments import fam_common as fc
    src = tmp_path / "lab-cache" / "cache"
    src.mkdir(parents=True)
    for f in ("daily_panel.parquet", "perp_daily.parquet"):
        (src / f).write_text("paper", encoding="utf-8")
    old_out = fc.OUT
    monkeypatch.setattr(fc, "_PANEL", "a stale one loaded before")

    class P:
        days = np.array([rp.dnum("2026-10-11") * rp.DAY_US])

    def load():
        assert fc._PANEL is None and fc.OUT not in (old_out, tmp_path / "lab-cache")
        assert (fc.OUT / "cache" / "daily_panel.parquet").read_text(encoding="utf-8") == "paper"
        assert (fc.OUT / "cache" / "perp_daily.parquet").stat().st_mtime == \
            pytest.approx((src / "perp_daily.parquet").stat().st_mtime)
        (fc.OUT / "cache" / "perp_daily.parquet").write_text("rebuilt", encoding="utf-8")
        return P
    monkeypatch.setattr(fc, "load_panel", load)
    monkeypatch.setattr(rp, "ROOT", tmp_path)
    assert rp.sweep_panel() is P and fc._PANEL is P and fc.OUT == old_out
    assert (src / "perp_daily.parquet").read_text(encoding="utf-8") == "paper"
    from lab.experiments import director_common as dc
    monkeypatch.setattr(dc, "cut_panel", lambda p, day: p)
    with pytest.raises(ValueError, match="the sweep panel ends on 2026-10-11, the replay on 2026-12-21"):
        rp.lowvol_leg("2026-10-20", rp.dnum("2026-12-21") * rp.DAY_US, lambda s: None)


def test_the_bands_tie_order_is_put_back_for_the_check_only():
    from lab.experiments import xs_daily as xs
    rng = np.random.default_rng(1)
    a = np.round(rng.normal(size=200), 1)                                  # many true ties
    with rp.constants(xs, np=rp.BandTies()):
        assert (xs.np.argsort(-a, kind="stable") == np.argsort(-a)).all()
        assert xs.np.nan_to_num is np.nan_to_num
    assert xs.np is np and (xs.np.argsort(-a, kind="stable") == np.argsort(-a, kind="stable")).all()
    assert rp.CHECK_TOL == 5e-11 and (rp.COST_MAX, rp.CORR_MIN, rp.CORR_ROWS) == (1.5, 0.7, 11)
    assert (rp.MIN_DAYS, rp.MIN_REBALANCES) == (30, 30)


def test_the_fix_is_declared_without_a_trial():
    from lab.ops import trial_audit
    rows = [d for d in trial_audit.DECLARED if d[0] == "gate7_replay_fix"]
    assert len(rows) == 1 and rows[0][2] == 0 and rows[0][3] == "gate7_replay_fix_prereg.md"
    assert trial_audit.quote_ok(rows[0][3], rows[0][4])
