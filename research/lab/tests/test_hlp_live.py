"""HLP executor (lab.paper.hlp_live) on fake answers: nothing without the setup, the target (ack, paper book, GO_FLAT,
10 USD before the judging day, the cap), deposits only above the pilot's allocation, the lock-up on withdrawal, micro
USD in the action, a signature the API wallet's address recovers, the dry run sends nothing; the job in the table.

Run from research/lab:  python -m pytest tests/test_hlp_live.py
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lab.paper import hl_live as hl, hlp_live as hx

KEY = "0x" + "11" * 32
ADDR = "0x" + "ab" * 20
DEC17 = 1_797_465_600_000           # 2026-12-17 00:00 UTC
DEC05 = 1_796_428_800_000           # 2026-12-05 00:00 UTC
TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"


@pytest.fixture
def setup(tmp_path, monkeypatch):
    live = tmp_path / "hl-live"
    live.mkdir()
    (live / "agent.key").write_text(KEY)
    (live / "hl-live.env").write_text(f"HL_LIVE_ADDRESS={ADDR}\nHL_LIVE_AGENT_KEY_FILE={live / 'agent.key'}\n")
    (live / "hlp.ack").write_text("I accept that I can lose all of it\ndate=2026-12-01\nusd: 57\n")
    (live / "hl-pilot.ack").write_text("I accept that I can lose all of it\nbook: m4_hl_5x5\nusd: 108\n2026-12-01\n")
    monkeypatch.setattr(hl, "HL_DIR", live)
    monkeypatch.setattr(hl, "PILOT_FILE", live / "hl-pilot.ack")
    data = tmp_path / "data"
    (data / "paper" / "hlp").mkdir(parents=True)
    (data / "paper" / "hlp" / "latest.json").write_text(json.dumps({"state": {"status": "in"}}))
    return {"live": live, "data": data}


def fetcher(value=180.0, withdrawable=170.0, equity=0.0):
    def f(body):
        if body["type"] == "clearinghouseState":
            return {"marginSummary": {"accountValue": str(value)}, "withdrawable": str(withdrawable)}
        return [{"vaultAddress": hx.HLP, "equity": str(equity)}] if equity else []
    return f


def test_nothing_without_env(tmp_path, monkeypatch):
    monkeypatch.setattr(hl, "HL_DIR", tmp_path)
    assert "nothing to do" in hx.run(tmp_path, DEC17)["done"]


def test_target_rules():
    assert hx.target(57, "in", False, "2026-12-05") == (10, "test round trip")
    assert hx.target(57, "in", False, "2026-12-16")[0] == 57
    assert hx.target(500, "in", False, "2026-12-20")[0] == hx.MAX_USD
    assert hx.target(57, "exiting", False, "2026-12-20")[0] == 0
    assert hx.target(57, "in", True, "2026-12-20")[0] == 0
    assert hx.target(None, "in", False, "2026-12-20")[0] == 0


def test_deposit_above_the_pilot_only(setup):
    sent = []
    r = hx.run(setup["data"], DEC17, fetch=fetcher(value=170.0), post=lambda p: sent.append(p) or {"status": "ok"},
               card=lambda c: None)
    assert r["plan"] == "deposit" and r["usd"] == 57.0 and r["pilot_reserve"] == 108
    a = sent[0]["action"]
    assert a == {"type": "vaultTransfer", "vaultAddress": hx.HLP, "isDeposit": True, "usd": 57_000_000}
    digest = hl.l1_digest(hl.phantom_agent(hl.action_hash(a, sent[0]["nonce"], None, None)))
    assert hl.address_of(hl.recover(digest, sent[0]["signature"])) == hl.address_of(hl._mul(int(KEY, 16)))
    flows = [json.loads(x) for x in (setup["data"] / "live" / "flows.jsonl").read_text().splitlines()]
    assert flows == [{"ts_ms": DEC17, "usd": -57.0, "by": "hlp_live"}]
    assert hx.plan(57, 0, 140, 140, 108, None, DEC17)[1] == 27.0           # 140 - 108 - 5: only what is above
    r = hx.run(setup["data"], DEC17 + 1000, fetch=fetcher(value=115.0), post=lambda p: sent.append(p),
               card=lambda c: None)
    assert r["plan"] == "hold" and "pilot" in r["why"] and len(sent) == 1  # 2 USD room: below MIN_TRANSFER


def test_test_round_trip_and_lockup(setup):
    sent = []
    post = lambda p: sent.append(p) or {"status": "ok"}             # noqa: E731
    r = hx.run(setup["data"], DEC05, fetch=fetcher(), post=post, card=lambda c: None)
    assert r["plan"] == "deposit" and r["usd"] == 10.0
    (setup["live"] / "hlp.ack").unlink()                            # the owner wants out
    r = hx.run(setup["data"], DEC05 + 3_600_000, fetch=fetcher(equity=10.0), post=post, card=lambda c: None)
    assert r["plan"] == "hold" and "lock-up" in r["why"]
    r = hx.run(setup["data"], DEC05 + 4 * 86_400_000 + 1, fetch=fetcher(equity=10.02), post=post, card=lambda c: None)
    assert r["plan"] == "withdraw" and sent[-1]["action"]["isDeposit"] is False and sent[-1]["action"]["usd"] == 10_020_000


def test_dry_run_sends_nothing(setup):
    sent = []
    r = hx.run(setup["data"], DEC17, fetch=fetcher(), post=lambda p: sent.append(p), dry=True)
    assert r["plan"] == "deposit" and not sent and not (setup["data"] / "paper" / "hlp" / "live").exists()
    assert not (setup["data"] / "live").exists()


def test_job_in_the_table():
    t = TABLE.read_text(encoding="utf-8")
    assert "name: hlp-live" in t and "python -m lab.paper.hlp_live" in t
    job = t[t.index("name: hlp-live"):t.index("name: hlp-live") + 700]
    assert "/etc/pythia/hl-live:/hl-live:ro" in job and "hl-wallet" not in job
