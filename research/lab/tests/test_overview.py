"""The weekly overview (lab.ops.overview) on a fake data root: the pilot, the allocator, H2 and F1 rows, a stale
recorder under Achtung, the judging days, --print writes and sends nothing; the job in the table.

Run from research/lab:  python -m pytest tests/test_overview.py
"""

from __future__ import annotations

import json
from pathlib import Path

from lab.ops import notify, overview

NOW = 1_796_342_400_000            # 2026-12-04 00:00 UTC in ms
TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"


def put(p: Path, data) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")


def root(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHIA_REPORTS", str(tmp_path / "reports"))
    put(tmp_path / "paper/m4_hl_5x5/live/reconcile.json", {"value": 0.0, "notional": {}})
    put(tmp_path / "paper/m4_hl_5x5/journal.csv", "date,equity_usd\n2026-11-26,100\n2026-12-03,107.5\n")
    put(tmp_path / "reports/capital/latest.json", {"mode": "paper", "budget_eur": 50, "used_eur": 0})
    put(tmp_path / "paper/hlp/latest.json", {"row": {"status": "in", "equity_usd": 57.1, "dd": -0.001,
                                                     "worst_24h": -0.002, "why": ""}})
    put(tmp_path / "paper/hlp/journal.csv", "day,equity_usd,blind\n2026-12-02,57.0,False\n2026-12-03,57.1,True\n")
    put(tmp_path / "paper/stinkbid/latest.json", {"row": {"equity_usd": 90.0, "closed": 0, "open": 0,
                                                          "twin_closed": 0}})
    fresh = {"errors": {}, "tables": {"t": {"last_ts_us": NOW * 1000 - 3_600_000_000, "rows": 5, "gaps": 0}}}
    for s in ("hlp", "hl_candles", "hip3"):
        put(tmp_path / f"free/{s}/health.json", fresh)
    put(tmp_path / "free/hl_leaders/health.json",
        {"errors": {}, "tables": {"t": {"last_ts_us": NOW * 1000 - 50 * 3_600_000_000, "rows": 5, "gaps": 0}}})
    return tmp_path


def test_card(tmp_path, monkeypatch):
    r = overview.run(root(tmp_path, monkeypatch), now=NOW, poster=lambda *a, **k: (True, None))
    t = r["text"]
    assert "noch kein Geld auf dem Konto" in t and "107.50 USD, Woche +7.50 USD" in t
    assert "Papier, Budget 50 EUR" in t and "H2 HLP:" in t and "drin, 57.10 USD" in t and "1 blinde Tage" in t
    assert "F1 Stink-Bids:" in t and "Achtung" in t and "Bestenliste:** zuletzt vor 50 h" in t
    assert "2026-12-16 H2 HLP:** in 12 Tagen" in t and r["bad"] == 1
    assert (tmp_path / "reports/overview/latest.md").exists()


def test_print_writes_nothing(tmp_path, monkeypatch):
    sent = []
    r = overview.run(root(tmp_path, monkeypatch), now=NOW, write=False, poster=lambda *a, **k: sent.append(a))
    assert r["text"] and not sent and not (tmp_path / "reports/overview").exists()


def test_job_in_the_table():
    t = TABLE.read_text(encoding="utf-8")
    assert "name: overview" in t and "python -m lab.ops.overview" in t
    assert notify.Card                                                    # the module the card is built with
