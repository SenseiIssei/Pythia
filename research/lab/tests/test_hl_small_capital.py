"""hl_small_capital (results/hl_small_capital_prereg.md) on a fixture: the listing by base, each book's weights from
its state, the holding on the paper share (C x L x |w|, under 10 USD dropped, nothing handed on), the need, the
record's costs, funding and return a year, the 20 trials registered by id once.

Run from research/lab:  python -m pytest tests/test_hl_small_capital.py
"""

from __future__ import annotations

import json

import pytest

from lab import metrics
from lab.experiments import hl_small_capital as H


def test_base_reads_every_spelling():
    assert [H.base(s) for s in ("BTCUSDT", "1000PEPEUSDT", "PEPE", "kPEPE", "kBONK", "ADA")] == \
        ["BTC", "PEPE", "PEPE", "PEPE", "BONK", "ADA"]


def test_twenty_trials_in_the_prereg_grid():
    ids = [t["id"] for t in H.TRIALS]
    assert len(ids) == len(set(ids)) == 20
    assert "hand:hl_small_capital:m4_hl_small:need" in ids and "hand:hl_small_capital:picks_ls_v2:50" in ids
    assert all(t["family"] == "hand" and t["source"] == H.PREREG for t in H.TRIALS)


def test_holding_keeps_the_paper_share_and_drops_small_and_unlisted():
    w = {"A": 0.10, "B": -0.05, "C": 0.02, "X": 0.03}            # X unlisted
    h = H.holding(w, {"A", "B", "C"}, 100.0, 2.0)                # 20, 10, 4 USD: C under 10
    assert (h["held"], h["too_small"]) == (2, 1)
    assert h["kept"] == pytest.approx(0.15 / 0.20)
    assert h["gross_usd"] == pytest.approx(30.0)                 # never scaled up to fill what is dropped
    assert H.need(w, {"A", "B", "C"}, 2.0) is None               # unlisted: never
    assert H.need({"A": 0.10, "C": -0.02}, {"A", "C"}, 2.0) == pytest.approx(250.0)
    assert H.need({"A": 0.10, "C": -0.02}, {"A", "C"}, 1.0) == pytest.approx(500.0)


def _book(root, name, st, rows):
    d = root / "paper" / name
    d.mkdir(parents=True)
    (d / "state.json").write_text(json.dumps(st), encoding="utf-8")
    cols = list(rows[0])
    (d / "journal.csv").write_text(",".join(cols) + "\n" + "".join(",".join(str(r[c]) for c in cols) + "\n"
                                                                    for r in rows), encoding="utf-8")


@pytest.fixture()
def lake(tmp_path):
    lst = {"BTC": {"first_day": "2023-01-01", "delisted": False}, "ETH": {"first_day": "2023-01-01", "delisted": False},
           "kPEPE": {"first_day": "2023-05-01", "delisted": False}, "OLD": {"first_day": "2023-01-01", "delisted": True}}
    p = tmp_path / "free" / "perps_all" / "hyperliquid"
    p.mkdir(parents=True)
    (p / "listings.json").write_text(json.dumps(lst), encoding="utf-8")
    ms = 1_796_600_000_000
    rows = [{"date": f"2026-11-{d:02d}", "equity": 10000 + 10 * d, "paper_cost_bps": 2.0, "funding_pct": -0.01,
             "long_exposure": 0.5, "short_exposure": 0.5, "held": 3} for d in range(1, 11)]
    _book(tmp_path, "m4_perps", {"weights": {"BTCUSDT": 0.25, "1000PEPEUSDT": 0.25, "ETHUSDT": -0.5},
                                 "last_run_ms": ms}, rows)
    _book(tmp_path, "funding_carry", {"weights": {"BTCUSDT": 0.5, "OLDUSDT": -0.5}, "last_run_ms": ms}, rows)
    _book(tmp_path, "m4_hl_small", {"units": {"BTC": 0.001, "kPEPE": -10.0}, "mid": {"BTC": 50000.0, "kPEPE": 2.0},
                                    "equity_usd": 200.0, "last_run_ms": ms}, rows)
    _book(tmp_path, "picks_ls_v2", {"positions": {"ETHUSDT": {"side": "short", "qty": 1.0, "price": 2000.0}},
                                    "equity": 10000.0, "last_run_ms": ms},
          [{"date": "2026-11-01", "equity": 10000.0, "turnover": 1.0, "funding_pnl": -1.0},
           {"date": "2026-11-02", "equity": 10100.0, "turnover": 0.0, "funding_pnl": 2.0}])
    return tmp_path


def test_study_on_the_fixture(lake, tmp_path, monkeypatch):
    reg = tmp_path / "trials" / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(reg))
    o = H.study(root=lake, register=metrics.register, pool_fn=None)
    o2 = H.study(root=lake, register=metrics.register, pool_fn=None)
    mine = [r for r in metrics.read_registry(reg) if r["id"].startswith("hand:hl_small_capital:")]
    assert len(mine) == 20 and o["trials"] == o2["trials"]                       # a second run adds nothing
    assert o["listed"] == 3                                                     # OLD is delisted
    b = o["books"]
    assert b["perps_neutral"]["missing"] and b["perps_neutral"]["verdict"] == "no state"

    m = b["m4_perps"]                                                           # all listed, smallest |w| 0.25
    assert m["unlisted"] == [] and m["need"]["2x"] == pytest.approx(20.0) and m["need"]["1x"] == pytest.approx(40.0)
    assert m["fits"] == [50.0, 100.0, 200.0] and m["verdict"] == "fits 50 USD"
    assert m["k1_min_capital"] == pytest.approx(10 * 3 / 1.0 * 1.25)
    r = m["record"]
    assert r["days"] == 10 and r["cost_year"] == pytest.approx(10 * 2e-4 * 365 / 10)
    assert r["funding_year"] == pytest.approx(10 * 1e-4 * 365 / 10)              # paid is plus
    assert r["return_year"] == pytest.approx((10100 / 10010 - 1) * 365 / 9)
    c = next(h for h in m["cells"] if h["capital"] == 50.0 and h["leverage"] == 2.0)
    assert c["kept"] == 1.0 and c["cost_year"] == pytest.approx(2 * r["cost_year"])

    f = b["funding_carry"]
    assert f["unlisted"] == ["OLD"] and f["unlisted_share"] == pytest.approx(0.5)
    assert f["need"]["2x"] is None and f["verdict"] == "never: unlisted" and f["fits"] == []
    c = next(h for h in f["cells"] if h["capital"] == 200.0 and h["leverage"] == 2.0)
    assert c["kept"] == pytest.approx(0.5) and c["return_year"] == pytest.approx(r["return_year"])

    h = b["m4_hl_small"]                                                        # BTC 50 USD, PEPE -20 on 200
    assert h["need"]["2x"] == pytest.approx(10 / (2 * 0.1)) and h["verdict"] == "fits 50 USD"
    p = b["picks_ls_v2"]
    assert p["need"]["2x"] == pytest.approx(10 / (2 * 0.2)) and p["k1_min_capital"] is None
    assert p["record"]["cost_year"] == pytest.approx(1.0 * H.PICKS_COST * 365 / 2)
    assert p["record"]["funding_year"] == pytest.approx((1 / 10000 - 2 / 10100) * 365 / 2)
    md = H.markdown(o)
    assert "never: unlisted" in md and "No state: perps_neutral." in md
    assert "\u2014" not in md and "\u2014" not in H.HEAD
