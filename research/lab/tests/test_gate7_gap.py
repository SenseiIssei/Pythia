"""Gate 7 gap (results/gate7_gap_prereg.md): the parts of paper minus replay on a small fixture (a day with a late
fill, a day with a panel hole), the registered rule, the run times, the kept-weights copies against the replay's own
calls, the weekly replay job and the trial declaration."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from lab.ops import jobs, trial_audit
from lab.paper import gate7_gap as gg
from lab.paper import review_perps as rp

DAY, HOUR = gg.DAY_US, gg.HOUR_US
FIELDS = ["date", "equity", "gross_ret_pct", "funding_pct", "paper_cost_bps", "model_cost_bps", "turnover"]


class FakeBars:
    """Step prices: a coin's price at t is the last one set at or before t."""

    def __init__(self, px: dict[str, list[tuple[int, float]]]):
        self.px = {c: sorted(v) for c, v in px.items()}

    def price(self, coin, t):
        p = [x for s, x in self.px.get(coin, []) if s <= t]
        return p[-1] if p else None

    def ret(self, coin, t0, t1):
        a, b = self.price(coin, t0), self.price(coin, t1)
        return b / a - 1 if a and b else None

    def funding(self, coin, t0, t1):
        return 0.0


def at(day: str, hour: float) -> int:
    return rp.dnum(day) * DAY + int(hour * HOUR)


def world(tmp_path: Path):
    """m4_perps over 2026-11-27 to 12-01. The replay is short A, long B. A halves between the replay's 01:00 fill
    and the paper's 05:00 run on 11-28; the panel has no perp row on 11-29 (the replay holds nothing on 11-30) while
    the paper is long A, short B and B rises 20 %."""
    dates = ["2026-11-27", "2026-11-28", "2026-11-29", "2026-11-30", "2026-12-01"]
    bars = FakeBars({"A": [(at("2026-11-01", 0), 1.0), (at("2026-11-28", 3), 0.5)],
                     "B": [(at("2026-11-01", 0), 1.0), (at("2026-11-30", 12), 1.2)]})
    rdays = [rp.dnum(d) for d in dates[:-1]]
    W = {d: {"A": -0.5, "B": 0.5} for d in rdays}
    W[rp.dnum("2026-11-30")] = {}
    R = {d: {"A": bars.ret("A", d * DAY + HOUR, (d + 1) * DAY + HOUR),
             "B": bars.ret("B", d * DAY + HOUR, (d + 1) * DAY + HOUR)} for d in rdays}
    gross = {d: sum(w * R[d][c] for c, w in W[d].items()) for d in rdays}
    fund = {d: 0.0001 for d in rdays}
    cost = {d: 0.0002 for d in rdays}
    rb = {"ret": {d: gross[d] + fund[d] - cost[d] for d in rdays}, "fund": fund, "cost": cost,
          "legs": [{"fill_h": 1, "W": W, "R": R}], "panel": {d: {"A", "B"} for d in rdays}, "fallback": R}
    sig = {"2026-11-27": {"A": -0.5, "B": 0.5}, "2026-11-28": {"A": -0.5, "B": 0.5},
           "2026-11-29": {"A": -0.5, "B": 0.5}, "2026-11-30": {"A": 0.5, "B": -0.5, "C": 0.1}}
    for d, w in sig.items():
        p = tmp_path / "signals" / "m4_perps" / f"{d}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"generated_ms": at(d, 5) // 1000, "weights": w}))
    times = {d: (at(d, 5), "signal") for d in dates}
    eq, rows = 10_000.0, []
    for i, d in enumerate(dates):
        g = 0.0
        if i:
            w = sig[dates[i - 1]]
            g = sum(x * (bars.ret(c, at(dates[i - 1], 5), at(d, 5)) or 0.0) for c, x in w.items())
        f, c = (0.0003 if i else 0.0), 0.0004
        eq *= (1 + g + f) * (1 - c)
        rows.append({"date": d, "equity": f"{eq:.2f}", "gross_ret_pct": g * 100, "funding_pct": f * 100,
                     "paper_cost_bps": c * 1e4, "model_cost_bps": 1.0, "turnover": 0.2})
    p = tmp_path / "paper" / "m4_perps" / "journal.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=FIELDS)
        wr.writeheader()
        wr.writerows(rows)
    return rp.journal("m4_perps", tmp_path), rb, bars, times


