"""cb_eurc_t2 on synthetic minutes, no network."""

import numpy as np
import pytest

from lab.experiments import cb_eurc_t2 as t2

DASHES = (chr(8212), chr(8211))
T0 = t2._us("2026-01-05")


def pairs(dev: np.ndarray, b: float = 0.9) -> dict:
    t = T0 + np.arange(len(dev), dtype=np.int64) * t2.MIN_US
    return {"EURC-USDC": (t, (1 + dev) / b), "USDC-EUR": (t.copy(), np.full(len(dev), b))}


def test_desired():
    dev = np.array([0, -0.0012, -0.0005, 0.0001, 0.0011, 0.0003, -0.0001, 0])
    assert list(t2.desired(dev)) == [0, 1, 1, 0, -1, -1, 0, 0]


def test_one_round_trip():
    dev = np.zeros(10)
    dev[3:5] = -0.0015                                # signal at 3, bought at 4's close, dev back to 0 at 5
    m = t2.common(*pairs(dev).values())
    tr = t2.simulate(m, 0.0)["trips"]
    assert len(tr) == 1 and tr[0]["side"] == "eurc"
    gain = 0.5 * (1 / (1 - 0.0015) - 1)               # 4 -> 5 at weight 1
    assert tr[0]["net"] == pytest.approx(gain - 2 * 0.5 * t2.HALF_TICK)
    assert tr[0]["dev_part"] == pytest.approx(0.5 * -np.log1p(-0.0015))
    assert tr[0]["eur_part"] == pytest.approx(0.0)
    late = t2.simulate(m, 0.0, lag=2)["trips"]        # bought at 5's close: dev already back, nothing to gain
    assert late[0]["net"] == pytest.approx(-2 * 0.5 * t2.HALF_TICK)


def test_fetch_pages_and_sorts():
    calls = []

    def fetch(url):
        calls.append(url)
        if len(calls) == 1:
            return [[(T0 + 2 * t2.MIN_US) // 1_000_000, 0, 0, 0, 1.2, 1], [T0 // 1_000_000, 0, 0, 0, 1.0, 1]]
        return []
    t, c = t2.fetch_pair("EURC-USDC", fetch, T0, T0 + 400 * t2.MIN_US)
    assert len(calls) == 2 and list(c) == [1.0, 1.2] and t[0] == T0
    assert "granularity=60" in calls[0] and "EURC-USDC" in calls[0]


def test_study_and_markdown():
    rng = np.random.default_rng(3)
    dev = np.zeros(4000)
    for k in range(50, 4000, 80):                     # 50 cheap or dear spells that close
        dev[k:k + 3] = rng.choice([-0.0014, 0.0014])
    seen = []
    o = t2.study(register=seen.extend, pairs=pairs(dev))
    assert seen == [t2.TRIAL] and o["common"] == 4000
    j = o["result"]
    assert j["fees"]["zero"]["all"]["trips"] == 50 and j["fees"]["zero"]["all"]["mean_bps"] > 2
    assert j["fees"]["maker"]["all"]["mean_bps"] < 0
    md = t2.markdown(o)
    assert "**Verdict:" in md and not any(c in md for c in DASHES)
