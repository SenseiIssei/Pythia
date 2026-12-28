"""Gate 7 for the perps books (results/gate7_perps_prereg.md): the verdict, paper against the stored replay, both cost
ratios, the return at C2's cost, the widest rows and their reasons, the replay's pieces; review.py's tsmom rows
unchanged with the perps rows beside them."""

from __future__ import annotations

import csv
import json

import numpy as np
import pytest

from lab import report
from lab.paper import gate7_picks, review, review_perps as rp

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


def _signals(root, book: str, hours: dict[str, float]):
    """The dated signals of a book: {date: the hour its run ended}."""
    d = root / "signals" / book
    d.mkdir(parents=True, exist_ok=True)
    for day, h in hours.items():
        (d / f"{day}.json").write_text(json.dumps({"generated_ms": rp.dnum(day) * 86_400_000 + int(h * 3_600_000),
                                                   "weights": {}}), encoding="utf-8")


def _hour_stand_ins() -> dict:
    """The second line's heavy pieces: the first line's stand-in returns with an empty book, so the line at the book's
    hour equals the first one."""
    empty = {"W": {}, "R": {}, "panel": {}, "fund": {}, "cost": {}}

    def put(self, book, days):
        z = np.zeros(len(days))
        self.books[book] = {"first_decision": rp.dstr(int(days[0]) // rp.DAY_US),
                            **rp.series(days, ret=0.01 * np.sin(np.arange(len(days))), fund=z, cost=z)}

    def m4(self, book, X, t0, t1, listed):
        self.kept["m4"][book] = empty
        put(self, book, X["days"][t0:t1 + 1])

    def m4_leg(self, X, t0, t1, listed):
        self.kept["m4_leg"][int(X["days"][t0]) // rp.DAY_US + 1] = empty

    def carry(self, book, F, rows):
        days = F["days"][rows]
        self.kept["carry"][int(days[0]) // rp.DAY_US + 1] = empty
        put(self, book, days)

    def neutral(self, first_decision, last_us):
        self.kept["lowvol"] = empty
        days = [rp.dnum(d) for d in self.books["perps_neutral"]["days"]]
        self.kept["neutral"] = {"days": days, "BW": np.full((len(days), 3), 1 / 3), "cost": np.zeros(len(days))}
    return {"m4": m4, "m4_leg": m4_leg, "carry": carry, "neutral": neutral}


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

    def picks_replay(first_decision, log=print):
        d = np.arange(rp.dnum(first_decision) + 1, rp.dnum("2026-12-18") + 1 + 1) * rp.DAY_US
        z = np.zeros(len(d))
        ret = np.round(0.01 * np.sin(np.arange(len(d))), 10)
        return dict(ok), {"days": d, "perps": ["AUSDT"], "ret": ret, "fund": z, "cost": z, "names": {}, "holes": [],
                          "still": {"ret": ret, "fund": z, "cost": z, "W": np.zeros((len(d), 1))},
                          "R": np.zeros((len(d), 1))}

    for b in rp.BOOKS:
        _signals(tmp_path, b, {d: 5.25 for d in _days("2026-10-21", 62)})
    for name, f in _hour_stand_ins().items():
        monkeypatch.setattr(rp.BookHour, name, f)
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
                         (rp, "lowvol_leg", lowvol_leg), (gate7_picks, "replay", picks_replay)):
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
    assert f"1 of 5 books without a replay: {bad}" in capsys.readouterr().out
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
    assert set(rep["books"]) == {"funding_carry", "picks_ls_v2"}      # neither reads the M4 books' panel
    assert set(rep["errors"]) == set(rp.BOOKS) - {"funding_carry", "picks_ls_v2"}


def test_a_failed_check_is_named_and_gives_no_replay(tmp_path, monkeypatch):
    _replay_setup(tmp_path, monkeypatch)
    monkeypatch.setattr(rp, "check", lambda log=print: {
        "m4_perps": {"ok": True}, "m4_hl_small": {"ok": False, "error": "OSError: gone"},
        "funding_carry": {"ok": False, "max_diff": 0.0039, "days": 910}})
    assert rp.main(["--replay"]) == 1
    rep = _stored(tmp_path)
    assert set(rep["books"]) == {"m4_perps", "perps_neutral", "picks_ls_v2"}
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


# ---------------------------------------------------------------- the second line: the replay at the book's own hour
# results/gate7_book_hour_prereg.md

DAY, HOUR = rp.DAY_US, 3_600_000_000


class HourBars:
    """A coin's price is 1 + 1 % per hour since 2026-12-01 00:00 of its slope: a return names the hours it spans."""

    def price(self, coin, t):
        return 1 + 0.01 * (t - rp.dnum("2026-12-01") * DAY) / HOUR if coin == "A" else None

    def ret(self, coin, t0, t1):
        a, b = self.price(coin, t0), self.price(coin, t1)
        return b / a - 1 if a and b else None


def _hour_world(tmp_path, hours: dict[str, float], coin="A"):
    from lab.paper import gate7_gap as gg
    dates = sorted(hours)
    _signals(tmp_path, "m4_perps", hours)
    days = [rp.dnum(d) for d in dates[:-1]]
    rb = {"ret": {d: 0.001 for d in days},
          "legs": [{"fill_h": 1, "W": {d: {coin: 0.5} for d in days}, "R": {d: {coin: 0.02} for d in days}}]}
    return [{"date": d} for d in dates], rb, gg.run_times("m4_perps", dates, tmp_path)


def test_the_replay_follows_the_dated_signal_when_the_run_hour_changes(tmp_path):
    bars = HourBars()
    at = lambda d, h: rp.dnum(d) * DAY + int(h * HOUR)                                       # noqa: E731
    hours = {"2026-12-02": 5.25, "2026-12-03": 5.25, "2026-12-04": 9.5, "2026-12-05": 9.5}   # moved on 12-04
    out, left = rp.hour_rows(*(lambda j, rb, t: (j, rb, bars, t))(*_hour_world(tmp_path, hours)))
    assert left == [] and [x["filled"] for x in out] == ["05:15", "05:15", "09:30"]
    for x in out:
        p, d = x["prev"], x["date"]
        want = 0.001 + 0.5 * (bars.ret("A", at(p, hours[p]), at(d, hours[d])) - bars.ret("A", at(p, 1), at(d, 1)))
        assert x["ret"] == pytest.approx(want, abs=1e-9)
    assert out[1]["ret"] - out[0]["ret"] > 0.01                      # the row across the change holds 28.25 hours


def test_a_run_without_a_known_time_and_a_row_without_bars_are_left_out(tmp_path):
    hours = {d: 5.25 for d in ("2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05")}
    j, rb, times = _hour_world(tmp_path, hours)
    (tmp_path / "signals" / "m4_perps" / "2026-12-03.json").unlink()
    from lab.paper import gate7_gap as gg
    out, left = rp.hour_rows(j, rb, HourBars(), gg.run_times("m4_perps", sorted(hours), tmp_path))
    assert [x["date"] for x in out] == ["2026-12-05"]                # never the constant 01:00
    assert [x["why"] for x in left] == ["no run time of 2026-12-03"] * 2
    ops = tmp_path / "_ops" / "runs"
    ops.mkdir(parents=True)
    (ops / "2026-12.jsonl").write_text(json.dumps({"job": "paper-m4-perps", "status": "ok",
                                                   "end": "2026-12-03T07:30:00Z"}), encoding="utf-8")
    out, left = rp.hour_rows(j, rb, HourBars(), gg.run_times("m4_perps", sorted(hours), tmp_path))
    assert left == [] and [x["filled"] for x in out] == ["05:15", "07:30", "05:15"]          # the run log's hour
    out, left = rp.hour_rows(*(lambda j, rb, t: (j, rb, HourBars(), t))(*_hour_world(tmp_path, hours, coin="NOBAR")))
    assert out == [] and {x["why"] for x in left} == {"no bars yet for most of its weight"}


def _after(tmp_path, n: int, book="funding_carry", turnover=0.2):
    """40 rows up to the registration day and n after it; a replay that tracks the later ones only."""
    from datetime import date
    rng = np.random.default_rng(4)
    first = rp.dstr(rp.dnum(rp.HOUR_REGISTERED) - 39)
    dates = _days(first, 40 + n)
    ret = rng.normal(0.001, 0.01, 40 + n)
    eq = 10_000 * np.cumprod(1 + ret)
    _journal(tmp_path, book, [{"date": d, "equity": f"{e:.6f}", "gross_ret_pct": 0, "funding_pct": 0,
                               "paper_cost_bps": 1, "model_cost_bps": 1, "turnover": turnover}
                              for d, e in zip(dates, eq)])
    assert date.fromisoformat(dates[39]).isoformat() == rp.HOUR_REGISTERED
    old, new = rng.normal(0, 0.01, 40), ret[40:] + rng.normal(0, 0.001, n)
    r = np.r_[old, new]
    rows = [{"prev": p, "date": d, "filled": "05:45", "ret": float(x)} for p, d, x in zip(dates, dates[1:], r[1:])]
    return {"books": {}, "book_hour": {"books": {book: {"rows": rows, "left_out": []}}, "errors": {}}}


def test_no_row_up_to_the_registration_day_enters_the_new_verdict(tmp_path):
    rep = _after(tmp_path, 30)
    j = rp.journal("funding_carry", tmp_path)
    h = rp.book_review("funding_carry", j, rep)["book_hour"]
    assert (h["days"], h["rebalances"], h["rows_compared"]) == (30, 30, 30)
    assert h["gate7"] == "pass" and h["daily_corr"] > 0.95 and h["known"]["rows"] == 39
    assert abs(h["known"]["daily_corr"]) < 0.5                       # the old rows alone would have failed it
    for x in rep["book_hour"]["books"]["funding_carry"]["rows"]:     # whatever they say, the verdict does not move
        if x["date"] <= rp.HOUR_REGISTERED:
            x["ret"] = -5 * x["ret"]
    for r in j:
        if r["date"] <= rp.HOUR_REGISTERED:
            r["paper_cost_bps"], r["turnover"] = "900", "0"
    again = rp.book_review("funding_carry", j, rep)["book_hour"]
    assert {k: v for k, v in again.items() if k != "known"} == {k: v for k, v in h.items() if k != "known"}
    assert rp.HOUR_REGISTERED == "2026-12-26"


def test_the_new_line_waits_for_its_own_30_and_30_and_shows_the_known_rows_beside_it(tmp_path):
    rep = _after(tmp_path, 29)
    r = rp.book_review("funding_carry", rp.journal("funding_carry", tmp_path), rep)
    assert r["days"] == 69 and r["gate7"] == "not yet: no replay over enough rows"           # the first line, untouched
    h = r["book_hour"]
    assert h["gate7"] == "not yet, 29 of 30 rebalances (29 of 30 days)" and h["daily_corr"] is None
    text = rp.sentence(r).split("\n")
    assert len(text) == 3 and "rows after 2026-12-26 only: gate 7 not yet, 29 of 30 rebalances" in text[2]
    assert "never judged: correlation" in text[2] and "over 39 rows" in text[2] and "(05:45 UTC)" in text[2]
    (tmp_path / "b").mkdir()
    still = _after(tmp_path / "b", 35, turnover=0)                   # days alone are not enough
    h = rp.book_review("funding_carry", rp.journal("funding_carry", tmp_path / "b"), still)["book_hour"]
    assert h["gate7"] == "not yet, 0 of 30 rebalances (35 of 30 days)"
    none = rp.book_review("funding_carry", rp.journal("funding_carry", tmp_path), None)      # a json without the line
    assert "after the next weekly replay" in rp.sentence(none)


def test_the_new_lines_limits_are_the_gates(tmp_path):
    rep = _after(tmp_path, 40)
    j = rp.journal("funding_carry", tmp_path)
    rng = np.random.default_rng(9)
    for x in rep["book_hour"]["books"]["funding_carry"]["rows"]:
        x["ret"] = float(rng.normal(0, 0.01))
    for r in j:
        r["paper_cost_bps"] = "1.6"
    h = rp.book_review("funding_carry", j, rep)["book_hour"]
    assert h["gate7"].startswith("fail: costs 1.60x the model, correlation ")


def test_the_weekly_flags_read_the_first_line_only(tmp_path):
    from lab.ops import weekly
    r = rp.book_review("funding_carry", rp.journal("funding_carry", tmp_path), None) or {"book": "funding_carry"}
    flag = [weekly.flags("funding_carry", {"funding_carry": 2},
                         {"books": [{**r, "gate7": g, "book_hour": {"gate7": h}}]}, set())["text"]
            for g, h in (("fail: correlation 0.56", "pass"), ("pass", "fail: correlation 0.10"))]
    assert "Tor 7 fail" in flag[0] and "Tor 7 bestanden" in flag[1]


def test_both_lines_come_from_one_run_and_the_first_is_the_same_without_the_second(tmp_path, monkeypatch):
    _replay_setup(tmp_path, monkeypatch)
    assert rp.main(["--replay"]) == 0
    rep = _stored(tmp_path)
    alone = json.loads(json.dumps(rp.replay(lambda s: None, tmp_path)))
    hour = rep.pop("book_hour")
    assert "book_hour" not in alone and {k: v for k, v in rep.items() if k != "generated"} == \
        {k: v for k, v in alone.items() if k != "generated"}
    assert set(hour["books"]) == set(rp.BOOKS) and hour["errors"] == {} and hour["registered"] == rp.HOUR_REGISTERED
    for b, x in hour["books"].items():                                # empty books: no shift, the first line's returns
        assert x["left_out"] == [] and [r["date"] for r in x["rows"]] == _days("2026-10-22", 60)
        if b != "perps_neutral":
            assert [r["ret"] for r in x["rows"]] == rep["books"][b]["ret"]
    text = (tmp_path / "results" / "gate7_perps.md").read_text(encoding="utf-8")
    assert text.count("Replay at the book's own run hour") == 5


@pytest.mark.parametrize("bad,piece", [("m4_hl_small", "m4"), ("perps_neutral", "neutral"), ("funding_carry", "carry")])
def test_a_book_failing_at_its_own_hour_stops_nothing_else(tmp_path, monkeypatch, capsys, bad, piece):
    _replay_setup(tmp_path, monkeypatch)
    good = getattr(rp.BookHour, piece)

    def boom(self, *a):
        if piece == "neutral" or a[0] == bad:
            raise IndexError("no such row")
        good(self, *a)
    monkeypatch.setattr(rp.BookHour, piece, boom)
    assert rp.main(["--replay"]) == 1                                # named, and the job says so
    rep = _stored(tmp_path)
    assert set(rep["books"]) == set(rp.BOOKS) and rep["errors"] == {}
    assert set(rep["book_hour"]["books"]) == set(rp.BOOKS) - {bad}
    assert rep["book_hour"]["errors"] == {bad: "IndexError: no such row"}
    assert f"1 of 5 books without a line at their own hour: {bad}" in capsys.readouterr().out
    rows, lines = rp.review(tmp_path, tmp_path / "results")
    assert all(r["rows_compared"] > 50 for r in rows)
    assert any(f"**{bad}**" in x and "its last run failed (IndexError" in x for x in lines)
    assert "**Failed, no line at the book's hour:** " + bad in \
        (tmp_path / "results" / "gate7_perps.md").read_text(encoding="utf-8")


def test_a_book_without_a_first_line_has_no_second(tmp_path, monkeypatch):
    _replay_setup(tmp_path, monkeypatch)
    monkeypatch.setattr(rp, "check", lambda log=print: {
        "m4_perps": {"ok": True}, "m4_hl_small": {"ok": False, "error": "OSError: gone"},
        "funding_carry": {"ok": True}})
    assert rp.main(["--replay"]) == 1
    h = _stored(tmp_path)["book_hour"]
    assert "m4_hl_small" not in h["books"] and h["errors"]["m4_hl_small"].startswith("no replay: check on M4L")


def test_a_day_without_perp_rows_keeps_the_m4_book(tmp_path):
    from test_gate7_gap import hl_matrices
    X = hl_matrices()                                                # row 3, decision day 12-04, has no perp rows
    X["score"][3] = np.nan
    X["F_hl"] = np.zeros_like(X["R"])
    X["R"][:] = np.random.default_rng(1).normal(0, 0.02, X["R"].shape)
    listed = np.ones_like(X["score"], dtype=bool)
    W = {}
    for still in (True, False):
        h = rp.BookHour(lambda s: None, still=still)
        h.m4("m4_perps", X, 2, 5, listed)
        h.m4_leg(X, 2, 5, listed)
        W[still] = h.kept["m4"]["m4_perps"]["W"], h.kept["m4_leg"][rp.dnum("2026-12-04")]
        assert h.books["m4_perps"]["first_decision"] == "2026-12-03"
    first = rp.m4_replay(X, 2, 5, "m4_perps", listed)["ret"]
    d4, d5 = rp.dnum("2026-12-04"), rp.dnum("2026-12-05")
    assert W[False][0][d5] == {} and W[False][1]["W"][d5] == {}      # the first line sells everything
    for w in (W[True][0], W[True][1]["W"]):
        assert len(w[d4]) == 20 and set(w[d5]) == set(w[d4])
        drift = [w[d5][c] / w[d4][c] / (1 + X["R"][2, X["syms"].index(c + "USDT")]) for c in w[d4]]
        assert drift == pytest.approx([drift[0]] * 20, rel=1e-12)    # every coin moved with its price: nothing traded
    assert np.isnan(X["liq"][3]).all() and np.isnan(X["score"][3]).all()                     # X itself is untouched
    assert (rp.m4_replay(X, 2, 5, "m4_perps", listed)["ret"] == first).all()


def test_the_second_line_is_declared_without_a_trial():
    from lab.ops import trial_audit
    rows = [d for d in trial_audit.DECLARED if d[0] == "gate7_book_hour"]
    assert len(rows) == 1 and rows[0][2] == 0 and rows[0][3] == "gate7_book_hour_prereg.md"
    assert trial_audit.quote_ok(rows[0][3], rows[0][4])
