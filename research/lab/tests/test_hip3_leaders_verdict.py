"""C3 and C4's verdict (results/hip3_leaders_prereg.md, results/hip3_leaders_verdict_prereg.md) on made-up recordings:
a pass, a fail on each rule, a day with missing hours, the early close and Christmas, delisted and thin markets, "not
yet" before the date without a read, trials before the numbers, one verdict that no later run overwrites.

Run from research/lab:  python -m pytest tests/test_hip3_leaders_verdict.py
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from lab import metrics
from lab.experiments import hip3_leaders_verdict as V

H, D = V.HOUR_US, V.DAY_US
JOBS = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
SES = V.sessions()


@pytest.fixture()
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "trials" / "registry.jsonl"))
    return tmp_path


def close(i: int) -> float:
    return 100.0 * (1 + 0.01 * np.sin(i))


def mark_at(h: int, off: float) -> float:
    """The ETF's last close at hour h; `off` moves every second session by that share."""
    i = max([k for k, (_, t) in enumerate(SES) if t <= h], default=0)
    return close(i) * (1 + off * (i % 2))


def ctx(coin="xyz:XYZ100", funding=1e-6, half=1e-4, off=0.0, skip=(), delisted=False, growth="enabled", scale=1.0):
    """Every hour from a day before the window to a day after; the hours outside would fail every rule."""
    out = []
    for k in range(-24, V.DAYS * 24 + 24):
        h = V.START_US + k * H
        if k in skip:
            continue
        inside = 0 <= k < V.DAYS * 24
        m = mark_at(h, off)
        x = half if inside else 0.1
        out.append({"ts_us": h, "dex": coin.split(":")[0], "coin": coin, "funding": funding if inside else 1.0,
                    "mark": m, "mid": m, "impact_bid": m * (1 - x), "impact_ask": m * (1 + x), "growth_mode": growth,
                    "fee_scale": scale, "delisted": delisted})
    return out


def leaders(good=True, skip=(), flat=False):
    rng, out = np.random.default_rng(1), []
    for c in V.COINS:
        mid = 100.0
        for i in range(V.DAYS + 3):
            s = float(rng.normal())
            if i not in skip:
                out.append({"ts_us": V.START_US + i * D, "coin": c, "signal": 0.5 if flat else s, "mid": mid,
                            "accounts": 50})
            mid *= 1 + 0.01 * (s if good else -s)
    return out


