"""K1: the capital allocator (results/capital_allocator_prereg.md) on fake data: paper by default, live only with the
ack; a book is funded only from live_ready.json with step 4 and an executor and its minimum capital; the minimum from
the journal; start at the minimum; each withdrawal line; growth, the raise proposal and the owner's raise ack; the
sweep proposal; the live hand-over (allocation.json, GO_FLAT) and the step 5 record; the job in the table.

Run from research/lab:  python -m pytest tests/test_capital.py
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from lab.ops import capital as k

DAY = 86_400_000
NOW = 1_796_083_200_000            # 2026-12-01 00:00 UTC
COLS = ["date", "equity_usd", "held", "long_exposure", "short_exposure"]
REPO_TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHIA_DATA", str(tmp_path))
    monkeypatch.setenv("PYTHIA_REPORTS", str(tmp_path / "reports"))
    monkeypatch.setattr(k, "eurusd", lambda root: (1.0, "test"))
    return tmp_path


def wj(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d))


def ready(root: Path, *names: str) -> None:
    wj(root / "promotions" / "live_ready.json",
       {"candidates": [{"id": f"book:{n}", "name": n, "date": "2026-11-30", "venue": "x"} for n in names]})


def ladder(root: Path, step: int = 4, name: str = "m4_hl_small", failed: bool | None = None) -> None:
    row = {"id": f"book:{name}", "name": name, "step": step, "steps": {}}
    if failed is not None:
        row["steps"]["5"] = [{"id": "failed", "ok": not failed}]
    wj(root / "reports" / "ladder" / "latest.json", {"rows": [row]})


def journal(root: Path, name: str = "m4_hl_small", held: int = 4, gross: float = 1.0,
            equity: list[float] | None = None) -> None:
    p = root / "paper" / name / "journal.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(COLS)
        for i, e in enumerate(equity or [230.0]):
            w.writerow([f"2026-11-{i + 1:02d}", e, held, gross / 2, gross / 2])


def armed(tmp: Path) -> Path:
    p = tmp / "capital.ack"
    p.write_text(f"{k.ACK_LINE}\ndate=2026-11-30\n")
    return p


def live_files(root: Path, value: float, drift: float = 0.0, stopped: bool = False, name: str = "m4_hl_small"):
    lf = root / "paper" / name / "live"
    wj(lf / "reconcile.json", {"value": value, "drift": drift, "missing": [], "extra": []})
    wj(lf / "state.json", {"stopped": stopped})


def go(root, now=NOW, ack=None, raise_file=None, posted=None):
    posted = [] if posted is None else posted
    return k.run(root, now=now, ack_file=ack or root / "no.ack", raise_file=raise_file or root / "no-raise.ack",
                 poster=lambda *a, **kw: posted.append(a) or (True, None), log=lambda s: None)


# ---------------------------------------------------------------- rule 3

def test_min_capital_from_the_journal():
    need, how = k.min_capital_usd({"held": "20", "long_exposure": "0.4085", "short_exposure": "0.47"}, 10.0)
    assert need == pytest.approx(10 * 20 / 0.8785 * 1.25) and "20 positions" in how
    assert k.min_capital_usd({"held": "", "long_exposure": "0.4"}, 10.0)[0] is None          # fail closed
    assert k.min_capital_usd(None, 10.0)[0] is None
    assert k.round_up(41.2) == 45 and k.round_up(45.0) == 45


def test_m4_hl_small_today_does_not_fit_50_eur(root):
    ready(root, "m4_hl_small"), ladder(root), journal(root, held=20, gross=0.8785)
    d = go(root)
    r = d["rows"][0]
    assert r["eligible"] is False and r["need_eur"] == 285 and "free" in r["why"] and d["used_eur"] == 0


# ---------------------------------------------------------------- rules 2 and 4

def test_nothing_ready_nothing_funded(root):
    d = go(root)
    assert d["mode"] == "paper" and d["rows"] == [] and d["events"] == []
    assert (root / "reports" / "capital" / "latest.md").exists()


def test_funded_at_its_minimum_in_paper_mode(root):
    ready(root, "m4_hl_small"), ladder(root), journal(root, held=4, gross=1.0)       # 4 x 10 / 1 x 1.25 = 50
    posted = []
    d = go(root, posted=posted)
    assert d["mode"] == "paper" and d["events"] == [{"event": "fund", "book": "m4_hl_small", "eur": 50.0}]
    assert d["used_eur"] == 50 and "sent" in d                                        # a card (held in quiet hours here)
    assert not (root / "paper" / "m4_hl_small" / "live" / "allocation.json").exists()    # paper: nothing handed over
    st = json.loads((root / "capital" / "state.json").read_text())
    assert st["books"]["m4_hl_small"]["status"] == "funded"
    assert go(root)["events"] == []                                                    # funded once, not again


@pytest.mark.parametrize("why,setup", [
    ("ladder step 3", lambda r: ladder(r, step=3)),
    ("no executor", lambda r: (ready(r, "other"), ladder(r, name="other"), journal(r, name="other"))),
    ("minimum capital unknown", lambda r: (r / "paper" / "m4_hl_small" / "journal.csv").write_text("date\n1\n")),
])
def test_not_eligible(root, why, setup):
    ready(root, "m4_hl_small"), ladder(root), journal(root)
    setup(root)
    d = go(root)
    assert all(not r["eligible"] for r in d["rows"]) and any(why in r["why"] for r in d["rows"])
    assert not d["events"]


# ---------------------------------------------------------------- live mode and rule 5

def test_live_needs_the_ack(root, tmp_path):
    ready(root, "m4_hl_small"), ladder(root), journal(root)
    bad = tmp_path / "bad.ack"
    bad.write_text("yes\ndate=2026-11-30\n")
    assert go(root, ack=bad)["mode"] == "paper"
    fut = tmp_path / "fut.ack"
    fut.write_text(f"{k.ACK_LINE}\ndate=2027-01-01\n")
    assert go(root, ack=fut)["mode"] == "paper"


def test_live_hands_over_and_writes_step5_record(root, tmp_path):
    ready(root, "m4_hl_small"), ladder(root), journal(root), live_files(root, 50.0)
    d = go(root, ack=armed(tmp_path))
    assert d["mode"] == "live"
    a = json.loads((root / "paper" / "m4_hl_small" / "live" / "allocation.json").read_text())
    assert a["usd"] == 50.0 and a["eur"] == 50.0
    ex = json.loads((root / "reports" / "execution" / "latest.json").read_text())["m4_hl_small"]
    assert ex["start"] == "2026-12-01" and ex["cap_eur"] == 50.0 and ex["reconcile_mismatches"] == 0


def _funded_live(root, tmp_path):
    ready(root, "m4_hl_small"), ladder(root), journal(root, equity=[230.0]), live_files(root, 50.0)
    ack = armed(tmp_path)
    go(root, ack=ack)
    return ack


def test_withdraw_on_peak_stop(root, tmp_path):
    ack = _funded_live(root, tmp_path)
    live_files(root, 60.0)
    assert go(root, now=NOW + DAY, ack=ack)["events"] == []                           # new peak 60
    live_files(root, 47.9)                                                             # 20.2 % below 60
    d = go(root, now=NOW + 2 * DAY, ack=ack)
    assert d["events"][0]["event"] == "withdraw" and "peak" in d["events"][0]["why"]
    lf = root / "paper" / "m4_hl_small" / "live"
    assert (lf / "GO_FLAT").exists() and json.loads((lf / "allocation.json").read_text())["usd"] == 0.0
    assert go(root, now=NOW + 3 * DAY, ack=ack)["events"] == []                       # never funded again by the rule


def test_withdraw_on_ladder_step(root, tmp_path):
    ack = _funded_live(root, tmp_path)
    ladder(root, step=3)
    assert "ladder step 3" in go(root, now=NOW + DAY, ack=ack)["events"][0]["why"]


def test_withdraw_on_executor_stop(root, tmp_path):
    ack = _funded_live(root, tmp_path)
    live_files(root, 50.0, stopped=True)
    assert "stop fired" in go(root, now=NOW + DAY, ack=ack)["events"][0]["why"]


def test_withdraw_on_gap_only_after_14_days(root, tmp_path):
    ack = _funded_live(root, tmp_path)
    journal(root, equity=[230.0, 253.0])                                               # paper +10 %
    live_files(root, 51.0)                                                             # live +2 %: gap -8 points
    assert go(root, now=NOW + 13 * DAY, ack=ack)["events"] == []
    d = go(root, now=NOW + 14 * DAY, ack=ack)
    assert "live minus paper" in d["events"][0]["why"]


def test_withdraw_on_drift_three_days(root, tmp_path):
    ack = _funded_live(root, tmp_path)
    live_files(root, 50.0, drift=0.2)
    assert go(root, now=NOW + DAY, ack=ack)["events"] == []
    assert go(root, now=NOW + DAY, ack=ack)["events"] == []                            # same day counts once
    assert go(root, now=NOW + 2 * DAY, ack=ack)["events"] == []
    assert "drift" in go(root, now=NOW + 3 * DAY, ack=ack)["events"][0]["why"]


def test_withdraw_on_failed_swaps(root, tmp_path):
    ack = _funded_live(root, tmp_path)
    ladder(root, failed=True)
    assert "failed swaps" in go(root, now=NOW + DAY, ack=ack)["events"][0]["why"]


# ---------------------------------------------------------------- rules 6 and 7

def test_growth_raise_proposal_and_owner_ack(root, tmp_path):
    ack = _funded_live(root, tmp_path)                                                 # 50 of 50 EUR used
    live_files(root, 55.0)
    d = go(root, now=NOW + 60 * DAY, ack=ack)
    assert [e["event"] for e in d["events"]] == ["propose_raise"] and d["events"][0]["eur"] == 100
    assert go(root, now=NOW + 61 * DAY, ack=ack)["events"] == []                      # proposed once
    rf = tmp_path / "raise.ack"
    rf.write_text("budget=300\ndate=2026-12-01\n")                                     # above twice: ignored
    d = go(root, now=NOW + 62 * DAY, ack=ack, raise_file=rf)
    assert d["budget_eur"] == 50 and "ignored" in d["note"]
    rf.write_text("budget=100\ndate=2026-12-01\n")
    d = go(root, now=NOW + 63 * DAY, ack=ack, raise_file=rf)
    assert d["budget_eur"] == 100 and [e["event"] for e in d["events"]] == ["grow"]
    assert d["funded"]["m4_hl_small"]["alloc_eur"] == 100


def test_ceiling_holds(root, tmp_path):
    (root / "capital").mkdir()
    (root / "capital" / "settings.json").write_text(json.dumps({"budget_eur": 900}))
    rf = tmp_path / "raise.ack"
    rf.write_text("budget=1800\ndate=2026-12-01\n")
    d = go(root, raise_file=rf)
    assert d["budget_eur"] == 900 and "ceiling" in d["note"]


def test_sweep_proposal_once_a_week(root, tmp_path):
    ack = _funded_live(root, tmp_path)
    live_files(root, 75.0)                                                             # 25 EUR over 50: 50 %
    d = go(root, now=NOW + DAY, ack=ack)
    assert {"event": "propose_sweep", "book": "m4_hl_small", "eur": 25.0} in d["events"]
    assert not any(e["event"] == "propose_sweep" for e in go(root, now=NOW + 3 * DAY, ack=ack)["events"])
    assert any(e["event"] == "propose_sweep" for e in go(root, now=NOW + 8 * DAY, ack=ack)["events"])


def test_print_writes_nothing(root):
    ready(root, "m4_hl_small"), ladder(root), journal(root)
    k.run(root, now=NOW, ack_file=root / "no.ack", write=False, log=lambda s: None)
    assert not (root / "capital").exists() and not (root / "reports" / "capital").exists()


def test_job_in_the_table():
    text = REPO_TABLE.read_text(encoding="utf-8")
    assert "name: capital" in text and "python -m lab.ops.capital" in text
