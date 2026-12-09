"""SB2 (results/stinkbid_step2_prereg.md) on made-up minutes: one bar late, the era's fees by date, the book by day,
the DSR per fill clustered by day (and the ladder's recomputation of it), the PBO's reason, the bands and their exact
replay from results/stinkbid_step2.json, T1's check of S1's rule, the trials before the judged numbers.

Run from research/lab:  python -m pytest tests/test_stinkbid_step2.py
"""

from __future__ import annotations

import json
import math

import numpy as np
import polars as pl
import pytest

import test_stinkbid_s1 as S
from lab.experiments import stinkbid_s1 as s1
from lab.experiments import stinkbid_step2 as sb
from lab.paper import forward_report as fr

T0 = s1.VALID[0] - s1.HOUR_US


def test_the_fees_are_the_preregistered_and_the_labs():
    from lab.experiments import hl_funding_t11 as t11, pit_universe_t5 as t5
    assert sb.BN_TAKER == t5.SPOT_FEE and sb.BN_MAKER == 0.0010 and sb.HL_MAKER == 1.5e-4 and sb.ADVERSE == 3e-4
    assert [(None if u is None else sb._uday(u), v) for u, v in sb.HL_TAKER] == [
        (u, v) for u, v in t11.HL_FEES] and sb._uday(sb.HL_FROM) == t11.FIRST
    day = lambda d: s1._us(d)  # noqa: E731
    assert sb.maker(day("2023-05-11")) == 0.0010 and sb.maker(day("2023-05-12")) == 1.5e-4
    assert [sb.taker(day(d)) for d in ("2023-05-11", "2023-05-12", "2024-01-01", "2025-04-30", "2025-05-01")] == \
        [0.0010, 2.5e-4, 3.5e-4, 3.5e-4, 4.5e-4]
    f = {"fill_t": day("2023-05-11"), "exit_t": day("2023-05-12")}
    assert sb.era_cost(f) == pytest.approx(0.0010 + 2.5e-4 + 3e-4)
    assert sb.HORIZONS == (30, 60, 90) and sb.BLOCK_DAYS == 7 and sb.FAMILY == "hand"


def test_one_bar_late_sets_the_bid_a_minute_later_and_skips_that_minute():
    m = S.minutes()
    m["c"][60] = 90.0                               # the hour's first minute (12:00 + 0) closes at 90
    m["h"][60], m["l"][60] = 100.0, 86.0            # and its own low would fill a bid from 100 (96) and from 90 (86.4)
    late = sb.hours_late(m)
    assert late["ref"][1] == 90.0 and late["first"][1] == 61
    assert s1.simulate(m, 0.04, late, 0.0) == []    # minute 60 cannot fill the late bid
    on = s1.simulate(m, 0.04)
    assert len(on) == 1 and on[0]["fill_t"] == m["t"][60] and on[0]["entry"] == pytest.approx(96.0)
    m2 = S.minutes()
    m2["c"][60:] = 90.0
    m2["h"][60:] = 90.0
    m2["l"][60:] = 90.0
    m2["l"][61] = 86.0                              # the minute after: fills the late bid at 86.4
    f = s1.simulate(m2, 0.04, sb.hours_late(m2), 0.0)
    assert len(f) == 1 and f[0]["fill_t"] == m2["t"][61] and f[0]["entry"] == pytest.approx(86.4)


def test_late_without_the_hours_first_minute_falls_back_to_the_minute_before():
    m = S.minutes()
    keep = np.ones(len(m["t"]), bool)
    keep[60] = False                                # 12:00 missing: the reference is 11:59, fills from 12:01
    m = {k: v[keep] for k, v in m.items()}
    late = sb.hours_late(m)
    assert late["ref"][1] == 100.0 and m["t"][late["first"][1]] == T0 + 61 * s1.MIN_US