def lay(root: Path, rows, sig=None, etf_until=date(2027, 1, 5)):
    for p in ("free/hip3", "free/hl_leaders", "etf/daily"):
        (root / p).mkdir(parents=True, exist_ok=True)
    pl.DataFrame(rows, infer_schema_length=None).write_parquet(root / "free/hip3/ctx.parquet")
    pl.DataFrame(sig or leaders()).write_parquet(root / "free/hl_leaders/signal.parquet")
    lines = ["Date,Close", "2026-12-01,50"] + [f"{d},{close(i)}" for i, (d, _) in enumerate(SES) if d <= etf_until]
    for s in ("SPY", "QQQ", "GLD"):
        (root / f"etf/daily/{s}.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def go(root, now=V.JUDGE_US):
    return V.run(root, now=now, results=root / "results")


def one(root, **kw):
    lay(root, ctx(**kw))
    return go(root)["c3"][0]


def test_the_days_and_the_bars_are_the_registered_ones():
    assert V._hm(V.START_US) == "2026-12-02 00:00 UTC" and V._hm(V.END_US) == "2027-01-01 00:00 UTC"
    assert V._hm(V.JUDGE_US) == "2027-01-02 00:00 UTC" and V._hm(V.WAIT_US) == "2027-01-09 00:00 UTC"
    assert (V.MAX_COST, V.MAX_TRACK, V.MAX_SPREAD_BPS, V.MIN_IC, V.MIN_T, V.ROUND_TRIPS) == (.04, .005, 5, .1, 2, 12)
    s = dict(SES)
    assert len(s) == 21 and date(2026, 12, 25) not in s and SES[-1][0] == date(2026, 12, 31)
    assert V._hm(s[date(2026, 12, 24)]) == "2026-12-24 18:00 UTC" and V._hm(s[date(2026, 12, 23)])[11:13] == "21"


def test_a_pass_names_the_venue_and_registers_the_trials(root):
    lay(root, ctx() + ctx("para:SPX", growth=None))
    doc = go(root)
    by = {m["market"]: m for m in doc["c3"]}
    m = by["xyz:XYZ100"]
    assert m["verdict"] == "pass" and m["etf"] == "QQQ" and by["para:SPX"]["etf"] == "SPY"
    assert m["hours_funding"] == 720 and m["returns"] == 20 and m["missing_per_day"] == {}
    assert m["fee_bps"] == pytest.approx(0.9) and by["para:SPX"]["fee_bps"] == pytest.approx(9.0)
    assert m["cost_year"] == pytest.approx(1e-6 * 8760 + 24 * 0.9e-4)
    assert m["track_p95"] == pytest.approx(0, abs=1e-12) and m["spread_bps"] == pytest.approx(2.0)
    assert doc["c4"]["verdict"] == "pass" and doc["c4"]["coin_days"] == 90 and doc["c4"]["ic"] > 0.9
    ids = ["hand:hip3_c3:para:SPX", "hand:hip3_c3:xyz:XYZ100", "hand:hl_leaders_c4:ic"]
    assert doc["trials"] == ids
    reg = [r for r in metrics.read_registry() if r["id"] in ids]
    assert len(reg) == 3 and all(r["family"] == "hand" and r["n"] == 1 and r["sharpe"] is None for r in reg)
    md = (root / "results" / V.RESULT).read_text(encoding="utf-8")
    assert "need their own pre-registration" in md and "more recording, never trading" in md
    assert "free-hl-leaders" not in md and "\u2014" not in md


@pytest.mark.parametrize("kw, rule", [({"funding": 5e-6}, "cost"), ({"off": 0.01}, "tracking"),
                                      ({"half": 3e-4}, "spread")])
def test_each_rule_fails_alone(root, kw, rule):
    m = one(root, **kw)
    assert m["verdict"] == "fail" and [k for k, v in m["ok"].items() if not v] == [rule]


def test_the_fee_counts_in_the_holding_cost(root):
    # 2.6 % funding passes in growth mode (0.2 % fees) and fails at the full fee (2.2 %)
    assert one(root, funding=3e-6)["ok"]["cost"]
    rows = V.markets(pl.DataFrame(ctx(funding=3e-6, growth=None), infer_schema_length=None))["xyz:XYZ100"]
    closes = V.read_closes(root)
    full = V.judge_market(V.screen("xyz:XYZ100", rows, closes), rows, closes["QQQ"])
    assert full["cost_year"] == pytest.approx(3e-6 * 8760 + 24 * 9e-4) and not full["ok"]["cost"]


def test_a_bar_met_exactly_fails(monkeypatch, root):
    m = one(root)
    monkeypatch.setattr(V, "MAX_COST", m["cost_year"])
    rows = V.markets(pl.DataFrame(ctx(), infer_schema_length=None))["xyz:XYZ100"]
    assert V.judge_market(m, rows, V.read_closes(root)["QQQ"])["ok"]["cost"] is False


def test_a_day_with_missing_hours(root):
    # 2026-12-03 from 18:00 to midnight gone: 6 hours left out, its close drops the two returns that touch it
    m = one(root, skip=set(range(42, 48)))
    assert m["missing_per_day"] == {"2026-12-03": 6} and m["hours_funding"] == 714 and m["returns"] == 18
    assert "2026-12-03" not in [c[0] for c in m["closes"]] and m["verdict"] == "pass"
    assert "12-03 6" in (root / "results" / V.RESULT).read_text(encoding="utf-8")


def test_christmas_eve_reads_the_early_close(root):
    # a mark that only holds at 21:00 of the 24th would track badly there; the 18:00 mark is read
    rows = ctx()
    for r in rows:
        if r["ts_us"] == V.START_US + 22 * D + 21 * H:
            r["mark"] *= 1.5
    lay(root, rows)
    m = go(root)["c3"][0]
    assert m["track_max"] < 1e-9 and "2026-12-25" not in [c[0] for c in m["closes"]]


def test_delisted_and_thin_markets_are_named_not_judged_and_no_trial(root):
    lay(root, ctx() + ctx("flx:GOLD", delisted=True) + ctx("io:XAU", skip=set(range(0, 73)))
        + ctx("xyz:GOLDX") + ctx("xyz:TSLA"))
    doc = go(root)
    by = {m["market"]: m for m in doc["c3"]}
    assert set(by) == {"xyz:XYZ100", "flx:GOLD", "io:XAU"}
    assert by["flx:GOLD"]["why"] == "delisted" and by["io:XAU"]["why"] == V.THIN and "cost_year" not in by["io:XAU"]
    assert doc["trials"] == ["hand:hip3_c3:xyz:XYZ100", "hand:hl_leaders_c4:ic"]
    assert "flx:GOLD (delisted), io:XAU (record too thin)" in V.markdown(doc)


def test_c4_fails_on_a_wrong_or_constant_signal_and_proposes_the_stop(root):
    lay(root, ctx(), leaders(good=False))
    doc = go(root)
    assert doc["c4"]["verdict"] == "fail" and doc["c4"]["ic"] < 0
    assert "stop the job `free-hl-leaders`; nothing was stopped here" in V.markdown(doc)
    flat = V.judge_ic(V.coin_days(pl.DataFrame(leaders(flat=True))))
    assert flat["ic"] == 0 and flat["verdict"] == "fail"


def test_c4_needs_both_the_correlation_and_t():
    rng = np.random.default_rng(3)
    x = rng.normal(size=90)
    weak = [("d", "BTC", float(a), float(0.17 * a + b), 50) for a, b in zip(x, rng.normal(size=90))]
    r = V.judge_ic(weak)
    assert r["t"] == pytest.approx(r["ic"] * 88 ** 0.5 / (1 - r["ic"] ** 2) ** 0.5)
    for ic, want in ((0.15, "fail"), (0.25, "pass")):               # 0.15 over 90 has t 1.42: above 0.10, not enough
        class S:
            statistic = ic
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(V.stats, "spearmanr", lambda *_: S)
            got = V.judge_ic(weak)
        assert got["ok"]["ic"] and got["verdict"] == want


def test_c4_missing_days_drop_their_returns_and_a_thin_record_is_not_judged(root):
    assert len(V.coin_days(pl.DataFrame(leaders(skip={5})))) == 84     # the day and the one before it
    assert len(V.coin_days(pl.DataFrame(leaders(skip={30})))) == 87    # the mid of 2027-01-01
    lay(root, ctx(), leaders(skip={3, 6, 9, 12}))
    doc = go(root)
    assert doc["c4"] == {"coin_days": 66, "verdict": "not judged", "why": V.THIN}
    assert doc["trials"] == ["hand:hip3_c3:xyz:XYZ100"]


def test_before_the_date_nothing_is_read_or_written(root, monkeypatch, capsys):
    monkeypatch.setattr(V.pl, "read_parquet", lambda *a, **k: pytest.fail("read before the due time"))
    monkeypatch.setattr(V, "read_closes", lambda *a: pytest.fail("read before the due time"))
    assert go(root, V.JUDGE_US - 1) == {"verdict": "not yet", "text": "not yet, judged on 2027-01-02"}
    assert list(root.iterdir()) == []
    from lab.ops import notify
    monkeypatch.setattr(notify, "data_root", lambda: root)
    monkeypatch.setattr(notify, "clock_ms", lambda: V.JUDGE_US // 1000 - 1)
    assert V.main([]) == 0 and capsys.readouterr().out == "not yet, judged on 2027-01-02\n"
    assert V.main(["--md"]) == 0 and "not yet, judged on 2027-01-02" in capsys.readouterr().out


def test_it_waits_for_the_last_etf_close_then_judges_without(root):
    lay(root, ctx(), etf_until=date(2026, 12, 30))
    w = go(root)
    assert w["verdict"] == "waiting" and "GLD, QQQ, SPY" in w["text"] and "c3" not in w
    assert not (root / V.OUT).exists() and not (root / "trials").exists() and not (root / "results").exists()
    assert go(root, V.WAIT_US)["c3"][0]["returns"] == 19


def test_a_second_run_never_overwrites(root):
    lay(root, ctx())
    first = go(root)
    f, md = root / V.OUT, root / "results" / V.RESULT
    a, b, reg = f.read_bytes(), md.read_bytes(), metrics.registry_path().read_bytes()
    lay(root, ctx(funding=1e-3), leaders(good=False))                 # other data: a new look would fail
    assert go(root, V.JUDGE_US + 3 * D) == first
    assert f.read_bytes() == a and md.read_bytes() == b and metrics.registry_path().read_bytes() == reg
    md.unlink()                                                       # the text comes back from the frozen file
    go(root, V.JUDGE_US + 4 * D)
    assert md.read_bytes() == b
    with pytest.raises(FileExistsError):
        V._freeze(f, {"x": 1})
    assert f.read_bytes() == a and [p.name for p in f.parent.iterdir()] == ["verdict.json"]
    f.write_text("{", encoding="utf-8")                               # broken: an error, not a second verdict
    with pytest.raises(json.JSONDecodeError):
        go(root, V.JUDGE_US + 5 * D)


def test_a_missing_recording_is_an_error_not_a_verdict(root):
    lay(root, ctx())
    (root / "free/hl_leaders/signal.parquet").unlink()
    with pytest.raises(FileNotFoundError):
        go(root)
    assert not (root / V.OUT).exists() and not (root / "trials").exists()


def test_the_trials_are_registered_before_the_first_number(root, monkeypatch):
    lay(root, ctx())
    seen = []
    monkeypatch.setattr(V.metrics, "register", lambda rows: seen.append(len(rows)))
    monkeypatch.setattr(V, "judge_market", lambda *a: seen.append("number") or {"market": "x", "verdict": "fail"})
    V.judge(root, V.JUDGE_US, V.read_closes(root))
    assert seen == [2, "number"]


def test_the_job_runs_daily_after_the_recordings():
    from lab.ops import jobs
    j = jobs.load_table(JOBS).jobs["hip3-leaders-verdict"]
    assert j["enabled"] and j["kind"] == "lab" and j["image"] == "pythia-lab" and j["schedule"] == "35 1 * * *"
    assert j["command"] == "python -m lab.experiments.hip3_leaders_verdict" and not j["env_files"]
