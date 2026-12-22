"""The research catalog (lab.ops.catalog): the format checker, the gaps and the report with the books' live numbers."""

from __future__ import annotations

import json
from pathlib import Path

from lab.ops import catalog

OPS = Path(__file__).resolve().parents[2] / "ops"
DAY = 86_400_000


def _entry(**kw) -> dict:
    e = {"id": "spread", "kind": "study", "venue": "kraken", "title": "Kraken and Binance spread",
         "what": "Does the price gap between two exchanges ever pay for the fees?", "status": "failed",
         "verdict": "No: the gap was 2 to 9 bps against about 50 bps of fees.", "source": "research/lab/results/spread.md"}
    return {**e, **kw}


def _home(tmp_path, *names: str) -> Path:
    (tmp_path / "results").mkdir()
    for n in names:
        (tmp_path / "results" / f"{n}.md").write_text("# x\n")
    return tmp_path


def test_the_repository_catalog_follows_the_format():
    entries = catalog.load()
    assert catalog.check(entries) == [], "every catalog file follows the format"
    other = json.loads((catalog.CATALOG / "other.json").read_text(encoding="utf-8"))
    assert other and all(e["venue"] in ("other", "kraken") for e in other)


def test_the_checker_names_each_problem(tmp_path):
    home = _home(tmp_path, "spread")
    assert catalog.check([_entry(_file="other.json")], home) == []
    bad = [
        _entry(_file="a.json", title="x" * 41),
        _entry(_file="a.json", id="b", what="y" * 161),
        _entry(_file="a.json", id="c", kind="idea", venue="binance", status="great"),
        _entry(_file="a.json", id="d", source="research/lab/results/missing.md"),
        _entry(_file="a.json", id="e", source="research/lab/../../etc/passwd"),
        _entry(_file="a.json", id="e2", source="results/spread.md"),
        _entry(_file="a.json", id="f", verdict=""),
        _entry(_file="a.json", id="g", what="A \u2014 B"),
        _entry(_file="b.json", id="b"),
        _entry(_file="b.json", id="b", kind="book"),
        _entry(_file="a.json", id="h", extra=1),
        {"_file": "c.json", "_error": "not a list"},
    ]
    p = "\n".join(catalog.check(bad, home))
    assert p.count(" id b again") == 1, "a book may share its study's name"
    for want in ("title has 41 characters, at most 40", "what has 161 characters", "kind 'idea'", "venue 'binance'",
                 "status 'great'", "source research/lab/results/missing.md does not exist", "research/lab/../../etc/passwd does not exist",
                 "source results/spread.md does not start with research/lab/",
                 "verdict missing or empty", "what has a long dash", "study id b again (first in a.json)",
                 "unknown fields extra", "c.json[11] ?: not a list"):
        assert want in p, want


def test_load_reads_every_file_and_flags_broken_ones(tmp_path):
    (tmp_path / "a.json").write_text(json.dumps([_entry()]), encoding="utf-8")
    (tmp_path / "b.json").write_text("{", encoding="utf-8")
    (tmp_path / "c.json").write_text("{}", encoding="utf-8")
    rows = catalog.load(tmp_path)
    assert rows[0]["_file"] == "a.json" and rows[0]["id"] == "spread"
    assert [r.get("_error", "")[:8] for r in rows[1:]] == ["not JSON", "not a li"]


def test_gaps_count_a_prereg_as_covered_by_its_study():
    entries = [_entry(id="m4l", source="research/lab/results/m4l.md"), _entry(id="tsmom", kind="book", source="research/lab/results/x.md"),
               _entry(id="hlp", kind="study", source="research/lab/results/hlp_h2.md")]
    g = catalog.gaps(entries, ["m4l", "m4l_prereg", "m4l_run", "x", "lone_prereg", "other"], ["tsmom", "hlp"])
    assert "hlp" in g["books"], "a study of the same name does not cover the book"
    assert g == {"studies": ["lone_prereg", "other"], "books": ["hlp"]}