def test_the_book_by_day_ends_where_s1s_book_ends():
    ms = {c: S.minutes(6000, 100.0 * (k + 1)) for k, c in enumerate(s1.COINS)}
    for k, c in enumerate(s1.COINS):
        S.level(ms[c], 100, 95.0 * (k + 1))
        S.level(ms[c], 400, 99.0 * (k + 1))
    fills = s1.run_all(ms)
    assert fills
    hi = T0 + s1.HOUR_US + 3 * sb.DAY_US
    d = sb.daily(fills, ms, T0 + s1.HOUR_US, hi)
    assert d["equity"][-1] == pytest.approx(s1.book(fills, ms, T0 + s1.HOUR_US, hi)["end_equity"])
    assert d["fills"].sum() == len(fills) and d["net"].sum() == pytest.approx(sum(f["net"] for f in fills))
    assert len(d["returns"]) == 3


def _series(n=200, seed=1, mu=0.006):
    rng = np.random.default_rng(seed)
    return [[f"2024-{1 + i // 28:02d}-{1 + i % 28:02d}", float(x)] for i, x in enumerate(rng.normal(mu, 0.02, n))]


def test_fill_dsr_is_the_pumpfun_deflation_on_the_fills_clock():
    from lab.metrics import deflated_sharpe
    from lab.pumpfun_rt import factory as F
    xs = _series()
    xs += [[xs[0][0], 0.01]]                        # two fills on one day
    d = sb.fill_dsr(xs, 1000, 1e-4, 1461.0)
    x = np.array([v for _, v in xs])
    days = sorted({a for a, _ in xs})
    r = F.by_day(x, np.array([days.index(a) for a, _ in xs]), len(days))
    sd = x.std(ddof=1)
    sk = ((x - x.mean()) ** 3).mean() / sd ** 3
    ku = ((x - x.mean()) ** 4).mean() / sd ** 4
    want = deflated_sharpe(x.mean() / sd, r["n_eff"], 1000, 1e-4 * 1461 / r["n_eff"], sk, ku)
    assert d["dsr"] == pytest.approx(want) and d["n_eff"] == pytest.approx(r["n_eff"]) and d["fills"] == 201
    assert sb.fill_dsr(xs, 100_000, 1e-4, 1461.0)["dsr"] < d["dsr"]       # more trials, a lower DSR
    assert sb.fill_dsr(xs[:1], 1000, 1e-4, 1461.0)["dsr"] == 0.0


def test_the_ladder_recomputes_the_per_fill_dsr_and_shows_the_pbos_reason():
    from lab.ops import ladder
    xs = _series()
    pool = {"n_trials": 7000, "var": 2e-3, "families": {"hand": 2500}, "family_var": {"hand": 3e-3}}
    r = {"study": "SB2", "first": "2022-12-01", "last": "2026-11-30", "late": {"cagr": 0.07, "sharpe": 2.1},
         "era": {"cagr": 0.07, "proxy": "x"}, "family": "hand", "oos_fills": xs, "span_days": 1461.0,
         "pbo": {"value": None, "why": sb.PBO_WHY}, "json": ladder.SB2_JSON}
    (a, at), (f, ft) = ladder.m4s2_dsr(r, {"pool": pool})
    assert a == pytest.approx(sb.fill_dsr(xs, 7000, 2e-3, 1461.0)["dsr"])
    assert f == pytest.approx(sb.fill_dsr(xs, 2500, 3e-3, 1461.0)["dsr"])
    assert "per fill" in at and "7,000 trials" in at and "2,500 hand trials" in ft
    rows = {x["id"]: x for x in ladder.m4s2_tested({"name": "stinkbid"}, {"m4s2": {"stinkbid": r}, "pool": pool})}
    assert rows["pbo"]["ok"] is False and rows["pbo"]["value"] == sb.PBO_WHY
    assert rows["late"]["ok"] and rows["late"]["path"] == "research/lab/results/stinkbid_step2.json"


def _study(tmp_path, monkeypatch):
    monkeypatch.setattr(s1, "RESULTS", tmp_path)
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "s1reg.jsonl"))
    hist = tmp_path / "hist" / "binance_spot" / "klines_1m"
    S.lake(hist, s1.COINS, s1.VALID[0] - 72 * s1.HOUR_US, n=6000)
    assert s1.main(["--hist", str(hist)]) == 0
    return hist


