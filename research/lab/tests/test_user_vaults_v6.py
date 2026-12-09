"""V6 (results/user_vaults_v6_prereg.md) on fake vaults: flows do not count, the rule's eligibility (age, 100k at t,
HLP and its children out), the top 5 by Sharpe, the profit share, an emptied pick, the unreadable count and the fetch
cache. Nothing fetched.

Run from research/lab:  python -m pytest tests/test_user_vaults_v6.py
"""

from __future__ import annotations

import json

import numpy as np
import pytest

from lab.experiments import user_vaults_v6 as v6

D = v6.DAY_MS
T0 = v6.GRID_START_MS - 400 * D


def vault(addr, daily, value=200_000.0, created=T0, every=7, n_days=1700, empty_from=None, **kw):
    """History every `every` days with a steady daily return; value constant (or 0 from empty_from)."""
    ts = list(range(T0, T0 + n_days * D, every * D))
    pnl, p, val = [], 0.0, []
    for i, t in enumerate(ts):
        v = 0.0 if empty_from is not None and t >= empty_from else value
        if i:
            p += val[-1] * ((1 + daily) ** every - 1) if val[-1] > 0 else 0.0
        pnl.append([t, p])
        val.append(v)
    return {"addr": addr, "ok": True, "value": [[t, v] for t, v in zip(ts, val)], "pnl": pnl, "created": created,
            "closed": empty_from is not None, "children": kw.get("children", [])}


def noisy(addr, daily, seed, **kw):
    v = vault(addr, daily, **kw)
    rng = np.random.default_rng(seed)
    for row in v["pnl"][1:]:
        row[1] += float(rng.normal(0, 200))
    return v


def test_flows_do_not_count():
    v = {"value": [[0, 1000.0], [1, 5000.0], [2, 5010.0]], "pnl": [[0, 0.0], [1, 10.0], [2, 30.0]]}
    _, idx, _ = v6.index(v)
    assert idx == pytest.approx([1.0, 1.01, 1.01 * (1 + 20 / 5000)])


def raw_of(vs, unread=0):
    return {"listed": len(vs) + unread, "fetched_ms": v6.END_MS,
            "vaults": vs + [{"addr": f"0xu{i}", "ok": False} for i in range(unread)]}


def test_rule_picks_top5_and_beats_a_flat_hlp():
    hlp = vault(v6.HLP, 0.0, children=["0xchild"])
    good = [noisy(f"0xg{i}", 0.002, i) for i in range(6)]          # about 0.2 % a day each
    small = noisy("0xsmall", 0.01, 50, value=50_000.0)                 # best, but under 100k
    young = noisy("0xyoung", 0.01, 51, created=v6.END_MS - 100 * D)    # best, but too young until the end
    child = noisy("0xchild", 0.01, 52)                                  # HLP's child: never a pick
    bad = [noisy(f"0xb{i}", -0.001, 60 + i) for i in range(5)]
    j = v6.judge(raw_of([hlp, small, young, child] + good + bad))
    picks = {a for s in j["steps"] for a in s["picks"]}
    assert not picks & {"0xsmall", "0xchild", v6.HLP} and picks <= {f"0xg{i}" for i in range(6)}
    assert j["validation"]["hlp_ann"] == pytest.approx(0.0, abs=1e-9)
    r = (1.002 ** 28 - 1) * (1 - v6.PROFIT_SHARE)
    assert j["validation"]["picks_ann"] == pytest.approx((1 + r) ** 13 - 1, rel=0.05)
    assert j["pass"] and j["rules"][2]["value"] == 0


def test_emptied_pick_and_unreadable_share():
    hlp = vault(v6.HLP, 0.0001)
    good = [noisy(f"0xg{i}", 0.002, i) for i in range(10)]
    gone = noisy("0xgone", 0.003, 99, empty_from=v6.END_MS - 200 * D)
    j = v6.judge(raw_of([hlp, gone] + good, unread=3))
    assert j["validation"]["closed_picks"] >= 1
    assert j["rules"][2]["value"] == pytest.approx(3 / (j["ever_eligible"] + 3))


def test_fetch_resumes_from_the_cache(tmp_path):
    lst = [{"summary": {"vaultAddress": a, "createTimeMillis": T0}} for a in ("0xA", "0xB")]
    cache = tmp_path / "c.jsonl"
    cache.write_text(json.dumps({"addr": "0xa", "ok": False, "error": "x"}) + "\n")
    asked = []

    def poster(body):
        asked.append(body["vaultAddress"])
        v = vault(body["vaultAddress"], 0.001)
        return {"portfolio": [["allTime", {"accountValueHistory": v["value"], "pnlHistory": v["pnl"]}]],
                "isClosed": False, "leaderCommission": 0.1, "relationship": {"type": "normal"}}

    raw = v6.fetch(cache, poster=poster, lister=lambda url: lst, pause=0)
    assert sorted(asked) == sorted(["0xb", v6.HLP]) and raw["listed"] == 3
    assert {v["addr"]: v["ok"] for v in raw["vaults"]}["0xa"] is False