def test_parts_add_up_and_name_the_late_fill_and_the_hole(tmp_path):
    rows, rb, bars, times = world(tmp_path)
    holes = {rp.dnum("2026-11-29")}
    r = gg.decompose("m4_perps", rows, rb, bars, times, holes, tmp_path)
    by = {x["date"]: x for x in r["by_row"]}
    assert r["rows"] == 4
    for x in r["by_row"]:                                       # the parts add to paper minus replay, row by row
        assert sum(x[k] for k in gg.PARTS) == pytest.approx(x["diff"], abs=1e-12)
    assert sum(r["parts_pts"].values()) == pytest.approx(r["cum_diff_pts"], abs=1e-9)
    assert sum(r["share"].values()) == pytest.approx(1.0) and sum(r["var_share"].values()) == pytest.approx(1.0)
    late = by["2026-11-29"]                                     # the return day 11-28: A halves at 03:00
    assert late["replay"] == pytest.approx(0.25 + 0.0001 - 0.0002)
    assert late["a"] == pytest.approx(-0.25) and late["b1"] == late["b2"] == 0.0
    assert late["c"] == pytest.approx(0.0, abs=1e-12)
    assert late["d"] == pytest.approx(0.0003 - 0.0001) and late["e"] == pytest.approx(-(0.0004 - 0.0002))
    hole = by["2026-12-01"]                                     # the return day 11-30 after the hole of 11-29
    assert hole["hole"] and hole["b2"] == 0.0
    assert hole["b1"] == pytest.approx(-0.5 * 0.2) and hole["a"] == 0.0
    assert hole["missing"] == {"C": 0.1}                        # the panel has no row for C (and no bar prices it)
    assert "2026-12-01" in r["holes_touched"]
    assert r["largest"][0]["date"] == "2026-11-29" and r["largest"][0]["reason"] == "fill time"
    assert r["run_time_sources"]["signal"] == 4
    assert r["unpriced_share"]["paper"] > 0                     # coin C has no bar and no panel row


def test_a_coin_the_panel_lacks_is_listed_as_missing(tmp_path):
    rows, rb, bars, times = world(tmp_path)
    for d in rb["panel"]:
        rb["panel"][d] = {"A"}
    r = gg.decompose("m4_perps", rows, rb, bars, times, set(), tmp_path)
    x = {x["date"]: x for x in r["by_row"]}["2026-12-01"]
    assert x["missing"] == {"B": -0.5, "C": 0.1} and x["b2"] == pytest.approx(-0.1) and x["b1"] == 0.0


def test_a_multi_day_row_keeps_the_paper_clock(tmp_path):
    assert gg.boundaries([10, 11, 12], 10 * DAY + 5 * HOUR, 13 * DAY + 6 * HOUR) == \
        [10 * DAY + 5 * HOUR, 11 * DAY + 5 * HOUR, 12 * DAY + 5 * HOUR, 13 * DAY + 6 * HOUR]


def test_the_registered_rule():
    assert gg.removes_half(0.5) and gg.removes_half(1.0) and gg.removes_half(1.5)
    assert not gg.removes_half(0.49) and not gg.removes_half(1.6) and not gg.removes_half(None)
    r = {"book": "x", "paper_pct": 28.1, "replay_pct": 12.0, "after_a_pct": 25.0, "rows": 40, "first": "a",
         "last": "b", "cum_diff_pts": 10.0, "explains": ["a"], "lead_survives_a": True,
         "parts_pts": {"a": 7.0, "b1": 0.5, "b2": 1.5, "c": 0.5, "d": 0.2, "e": 0.2, "u": 0.1},
         "share": {"a": 0.7, "b1": 0.05, "b2": 0.15, "c": 0.05, "d": 0.02, "e": 0.02, "u": 0.01},
         "corr": {"replay": 0.36, "a": 0.85, "b1": 0.86, "b2": 0.9, "c": 0.95, "d": 0.96, "e": 0.97}}
    s = gg.sentence(r)
    assert "timing (fill time, +0.70 of the difference, correlation +0.36 to +0.85)" in s
    assert "unexplained (its largest part targets, +1.5 points)" in s and "lead survives (a)" in s
    r.update(explains=[], lead_survives_a=False)
    assert "No part explains its lead: unexplained, +10.0 points (largest part fill time" in gg.sentence(r)
    r.update(cum_diff_pts=-3.0)
    assert "no lead to survive, the paper stays below it" in gg.sentence(r)