def test_the_study_registers_before_its_judged_numbers_and_stops_on_a_bad_rerun(tmp_path, monkeypatch):
    hist = _study(tmp_path, monkeypatch)
    ms = s1.load_all(hist, until=sb.CUT)
    seen = []
    calls = []

    def summary(*a, **k):
        calls.append(len(seen))
        return real(*a, **k)
    real = sb.summary
    monkeypatch.setattr(sb, "summary", summary)
    j = sb.study(ms, tmp_path / "stinkbid_s1.json", register=seen.append, pool_fn=lambda: None)
    assert len(seen) == 1 and [t["id"] for t in seen[0]] == [
        "hand:sb2:late", "hand:sb2:era", "hand:sb2:band:c1:eu_entry", "hand:sb2:band:c1:mid",
        "hand:sb2:band:c1:intro"] and calls and min(calls) == 1
    assert j["check"]["result"] and j["check"]["fills"] and j["result"]["pass"] is False
    assert [r["id"] for r in j["result"]["rows"]] == ["leak", "late", "era", "dsr_all", "dsr_family", "pbo"]
    b = j["books"]["stinkbid"]
    assert b["pbo"] == {"value": None, "why": sb.PBO_WHY, "families": {}} and b["family"] == "hand"
    assert len(b["oos_fills"]) == b["late"]["fills"] and b["span_days"] == 1461
    assert set(j["bands"]) == {"stinkbid", "stinkbid_cb:eu_entry", "stinkbid_cb:mid", "stinkbid_cb:intro"}
    bad = json.loads((tmp_path / "stinkbid_s1.json").read_text())
    bad["result"]["pass"] = not bad["result"]["pass"]
    (tmp_path / "bad.json").write_text(json.dumps(bad))
    seen.clear()
    j = sb.study(ms, tmp_path / "bad.json", register=seen.append)
    assert j.get("stopped") and seen == [] and "books" not in j
    assert "Stopped" in sb.markdown(j, "now")


def test_main_on_made_up_minutes(tmp_path, monkeypatch):
    hist = _study(tmp_path, monkeypatch)
    from lab import data
    monkeypatch.setattr(data, "ROOT", tmp_path)
    monkeypatch.setattr(sb, "RESULTS", tmp_path)
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "reg.jsonl"))
    assert sb.main(["--hist", str(hist)]) == 0
    reg = [json.loads(x) for x in (tmp_path / "reg.jsonl").read_text().splitlines()]
    assert {r["id"] for r in reg if r["id"].startswith("hand:sb2:")} == {t["id"] for t in sb.trials({})}
    j = json.loads((tmp_path / "stinkbid_step2.json").read_text())
    assert j["books"]["stinkbid"]["leak"]["ok"] is True and j["pool"]["n_trials"] > 0
    d = j["books"]["stinkbid"]["dsr"]["all"]
    assert d["n_trials"] == j["pool"]["n_trials"]
    md = (tmp_path / "stinkbid_step2.md").read_text()
    assert sb.MARK in md and "**Step 2: failed.**" in md and "\u2014" not in md
    (tmp_path / "stinkbid_step2.md").write_text("# head\n\nmy reading\n\n" + md[md.index(sb.MARK):])
    sb.write_md(j, "again", tmp_path / "stinkbid_step2.md")
    assert (tmp_path / "stinkbid_step2.md").read_text().startswith("# head\n\nmy reading\n\n" + sb.MARK)


