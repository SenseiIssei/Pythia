"""The Coinbase round's backward run (lab.experiments.cb_round20): the past as a market shows nothing of the day it stands
on, the walk uses the paper engine, and the stored bands are in the forward report's shape.

Run from research/lab:  python -m pytest tests/test_cb_round20.py
"""

from __future__ import annotations

import json
from datetime import date

import pytest

from lab.experiments import cb_round20 as X
from lab.paper import cb_round as R
from lab.paper.cb_rules import ALL, CHAINS, HELD, Postpone

D0 = date(2019, 1, 1).toordinal()
N = date(2020, 4, 1).toordinal() - D0


@pytest.fixture()
def past(tmp_path, monkeypatch):
    """BTC and ETH rising by 1 a day from 1000, every series counting its days: a value names the day it comes from."""
    (tmp_path / "days").mkdir()

    def put(n, x):
        (tmp_path / f"{n}.json").write_text(json.dumps(x), encoding="utf-8")
    line = [[D0 + i, 1000.0 + i, 1000.0 + i, 1000.0 + i, 5.0] for i in range(N)]
    put("days/BTC", line)
    put("days/ETH", line)
    put("days/NEW", [[D0 + 380 + i, 10.0 + i, 10.0 + i, 10.0 + i, 1e6] for i in range(60)])
    hours = [[R.day_ms(D0 + i) + h * R.HOUR_MS, 999.0 + i, 1001.0 + i, 1000.0 + i, 1.0] for i in range(N) for h in range(24)]
    for s in ("BTC", "ETH", "PAXG"):
        put(f"hour_{s}", hours)
    count = [[D0 + i, float(i)] for i in range(N)]
    for n in ("fng", "macro_nasdaq", "macro_vix", "macro_dollar", "cm_CapMVRVCur_btc", "cm_HashRate_btc", "cm_AdrActCnt_btc",
              "cm_AdrActCnt_eth", *(f"fees_{c}" for c in CHAINS)):
        put(n, count)
    weeks = {str(date.fromordinal(D0 + i)): float(i) for i in range(1, N, 7)}
    every = {str(date.fromordinal(D0 + i)): 0.0 for i in range(N)}
    put("fed", {"soma": weeks, "cash": every, "repo": every})
    monkeypatch.setattr(X, "FIRST", date(2020, 1, 1))
    monkeypatch.setattr(X, "HI", date(2020, 3, 1))
    return tmp_path


def test_nothing_of_the_day_itself_is_seen(past):
    M, d = X.Past(past), date(2020, 2, 1).toordinal()
    M.move(R.day_ms(d))
    i = d - D0
    assert M.bars("BTC")[-1][0] == d - 1 and len(M.bars("BTC")) == 350 and M.price("BTC") == 1000.0 + i - 1
    assert M.macro("vix", 1) == [i - 1] and M.chain("HashRate", "btc", 60)[-1] == i - 2
    assert M.fees("SOL")[-1] == i - 2 and M.fear_greed() == i
    now, then = M.net_liquidity()
    assert now - then == 91 and now <= i - 2
    assert M.gone("NEW") is False and M.listings() == [("NEW", D0 + 380)]
    assert M.gone("XRP") and M.product("XRP") is None
    M.hour_px = True
    M.move(R.day_ms(d) + 5 * R.HOUR_MS)
    b = M.minutes("BTC", M.now - R.HOUR_MS - R.MIN_MS, M.now - R.MIN_MS)
    assert [x[0] for x in b] == [M.now - R.HOUR_MS], "only the hour that is over"
    with pytest.raises(Postpone):
        M.upto("fng", 0, 10_000, 3)


def test_the_walk_and_the_bands(past, monkeypatch):
    M = X.Past(past)
    eq, b = X.walk(M, "hold_btc")
    assert b["from"] == "2020-01-01" and len(eq) == 60 and len(b["trades"]) == 1
    up = (1000 + M.days["BTC"][-1][0] - D0)
    assert eq[-1] == pytest.approx(100 / 1.005 / 1.0005 * 1424 / 1364, rel=2e-3) and up > 1364
    eq, b = X.walk(M, "btc_grid")
    assert len(eq) == 60 and b["mem"]["grid"]
    res = X.run(past)
    assert set(res["bands"]) == {f"cbr_{n}" for n in ALL if n not in X.NO_PAST and n != "hold_usdc"}
    assert len(res["bands"]["cbr_mom12"]["returns"]) == 8 and R.STOP_AT == 70.0
    assert res["books"]["mom12"]["against"] == "hold_5050" and "base_cagr" in res["books"]["mom12"]
    text = X.markdown(res)
    assert text.count("\n| `") == 20 + 22 - len(X.NO_PAST) and "not calculated" in text
    assert all(n in HELD or ALL[n][2] for n in ALL)
