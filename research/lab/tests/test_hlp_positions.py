"""HLP's positions per coin (lab.collect.hlp_positions, results/hlp_inventory_prereg.md) on made-up answers in the
source's format, no network: a normal run, a child that left, one that does not answer, an empty one, a 429, a cut answer,
an unread list, yesterday's slots, the report, the disk, the job table.

Run from research/lab:  python -m pytest tests/test_hlp_positions.py
"""

from __future__ import annotations

import io
import json
import random
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import polars as pl
import pytest

from lab import report
from lab.collect import hlp_positions as C
from lab.collect import pit
from lab.collect.hlp import HLP
from lab.ops import jobs, trial_audit

REPO_TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
RUN = datetime(2026, 12, 28, 10, 8, tzinfo=timezone.utc)
STEP = timedelta(minutes=15)
A, B, NEW = ("0x" + x * 20 for x in ("a1", "b2", "c3"))                     # made-up child vaults
PRICE = "71234.5"                                                            # in no report, health file or log
MIDS = {"BTC": PRICE, "kPEPE": "0.0123", "@1": "3.5", "#10": "0.5", "PURR/USDC": "0.1", "xyz:GOLD": "4000.0"}


def held(coin: str, size: str, notional: str = "1000.5") -> dict:
    return {"type": "oneWay", "position": {
        "coin": coin, "szi": size, "leverage": {"type": "cross", "value": 20}, "entryPx": PRICE, "positionValue": notional,
        "unrealizedPnl": "-61.8", "returnOnEquity": "0.1", "liquidationPx": None, "marginUsed": "50.0", "maxLeverage": 40,
        "cumFunding": {"allTime": "1.0", "sinceOpen": "1.0", "sinceChange": "1.0"}}}


