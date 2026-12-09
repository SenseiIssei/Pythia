"""The owner's reports carry everything that runs (2026-12-09): the Hyperliquid pilot and the new paper books in the
morning briefing, every running book in Discord's table (the newest first, paused ones out), the younger books in the
Monday overview, and both weekly cards with the alert env.

Run from research/lab:  python -m pytest tests/test_report_gaps.py
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from lab.ops import briefing, discord_feed, i18n, notify, overview

NOW = int(datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc).timestamp() * 1000)
TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
BOOKS = [{"name": "tsmom", "label": "Momentum, 20 coins", "since": "2026-10-06", "return_pct": -6.8, "days": 59,
          "status": "on_track"},
         {"name": "eq1_hold_world_once", "label": "eq1_hold_world_once", "since": "2026-11-30", "return_pct": 0.0,
          "days": 22, "status": "unknown", "paused": "2026-12-01"},
         {"name": "hlp", "label": "hlp", "since": "2026-12-02", "return_pct": 0.07, "days": 8, "status": "unknown"},
         {"name": "weekend_fade", "label": "weekend_fade", "since": "2026-12-14", "return_pct": None, "days": 0,
          "status": "early"}]


def put(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d), encoding="utf-8")


@pytest.fixture()
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHIA_DATA", str(tmp_path))
    monkeypatch.delenv("PYTHIA_REPORTS", raising=False)
    return tmp_path


def pilot(root, value=153.39, stopped=False, age_h=0.5):
    d = root / "paper" / "m4_hl_5x5" / "live"
    put(d / "state.json", {"start_usd": 157.2, "stopped": stopped})
    put(d / "reconcile.json", {"value": value, "positions": {f"C{i}": 1.0 for i in range(10)}})
    at = NOW / 1000 - age_h * 3600
    os.utime(d / "reconcile.json", (at, at))
    return briefing.pilot_state(NOW)


def card(p, lang="de"):
    return briefing.real_money_card([], None, [], NOW, 160.0, lang, p)[0]


def test_the_pilot_is_in_the_real_money_card(root):
    assert briefing.pilot_state(NOW) is None and card(None).emoji == "⚪"
    c = card(pilot(root))
    text = c.render("telegram", "de")
    assert "M4 auf Hyperliquid" in text and "153,39" in text and "157,20" in text and "10 Positionen" in text
    assert c.emoji == "🔴", "below its start"
    assert card(pilot(root, value=160.0)).emoji == "🟢"
    assert "M4 on Hyperliquid" in card(pilot(root), "en").render("telegram", "en")
    assert pilot(root, value=0.0) is None, "no money on the account, no row"


def test_a_stopped_or_silent_pilot_is_said(root):
    c = card(pilot(root, stopped=True))
    assert c.emoji == "🛑" and "gestoppt" in c.render("telegram", "de")
    c = card(pilot(root, age_h=5))
    assert c.emoji == "🛑" and "kein frischer Stand" in c.render("telegram", "de")


def test_new_books_by_name_and_paused_ones_counted_apart():
    parts, _, _ = briefing.paper_section(None, {"books": BOOKS}, None, {}, NOW, "de")
    text = "\n".join(f"{p.lead} {p.text}" for p in parts)
    assert "Neue Papierbücher Rohstoff-Wochenende · HLP-Tresor +0,1 %" in text
    assert "4 Papierbücher" in text and "1 ⏸ pausiert" in text
    assert "Momentum" not in text and "eq1" not in text
    old, _, _ = briefing.paper_section(None, {"books": BOOKS[:1]}, None, {}, NOW, "de")
    assert len(old) == 1, "no line without a new book"


def test_discord_lists_every_running_book_newest_first():
    many = BOOKS + [{"name": f"b{i}", "label": f"A fairly long book name {i}", "since": "2026-10-20", "days": 50,
                     "return_pct": -12.3, "status": "on_track"} for i in range(35)]
    c = discord_feed.forward_card({"books": many, "generated": "2026-12-10", "headline": "x"}, "de")
    rows = c.parts[0].rows
    assert [r[0] for r in rows[:2]] == ["Rohstoff-Wochenende", "HLP-Tresor"] and len(rows) == 38
    assert not any("eq1" in r[0] for r in rows)
    body = notify.discord_embed(c, "de")["description"]
    assert len(body) <= notify.DISCORD_DESC_LIMIT and "A fairly long book na" in body and not body.endswith("…")


def test_book_names_in_both_languages():
    assert notify.book_name({"name": "x", "label": "EXPERIMENT: BTC only"}, "de") == "BTC only"
    en = {k for k in i18n.CATALOG["en"] if k.startswith("book_")}
    assert en and en == {k for k in i18n.CATALOG["de"] if k.startswith("book_")}


def test_the_overview_names_the_younger_books(root):
    put(root / "paper/stinkbid_cb/latest.json", {"row": {"equity_usd_intro": 89.91, "closed": 13, "open": 0}})
    put(root / "paper/stinkbid_f2/latest.json", {"row": {"equity_usd": 510.0, "closed": 0, "open": 0}})
    put(root / "paper/weekend_fade/latest.json", {"row": None})
    t = overview.run(root, now=NOW, write=False)["text"]
    assert "C1 Stink-Bids Coinbase:** 89.91 USD, 13 geschlossen" in t and "F2 Stink-Bids 17 Coins:** 510.00 USD" in t
    assert "R3 Rohstoff-Wochenende" not in t, "nothing before its first row"


def test_the_overview_follows_idea_11(root):
    assert "wartet auf den ersten Handel" in overview.light_shorts(root).text
    put(root / "exec/light_shorts_paper/state.json", {"stopped": None, "marks": [
        {"day": "2026-12-31", "held": {"AAA": 1, "BBB": 2}, "value": 503.2}, {"day": "2027-01-29", "held": {"AAA": 1}}]})
    t = overview.light_shorts(root).text
    assert "2 Monatsumbauten, zuletzt 2027-01-29, 1 Aktien" in t and "503.20 von 500 USD" in t and "gestoppt" not in t


def test_both_weekly_cards_have_the_alert_env():
    jobs = {j["name"]: j for j in yaml.safe_load(TABLE.read_text(encoding="utf-8"))["jobs"]}
    for name in ("overview", "weekly-page"):
        assert jobs[name]["env_file"] == jobs["hl-live-send"]["env_file"] == ["/etc/pythia/alerts.env",
                                                                             "/etc/pythia/discord.env?"]
