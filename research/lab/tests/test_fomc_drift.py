"""fomc_drift (results/fomc_drift_prereg.md) on fake prices: the four windows, the other days leave every window that
touches an event, the statistics, the pick by in-sample Welch t, the sleeve; the FOMC page headings parse to the
announcement day. Nothing downloaded.

Run from research/lab:  python -m pytest tests/test_fomc_drift.py
"""

from __future__ import annotations

import numpy as np
import pytest

from lab.collect import fomc_history as fh
from lab.experiments import fomc_drift as f


def test_headings():
    assert fh.parse_heading("January 31-February 1 Meeting - 1995") == {"date": "1995-02-01", "kind": "scheduled"}
    assert fh.parse_heading("April/May 30-1 Meeting - 2013")["date"] == "2013-05-01"
    assert fh.parse_heading("July 31-August 1  Meeting - 2012")["date"] == "2012-08-01"
    assert fh.parse_heading("October 16 (unscheduled) - 2013")["kind"] == "unscheduled"
    assert fh.parse_heading("March 24 Conference Call - 1994")["kind"] == "conference_call"
    assert fh.parse_heading("September 15 Meeting - 2003")["kind"] == "unscheduled"
    assert fh.parse_heading("Minutes of the meeting") is None


def test_windows():
    o = np.array([10.0, 11.0, 12.0, 13.0])
    c = np.array([10.5, 11.5, 12.5, 13.5])
    r = f.window_returns(o, c)
    assert r["W1"][2] == pytest.approx(12.5 / 11.5 - 1) and r["W2"][2] == pytest.approx(12.5 / 10.5 - 1)
    assert r["W3"][2] == pytest.approx(12.0 / 11.5 - 1) and r["W4"][2] == pytest.approx(12.5 / 12.0 - 1)
    assert np.isnan(r["W2"][1]) and np.isnan(r["W1"][0])


def test_others_leave_touching_windows():
    ev = np.array([3])
    assert f.others_mask(6, ev, "W1").tolist() == [True, True, True, False, True, True]
    assert f.others_mask(6, ev, "W2").tolist() == [True, True, True, False, False, True]


def test_event_index_reports_non_sessions():
    dates = np.datetime64("2016-01-04") + np.arange(5)
    idx, missing = f.event_index(dates, [np.datetime64("2016-01-05"), np.datetime64("2016-01-10")])
    assert idx.tolist() == [1] and missing == ["2016-01-10"]


def fake(T=12000, bump=0.006, seed=0):          # calendar days to 2026-11, about 80 events from 2016
    rng = np.random.default_rng(seed)
    dates = np.datetime64("1994-01-03") + np.arange(T)
    r = rng.normal(0.0002, 0.01, T)
    ev = np.arange(300, T, 45)
    r[ev] += bump
    c = np.cumprod(1 + r) * 100
    o = np.r_[100.0, c[:-1]]                       # the open is the day before's close: W1 = W4 here
    fomc = [{"date": dates[i], "kind": "scheduled", "projections": None} for i in ev]
    return dates, o, c, fomc, ev


def test_study_finds_a_planted_drift_and_judges_it():
    dates, o, c, fomc, ev = fake()
    j = f.study(dates, o, c, fomc)
    assert j["pick"] in ("W1", "W2", "W4")
    assert j["windows"]["W1"]["oos"]["welch"] > 2 and j["windows"]["W3"]["select"]["mean"] == pytest.approx(0.0)
    assert j["pass"] and j["sleeve"]["oos"]["invested"] < 0.05


def test_no_drift_fails():
    dates, o, c, fomc, ev = fake(bump=0.0, seed=1)
    assert not f.study(dates, o, c, fomc)["pass"]


def test_trials():
    assert [t["id"] for t in f.TRIALS] == [f"hand:fomc_drift:W{i}" for i in range(1, 5)]