@pytest.fixture(autouse=True)
def lake(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path / "free")
    monkeypatch.setattr(report, "REPORTS", tmp_path / "reports")
    monkeypatch.delenv("PYTHIA_RESULTS", raising=False)

    def no_net(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", no_net)
    return tmp_path


class Venue:
    """The info endpoint behind a clock of its own, answering with text. `kids` the list; `held` each account's positions;
    `text` an account's (or a type's) whole answer; `fail` the errors of the next requests (None: normally); `broken`
    accounts and types that always answer HTTP 500."""

    def __init__(self):
        self.t = RUN.timestamp()
        self.kids = [A, B]
        self.held = {A: [held("BTC", "-0.50000"), held("kPEPE", "120000")], B: [held("BTC", "1.25")]}
        self.text: dict[str, str] = {}
        self.fail: list[tuple[int, dict] | None] = []
        self.broken: set[str] = set()
        self.asked: list[str] = []
        self.at: list[float] = []

    def sleep(self, s):
        self.t += s

    def __call__(self, req, timeout):
        assert req.full_url == "https://api.hyperliquid.xyz/info" and req.get_method() == "POST"
        body = json.loads(req.data)
        what = body["user"] if body["type"] == "clearinghouseState" else body["type"]
        self.asked.append(what)
        self.at.append(self.t)
        f = self.fail.pop(0) if self.fail else (500, {}) if what in self.broken else None
        if f:
            raise urllib.error.HTTPError(req.full_url, f[0], "no", f[1], None)
        return io.BytesIO((self.text.get(what) or json.dumps(self.answer(what))).encode())

    def answer(self, what: str) -> dict:
        if what == "vaultDetails":
            return {"name": "HLP", "vaultAddress": HLP, "portfolio": [["day", {"pnlHistory": [[1, PRICE]]}]],
                    "relationship": {"type": "parent", "data": {"childAddresses": self.kids}}}
        if what == "allMids":
            return MIDS
        pos = self.held.get(what, [])
        m = {"accountValue": "5000.0" if pos else "0.0", "totalNtlPos": "2001.0" if pos else "0.0", "totalRawUsd": "0.0",
             "totalMarginUsed": "100.0" if pos else "0.0"}
        return {"marginSummary": m, "crossMarginSummary": m, "crossMaintenanceMarginUsed": "0.0", "withdrawable": "0.0",
                "assetPositions": pos, "time": int(self.t * 1000) - 400}


def run(v: Venue, at: datetime | None = None, args: list[str] | None = None) -> tuple[int, dict]:
    """main() at a time, and health.json after it."""
    if at is not None:
        v.t = at.timestamp()
    v.asked.clear()
    v.at.clear()
    with pytest.MonkeyPatch.context() as m:
        m.setattr(pit, "now_us", lambda: int(v.t * 1e6))
        code = C.main(args or [], C.Api(opener=v, sleep=v.sleep, clock=lambda: v.t))
    p = pit.FREE / "hlp_positions/health.json"
    return code, json.loads(p.read_text()) if p.exists() else {}


def table(name: str, day: str = "2026-12-28") -> pl.DataFrame:
    return C.stored(name, day)


def us(t: datetime) -> int:
    return int(t.timestamp() * 1e6)


def latest() -> dict:
    return json.loads((report.REPORTS / "hlp_positions/latest.json").read_text())


def fill(day: str, n: int, first: int = 0) -> None:
    """`n` full slots of a day without the venue."""
    lo = pit.us_of(C.date.fromisoformat(day))
    s = [lo + k * C.SLOT_US for k in range(first, first + n)]
    for t, rows in (("children", [{"ts_us": x, "slot_us": x, "address": a} for x in s for a in (A, B)]),
                    ("accounts", [{"ts_us": x, "slot_us": x, "address": a, "account_value": 1.0, "notional": 0.0,
                                   "margin_used": 0.0, "coins": 0} for x in s for a in (HLP, A, B)])):
        pit.append("hlp_positions", f"{t}/{day}", pit.stamp(pl.DataFrame(rows, schema=C.SCHEMA[t]), lo), C.KEYS[t])


# ---------------------------------------------------------------- a normal run

def test_a_normal_run_stores_the_list_the_accounts_the_positions_and_the_mids():
    v = Venue()
    code, doc = run(v)
    assert code == 0 and doc["errors"] == {} and "notes" not in doc
    assert v.asked == ["vaultDetails", "allMids", HLP, A, B]
    assert min(b - a for a, b in zip(v.at, v.at[1:])) >= C.D.PACE_S
    slot = us(datetime(2026, 12, 28, 10, 0, tzinfo=timezone.utc))
    assert sorted(table("children")["address"]) == [A, B]
    pos = table("positions").sort(["address", "coin"])
    assert pos.select("address", "coin", "size").rows() == [(A, "BTC", -0.5), (A, "kPEPE", 120000.0), (B, "BTC", 1.25)]
    assert pos.select("notional", "entry", "upnl", "leverage", "leverage_type").row(0) == (1000.5, 71234.5, -61.8, 20, "cross")
    acc = {r["address"]: r for r in table("accounts").iter_rows(named=True)}
    assert (acc[A]["account_value"], acc[A]["notional"], acc[A]["margin_used"], acc[A]["coins"]) == (5000, 2001, 100, 2)
    assert dict(table("mids").select("coin", "mid").iter_rows()) == {"BTC": 71234.5, "kPEPE": 0.0123}
    for t in C.KEYS:
        d = table(t)
        assert set(d["slot_us"]) == {slot} and not d["backfilled"].any() and (d["known_us"] >= d["ts_us"]).all()
        assert (d["known_us"] == d["collected_us"]).all()
    assert (table("accounts")["ts_us"] < table("accounts")["collected_us"]).all()       # the venue's own time


def test_a_stored_row_is_never_overwritten():
    v = Venue()
    run(v)
    before = {t: table(t) for t in C.KEYS}
    v.held[A] = [held("ETH", "9")]
    code, doc = run(v, RUN + timedelta(minutes=5))                                      # the same slot once more
    assert code == 0 and doc["errors"] == {} and v.asked == ["vaultDetails", "allMids"]
    assert all(table(t).equals(before[t]) for t in C.KEYS)
    run(v, RUN + STEP)
    assert table("positions").height == 3 + 2 and table("accounts").height == 6
    assert table("positions").filter(pl.col("slot_us") == before["accounts"]["slot_us"][0]).equals(before["positions"])


def test_a_second_run_in_a_slot_reads_only_what_the_first_one_lacks():
    v = Venue()
    v.broken = {B}
    code, doc = run(v)
    assert code == 0 and list(doc["errors"]) == [C.short(B)] and sorted(table("accounts")["address"]) == sorted([HLP, A])
    assert C.full_slots("2026-12-28") == set()
    v.broken = set()
    _, doc = run(v, RUN + timedelta(minutes=4))
    assert v.asked == ["vaultDetails", "allMids", B] and doc["errors"] == {} and len(C.full_slots("2026-12-28")) == 1


# ---------------------------------------------------------------- the children

def test_an_empty_child_is_stored_as_empty_and_is_no_error():
    v = Venue()
    v.held[B] = []
    _, doc = run(v)
    assert doc["errors"] == {} and "notes" not in doc
    acc = dict(table("accounts").select("address", "coins").iter_rows())
    assert acc == {HLP: 0, A: 2, B: 0} and set(table("positions")["address"]) == {A}
    assert len(C.full_slots("2026-12-28")) == 1


def test_a_child_that_left_the_list_is_asked_until_the_next_days_end():
    v = Venue()
    run(v)
    v.kids = [A]
    _, doc = run(v, RUN + timedelta(days=1))
    assert v.asked[-1] == B and doc["notes"]["left"].endswith(C.short(B)) and C.short(B) not in doc["errors"]
    assert B in set(table("accounts", "2026-12-29")["address"]) and set(table("children", "2026-12-29")["address"]) == {A}
    v.broken = {B}
    _, doc = run(v, RUN + timedelta(days=1) + STEP)                                     # known yesterday, no answer: red
    assert "HTTP Error 500" in doc["errors"][C.short(B)]
    _, doc = run(v, RUN + timedelta(days=2))
    assert B not in v.asked and C.short(B) not in doc["errors"] and "notes" not in doc


def test_a_new_child_is_read_at_once_and_noted():
    v = Venue()
    run(v)
    v.kids = [NEW, A, B]
    _, doc = run(v, RUN + STEP)
    assert NEW in v.asked and doc["errors"] == {} and doc["notes"] == {"new": f"new on HLP's list: {C.short(NEW)}"}
    _, doc = run(v, RUN + 2 * STEP)
    assert "notes" not in doc


@pytest.mark.parametrize("text", ['{"name": "HLP"}', '{"relationship": {"type": "parent", "data": {"childAddresses": []}}}',
                                  '{"relationship": {"type": "normal"}}', "null",
                                  '{"relationship": {"data": {"childAddresses": ["0x12"]}}}'])
def test_without_a_list_the_last_one_is_used_and_the_run_is_red(text):
    v = Venue()
    run(v)
    v.text["vaultDetails"] = text
    code, doc = run(v, RUN + STEP)
    assert code == 0 and list(doc["errors"]) == ["list"] and v.asked == ["vaultDetails", "allMids", HLP, A, B]
    assert table("accounts").height == 6 and table("children").height == 2
    assert len(C.full_slots("2026-12-28")) == 1                                         # a slot without its list is not there


# ---------------------------------------------------------------- 429, cut and odd answers

def test_a_429_waits_and_the_run_goes_on():
    v = Venue()
    v.fail = [None, None, None, (429, {"Retry-After": "75"})]
    code, doc = run(v)
    assert code == 0 and doc["errors"] == {} and v.asked == ["vaultDetails", "allMids", HLP, A, A, B]
    assert v.at[4] - v.at[3] >= 75 and len(C.full_slots("2026-12-28")) == 1


def test_the_third_429_gives_up_and_keeps_what_was_read():
    v = Venue()
    v.fail = [None, None, None, *[(429, {})] * 3]
    code, doc = run(v)
    assert code == 0 and v.asked == ["vaultDetails", "allMids", HLP, A, A, A]
    assert "429" in doc["errors"]["stopped"] and "2 accounts not read" in doc["errors"]["stopped"]
    assert table("accounts")["address"].to_list() == [HLP] and table("mids").height == 2
    _, doc = run(v, RUN + STEP)
    assert doc["errors"] == {}


def test_a_429_from_the_first_request_on_is_a_failed_run():
    v = Venue()
    v.fail = [(429, {})] * 3
    code, doc = run(v)
    assert code == 1 and "1 accounts not read" in doc["errors"]["stopped"]                # HLP: no child is known yet
    assert not (pit.FREE / "hlp_positions/accounts").exists() and doc["tables"]["accounts"]["last_ts_us"] is None


def test_a_long_wait_ends_the_run_before_the_next_one():
    v = Venue()
    v.fail = [None, None, None, (429, {"Retry-After": "590"})]
    code, doc = run(v)
    assert code == 0 and "8 minutes are up" in doc["errors"]["stopped"] and v.t - RUN.timestamp() <= C.RUN_MAX_S


def test_a_cut_answer_is_tried_again_then_left_out():
    v = Venue()
    whole = json.dumps(v.answer(A))
    v.text[A] = whole[:len(whole) // 2]
    code, doc = run(v)
    assert code == 0 and v.asked == ["vaultDetails", "allMids", HLP, A, A, A, B]
    assert list(doc["errors"]) == [C.short(A)] and set(table("positions")["address"]) == {B}
    assert set(table("accounts")["address"]) == {HLP, B}


def odd(**change) -> str:
    doc = Venue().answer(A)
    p = doc["assetPositions"][1]["position"]
    p.update(change)
    return json.dumps({**doc, "assetPositions": doc["assetPositions"]})


@pytest.mark.parametrize("text", ["null", "[]", "{}", '{"assetPositions": [], "time": 1}', odd(szi=None), odd(entryPx="NaN"),
                                  odd(leverage=None), odd(positionValue=f"x{PRICE}")])
def test_an_account_in_another_form_stores_nothing_of_it_and_shows_no_value(text, capsys):
    v = Venue()
    v.text[A] = text
    code, doc = run(v)
    assert code == 0 and doc["errors"] == {C.short(A): "ValueError: an account without its fields"}
    assert A not in set(table("positions")["address"]) | set(table("accounts")["address"])
    assert PRICE not in capsys.readouterr().out + json.dumps(doc)


@pytest.mark.parametrize("text", ["null", "[]", "{}", '{"@1": "2"}', '{"BTC": null}', '{"BTC": "inf"}'])
def test_unread_mids_are_red_and_the_accounts_are_still_read(text):
    v = Venue()
    v.text["allMids"] = text
    _, doc = run(v)
    assert list(doc["errors"]) == ["mids"] and table("accounts").height == 3 and table("mids").is_empty()


# ---------------------------------------------------------------- yesterday's slots

@pytest.mark.parametrize("n, red", [(96, False), (87, False), (86, True), (0, True)])
def test_under_ninety_percent_of_yesterdays_slots_is_red(n, red):
    fill("2026-12-26", 96)
    if n:
        fill("2026-12-27", n)
    _, doc = run(Venue())
    assert ("slots" in doc["errors"]) == red
    assert not red or doc["errors"]["slots"] == f"2026-12-27 {n} of 96 slots (under 90 %)"


def test_the_first_day_counts_from_its_first_slot():
    v = Venue()
    _, doc = run(v)
    assert doc["tables"]["accounts"]["slots_expected"] == 0
    fill("2026-12-28", 55, first=41)
    _, doc = run(v, RUN + timedelta(days=1))
    h = doc["tables"]["accounts"]
    assert (h["slots_yesterday"], h["slots_expected"]) == (56, 56) and doc["errors"] == {}


# ---------------------------------------------------------------- report and disk

def test_the_report_shows_counts_only_and_comes_once_a_day(capsys):
    fill("2026-12-27", 90)
    v = Venue()
    _, doc = run(v)
    d = latest()
    assert d["headline"].startswith("2026-12-27: 90 of 96 slots, 3 accounts, 0 coins held") and d["status"] == "ok"
    assert d["written"] == "2026-12-28" and d["days"][0]["missed"] == 6 and d["full_days"] == 1
    run(v, RUN + STEP)
    assert latest() == d                                                                # not again on the same day
    _, doc = run(v, RUN + timedelta(days=1))
    d = latest()
    assert d["days"][0]["day"] == "2026-12-28" and d["days"][0]["coins"] == 2 and d["days"][0]["slots"] == 2
    assert {r["account"]: r["coins at the end"] for r in d["accounts"]} == {"HLP": 0, C.short(A): 2, C.short(B): 1}
    assert d["status"] == "watch"
    text = (report.REPORTS / "hlp_positions/latest.md").read_text() + json.dumps(d) + json.dumps(doc) + capsys.readouterr().out
    for secret in (PRICE, "71,234", "0.0123", "61.8", "1000.5", "120000", "120,000", "1.25", "2001", "5000", "5,000", A, B):
        assert secret not in text


def test_the_report_of_the_first_day_and_of_an_empty_store():
    C.write_report(us(RUN))
    assert latest()["status"] == "watch"
    run(Venue(), RUN + timedelta(days=1), ["report"])
    v = Venue()
    (report.REPORTS / "hlp_positions/latest.json").unlink()
    run(v)
    assert latest()["headline"].startswith("2026-12-28: 1 of 1 slots, 3 accounts, 2 coins held")


def test_a_day_without_a_slot_is_in_the_report():
    fill("2026-12-26", 96)
    run(Venue())
    d = latest()
    assert [(r["day"], r["slots"], r["missed"]) for r in d["days"]] == [("2026-12-27", 0, 96), ("2026-12-26", 96, 0)]
    assert d["headline"].startswith("2026-12-27: 0 of 96") and d["status"] == "watch"


def test_the_worst_day_stays_under_the_budget_and_a_larger_one_is_named(monkeypatch):
    r, n = random.Random(7), 96 * 7 * 177                                               # every number new in every slot
    slot = [us(RUN) // pit.DAY_US * pit.DAY_US + i // (7 * 177) * C.SLOT_US for i in range(n)]
    df = pl.DataFrame({"ts_us": slot, "slot_us": slot, "address": [f"0x{i // 177 % 7:040x}" for i in range(n)],
                       "coin": [f"C{i % 177}" for i in range(n)], "size": [round(r.uniform(-1e4, 1e4), 2) for _ in range(n)],
                       "notional": [round(r.uniform(0, 1e5), 4) for _ in range(n)],
                       "entry": [round(r.uniform(0, 100), 4) for _ in range(n)],
                       "upnl": [round(r.uniform(-1e3, 1e3), 4) for _ in range(n)], "leverage": [20.0] * n,
                       "leverage_type": ["cross"] * n}, schema=C.SCHEMA["positions"])
    pit.append("hlp_positions", "positions/2026-12-28", pit.stamp(df, slot[-1]), C.KEYS["positions"])
    assert 1 < C.day_mb("2026-12-28") < C.BUDGET_MB - 0.5
    monkeypatch.setattr(C, "BUDGET_MB", 1.0)
    assert "over the 1 MB" in C.health({}, {}, us(RUN) + pit.DAY_US, dry=True)["notes"]["disk"]


def test_a_dry_run_writes_nothing():
    code, _ = run(Venue(), args=["--dry-run"])
    assert code == 0 and not pit.FREE.exists() and not report.REPORTS.exists()


# ---------------------------------------------------------------- the job table

def test_the_feed_row_through_the_job_table(lake):
    t = jobs.load_table(REPO_TABLE)
    feed = next(f for f in t.feeds if f["name"] == "hlp-positions")
    assert feed["status"] == "free/hlp_positions/health.json" and feed["job"] == "free-hlp-positions"
    t.data = lake
    v = Venue()

    def stamped(at: datetime) -> None:                                                  # write_health takes the real clock
        p = pit.FREE / "hlp_positions/health.json"
        p.write_text(json.dumps({**json.loads(p.read_text()), "at": at.strftime("%Y-%m-%dT%H:%M:%SZ")}))

    run(v)
    stamped(RUN)
    assert jobs.feed_check(t, feed, RUN + timedelta(minutes=44))[1]
    assert not jobs.feed_check(t, feed, RUN + timedelta(minutes=46))[1]
    v.broken = {B}
    run(v, RUN + STEP)
    stamped(RUN + STEP)
    _, ok, why = jobs.feed_check(t, feed, RUN + STEP)
    assert not ok and C.short(B) in why


def test_the_job_its_minutes_and_its_rows():
    t = jobs.load_table(REPO_TABLE)
    job = t.jobs["free-hlp-positions"]
    assert job["command"] == "python -m lab.collect.hlp_positions" and job["enabled"] and not job.get("env_file")
    assert "heavy" not in job["locks"] and C.RUN_MAX_S < jobs.parse_duration("10m") < 15 * 60
    mine, at = set(), RUN
    for _ in range(4):
        at = job["cron"].next_after(at)
        mine.add(at.minute)
    assert mine == {8, 23, 38, 53}
    day = datetime(2026, 12, 28, tzinfo=timezone.utc)                                   # a Monday
    for name in ("free-hyperliquid", "free-hip3", "free-hl-leaders", "free-hl-candles", "free-hlp", "free-perps-all",
                 "free-hl-perps-1d", "free-hl-perps-1h", "perps-books", "upbit-quotes", "hl-live-watch", "hl-live-send",
                 "hlp-live", "paper-upbit-fade", "paper-m4-hl-small", "paper-m4-hl-5x5", "paper-weekend-fade"):
        cron, x = t.jobs[name]["cron"], day - timedelta(minutes=1)
        while (x := cron.next_after(x)) and x < day + timedelta(days=1):
            assert x.minute not in mine, name
    ds = next(d for d in t.datasets if d["name"] == "hlp-positions")
    assert ds["path"] == "free/hlp_positions" and not ds.get("retention_days")
    assert C.BACKUP_LINE.strip("- ") == ds["path"]


def test_no_trial_is_declared():
    rows = [d for d in trial_audit.DECLARED if d[0] == "hlp_inventory"]
    assert len(rows) == 1 and rows[0][2] == 0 and trial_audit.quote_ok(rows[0][3], rows[0][4])