def test_decide_on_correlation_lift(tmp_path):
    rows, rb, bars, times = world(tmp_path)
    r = gg.decompose("m4_perps", rows, rb, bars, times, {rp.dnum("2026-11-29")}, tmp_path)
    c = r["corr"]
    for i, k in enumerate(gg.PARTS[:-1]):
        before = c[(["replay"] + list(gg.PARTS))[i]]
        lifted = c[k] is not None and c[k] >= 0.8 and (before is None or before < 0.8)
        assert (k in r["explains"]) == (lifted or gg.removes_half(r["share"][k]))


def test_run_times_signal_then_run_log_then_one_oclock(tmp_path):
    s = tmp_path / "signals" / "funding_carry"
    s.mkdir(parents=True)
    (s / "2026-11-28.json").write_text(json.dumps({"generated_ms": at("2026-11-28", 5.75) // 1000, "weights": {}}))
    (s / "2026-11-29.json").write_text(json.dumps({"generated_ms": at("2026-11-30", 5.75) // 1000}))  # not its day
    o = tmp_path / "_ops" / "runs"
    o.mkdir(parents=True)
    o.joinpath("2026-11.jsonl").write_text("\n".join(json.dumps(x) for x in [
        {"job": "paper-funding-carry", "status": "ok", "end": "2026-11-29T05:45:49Z"},
        {"job": "paper-funding-carry", "status": "failed", "end": "2026-11-29T07:00:00Z"},
        {"job": "paper-m4-perps", "status": "ok", "end": "2026-11-30T05:16:00Z"}]) + "\n")
    t = gg.run_times("funding_carry", ["2026-11-28", "2026-11-29", "2026-11-30"], tmp_path)
    assert t["2026-11-28"] == (at("2026-11-28", 5.75), "signal")
    assert t["2026-11-29"] == (at("2026-11-29", 5 + 45 / 60 + 49 / 3600), "run log")
    assert t["2026-11-30"] == (at("2026-11-30", 1), "01:00")


def test_paper_weights_from_the_signal_else_the_journal(tmp_path):
    p = tmp_path / "signals" / "m4_perps"
    p.mkdir(parents=True)
    (p / "2026-11-28.json").write_text(json.dumps({"weights": {"PEPE": 0.05}}))
    assert gg.paper_weights("m4_perps", {"date": "2026-11-28"}, tmp_path) == {"PEPE": 0.05}
    r = {"date": "2026-11-29", "weights": json.dumps({"1000PEPEUSDT": -0.05, "BTCUSDT": 0.05})}
    assert gg.paper_weights("m4_perps", r, tmp_path) == {"PEPE": -0.05, "BTC": 0.05}
    assert gg.paper_weights("perps_neutral", {"date": "2026-11-29"}, tmp_path) is None


def test_bars_minute_first_then_the_nearest_hour(tmp_path):
    import polars as pl
    t0 = at("2026-11-28", 0)
    for kind, step, n, sym in (("klines_1h", HOUR, 24, "AUSDT"), ("klines_1m", 60_000_000, 600, "AUSDT"),
                               ("klines_1h", HOUR, 24, "1000BUSDT")):
        d = tmp_path / "hist" / "binance_spot" / kind / f"symbol={sym}"
        d.mkdir(parents=True, exist_ok=True)
        base = 100.0 if kind == "klines_1h" else 200.0
        pl.DataFrame({"open_time_us": [t0 + i * step for i in range(n)],
                      "close": [base + i for i in range(n)]}).write_parquet(d / "2026-11.parquet")
    b = gg.Bars(tmp_path)
    assert b.price("A", t0 + 5 * HOUR + 15 * 60_000_000 + 7) == 200.0 + 315        # the minute holding it
    assert b.price("A", t0 + 12 * HOUR) is None or b.price("A", t0 + 12 * HOUR) == 100.0 + 11  # past the minutes
    assert b.price("B", t0 + 5 * HOUR + 15 * 60_000_000) == 100.0 + 4             # nearest hour: 05:00's close
    assert b.price("B", t0 + 5 * HOUR + 45 * 60_000_000) == 100.0 + 5             # nearest hour: 06:00's close
    assert b.price("Z", t0) is None and b.ret("Z", t0, t0 + HOUR) is None


def test_kept_carry_book_equals_xs_daily_book():
    from lab.experiments import xs_daily as xs
    rng = np.random.default_rng(1)
    T, N = 30, 40
    M = {"R": rng.normal(0, 0.03, (T, N)), "perp_adv28": rng.uniform(1, 2, (T, N)),
         "fund": rng.normal(0, 1e-4, (T, N))}
    M["perp_adv28"][5, :] = np.nan                                                   # a panel hole
    s = rng.normal(size=(T, N))
    C = np.full((T, N), 0.001)
    g, cost, fu, _ = xs.book(M, s, 5, 3, 30, True, C=C)
    g2, cost2, fu2, W = gg.book_kept(M, s, 5, 3, 30, C)
    assert np.allclose(g, g2, atol=1e-15) and np.allclose(cost, cost2) and np.allclose(fu, fu2)
    assert np.allclose(W @ np.ones(N) * 0, 0) and np.abs(W[5]).sum() < np.abs(W[4]).sum()


def test_kept_lowvol_and_neutral_equal_the_replays_calls():
    from lab.experiments import pit_universe_t5 as t5
    rng = np.random.default_rng(2)
    T, N = 25, 12
    P = SimpleNamespace(ret=rng.normal(0, 0.03, (T, N)), funding=rng.normal(0, 1e-4, (T, N)),
                        traded=rng.random((T, N)) > 0.05, perp_ok=rng.random((T, N)) > 0.1,
                        alive=rng.random((T, N)) > 0.02, T=T)
    W = np.full((T, N), np.nan)
    W[3::7] = rng.normal(0, 0.1, (len(range(3, T, 7)), N))
    C = np.full((T, N), 0.001)
    net, _ = t5.simulate(P, W, np.ones(T, dtype=bool), C, True, 3)
    price, fund, cost, H = gg.t5_kept(P, W, C, 3)
    assert np.allclose(price + fund - cost, net, atol=1e-15)
    days = [rp.dstr(rp.dnum("2026-10-25") + i) for i in range(20)]
    legs = {g: rng.normal(0, 0.01, 20) for g in rp.LEGS}
    legs["M4"][4] = np.nan
    a = rp.neutral(legs, days)
    b, BW, c = gg.neutral_kept(legs, days)
    assert np.allclose(np.nan_to_num(a, nan=9), np.nan_to_num(b, nan=9), atol=1e-15)
    assert np.isnan(BW[4]).all() and c[days.index("2026-11-01")] > 0


def test_the_carry_and_low_vol_books_trade_nothing_on_a_still_day():
    """The rows gate 7's second line keeps the book on (results/gate7_book_hour_prereg.md)."""
    rng = np.random.default_rng(3)
    T, N, hole = 16, 40, 7
    M = {"R": rng.normal(0, 0.03, (T, N)), "perp_adv28": rng.uniform(1, 2, (T, N)), "fund": np.zeros((T, N))}
    M["perp_adv28"][hole] = np.nan
    s, C, still = rng.normal(size=(T, N)), np.full((T, N), 0.001), np.arange(T) == hole
    drift = lambda w, r: w * (1 + r) / (1 + w @ r)                                           # noqa: E731
    _, cost, _, W = gg.book_kept(M, s, 5, 3, 30, C, still)
    assert cost[hole] == 0 and np.allclose(W[hole], drift(W[hole - 1], M["R"][hole - 1]), atol=1e-15)
    old = gg.book_kept(M, s, 5, 3, 30, C)
    assert old[1][hole] > 0 and np.abs(old[3][hole]).sum() < np.abs(W[hole]).sum() - 0.1     # a third of it sold
    assert all((a == b).all() for a, b in zip(old, gg.book_kept(M, s, 5, 3, 30, C, np.zeros(T, dtype=bool))))
    P = SimpleNamespace(ret=M["R"], funding=np.zeros((T, N)), traded=np.ones((T, N), dtype=bool),
                        perp_ok=np.ones((T, N), dtype=bool), alive=np.ones((T, N), dtype=bool), T=T)
    P.perp_ok[hole] = False
    Z = np.full((T, N), np.nan)
    Z[0], Z[hole] = rng.normal(0, 0.02, N), 0.0                                     # the week's row falls on the hole
    _, _, cost, H = gg.t5_kept(P, Z, C, 0, still)
    assert cost[hole + 1] == 0 and np.allclose(H[hole + 1], drift(H[hole], M["R"][hole]), atol=1e-15)
    assert np.abs(H[-1]).sum() > 0 and np.abs(gg.t5_kept(P, Z, C, 0)[3][-1]).sum() == 0


def test_assemble_scales_perps_neutrals_legs_by_the_book_weights():
    d1, d2 = rp.dnum("2026-11-02"), rp.dnum("2026-11-03")
    leg = lambda c: {"W": {d1: {c: 0.1}, d2: {c: 0.2}}, "R": {d1: {c: 0.01}, d2: {c: 0.02}},   # noqa: E731
                     "panel": {d1: {c}, d2: {c}}, "fund": {d1: 0.001, d2: 0.001}, "cost": {d1: 0.0, d2: 0.002}}
    first = rp.dnum("2026-10-21")
    kept = {"m4": {}, "m4_leg": {first: leg("A")}, "carry": {first: leg("B")}, "lowvol": leg("C"),
            "neutral": {"days": [d1, d2], "BW": np.array([[0.3, 0.38, 0.32], [0.3, 0.4, 0.3]]),
                        "cost": np.array([0.0, 0.0001])}}
    rep = {"books": {"perps_neutral": {"first_decision": "2026-10-20", "days": ["2026-11-02", "2026-11-03"],
                                       "ret": [0.01, 0.02]}}}
    rb = gg.assemble(rep, kept)["perps_neutral"]
    assert [x["fill_h"] for x in rb["legs"]] == [1, 1, 0]
    assert rb["legs"][1]["W"][d2] == {"B": pytest.approx(0.4 * 0.2)}
    assert rb["fund"][d1] == pytest.approx(0.001)
    assert rb["cost"][d2] == pytest.approx(0.0001 + 0.002)


def test_the_weekly_replay_job_is_in_the_table():
    t = jobs.load_table(Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml")
    j = t.jobs["gate7-replay"]
    assert j["command"] == "python -m lab.paper.review_perps --replay"
    assert j["schedule"].split()[4] == "0" and int(j["schedule"].split()[1]) >= 20       # Sunday night
    assert "heavy" in (j["lock"] if isinstance(j["lock"], list) else [j["lock"]]) and j["enabled"]
    assert j["kind"] == "lab"
    assert "gate7-replay" in jobs.render_cron(t)


def test_declared_as_a_measurement_without_trial():
    rows = [d for d in trial_audit.DECLARED if d[0] == "gate7_gap"]
    assert len(rows) == 1 and rows[0][2] == 0 and rows[0][3] == "gate7_gap_prereg.md"
    assert trial_audit.quote_ok(rows[0][3], rows[0][4])


# ---------------------------------------------------------------- m4_hl_small (results/gate7_gap_hl_prereg.md)

def _order(coin, side, size, px):
    return {"coin": coin, "side": side, "size": str(size), "notional_usd": round(size * px, 2)}


def hl_world(tmp_path: Path):
    """m4_hl_small over 2026-12-05 to 12-08 at 200 USD. The replay is long A, short B every day. The paper decides two
    days back: it is long A, short C, from 12-06 short B. On 12-06 it wanted 10 A more (under the minimum, skipped);
    A rises 10 % on 12-06 at noon, C 20 % on 12-05 at noon. kPEPE is 1,000 PEPE."""
    dates = ["2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08"]
    bars = FakeBars({"A": [(at("2026-11-01", 0), 1.0), (at("2026-12-06", 12), 1.1)],
                     "B": [(at("2026-11-01", 0), 2.0)],
                     "C": [(at("2026-11-01", 0), 1.0), (at("2026-12-05", 12), 1.2)],
                     "PEPE": [(at("2026-11-01", 0), 0.001)]})
    files = {"2026-12-05": {"decision_day": "2026-12-03", "orders": [
                 _order("A", "buy", 100, 1.0), _order("C", "sell", 80, 1.0), _order("kPEPE", "sell", 20, 1.0)],
                 "skipped": []},
             "2026-12-06": {"decision_day": "2026-12-04", "orders": [
                 _order("C", "buy", 80, 1.2), _order("B", "sell", 40, 2.0)],
                 "skipped": [{"coin": "A", "why": "9.00 USD under the 10 USD minimum", "units": 9.0},
                             {"coin": "Z", "why": "no price or size decimals"}]},
             "2026-12-07": {"decision_day": "2026-12-05", "orders": [], "skipped": []},
             "2026-12-08": {"decision_day": "2026-12-06", "orders": [], "skipped": []}}
    d = tmp_path / "paper" / "m4_hl_small"
    (d / "orders").mkdir(parents=True)
    for k, o in files.items():
        (d / "orders" / f"{k}.json").write_text(json.dumps(o))
    (d / "state.json").write_text(json.dumps({"units": {"A": 100.0, "B": -40.0, "kPEPE": -20.0}}))
    gross = [0.0, -80 * 0.2 / 200, 100 * 0.1 / 200, 0.0]
    eq, rows = 200.0, []
    for i, k in enumerate(dates):
        start = eq
        eq = 200.0 * (1 + gross[i])                     # every row's weights stand on 200 USD, as in the files
        rows.append({"date": k, "equity": eq * 50, "equity_usd": 200.0, "gross_ret_pct": (eq / start - 1) * 100,
                     "funding_pct": 0.0, "paper_cost_bps": 0.0, "turnover": 0.1, "held": 3,
                     "orders_skipped": len(files[k]["skipped"]), "model_trained": "2026-12-04", "gone": ""})
    rdays = [rp.dnum(k) for k in dates[:-1]]
    A = {x: {c: bars.ret(c, x * DAY + HOUR, (x + 1) * DAY + HOUR) for c in ("A", "B", "C", "PEPE")} for x in rdays}
    W = {x: {"A": 0.5, "B": -0.5} for x in rdays}
    aged = {**W, rdays[0]: {"A": 0.5, "C": -0.5}}       # the replay on the paper's older signal is short C at first
    ret = {x: sum(w * A[x][c] for c, w in W[x].items()) for x in rdays}
    rb = {"ret": ret, "fund": dict.fromkeys(rdays, 0.0), "cost": dict.fromkeys(rdays, 0.0),
          "legs": [{"fill_h": 1, "W": W, "R": A}], "panel": {x: set("ABC") | {"PEPE"} for x in rdays}, "fallback": A,
          "variants": {"hole": W, "age": aged, "model": aged, "rebuilt": aged}}
    return rows, rb, bars, {k: (at(k, 6), "run log") for k in dates}


def test_hl_units_are_the_sum_of_the_orders_and_the_target_holds_the_skipped_ones(tmp_path):
    rows, _, bars, _ = hl_world(tmp_path)
    u, c = gg.hl_units(rows, tmp_path)
    assert c == {"rows": 4, "without_units": [], "state": True}
    x = u["2026-12-06"]
    assert x["before"] == {"A": 100.0, "C": -80.0, "kPEPE": -20.0}
    assert x["held"] == {"A": 100.0, "B": -40.0, "kPEPE": -20.0}                 # C closed whole
    assert x["target"] == {"A": 109.0, "B": -40.0, "kPEPE": -20.0}               # a skip without units moves nothing
    w = gg.hl_weights({**x["held"], "NOBAR": 10.0}, {"NOBAR": 3.0}, 200.0, bars, at("2026-12-06", 6))
    assert w == {"A": pytest.approx(0.5), "B": pytest.approx(-0.4), "PEPE": pytest.approx(-0.1),
                 "NOBAR": pytest.approx(0.15)}
    rows[2]["held"] = 4                                                          # not the journal's count: named
    u, c = gg.hl_units(rows, tmp_path)
    assert c["without_units"] == ["2026-12-07"] and "2026-12-07" not in u and "2026-12-08" in u
    (tmp_path / "paper" / "m4_hl_small" / "orders" / "2026-12-06.json").unlink()
    u, c = gg.hl_units(rows, tmp_path)
    assert list(u) == ["2026-12-05"] and c["without_units"] == ["2026-12-06", "2026-12-07", "2026-12-08"]


def test_hl_parts_add_up_with_the_skipped_order_and_the_signal_age_apart(tmp_path):
    rows, rb, bars, times = hl_world(tmp_path)
    units, _ = gg.hl_units(rows, tmp_path)
    r = gg.decompose(gg.HL, rows, rb, bars, times, set(), tmp_path, units)
    assert tuple(r["parts_pts"]) == gg.HL_PARTS and r["rows"] == 3 and not r["no_paper_weights"]
    for x in r["by_row"]:
        assert sum(x[k] for k in gg.HL_PARTS) == pytest.approx(x["diff"], abs=1e-12)
    assert sum(r["share"].values()) == pytest.approx(1.0) and sum(r["var_share"].values()) == pytest.approx(1.0)
    by = {x["date"]: x for x in r["by_row"]}
    old = by["2026-12-06"]                                  # C + 20 %: the older signal is short it, half the account
    assert old["b2a"] == pytest.approx(-0.5 * 0.2) and old["b2h"] == old["b2m"] == 0.0
    assert old["b2r"] == pytest.approx(0.1 * 0.2) and old["s"] == 0.0            # the paper holds 0.4 of it, not 0.5
    skip = by["2026-12-07"]                                 # A + 10 %: 9 A were wanted and not sent
    assert skip["s"] == pytest.approx(-9 / 200 * 0.1) and skip["skipped"] == 2
    assert skip["b2r"] == pytest.approx(9 / 200 * 0.1) and skip["b2a"] == 0.0
    assert skip["shared"]["replay"] == 2 and skip["held"] == 3
    assert old["coins"][0]["coin"] == "C" and old["coins"][0]["paper"] == pytest.approx(-0.08)
    hole = gg.decompose(gg.HL, rows, rb, bars, times, {rp.dnum("2026-12-04")}, tmp_path, units)["by_row"][0]
    assert hole["b1"] == pytest.approx(-0.08) and all(hole[k] == 0.0 for k in gg.SPLIT)
    late = gg.decompose(gg.HL, rows, rb, bars, times, set(), tmp_path, units, since="2026-12-06")
    assert [x["date"] for x in late["by_row"]] == ["2026-12-07", "2026-12-08"]
    lost = gg.decompose(gg.HL, rows, rb, bars, times, set(), tmp_path, {})       # no units: nothing is guessed
    assert lost["no_paper_weights"] and all(x[k] == 0.0 for x in lost["by_row"] for k in ("b1", *gg.SPLIT, "s"))
    assert all(sum(x[k] for k in gg.HL_PARTS) == pytest.approx(x["diff"], abs=1e-12) for x in lost["by_row"])
    b = gg.beside(r)
    assert b["rebuilt"]["pts"]["b2m"] == pytest.approx(0.0) and b["shared"]["held"] == pytest.approx(3)


def hl_matrices(T: int = 6, N: int = 24):
    """Six decision days, 24 coins; the scores turn round from day to day, row 3 has no perp rows."""
    rng = np.random.default_rng(5)
    up = np.linspace(-1, 1, N)
    X = {"days": np.array([(rp.dnum("2026-12-01") + i) * DAY for i in range(T)]),
         "syms": [f"C{j}USDT" for j in range(N)], "perp": [f"C{j}USDT" for j in range(N)],
         "score": np.array([up if i % 2 == 0 else -up for i in range(T)]), "liq": rng.uniform(1, 2, (T, N)),
         "R": np.zeros((T, N)), "P": np.ones((T, N)), "slip": np.zeros((T, N)), "F": np.zeros((T, N)),
         "Fb": np.zeros((T, N)), "dec": [2] * N, "mult": np.ones(N)}
    X["liq"][3] = np.nan
    return X


def test_the_signal_age_reads_the_papers_decision_day_and_a_hole_the_day_before():
    from lab.experiments import m4h
    X = hl_matrices()
    d = lambda s: rp.dnum(s)                                                     # noqa: E731
    # decision rows 2 to 5 are the runs of 12-04 to 12-07; 12-06 has no run
    plan = {d("2026-12-04"): (d("2026-12-02"), "2026-11-27"), d("2026-12-05"): (d("2026-12-03"), "2026-12-04"),
            d("2026-12-07"): (d("2026-12-05"), "2026-12-04")}
    hole, age = gg.hl_sources(X["days"], X["liq"], 2, 5, plan)
    assert hole == {2: 2, 3: 2, 4: 4, 5: 5}
    assert age == {2: (1, "2026-11-27"), 3: (2, "2026-12-04"), 4: (2, "2026-12-04"), 5: (4, "2026-12-04")}
    listed = np.ones_like(X["score"], dtype=bool)

    def run(Z):
        return m4h.simulate(Z, 2, 5, 10, 1, 230.0, 0.0, "base", listed, keep_weights=True)
    up = {s: float(x) for s, x in zip(X["syms"], X["score"][0])}
    own = {"plan": plan, "stored": {(d("2026-12-05"), "2026-12-04"): {s: -x for s, x in up.items()}}, "rebuilt": {},
           "units": {"2026-12-04": {"before": {}, "target": {f"C{j}": (1.0 if j < 10 else -1.0) for j in range(24)
                                                             if j < 10 or j > 13}}}}
    W, steps = gg.hl_kept(X, 2, 5, listed, run, own)
    base = gg._rows_of(X["days"][2:6], run(X)["W"], X["R"][2:6], None, X["syms"])["W"]
    long = lambda w: {c for c, x in w.items() if x > 0}                          # noqa: E731
    top, low = {f"C{j}" for j in range(14, 24)}, {f"C{j}" for j in range(10)}
    r4, r5, r7 = d("2026-12-04"), d("2026-12-05"), d("2026-12-07")
    assert long(base[r4]) == top and base[r5] == {}                              # the replay sells all at the hole
    assert long(W["hole"][r5]) == top                                            # and keeps its book without it
    assert long(W["age"][r4]) == low and long(W["age"][r5]) == top               # the day before the replay's
    assert W["model"][r5] == W["age"][r5] and long(W["model"][r7]) == low        # the stored fit turns 12-05's scores
    assert long(W["age"][r7]) == top and W["rebuilt"] == W["model"]
    assert steps == [{"run": "2026-12-04", "decision": "2026-12-02", "fit": "2026-11-27", "stored": False, "names": 20,
                      "again": 20, "age_days": 2}]


def test_hl_plan_run_hour_and_stored_fits(tmp_path):
    rows, *_ = hl_world(tmp_path)
    assert gg.hl_plan(rows, tmp_path)[rp.dnum("2026-12-06")] == (rp.dnum("2026-12-04"), "2026-12-04")
    assert gg.run_times(gg.HL, ["2026-12-06"], tmp_path) == {"2026-12-06": (at("2026-12-06", 6), "06:00")}
    assert gg.stored_fits(tmp_path) == {}
    (tmp_path / "models" / "m4").mkdir(parents=True)
    (tmp_path / "lab-cache").mkdir()
    a = tmp_path / "models" / "m4" / "m4_hl_small_reg7n_2026-12-11.json.gz"
    a.write_bytes(b"")
    (a.parent / "m4_perps_reg7n_2026-12-12.json.gz").write_bytes(b"")
    m = tmp_path / "lab-cache" / "m4_hl_small_reg7n.json"
    m.write_text(json.dumps({"decision_day": rp.dnum("2026-12-18") * DAY}))
    assert gg.stored_fits(tmp_path) == {"2026-12-11": (a, None), "2026-12-18": (m.with_suffix(".txt"), m)}


def test_the_other_books_keep_their_parts(tmp_path):
    rows, rb, bars, times = world(tmp_path)
    r = gg.decompose("m4_perps", rows, rb, bars, times, set(), tmp_path)
    assert tuple(r["parts_pts"]) == gg.PARTS and "s" not in r["by_row"][0] and gg.HL not in gg.BOOKS


def test_the_hl_write_up_names_every_part_and_keeps_the_hand_written_part(tmp_path):
    rows, rb, bars, times = hl_world(tmp_path)
    units, checks = gg.hl_units(rows, tmp_path)
    r = gg.beside(gg.decompose(gg.HL, rows, rb, bars, times, set(), tmp_path, units))
    res = {"generated": "g", "prereg": gg.HL_PREREG, "replay_generated": "g", "panel_last": "p", "holes": [],
           "check": {}, "kept_checks": {}, "units": checks, "sum_check": 0.0, "exposure_check": 0.0, "stored": {},
           "fits": [{"fit": "2026-12-04", "runs": 4, "stored": False, "rows": 5, "stored_rows": None,
                     "rank_corr": None, "ends_shared": None}], "no_fit": ["2026-12-05"], "steps": [],
           "by_row": r["by_row"], "readings": {"All rows": r, "x": None}}
    (tmp_path / "gate7_gap_hl.md").write_text("# mine\n\n" + gg.MARKER + "\nlast week's\n", encoding="utf-8")
    text = gg.write_results(res, tmp_path).read_text(encoding="utf-8")
    assert text.startswith("# mine") and "last week" not in text
    assert all(f"({k}) {gg.LABEL[k]} |" in text for k in gg.HL_PARTS)
    assert "Runs without a stored fit: 2026-12-05." in text and "**2026-12-07** (run of 2026-12-06)" in text
    json.dumps(gg._js(res))


def test_the_hl_study_is_declared_without_a_trial():
    rows = [d for d in trial_audit.DECLARED if d[0] == "gate7_gap_hl"]
    assert len(rows) == 1 and rows[0][2] == 0 and trial_audit.quote_ok(rows[0][3], rows[0][4])
