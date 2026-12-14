"""The per-fill stink bid rows of T8 (results/stinkbid_power_prereg.md) on simulated fills: the test on the day's sum
of fills holds its 5 % over 3 years on a skewed, clustered fill pattern, a true edge shows by about the predicted
days, the records are read from fixture books. No lab data (the band check reads the committed results files).

Run from research/lab:  python -m pytest tests/test_stinkbid_power.py
"""

from __future__ import annotations

import csv
import json
import math

import numpy as np
import pytest

from lab import metrics, report
from lab.paper import forward_report as fr
from lab.paper import power as pw

DAYS = 1308
US = pw.DAY_US


def fill_days(rng, days: int, edge: float = 0.0, p: float = 0.12) -> tuple[np.ndarray, np.ndarray]:
    """Stink bid like days: few days with fills, fills in cascades of one outcome (all win +291 bps or all lose a heavy
    tail), each fill's net less its mean plus the edge."""
    n = (rng.geometric(0.45, days) * (rng.random(days) < p)).astype(float)
    win = rng.random(days) < 0.5
    per = np.where(win, 0.0291, -np.abs(rng.standard_t(2.5, days)) * 0.02)
    per = per - (0.5 * 0.0291 - 0.5 * np.mean(np.abs(rng.standard_t(2.5, 200_000)) * 0.02)) + edge
    return n * per, n


@pytest.mark.parametrize("edge", [0.006, 0.01, 0.02, 0.04])
def test_false_alarm_at_most_5_percent_over_3_years_on_clustered_skewed_fills(edge):
    x, n = fill_days(np.random.default_rng(1), DAYS)
    val = pw.fills_val(x, n, "synthetic")
    val["mean"] = edge * val["fills_a_day"]            # rho tuned to a validated edge of 60 to 400 bps a fill
    nf, rho_e, rho_b = pw.fill_rhos(val)
    fa = pw.false_alarm(val, rho_e, rho_b)
    assert fa["edge"] <= pw.FA_BOUND and fa["below"] <= pw.FA_BOUND, fa
    assert pw.FA_BOUND == pytest.approx(0.0646, abs=1e-4)


def test_true_edge_found_in_about_the_predicted_days():
    x, n = fill_days(np.random.default_rng(2), 20 * DAYS, edge=0.012)    # long enough to stand for the pattern
    val = pw.fills_val(x, n, "synthetic")
    nf, rho_e, _ = pw.fill_rhos(val)
    net = val["net"]
    need = pw.sequential_days(lambda rng, s: net[pw.block_index(rng, len(net), s)], rho_e)
    assert nf < need < 3 * nf
    fx, _ = fill_days(np.random.default_rng(99), 2000 * int(need), edge=0.012)
    y = fx.reshape(2000, int(need))
    found = (pw.log_e(np.cumsum(y, 1), np.cumsum(y * y, 1), rho_e) >= math.log(pw.LEVEL)).any(1).mean()
    assert 0.70 <= found <= 0.90, (need, found)


def test_block_index_keeps_consecutive_days():
    idx = pw.block_index(np.random.default_rng(3), 100, (5, 23))
    assert idx.shape == (5, 23) and idx.max() < 100
    assert (np.diff(idx[:, :7], axis=1) == 1).all()


def test_days_without_fills_leave_the_e_values_unchanged():
    x, n = fill_days(np.random.default_rng(4), DAYS, edge=0.01)
    val = pw.fills_val(x, n, "synthetic")
    rx, rn = np.array([0.03, 0.0, 0.0, 0.05, 0.0]), np.array([1, 0, 0, 2, 0.0])
    r = pw.assess_fills("stinkbid", "2026-12-02", rx, rn, val, sim=False)
    r2 = pw.assess_fills("stinkbid", "2026-12-02", rx[[0, 3]], rn[[0, 3]], val, sim=False)
    assert r["e_edge"] == pytest.approx(r2["e_edge"]) and r["e_below"] == pytest.approx(r2["e_below"])
    assert r["fills"] == 3 and r["fill_days"] == 2 and r["net_bps"] == pytest.approx(800 / 3)
    assert r["days"] == 5 and r["last"] == "2026-12-06" and r["judge_day"] == "2027-12-01"


def test_verdicts_and_rate():
    x, n = fill_days(np.random.default_rng(5), DAYS, edge=0.01)
    val = pw.fills_val(x, n, "synthetic")
    rng = np.random.default_rng(6)
    good, gn = fill_days(rng, 400, edge=0.06)
    r = pw.assess_fills("stinkbid", "2026-12-02", good, gn, val, sim=False)
    assert r["verdict"] == "edge shown" and r["edge_day"] and r["e_edge_max"] >= pw.LEVEL
    bad, bn = fill_days(rng, 400, edge=-0.05)
    r = pw.assess_fills("stinkbid", "2026-12-02", bad, bn, val, sim=False)
    assert r["verdict"] == "below its band" and r["below_day"] and not r["ladder"]["paper_ok"]
    r = pw.assess_fills("stinkbid", "2026-12-02", bad[:30], bn[:30], {**val, "mean": -0.001}, sim=True)
    assert r["fixed_days"] == -math.inf and r["seq_days"] == -math.inf and r["edge_by"] is None
    r = pw.assess_fills("stinkbid", "2026-12-02", good[:60], gn[:60], val, sim=True)
    rate = gn[:60].sum() / 60
    assert r["seq_days_at_rate"] == pytest.approx(r["seq_days"] * val["fills_a_day"] / rate)
    assert r["false_alarm"]["edge"] <= pw.FA_BOUND and r["withheld"] == []


