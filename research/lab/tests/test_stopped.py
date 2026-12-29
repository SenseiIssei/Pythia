"""lab.ops.stopped: the three signs of a stopped record, and a quiet week that is none
(results/stopped_records_prereg.md).

Run from research/lab:  python -m pytest tests/test_stopped.py
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from lab.ops import stopped

NOW = int(datetime(2026, 12, 27, 18, 0, tzinfo=timezone.utc).timestamp() * 1000)


def ms(day: str) -> int:
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp() * 1000)


def write(root: Path, rel: str, d) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(d if isinstance(d, str) else json.dumps(d), encoding="utf-8")


def ledger(root: Path, *rows: tuple[str, str]) -> None:
    write(root, stopped.PF_LEDGER, "rule,name,signal_ms,exit_ms,ret\n" + "".join(
        f'{r},"a, b",{ms(d)},{ms(d)},0.1\n' for r, d in rows))


def journal(root: Path, name: str, *days: str) -> None:
    write(root, f"paper/{name}/journal.csv", "date,equity\n" + "".join(f"{d},1.0\n" for d in days))


def book(root: Path, name: str, study: str = "forward") -> str | None:
    return stopped.book(stopped.read(root, NOW), name, study)


def off(root: Path, *jobs: str) -> None:
    write(root, "_health/jobs.json", {"jobs": [{"name": j, "enabled": False} for j in jobs]
                                      + [{"name": "paper", "enabled": True}]})


def test_the_newest_row_of_the_source_over_three_days_old(tmp_path):
    ledger(tmp_path, ("P_pool0", "2026-11-30"), ("P_press10", "2026-12-01"))
    s = stopped.read(tmp_path, NOW)
    assert stopped.pumpfun(s) == "2026-12-01"
    assert book(tmp_path, "P_pool0_10eur", "P3") == book(tmp_path, "P_pool5", "R2") == "2026-12-01"
    journal(tmp_path, "tsmom", "2026-12-22", "2026-12-23")
    assert book(tmp_path, "tsmom") == "2026-12-23"                       # four days apart
    journal(tmp_path, "tsmom", "2026-12-23", "2026-12-24")
    assert book(tmp_path, "tsmom") is None                               # three days apart: not over 3


def test_a_quiet_week_is_not_a_stop(tmp_path):
    # a rule without a trade since 12-01 while the collector closes other rules' trades
    ledger(tmp_path, ("P_pool0", "2026-12-01"), ("P_press10", "2026-12-27"))
    assert book(tmp_path, "P_pool0_10eur", "P3") is None and stopped.pumpfun(stopped.read(tmp_path, NOW)) is None
    # a book that did not trade writes its flat row a day
    journal(tmp_path, "btc_gated", *[f"2026-12-{d:02d}" for d in range(10, 28)])
    assert book(tmp_path, "btc_gated") is None
    # a book of single events writes a row only after one: its job alone decides
    journal(tmp_path, "weekend_fade", "2026-12-15")
    assert book(tmp_path, "weekend_fade") is None
    off(tmp_path, "paper-weekend-fade")
    assert book(tmp_path, "weekend_fade") == "2026-12-15"


def test_the_job_off_in_the_table(tmp_path):
    ledger(tmp_path, ("P_pool0", "2026-12-26"))
    journal(tmp_path, "eq1_hold_sp500_once", "2026-12-26")
    journal(tmp_path, "pumpfun_migration", "2026-12-26")
    journal(tmp_path, "tsmom", "2026-12-26")
    names = [("P_pool0_10eur", "P3"), ("eq1_hold_sp500_once", "EQ1"), ("pumpfun_migration", "forward"), ("tsmom", "forward")]
    assert [book(tmp_path, *n) for n in names] == [None] * 4
    off(tmp_path, "pumpfun-rt-realistic", "paper-etf-books", "pumpfun")
    assert [book(tmp_path, *n) for n in names] == ["2026-12-26"] * 3 + [None]


def test_the_owners_pause_while_the_rows_go_on(tmp_path):
    journal(tmp_path, "onchain_meme_trend_top", "2026-12-26", "2026-12-27")
    assert book(tmp_path, "onchain_meme_trend_top") is None
    write(tmp_path, "reports/forward/latest.json", {"books": [{"name": "onchain_meme_trend_top", "paused": "2026-12-01"}]})
    assert book(tmp_path, "onchain_meme_trend_top") == "2026-12-01"


def test_without_a_row_nothing_stopped_and_the_forward_report_stands_in(tmp_path):
    off(tmp_path, "paper-upbit-fade", "pumpfun-rt-realistic")
    assert book(tmp_path, "upbit_fade") is None and book(tmp_path, "P_x", "R2") is None and book(tmp_path, "tsmom") is None
    write(tmp_path, "reports/forward/latest.json", {"books": [{"name": "tsmom", "last": "2026-12-01"}]})
    assert book(tmp_path, "tsmom") == "2026-12-01"
    write(tmp_path, "factory/shadow/abc.csv", "date,net\n2026-11-29,0\n2026-11-30,0\n")
    s = stopped.read(tmp_path, NOW)
    assert stopped.shadow(s, "abc") == "2026-11-30" and stopped.shadow(s, "none") is None


@pytest.mark.parametrize("tail", [40, 41, 60, 10_000])
def test_the_end_of_a_big_ledger_is_enough(tmp_path, monkeypatch, tail):
    ledger(tmp_path, *[("P_pool0", f"2026-11-{d:02d}") for d in range(1, 29)], ("P_x", "2026-12-26"))
    monkeypatch.setattr(stopped, "TAIL", max(tail, 60))
    assert stopped.last_day(tmp_path / stopped.PF_LEDGER, tail=True) == "2026-12-26"
