"""light_shorts (results/light_shorts_prereg.md) on made files and a fake panel: both file layouts, old tickers, the
volume check, splits put back, nothing read after the decision, the judging. Nothing downloaded.

Run from research/lab:  python -m pytest tests/test_light_shorts.py
"""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pytest

from lab.experiments import light_shorts as s
from lab.experiments.equities_ranking import Panel

D = np.datetime64


def panel(start="2009-08-03", end="2026-12-09", N=60, seed=0):
    dates = np.arange(D(start), D(end))
    dates = dates[np.is_busday(dates)]
    T = len(dates)
    rng = np.random.default_rng(seed)
    close = 100 * np.cumprod(1 + rng.normal(0.0003, 0.01, (T, N)), axis=0)
    return Panel(dates=dates, names=[f"N{i}" for i in range(N)], close=close, dv=np.ones((T, N)),
                 member=np.ones((T, N), bool), alive=np.ones((T, N), bool), spy=close.mean(axis=1))


def test_both_layouts_and_a_missing_file(monkeypatch):
    col = {"A": 0, "BRK-B": 1}
    old = "Date|Symbol|ShortVolume|TotalVolume|Market\r\n20090803|A|10|40|Q\r\n20090803|BRK.B|1|2|Q\r\n20090803|ZZ|9|9|Q\r\n"
    new = "Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market\r\n20261201|A|5.5|99|20|N\r\n20261201|BRK/B|1|0|3|N\r\n2\r\n"
    assert s.parse(old, col).tolist() == [[10, 40], [1, 2]] and s.parse(new, col).tolist() == [[5.5, 20], [1, 3]]
    assert s.parse(old[old.index("2009"):], col).tolist() == [[10, 40], [1, 2]]       # one file has no header
    get = lambda u: None if "FNYXshvol20200103" in u else old if "FNSQ" in u else new
    days = np.array(["2020-01-02", "2020-01-03"], "datetime64[D]")
    with pytest.raises(RuntimeError):                                         # half the days refused is a fault
        s.fetch(days, ["A", "BRK-B"], get)
    monkeypatch.setattr(s, "MAX_GONE", 0.5)
    v = s.fetch(days, ["A", "BRK-B"], get)
    assert v[0].tolist() == [[15.5, 60], [2, 5]] and np.isnan(v[1]).all()


def test_tickers_of_the_day():
    assert s.tickers("META", D("2015-01-05")) == ["FB", "META"] and s.tickers("META", D("2023-01-05")) == ["META"]
    assert s.tickers("HWM", D("2018-01-05")) == ["ARNC", "HWM"] and s.tickers("AAPL") == ["AAPL"]
    assert s.tickers("WFM-201708", D("2010-01-05")) == ["WFMI", "WFM"] and s.base("BRK-B") == "BRK-B"
    assert all(a[1] < b[1] for v in s.OLD.values() for a, b in zip(v, v[1:]))


def test_signal_takes_the_match_that_fits_the_volume():
    col = {k: i for i, k in enumerate(("FB", "META", "X", "Y"))}
    sv = np.zeros((5, 4, 2))
    sv[:, 0], sv[:, 1], sv[:, 2], sv[:, 3] = (30, 100), (9, 10), (1, 2), (4, 8)
    sv[4] = np.nan                                                            # a day without files is left out of both
    vol = np.tile([400.0, 400.0, np.nan], (5, 1))
    vol[4] = 1e9
    got = s.signal(["META", "X", "Y"], D("2015-01-05"), sv, vol, col)
    assert got[0] == pytest.approx(0.3) and np.isnan(got[1]) and got[2] == pytest.approx(0.5)
    sv[:4, 0] = 0, 0                                                          # FB is gone: META itself is too small
    assert np.isnan(s.signal(["META", "X", "Y"], D("2015-01-05"), sv, vol, col)[0])


def test_shares_put_yahoos_splits_back():
    import polars as pl
    days = np.array(["2020-01-02", "2020-01-06"], "datetime64[D]")
    f = pl.DataFrame({"date": [datetime(2020, 1, 2), datetime(2020, 1, 3), datetime(2020, 1, 6), datetime(2020, 1, 2)],
                      "ticker": ["A", "A", "A", "B"], "volume": [400.0, 1.0, 100.0, 50.0],
                      "stock_splits": [0.0, 4.0, 0.0, 0.0], "source": ["yahoo", "yahoo", "yahoo", "tiingo"]})
    v = s.shares(f, days, ["A", "B"])
    assert v[:, 0].tolist() == [100.0, 100.0] and v[0, 1] == 50 and np.isnan(v[1, 1])


def test_groups_and_what_a_decision_reads():
    P = panel(end="2010-06-10", N=40)
    ends, win = s.decisions(P.dates)
    assert (win[:, -1] == ends[:-1] - 1).all() and win.shape[1] == 5 and len(win) == len(ends) - 1
    t = ends[3]
    sig = np.random.default_rng(1).random(40)
    sig[0] = np.nan
    P.member[t - 1, 1] = P.alive[t - 4, 2] = False
    lo, al, hi, m = s.groups(P, sig, t)
    want = [j for j in np.argsort(sig) if j not in (0, 1, 2)]
    assert lo.tolist() == want[:3] and hi.tolist() == want[-3:] and len(al) == 37 and m == 38
    P.close[t:], P.member[t:], P.alive[t:] = 1.0, False, False
    assert (s.groups(P, sig, t)[0] == lo).all()


def planted(pull, seed=2):
    """The share sold short is drawn anew each month; after the fill the heavily shorted names fall behind."""
    P = panel(seed=seed)
    rng = np.random.default_rng(seed)
    ends, _ = s.decisions(P.dates)
    sig = rng.uniform(0.2, 0.7, (len(ends) - 1, P.N))
    for i, t in enumerate(ends[:-1]):
        z = (sig[i] - 0.45) / 0.15
        n = ends[i + 1] - t
        P.close[t + 1:] *= np.cumprod(np.r_[np.tile(1 - pull * z, (n, 1)), np.ones((P.T - t - 1 - n, P.N))], axis=0)
    return P, np.full(P.N, 50.0), sig


def test_study_finds_a_planted_premium_and_not_a_missing_one():
    j = s.study(*planted(0.0004))
    assert j["rules"][0]["pass"] and j["rules"][1]["pass"] and j["judged"]["low_high"]["t"] > 2 > -2 > j["judged"]["high"]["t"]
    assert j["judged"]["from"] == "2010-01" and j["judged"]["to"] == "2026-11" and j["halves"][1]["from"] == "2018-01"
    assert j["judged"]["names"] == 6 and j["judged"]["short_low"] < j["judged"]["short_all"] < j["judged"]["short_high"]
    assert j["judged"]["gross"]["mean"] > j["judged"]["net"]["mean"] > j["judged"]["stress"]["mean"]
    assert "Verdict" in s.markdown(j)
    assert not s.study(*planted(0.0))["pass"]
    assert [t["id"] for t in s.TRIALS] == ["hand:light_shorts:D"]