def _forward(gen_day: str = "2026-12-22") -> dict:
    t0 = catalog._day_ms("2026-12-01")
    return {
        "generated": f"{gen_day}T06:15:00Z",
        "generated_ms": catalog._day_ms(gen_day) + 6 * 3_600_000,
        "btc_gate": {"days": [{"day_ms": t0 + i * DAY, "close": 100.0 + i} for i in range(22)]},
        "books": [
            {"name": "tsmom", "label": "Momentum", "since": "2026-12-01", "last": "2026-12-21", "days": 20,
             "return_pct": 4.567, "max_dd_pct": 2.0, "status": "on_track", "sentence": "On track."},
            {"name": "old", "label": "Old book", "since": "2026-12-01", "last": "2026-12-10", "days": 9,
             "return_pct": -1.0, "status": "unknown", "sentence": ""},
            {"name": "eq1_x", "label": "eq1_x", "since": "2026-11-20", "last": "2026-11-30", "days": 10,
             "return_pct": 0.0, "paused": "2026-12-01", "status": "unknown", "sentence": ""},
        ],
    }


def test_btc_move_over_the_books_days():
    closes = [(catalog._day_ms("2026-12-01") + i * DAY, 100.0 + i) for i in range(22)]
    assert catalog.btc_move(closes, "2026-12-01", "2026-12-21") == 20.0
    assert catalog.btc_move(closes, "2026-11-20", "2026-12-21") is None, "the closes do not reach back"
    assert catalog.btc_move(closes, None, "2026-12-21") is None


def test_the_report_joins_the_live_numbers(tmp_path):
    now = catalog._day_ms("2026-12-22") + 7 * 3_600_000
    entries = [_entry(id="tsmom", kind="book", status="paper", title="Momentum, 20 coins", source="research/lab/results/m4l.md")]
    d = catalog.build(entries, _forward(), ["tsmom", "spread"], now)
    live = {r["id"]: r for r in d["live"]}
    assert live["tsmom"]["return_pct"] == 4.57 and live["tsmom"]["btc_pct"] == 20.0 and not live["tsmom"]["stale"]
    assert live["old"]["stale"] and not live["eq1_x"]["stale"], "a paused book is paused, not stale"
    assert live["eq1_x"]["btc_pct"] is None
    assert d["status"] == "watch" and "1 books have no new mark" in d["headline"]
    assert d["headline"].startswith("2 strategies on paper now, 1 paused")
    assert d["items"][0] == {"label": "Momentum, 20 coins", "value": "+4.6 %", "status": "ok",
                             "detail": "20 days on paper, BTC +20.0 %", "link": "study:m4l"}
    assert d["gaps"] == {"studies": ["tsmom", "spread"], "books": ["old", "eq1_x"]}, "a book does not cover a study of its name"
    assert d["forward_age_h"] == 1.0 and not d["forward_stale"]
    old = catalog.build(entries, _forward(), [], now + 3 * DAY)
    assert old["forward_stale"] and "The forward numbers are old." in old["headline"]
    none = catalog.build(entries, None, [], now)
    assert none["live"] == [] and none["forward_stale"] and "No forward report." in none["headline"]


def test_main_writes_the_report(tmp_path, monkeypatch, capsys):
    data = tmp_path / "data"
    (data / "reports" / "forward").mkdir(parents=True)
    (data / "reports" / "forward" / "latest.json").write_text(json.dumps(_forward()), encoding="utf-8")
    monkeypatch.setenv("PYTHIA_DATA", str(data))
    monkeypatch.delenv("PYTHIA_REPORTS", raising=False)
    assert catalog.main([]) == 0
    d = json.loads((data / "reports" / "catalog" / "latest.json").read_text(encoding="utf-8"))
    assert d["title"] == "Research catalog" and len(d["live"]) == 3
    assert not list((data / "reports" / "catalog").glob("20*")), "latest.json only, no dated copies"
    assert catalog.main(["--check"]) == 0
    out = capsys.readouterr().out
    assert "studies and" in out and "book without entry: old" in out


def test_the_job_is_in_the_table():
    from lab.ops import jobs
    j = jobs.load_table(OPS / "jobs.yaml").jobs["catalog"]
    assert j["command"] == "python -m lab.ops.catalog" and j["enabled"]
    assert j["resources"]["memory"] == "256m"
