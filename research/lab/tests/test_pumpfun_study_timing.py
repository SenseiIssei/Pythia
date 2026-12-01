"""pumpfun-rt-study ran into its 6 h timeout on 2026-11-30 (exit 124, first time): the run records gave only the
whole run (11,881 to 21,248 s a night from 11-12 while the record shrank), the job's log is not kept where the lab
reads. The study now writes its seconds by stage into latest.json and the report, so the next long night is
measured from the report."""

from __future__ import annotations

import json

from lab.pumpfun_rt import store
from test_pumpfun_rt import T0, synth_store


def test_timing_line_in_minutes_by_stage():
    from lab.pumpfun_rt import study
    t = {"parallel": False, "warm_up": 180, "pass1": 3600, "model_half": 7200, "pass2_rules": 9000, "total": 21600}
    line = study.timing_line(t)
    assert line == ("warm-up 3 min, pass 1 60 min, model half of pass 2 120 min, rules of pass 2 150 min, "
                    "in all 360 min (one after the other)")
    assert study.timing_line({"parallel": True, "total": 60}) == "in all 1 min (in parallel)"


def test_the_study_reports_its_run_time_by_stage(tmp_path, monkeypatch):
    from lab.pumpfun_rt import study
    synth_store(tmp_path, hours=10)
    monkeypatch.setattr(store, "base", lambda: tmp_path)
    monkeypatch.setattr("lab.pumpfun_rt.study.WARM_DAYS", 0)
    lines = []
    res = study.run(now_ms=T0 + 3 * 86_400_000, root=tmp_path, log=lines.append, shadow={}, parallel=False)
    t = res["timing"]
    assert t["parallel"] is False
    assert set(t) == {"parallel", "warm_up", "pass1", "model_half", "pass2_rules", "total"}
    assert all(isinstance(t[k], int) and t[k] >= 0 for k in t if k != "parallel")
    assert t["total"] >= t["pass1"] + t["model_half"] + t["pass2_rules"] - 3     # rounded to seconds
    assert any("run time" in x for x in lines)
    data, md = study.report(res)
    assert json.loads(json.dumps(data, default=str))["timing"] == t
    assert "Run time: " in md and "(one after the other)" in md