def test_the_stored_bands_replay_exactly():
    """results/stinkbid_step2.json: every band and horizon is the forward report's bootstrap of its stored series in
    blocks of 7 days, the fills and net bps a fill counted on the same draws; the forward report reads them."""
    j = json.loads((sb.RESULTS / "stinkbid_step2.json").read_text())
    assert set(j["bands"]) == {"stinkbid", "stinkbid_cb:eu_entry", "stinkbid_cb:mid", "stinkbid_cb:intro"}
    for key, b in j["bands"].items():
        r, nf, nn = np.array(b["returns"]), np.array(b["fills"], float), np.array(b["net"])
        assert len(r) == 1461 and b["block_days"] == 7
        for h, x in b["horizons"].items():
            got = fr.bootstrap_band(r, int(h), block_days=7)
            assert {k: x[k] for k in got} == got
            idx, w = fr.block_draws(len(r), int(h), block_days=7)
            f, ns = (nf[idx] * w).sum(1), (nn[idx] * w).sum(1)
            assert x["fills"]["median"] == float(np.median(f))
            assert x["fills"]["low"] == float(np.quantile(f, 0.05)) and x["fills"]["high"] == float(np.quantile(f, 0.95))
            ok = f > 0
            assert x["net_bps"]["median"] == float(np.median(ns[ok] / f[ok] * 1e4))
            assert x["equity_usd"]["median"] == pytest.approx(90 * (1 + got["median_pct"] / 100))
        book, _, sched = key.partition(":")
        assert fr.stored_series(book, schedule=sched or None)["returns"] == b["returns"]
        e = fr.expectation(book, 30, sched or None)
        assert e["median_pct"] == b["horizons"]["30"]["median_pct"] and e["low_pct"] == b["horizons"]["30"]["low_pct"]
    assert fr.stored_series("stinkbid_cb") is None            # C1 only with its schedule


def test_the_stored_dsr_recomputes_from_the_stored_fills():
    j = json.loads((sb.RESULTS / "stinkbid_step2.json").read_text())
    b = j["books"]["stinkbid"]
    for k in ("all", "family"):
        d = b["dsr"][k]
        again = sb.fill_dsr(b["oos_fills"], d["n_trials"], d["var_fill"] * d["n_eff"] / b["span_days"],
                            b["span_days"])
        assert again["dsr"] == pytest.approx(d["dsr"]) and again["n_eff"] == d["n_eff"]
    assert j["result"]["pass"] is False and j["check"] == {"result": True, "fills": True, "fills_n": 1356,
                                                           "fills_ref": 1356}


def test_t1_checks_s1s_rule_and_finds_a_rule_that_looks_ahead(monkeypatch):
    from lab.leak import checks
    rng = np.random.default_rng(3)
    rows = []
    for k, c in enumerate(s1.COINS):
        n = 4000
        t = T0 + np.arange(n, dtype=np.int64) * s1.MIN_US
        px = 100 * (k + 1) * np.exp(np.cumsum(rng.normal(0, 0.002, n)))
        lo = px * (1 - np.abs(rng.normal(0, 0.003, n)))
        wick = rng.random(n) < 0.01
        lo[wick] *= 1 - rng.uniform(0.04, 0.12, wick.sum())
        rows.append(pl.DataFrame({"open_time_us": t, "high": px * 1.002, "low": lo, "close": px})
                    .with_columns(symbol=pl.lit(c), known_us=pl.col("open_time_us") + s1.MIN_US))
    raw = pl.concat(rows)
    assert checks.sb_fills(raw).height > 10
    r = checks.stinkbid(raw)
    assert r["ok"] and r["name"] == "stinkbid" and r["kind"] == "book" and r["runs"] == 16
    real = s1.hours

    def peek(m):                                     # the bid from the hour's own last close: a look ahead
        h = real(m)
        h["ref"] = m["c"][np.r_[h["first"][1:], len(m["t"])] - 1]
        return h
    monkeypatch.setattr(s1, "hours", peek)
    assert not checks.stinkbid(raw)["ok"]


def test_the_weekly_leak_check_and_the_audit_name_it():
    import inspect
    from lab.leak import __main__ as lk
    from lab.ops import trial_audit as T
    assert "checks.SB_NAME, checks.stinkbid" in inspect.getsource(lk.other_books)
    row = next(x for x in T.DECLARED if x[0] == "stinkbid_step2")
    assert row[1:3] == ("hand", 5) and T.quote_ok(row[3], row[4])
    assert math.isclose(sb.DAY_US, 86_400e6)
