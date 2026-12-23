"""Repair 3 of results/m4_repairs_prereg.md: m4_ls decides on the last complete day, its empty time is a gap.
Synthetic rows only. Run from research/lab: python -m pytest tests/test_m4_repair_last_day.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from lab.experiments import xs_daily as xs
from lab.paper import forward_report as fr, m4_ls as m4, m4_perps

DAY = xs.DAY_US


def ranked_rows(days: int = 30, coins: int = 25) -> pl.DataFrame:
    rng = np.random.default_rng(0)
    n = days * coins
    return pl.DataFrame({"day": np.repeat(np.arange(days, dtype=np.int64) * DAY, coins),
                         "symbol": [f"C{j:02d}USDT" for j in range(coins)] * days,
                         "perp": [f"C{j:02d}USDT" for j in range(coins)] * days,
                         "perp_adv28": np.tile(np.linspace(9e7, 1e7, coins), days), "fund7_raw": np.zeros(n),
                         "q3": rng.integers(0, 5, n), "fwd3": rng.normal(size=n), "y7n": rng.uniform(-0.5, 0.5, n),
                         **{c: rng.uniform(size=n) for c in xs.FEATURES}})


class Flat:
    """A model that scores a coin by its first feature."""
    def predict(self, X):
        return np.asarray(X)[:, 0].astype(float)


NOW = 100 * DAY + 5 * 3_600_000_000                     # 05:00 UTC: yesterday is day 99


def market(monkeypatch, tmp_path, perps_through: int, coins: int = 30):
    """The lab as the 04:45 job finds it: spot rows through day 99, perp rows through day `perps_through`."""
    E = ranked_rows(days=100, coins=coins).with_columns(
        perp=pl.when(pl.col("day") <= perps_through * DAY).then(pl.col("perp")),
        perp_adv28=pl.when(pl.col("day") <= perps_through * DAY).then(pl.col("perp_adv28")))
    syms = [f"C{j:02d}USDT" for j in range(coins)]
    net = {"exchangeInfo": {"symbols": [{"symbol": s, "contractType": "PERPETUAL", "status": "TRADING",
                                         "quoteAsset": "USDT"} for s in syms]},
           "ticker/bookTicker": [{"symbol": s, "bidPrice": "99.99", "askPrice": "100.01"} for s in syms],
           "premiumIndex": [{"symbol": s, "lastFundingRate": "0.0001"} for s in syms],
           "fundingInfo": [{"symbol": s, "fundingIntervalHours": 8} for s in syms]}
    monkeypatch.setattr(m4, "get", lambda url: net[url.split("/v1/")[1]] if "fundingRate" not in url else [])
    monkeypatch.setattr(m4, "live_panel", lambda d: (E, {"funding_fresh": True, "perp_day": None}))
    meta = {"decision_day": 98 * DAY}
    asked = []
    monkeypatch.setattr(m4, "model_for", lambda E, d, cfg=None, name=m4.NAME: (asked.append((name, d // DAY)), (Flat(), meta))[1])
    monkeypatch.setattr(m4.time, "time_ns", lambda: NOW * 1000)
    monkeypatch.setattr(m4.sys, "argv", ["m4_ls"])
    monkeypatch.setattr(m4, "DIR", tmp_path / "paper" / "m4_ls")
    return E, set(syms), asked


def runs(tmp_path) -> list[dict]:
    return fr.read_journal("m4_ls", tmp_path)


def test_m4_ls_takes_the_last_day_with_perps_and_starts_fully_invested(tmp_path, monkeypatch):
    E, live, _ = market(monkeypatch, tmp_path, perps_through=98)
    assert m4.candidates(E, Flat(), 99 * DAY, live).height == 0, "what it saw every morning since October"
    assert m4.main() == 0
    row, st = runs(tmp_path)[-1], json.loads((m4.DIR / "state.json").read_text())
    want = m4.new_tranche(m4.candidates(E, Flat(), 98 * DAY, live))
    assert st["tranches"][98 % 3] == want and all(len(t) == 20 for t in st["tranches"])
    assert float(row["long_exposure"]) == pytest.approx(float(row["short_exposure"]), abs=1e-3) and "restarted" not in st
    assert row["longs"].split() == sorted(s for s, x in want.items() if x > 0)


def test_a_book_that_ran_empty_starts_again_like_a_new_one_and_says_when(tmp_path, monkeypatch):
    market(monkeypatch, tmp_path, perps_through=98)
    m4.DIR.mkdir(parents=True)
    old = {"variant": "v", "config": m4.CONFIG, "started": "2026-10-08T04:45:26+00:00", "equity": 9847.07,
           "tranches": [{}, {}, {}], "weights": {}, "mid": {}, "last_run_ms": NOW // 1000 - 86_400_000}
    (m4.DIR / "state.json").write_text(json.dumps(old))
    assert m4.main() == 0
    st, row = json.loads((m4.DIR / "state.json").read_text()), runs(tmp_path)[-1]
    assert st["restarted"] and st["started"] == old["started"] and all(len(t) == 20 for t in st["tranches"])
    assert 9800 < float(row["equity"]) < 9847.07, "the equity goes on, less the entry's costs"
    before = st["restarted"]
    assert m4.main() == 0 and json.loads((m4.DIR / "state.json").read_text())["restarted"] == before


def test_no_complete_day_in_reach_trades_nothing_writes_nothing_and_does_not_fail(tmp_path, monkeypatch, capsys):
    market(monkeypatch, tmp_path, perps_through=96)                          # three days behind, one too many
    m4.DIR.mkdir(parents=True)
    held = {"tranches": [{"C00USDT": 0.05}, {}, {}], "weights": {"C00USDT": 0.05}, "mid": {"C00USDT": 100.0},
            "equity": 9000.0, "last_run_ms": NOW // 1000 - 86_400_000}
    (m4.DIR / "state.json").write_text(json.dumps(held))
    for _ in range(4):                                                       # the care script counts failures from 3
        assert m4.main() == 0
    assert json.loads((m4.DIR / "state.json").read_text()) == held and not (m4.DIR / "journal.csv").exists()
    assert "only 0 perps scoreable" in capsys.readouterr().err


def test_the_health_check_turns_red_without_a_row_for_today():
    text = (Path(__file__).resolve().parents[2] / "ops" / "system_health.sh").read_text(encoding="utf-8")
    books = next(x for x in text.splitlines() if x.strip().startswith("for b in tsmom "))
    assert " m4_ls " in books and 'add "paper $b" false "last row' in text


@pytest.mark.parametrize("through", [99, 98, 97, 96])
def test_m4_perps_steps_back_exactly_as_before(tmp_path, monkeypatch, through):
    E, live, asked = market(monkeypatch, tmp_path, perps_through=through)
    cfg = m4_perps.CONFIG
    # m4_perps.main's own loop until 2026-12-23, which m4_hl_small still has
    d, c, calls = 99 * DAY, m4.candidates(E, Flat(), 99 * DAY, live, cfg=cfg), []
    for _ in range(m4_perps.MAX_LAG_DAYS):
        if c.height >= m4_perps.MIN_SCOREABLE:
            break
        d -= DAY
        calls.append(("m4_perps", d // DAY))
        c = m4.candidates(E, Flat(), d, live, cfg=cfg)
    got = m4.last_complete(E, 99 * DAY, Flat(), {}, live, cfg=cfg, name="m4_perps")
    assert got[0] == d and got[3].equals(c) and asked == calls
    assert (m4_perps.MAX_LAG_DAYS, m4_perps.MIN_SCOREABLE) == (2, 20)


def m4_journal(*rows) -> list[dict]:
    return [{"date": d, "equity": str(e), "turnover": str(t), "held": str(h), "paper_cost_bps": "1", "model_cost_bps": "1",
             "funding_pct": "0"} for d, e, t, h in rows]


def test_the_empty_time_is_a_gap_and_the_fresh_record_starts_by_itself(tmp_path, monkeypatch):
    from lab import report
    monkeypatch.setattr(report, "REPORTS", tmp_path / "reports")
    j = m4_journal(("2026-10-08", 9996.21, 0.6667, 26), ("2026-10-09", 9856.49, 0.3393, 20),
                   ("2026-10-10", 9847.07, 0.3408, 0), ("2026-10-11", 9847.07, 0, 0), ("2026-12-23", 9847.07, 0, 0))
    row = fr.book_row("m4_ls", j)
    assert row["days"] == 0 and row["status"] == "early" and "return_pct" not in row
    assert row["frozen"]["gap"] == {"from": "2026-10-11", "through": "2026-12-23", "days": 2}
    assert "a gap and not a return of 0 %" in row["sentence"] and "starts with the next run" in row["sentence"]
    j += m4_journal(("2026-12-26", 9840.0, 1.0, 40), ("2026-12-27", 9945.5407, 0.3, 41))
    row = fr.book_row("m4_ls", j)
    assert row["since"] == "2026-12-26" and row["days"] == 2 and row["frozen"]["frozen_days"] == 5
    assert row["return_pct"] == pytest.approx(1.0), "from the equity at the cut"
    assert row["sentence"].startswith("Fresh record since 2026-12-23")
    other = fr.book_row("m4_perps", j)
    assert other["days"] == 7 and "frozen" not in other, "no other book is touched"
    assert fr.evidence({"generated_ms": 1, "books": [row], "autopilots": []})["books"]["m4_ls"]["frozen"]["gap"]["days"] == 2
    data = {"generated": "x", "verdict": "y", "books": [fr.book_row("m4_ls", j[:5])], "autopilots": [],
            "engine": {"reachable": False, "url": "u", "error": "e"}}
    assert "a gap and not a return of 0 %" in fr.markdown(data)