def test_withheld_verdict_when_the_check_fails(monkeypatch):
    x, n = fill_days(np.random.default_rng(7), DAYS, edge=0.01)
    val = pw.fills_val(x, n, "synthetic")
    good, gn = fill_days(np.random.default_rng(8), 400, edge=0.06)
    monkeypatch.setattr(pw, "false_alarm", lambda *a, **k: {"edge": 0.2, "below": 0.0})
    monkeypatch.setattr(pw, "sequential_days", lambda *a, **k: 100.0)
    r = pw.assess_fills("stinkbid", "2026-12-02", good, gn, val, sim=True)
    assert r["withheld"] == ["edge"] and r["e_edge"] >= pw.LEVEL and r["verdict"] == "consistent with validation"


def test_validated_f1_band_is_s1s_judged_fills_to_the_cut():
    val = pw.validated_fills("stinkbid")
    s1 = json.loads((fr.RESULTS / "stinkbid_s1.json").read_text())["fills"]
    lo, hi = 1_669_852_800_000_000, 1_782_864_000_000_000     # 2022-12-01, 2026-07-01
    judged = [f for f in s1 if lo <= f["fill_t"] < hi]
    assert val["days"] == DAYS and val["fills"].sum() == len(judged)
    assert val["net"].sum() == pytest.approx(sum(f["net"] for f in judged))
    assert pw.validated_fills("stinkbid_cb", "intro")["schedule"] == "intro"
    assert pw.validated_fills("stinkbid_f2")["days"] == DAYS


def _book(root, book, fills, cols, last_hour_us, start=None):
    d = root / "paper" / book
    d.mkdir(parents=True)
    with (d / "fills.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(fills)
    with (d / "journal.csv").open("w", newline="") as fh:
        fh.write(f"day,last_hour_us\n2026-12-14,{last_hour_us}\n")
    if start is not None:
        (d / "start.json").write_text(json.dumps({"start_us": start}))


def books(root):
    from lab.paper import stinkbid, stinkbid_cb, stinkbid_f2
    s1 = stinkbid.START_US
    hi = s1 + 12 * US + 3_600_000_000                         # 2026-12-14 01:00
    _book(root, "stinkbid", [
        {"venue": "hyperliquid", "fill_t": s1 + 3600_000_000, "net": 0.02, "open": False},
        {"venue": "hyperliquid", "fill_t": s1 + 3700_000_000, "net": -0.01, "open": False},
        {"venue": "binance_twin", "fill_t": s1 + 3600_000_000, "net": 0.5, "open": False},
        {"venue": "hyperliquid", "fill_t": s1 + 5 * US, "net": 0.03, "open": False}], stinkbid.FILL_COLS, hi)
    c = stinkbid_cb.START_US
    _book(root, "stinkbid_cb", [
        {"venue": "coinbase", "fill_t": c + 1000, "net_intro": -0.01, "net_mid": 0.0, "open": False},
        {"venue": "coinbase", "fill_t": c + 6 * US, "net_intro": 0.02, "net_mid": 0.03, "open": True},
        {"venue": "coinbase", "fill_t": c + 7 * US, "net_intro": 0.02, "net_mid": 0.03, "open": False}],
        stinkbid_cb.FILL_COLS, hi)
    f2 = s1 + 5 * US
    _book(root, "stinkbid_f2", [{"coin": "AAVE", "fill_t": f2 + 10, "net": 0.0291, "open": False}],
          stinkbid_f2.FILL_COLS, hi, start=f2)


def test_fill_record_reads_venue_schedule_start_and_open_fills(tmp_path):
    books(tmp_path)
    start, x, n = pw.fill_record("stinkbid", tmp_path)
    assert start == "2026-12-02" and len(x) == 12           # 12-02 to 12-13, the 14th has not ended
    assert n.tolist()[:6] == [2, 0, 0, 0, 0, 1] and x[0] == pytest.approx(0.01) and n.sum() == 3
    start, x, n = pw.fill_record("stinkbid_cb", tmp_path, "intro")
    assert start == "2026-12-03" and len(x) == 6 and n.sum() == 1 and x[0] == pytest.approx(-0.01)
    start, x, n = pw.fill_record("stinkbid_f2", tmp_path)
    assert start == "2026-12-07" and len(x) == 7 and n.sum() == 1
    assert pw.judge_day("stinkbid_f2", start) == "2027-12-07"
    (tmp_path / "paper" / "stinkbid_f2" / "start.json").unlink()
    assert pw.fill_record("stinkbid_f2", tmp_path)[0] is None


def test_build_adds_three_rows_without_a_trial_and_the_report_names_the_e_values(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "REPORTS", tmp_path / "reports")
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "registry.jsonl"))
    monkeypatch.setenv("PYTHIA_FACTORY_DIR", str(tmp_path / "factory"))
    books(tmp_path)
    data = pw.build(tmp_path, sim=False)
    rows = {r["name"]: r for r in data["rows"] if r["kind"] == "fills"}
    assert set(rows) == {"stinkbid", "stinkbid_f2", "stinkbid_cb"}
    assert rows["stinkbid_cb"]["validated"]["schedule"] == "intro" and rows["stinkbid_cb"]["seq_days"] == "never"
    assert not any("stinkbid" in r["id"] for r in metrics.read_registry())
    assert not any("stink" in f for f in data["families"])
    md = pw.markdown(data)
    part = md.split("## Per-fill books")[1].split("## Pooled")[0]
    assert all(f"`{b}`" in part for b in rows) and "stinkbid" not in md.split("## Per-fill books")[0]
    sec = "\n".join(pw.section(pw.summary(data)))
    for b in rows:
        line = next(x for x in sec.splitlines() if x.startswith(f"- `{b}`"))
        assert "for an edge" in line and "against validation" in line and "judged" in line
    json.loads(json.dumps(data, default=str))
