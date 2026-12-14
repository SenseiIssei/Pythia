"""H2 (results/hlp_h2_prereg.md) on fake answers: the recorder's snap and points, first value wins; the paper book's
index (flows do not count), each withdrawal rule, the lock-up, out means out, a gap of 6 hours is blind and not
judged; the jobs, feed and dataset in the table. Nothing fetched.

Run from research/lab:  python -m pytest tests/test_hlp_h2.py
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lab.collect import hlp as rec, pit
from lab.paper import hlp

H = hlp.HOUR_US
T0 = 1_796_169_600_000_000          # 2026-12-02 00:00 UTC in us
TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"


def doc(pnls, values, t0_ms=1_796_120_000_000, closed=False):
    pts = [[t0_ms + i * 600_000, str(v)] for i, v in enumerate(values)]
    pn = [[t0_ms + i * 600_000, str(p)] for i, p in enumerate(pnls)]
    w = {"accountValueHistory": pts, "pnlHistory": pn}
    return {"portfolio": [["day", w], ["allTime", w]], "apr": 0.11, "maxDistributable": "1", "isClosed": closed,
            "allowDeposits": True}


def test_recorder(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path)
    d = doc([0, 10, 30], [1000, 5000, 5010])
    res = rec.run(fetch=lambda url, body=None, text=False: d, now=T0 + 5 * 60_000_000)
    assert not res["errors"]
    s = pit.read("hlp", "snap").row(0, named=True)
    assert s["ts_us"] == T0 and s["value"] == 5010 and s["pnl_all"] == 30 and s["apr"] == 0.11
    p = pit.read("hlp", "points").sort("ts_us")["ret"].to_list()
    assert p == pytest.approx([0.01, 20 / 5000])                 # a 4,000 deposit is no return
    rec.run(fetch=lambda url, body=None, text=False: doc([0, 99, 99], [1, 1, 1]), now=T0 + 6 * 60_000_000)
    assert pit.read("hlp", "snap").height == 1 and pit.read("hlp", "snap")["pnl_all"][0] == 30


def snaps(rets, value=1000.0, gaps=(), closed_at=None):
    """Hourly snaps from T0 with the given hourly returns; hours in gaps are left out."""
    out, pnl = [], 0.0
    for i in range(len(rets) + 1):
        if i:
            pnl += rets[i - 1] * value
        if i not in gaps:
            out.append({"ts_us": T0 + i * H, "value": value, "pnl_all": pnl, "apr": 0.1,
                        "closed": closed_at is not None and i >= closed_at, "allow_deposits": True})
    return out


def test_steady_book_stays_in(tmp_path):
    s = snaps([0.0001] * 72)
    r = hlp.run(tmp_path, now=T0, snaps=s[:1], fx=1.1)
    assert r["state"]["start_usd"] == 55.0 and r["row"]["equity_usd"] == 55.0
    r = hlp.run(tmp_path, now=T0 + 72 * H, snaps=s)
    assert r["row"]["status"] == "in" and r["row"]["equity_usd"] == pytest.approx(55 * 1.0001 ** 72, rel=1e-6)
    assert (tmp_path / "paper" / "hlp" / "journal.csv").read_text().count("\n") == 3


def test_24h_fall_exits_after_the_lockup():
    s = snaps([0.0] * 10 + [-0.02, -0.015] + [0.001] * 120)
    st, row = hlp.step(None, s[:1], T0, 1.0)
    st, row = hlp.step(st, s, T0 + 50 * H, 1.0)
    assert st["status"] == "exiting" and st["rule_us"] == T0 + 12 * H and st["exit_us"] == T0 + 96 * H
    assert "24 hours" in st["why"]
    st, row = hlp.step(st, s, T0 + 132 * H, 1.0)
    assert st["status"] == "out" and st["exit_index"] == pytest.approx(0.98 * 0.985 * 1.001 ** 84)
    assert row["index"] == pytest.approx(st["exit_index"])      # frozen, the later gains do not count


def test_peak_rule():
    s = snaps([0.01] * 10 + [-0.001] * 130)        # slow fall: no 24 h of -3 %, but 10 % off the peak
    st, _ = hlp.step(None, s[:1], T0, 1.0)
    st, _ = hlp.step(st, s, T0 + 140 * H, 1.0)
    assert st["status"] == "out" and "peak" in st["why"]


def test_closed_vault():
    s = snaps([0.0] * 120, closed_at=100)
    st, _ = hlp.step(None, s[:1], T0, 1.0)
    st, _ = hlp.step(st, s, T0 + 120 * H, 1.0)
    assert st["status"] == "out" and "closed" in st["why"]


def test_gap_is_blind_and_not_judged():
    s = snaps([0.0] * 30 + [-0.01] * 8 + [0.0] * 20, gaps=range(31, 38))  # the fall happens inside a 7-hour gap
    st, _ = hlp.step(None, s[:1], T0, 1.0)
    st, row = hlp.step(st, s, T0 + 48 * H, 1.0)
    assert st["status"] == "in" and row["blind"] and row["max_gap_h"] == 7


def test_jobs_feed_dataset_in_the_table():
    t = TABLE.read_text(encoding="utf-8")
    for s in ("name: free-hlp", "python -m lab.collect.hlp", "name: paper-hlp", "python -m lab.paper.hlp",
              "status: free/hlp/health.json", "path: free/hlp"):
        assert s in t


# ---- the verdict on 2026-12-16 (lab.paper.hlp_h2): word for word the prereg, frozen once

from lab.paper import hlp_h2  # noqa: E402

N = hlp_h2.DAYS * 24            # hourly snaps over the 14 days, the last at 2026-12-16 00:00


def judged(tmp_path, s, now=hlp_h2.JUDGE_US):
    """The book run daily from T0 as the job does, then H2 at the judgment hour."""
    for d in range(hlp_h2.DAYS + 1):
        hlp.run(tmp_path, now=T0 + d * 24 * H + 40 * 60_000_000, snaps=s, fx=1.0)
    return hlp_h2.run(tmp_path, now=now, snaps=s)


def test_h2_window():
    assert hlp_h2.START_US == T0 and hlp_h2._hm(hlp_h2.END_US) == "2026-12-16 00:00 UTC"
    assert hlp_h2._hm(hlp_h2.JUDGE_US) == "2026-12-16 00:40 UTC"


def test_h2_clean_record_is_ready_and_frozen(tmp_path):
    s = snaps([0.0001] * N)
    v = judged(tmp_path, s)
    assert v["verdict"] == "ready" and v["book"] == "in" and v["missing_hours"] == 0 and v["blind_days"] == []
    assert v["return_14d"] == pytest.approx(1.0001 ** N - 1, rel=1e-6)
    assert len(v["missing_per_day"]) == 14 and "ready for a real-money proposal" in v["text"]
    md = hlp_h2.markdown(v)
    assert "vaultTransfer" in md and "allocator rule of 2026-12-01" in md and "Nothing is armed" in md
    f = tmp_path / hlp_h2.OUT
    first = f.read_text(encoding="utf-8")
    later = hlp_h2.run(tmp_path, now=hlp_h2.JUDGE_US + 3 * 24 * H, snaps=snaps([-0.01] * (N + 72)))
    assert later["frozen"] and later["verdict"] == "ready" and f.read_text(encoding="utf-8") == first
    assert hlp_h2.sentence(hlp_h2.read(tmp_path), "de").startswith("H2 vom 2026-12-16: bereit")


def test_h2_seven_missing_hours_is_not_ready(tmp_path):
    gaps = {20, 21, 100, 101, 200, 250, 300}                          # 7 hours, no run of 6
    v = judged(tmp_path, snaps([0.0001] * N, gaps=gaps))
    assert v["verdict"] == "not ready" and v["missing_hours"] == 7 and v["blind_days"] == [] and v["book"] == "in"
    six = hlp_h2.verdict(snaps([0.0001] * N, gaps=gaps - {300}), {"status": "in"}, [])
    assert six["verdict"] == "ready" and six["missing_hours"] == 6     # at most 6


def test_h2_blind_day_is_not_ready(tmp_path):
    gaps = set(range(46, 52))                                          # 2026-12-03 22:00 to 12-04 03:00, 6 in a row
    v = judged(tmp_path, snaps([0.0001] * N, gaps=gaps))
    assert v["missing_hours"] == 6 and v["blind_days"] == ["2026-12-03", "2026-12-04"] and v["verdict"] == "not ready"
    assert v["missing_per_day"]["2026-12-03"] == 2 and v["missing_per_day"]["2026-12-04"] == 4
    # the journal's mark alone: the 2026-12-06 row looks back over 2026-12-05
    rows = [{"day": "2026-12-06", "blind": "True"}, {"day": "2026-12-02", "blind": "True"}]
    assert hlp_h2.journal_blind(rows) == ["2026-12-05"]
    assert hlp_h2.verdict(snaps([0.0001] * N), {"status": "in"}, rows)["verdict"] == "not ready"


def test_h2_rule_hit_is_out_with_rule_and_hour(tmp_path):
    rets = [0.0] * 100 + [-0.01] * 4 + [0.0] * (N - 104)              # -3.9 % over 24 h at the snap of hour 104
    v = judged(tmp_path, snaps(rets))
    assert v["verdict"] == "not ready" and v["book"] == "out" and "over 24 hours" in v["rule"]
    assert v["rule_hour"] == "2026-12-06 08:00 UTC" and v["missing_hours"] == 0
    assert "book out (" in v["text"] and "vaultTransfer" not in hlp_h2.markdown(v)
    # a rule that held after the judgment hour does not count; no book is not in
    late = {"status": "exiting", "rule_us": hlp_h2.JUDGE_US + H, "why": "x"}
    assert hlp_h2.verdict(snaps([0.0001] * N), late, [])["verdict"] == "ready"
    assert hlp_h2.verdict(snaps([0.0001] * N), None, [])["book"] == "out"


def test_h2_before_the_date_says_not_yet_and_writes_nothing(tmp_path, capsys, monkeypatch):
    v = hlp_h2.run(tmp_path, now=hlp_h2.JUDGE_US - 1, snaps=snaps([0.0001] * N))
    assert v == {"verdict": "not yet", "text": "not yet, judged on 2026-12-16"}
    assert not (tmp_path / hlp_h2.OUT).exists() and not (tmp_path / "reports").exists()
    assert hlp_h2.sentence(None) == "H2: not yet, judged on 2026-12-16."
    assert "not yet, judged on 2026-12-16" in hlp_h2.markdown(v)
    from lab.ops import notify
    monkeypatch.setattr(notify, "data_root", lambda: tmp_path)
    monkeypatch.setattr(notify, "clock_ms", lambda: hlp_h2.JUDGE_US // 1000 - 1)
    assert hlp_h2.main([]) == 0 and capsys.readouterr().out == "not yet, judged on 2026-12-16\n"


def test_h2_result_file_and_audit_row():
    md = (Path(__file__).resolve().parents[1] / "results" / "hlp_h2.md").read_text(encoding="utf-8")
    assert "One record, `hand:hlp_h2:forward`, is not a trial." in md
    from lab.ops import trial_audit
    row = [r for r in trial_audit.DECLARED if r[0] == "hlp_h2"]
    assert row == [("hlp_h2", "hand", 0, "hlp_h2.md", row[0][4], "")] and trial_audit.quote_ok("hlp_h2.md", row[0][4])
