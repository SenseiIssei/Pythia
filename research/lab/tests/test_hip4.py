"""Hyperliquid's daily outcome markets (lab.collect.hip4, results/hip4_collector_prereg.md) on made-up answers in the
source's format, no network: a normal day, a contract that settles between two runs, a trade gap, a 429, an empty book,
odd answers, the health rule, the report, the job table.

Run from research/lab:  python -m pytest tests/test_hip4.py
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import polars as pl
import pytest

from lab import report
from lab.collect import hip4 as C
from lab.collect import pit
from lab.ops import jobs, trial_audit

REPO_TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
RUN = datetime(2026, 12, 28, 10, 4, tzinfo=timezone.utc)
STEP = timedelta(minutes=5)
END = datetime(2026, 12, 29, 6, 0, tzinfo=timezone.utc)
DAY = "2026-12-29"                                                           # the expiry day of the first contracts
IDS = {"BTC": 700, "ETH": 701, "SOL": 702, "HYPE": 703}
TARGET, MARK, PX = "43210.5", "43333.25", "0.7317"                           # in no report, health file or log
FULL = ["outcomeMeta", "metaAndAssetCtxs", *(f"{t} #{i}0" for i in IDS.values() for t in ("l2Book", "recentTrades"))]
LIGHT = [f"recentTrades #{i}0" for i in IDS.values()]


def us(t: datetime) -> int:
    return int(t.timestamp() * 1e6)


def listed(outcome: int, coin: str, end: datetime = END, **change) -> dict:
    d = {"class": "priceBinary", "underlying": coin, "expiry": end.strftime("%Y%m%d-%H%M"), "targetPrice": TARGET,
         "period": "1d", **change}
    return {"outcome": outcome, "name": "Recurring", "description": "|".join(f"{k}:{v}" for k, v in d.items()),
            "sideSpecs": [{"name": "Yes"}, {"name": "No"}], "quoteToken": "USDC"}


OTHERS = [                                                                   # what the registration leaves out
    {"outcome": 1, "name": "template:sportsContestWinner", "description": "participant:A Team", "venue": "out",
     "sideSpecs": [{"name": "Yes"}, {"name": "No"}], "quoteToken": "USDC", "deployerFeeScale": "1.0"},
    {"outcome": 2, "name": "template:binaryPrice", "description": "perp:BTC|seconds:60|threshold:1|time:20261229-0600",
     "venue": "skew", "sideSpecs": [{"name": "template:Yes"}, {"name": "template:No"}], "quoteToken": "USDC"},
    {"outcome": 3, "name": "Recurring Named Outcome", "description": "index:0", "sideSpecs": [{"name": "Yes"}],
     "quoteToken": "USDC"},
    listed(4, "BTC", period="15m"), listed(5, "DOGE"), {**listed(6, "BTC"), "venue": "fox"}]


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
    """The info endpoint behind a clock of its own. `list` the contracts, `tape` each one's trades [(tid, time in s)], `done`
    the settled ones {outcome: (fraction, price)}; `text` a request's whole answer; `fail` the errors of the next requests
    (None: normally); `broken` requests that always answer HTTP 500."""

    def __init__(self):
        self.t = RUN.timestamp()
        self.list = [*OTHERS, *(listed(i, c) for c, i in IDS.items())]
        self.tape = {i: [(i * 1000 + k, RUN.timestamp() - 3600 + 60 * k) for k in range(3)] for i in IDS.values()}
        self.done: dict[int, tuple[str, str]] = {}
        self.text: dict[str, str] = {}
        self.fail: list[tuple[int, dict] | None] = []
        self.broken: set[str] = set()
        self.asked: list[str] = []
        self.at: list[float] = []

    def sleep(self, s):
        self.t += s

    def trade(self, outcome: int, n: int) -> None:
        """`n` more trades, one a second, the newest a second ago."""
        k = len(self.tape[outcome])
        self.tape[outcome] += [(outcome * 1000 + k + j, self.t - n + j) for j in range(n)]

    def __call__(self, req, timeout):
        assert req.full_url == "https://api.hyperliquid.xyz/info" and req.get_method() == "POST"
        body = json.loads(req.data)
        assert set(body) <= {"type", "coin", "outcome"}                                 # nothing about an account
        what = " ".join(str(v) for v in body.values())
        self.asked.append(what)
        self.at.append(self.t)
        f = self.fail.pop(0) if self.fail else (500, {}) if what in self.broken else None
        if f:
            raise urllib.error.HTTPError(req.full_url, f[0], "no", f[1], None)
        return io.BytesIO((self.text.get(what) or json.dumps(self.answer(**body))).encode())

    def answer(self, type: str, coin: str = "", outcome: int = 0):
        if type == "outcomeMeta":
            return {"outcomes": self.list, "questions": [], "deployers": [], "feeScale": "1.0"}
        if type == "metaAndAssetCtxs":
            names = ["DOGE", *IDS]
            return [{"universe": [{"name": n} for n in names]},
                    [{"markPx": MARK, "midPx": MARK, "oraclePx": MARK, "funding": "0.1"} for _ in names]]
        if type == "settledOutcome":
            if outcome not in self.done:
                return None
            f, px = self.done[outcome]
            return {"spec": {"outcome": outcome}, "settleFraction": f, "details": f"price:{px}"}
        if type == "l2Book":
            return {"coin": coin, "time": int(self.t * 1000) - 300, "levels": [
                [{"px": PX, "sz": "50.0", "n": 1}, {"px": "0.7", "sz": "20.0", "n": 3}],
                [{"px": "0.7467", "sz": "10.0", "n": 2}]]}
        tape = sorted(self.tape[int(coin[1:-1])], key=lambda x: -x[1])
        return [{"coin": coin, "side": "B", "px": PX, "sz": "5.0", "time": int(t * 1000), "hash": "0xfeed", "tid": i,
                 "users": ["0xbeef", "0xcafe"]} for i, t in tape if t <= self.t][:C.NEWEST]


def run(v: Venue, at: datetime | None = None, args: list[str] | None = None) -> tuple[int, dict]:
    """main() at a time, and health.json after it."""
    if at is not None:
        v.t = at.timestamp()
    v.asked.clear()
    v.at.clear()
    with pytest.MonkeyPatch.context() as m:
        m.setattr(pit, "now_us", lambda: int(v.t * 1e6))
        code = C.main(args or [], C.Api(opener=v, sleep=v.sleep, clock=lambda: v.t))
    p = pit.FREE / "hip4/health.json"
    return code, json.loads(p.read_text()) if p.exists() else {}


def latest() -> dict:
    return json.loads((report.REPORTS / "hip4/latest.json").read_text())


def reads(outcome: int, day: str = DAY) -> list[bool]:
    return C.stored("reads", day).filter(pl.col("outcome") == outcome).sort("ts_us")["gap"].to_list()


# ---------------------------------------------------------------- a normal day

def test_a_run_stores_the_books_the_marks_the_trades_and_only_the_daily_binaries():
    v = Venue()
    code, doc = run(v)
    assert code == 0 and doc["errors"] == {} and "notes" not in doc and v.asked == FULL
    assert min(b - a for a, b in zip(v.at, v.at[1:])) >= C.D.PACE_S
    known = C.stored("contracts")
    assert dict(known.select("coin", "outcome").iter_rows()) == IDS
    assert set(known["expiry_us"]) == {us(END)} and set(known["target"]) == {43210.5} and set(known["quote"]) == {"USDC"}
    b = C.stored("books", DAY).row(0, named=True)
    assert (b["bid_px"], b["bid_sz"], b["bid_n"]) == ([0.7317, 0.7], [50, 20], [1, 3]) and b["ask_px"] == [0.7467]
    assert (b["mark"], b["mid"], b["oracle"], b["target"], b["expiry_us"]) == (43333.25,) * 3 + (43210.5, us(END))
    assert b["slot_us"] == us(RUN - timedelta(minutes=4)) and 0 < b["ts_us"] - b["perp_us"] < 60e6
    t = C.stored("trades", DAY)
    assert t.height == 12 and set(t.columns) == {*C.SCHEMA["trades"], *pit.PIT}          # no address, no hash
    for df in (known, C.stored("books", DAY), t, C.stored("reads", DAY)):
        assert (df["known_us"] == df["collected_us"]).all() and not df["backfilled"].any()


def test_the_runs_between_ask_only_the_trades_and_store_none_twice():
    v = Venue()
    run(v)
    books = C.stored("books", DAY)
    v.t = (RUN + STEP).timestamp()
    v.trade(700, 4)
    _, doc = run(v, RUN + STEP)
    assert v.asked == LIGHT and doc["errors"] == {} and C.stored("books", DAY).equals(books)
    t = C.stored("trades", DAY)
    assert t.height == 16 and t["tid"].n_unique() == 16
    assert C.stored("reads", DAY).filter(pl.col("outcome") == 700).sort("ts_us")["new"].to_list() == [3, 4]
    run(v, RUN + 2 * STEP)
    assert v.asked == LIGHT
    run(v, RUN + 3 * STEP)
    assert v.asked == FULL and C.stored("books", DAY).height == 8


def test_a_whole_day_has_its_snapshots_and_stays_far_under_the_budget():
    v = Venue()
    begin = END - timedelta(days=1)
    v.tape = {i: [(i * 1000 + k, begin.timestamp() + 60 * k) for k in range(1, 9)] for i in IDS.values()}
    at = begin + timedelta(minutes=4)
    while at < END:
        code, doc = run(v, at)
        assert code == 0 and doc["errors"] == {}
        at += 3 * STEP
    assert C.stored("books", DAY).height == 4 * 96 and C.stored("trades", DAY).height == 32
    assert not C.stored("reads", DAY)["gap"].any() and C.day_mb(DAY) < 1
    v.done = {i: ("1.0", "43400.5") for i in IDS.values()}
    v.list = [listed(i + 10, c, END + timedelta(days=1)) for c, i in IDS.items()]
    v.tape |= {i + 10: [] for i in IDS.values()}
    run(v, END + timedelta(minutes=4))
    run(v, END + timedelta(minutes=64))
    d = latest()
    assert (d["usable"], d["full_days"], d["status"]) == (4, 1, "ok")
    assert {k: d["days"][1][k] for k in ("day", "contracts", "settled", "snapshots", "slots", "trades", "gaps",
                                         "spread, cents")} == {
        "day": DAY, "contracts": 4, "settled": 4, "snapshots": 384, "slots": 384, "trades": 32, "gaps": 0,
        "spread, cents": "1.50"}


def test_the_option_surface_is_named_by_its_time_not_copied():
    s = pl.DataFrame({"currency": ["BTC", "ETH", "BTC", "BTC"], "atm_7": [0.5] * 4,
                      "ts_us": [us(RUN) - k * 60_000_000 for k in (70, 70, 10, -10)]})
    pit.append("deribit", "surface", s.with_columns(collected_us="ts_us", known_us="ts_us", backfilled=False),
               ["currency", "ts_us"])
    run(Venue())
    got = dict(C.stored("books", DAY).select("coin", "surface_us").iter_rows())
    assert got == {"BTC": us(RUN) - 600_000_000, "ETH": us(RUN) - 4_200_000_000, "SOL": None, "HYPE": None}


# ---------------------------------------------------------------- settlement

def rolled(v: Venue) -> None:
    """The next day's contracts replace the expired ones, whose book and trades are gone."""
    v.list = [*OTHERS, *(listed(i + 10, c, END + timedelta(days=1)) for c, i in IDS.items())]
    v.tape |= {i + 10: [] for i in IDS.values()}
    v.text |= {f"l2Book #{i}0": "null" for i in IDS.values()}
    v.broken = {f"recentTrades #{i}0" for i in IDS.values()}


def test_a_contract_that_settles_between_two_runs_gets_its_outcome_once():
    v = Venue()
    run(v, END - timedelta(minutes=1))
    rolled(v)
    v.done = {700: ("1.0", "43300.5"), 701: ("0.0", "43100.5"), 702: ("1.0", TARGET)}      # HYPE is late
    code, doc = run(v, END + timedelta(minutes=4))
    assert code == 0 and doc["errors"] == {} and "notes" not in doc
    assert v.asked[-4:] == [f"settledOutcome {i}" for i in IDS.values()] and len(v.asked) == 14
    out = C.stored("outcomes")
    assert out.select("outcome", "settle_fraction", "settle_price").rows() == [
        (700, 1.0, 43300.5), (701, 0.0, 43100.5), (702, 1.0, 43210.5)] and set(out["ts_us"]) == {us(END)}
    assert not set(v.asked) & {f"l2Book #{i}0" for i in IDS.values()}
    assert C.stored("books", "2026-12-30").height == 4 and set(C.stored("books", DAY)["outcome"]) == set(IDS.values())
    v.done = {**{i: ("0.0", "1.5") for i in IDS.values()}, 703: ("1.0", "43299.5")}
    run(v, END + timedelta(minutes=9))
    assert v.asked[4:] == ["settledOutcome 703"]
    assert C.stored("outcomes").head(3).equals(out) and C.stored("outcomes").height == 4
    run(v, END + timedelta(minutes=14))
    assert len(v.asked) == 4                                                            # nothing left to ask


def test_a_late_outcome_is_red_after_24_hours_and_asked_for_7_days():
    v = Venue()
    run(v, END - timedelta(minutes=1))
    rolled(v)
    v.list = [*OTHERS, *(listed(i + 10, c, END + timedelta(days=9)) for c, i in IDS.items())]
    _, doc = run(v, END + timedelta(hours=23, minutes=59))
    assert "outcomes" not in doc["errors"]
    _, doc = run(v, END + timedelta(hours=24, minutes=4))
    assert doc["errors"]["outcomes"] == "4 contracts without an outcome after 24 hours, the oldest 700"
    _, doc = run(v, END + timedelta(days=7, minutes=4))
    assert "outcomes" not in doc["errors"] and not any("settledOutcome" in a for a in v.asked)


def test_an_outcome_that_does_not_fit_its_price_is_stored_as_given_and_noted():
    v = Venue()
    run(v, END - timedelta(minutes=1))
    rolled(v)
    v.done = {i: ("0.0", "43300.5") for i in IDS.values()}
    _, doc = run(v, END + timedelta(minutes=4))
    assert "do not agree" in doc["notes"]["BTC outcome"] and "43300" not in json.dumps(doc)
    assert C.stored("outcomes")["settle_fraction"].to_list() == [0.0] * 4


# ---------------------------------------------------------------- trade gaps

def test_a_read_that_does_not_reach_back_is_a_gap_with_its_ends():
    v = Venue()
    run(v)
    old = max(t for _, t in v.tape[700])
    v.t = (RUN + STEP).timestamp()
    v.trade(700, 12)
    v.trade(701, 9)                                                                     # 9 new and one known: no gap
    _, doc = run(v, RUN + STEP)
    assert doc["errors"] == {} and list(doc["notes"]) == ["BTC gap"] and doc["tables"]["reads"]["trade_gaps"] == 1
    r = C.stored("reads", DAY).filter(pl.col("gap")).row(0, named=True)
    first = min(t for _, t in v.tape[700][-10:])
    assert (r["outcome"], r["returned"], r["new"]) == (700, 10, 10)
    assert abs(r["gap_from_us"] - old * 1e6) < 1000 and abs(r["gap_to_us"] - first * 1e6) < 1000
    assert reads(701) == [False, False]
    run(v, RUN + 2 * STEP)
    assert reads(700) == [False, True, False]                                           # whole again from here on


def test_the_first_read_of_a_contract_is_whole_only_with_fewer_trades_than_an_answer_holds():
    v = Venue()
    v.trade(700, 7)
    v.tape[701] = []
    v.trade(702, 6)
    run(v)
    assert [reads(i) for i in IDS.values()] == [[True], [False], [False], [False]]
    r = C.stored("reads", DAY).filter(pl.col("outcome") == 700).row(0, named=True)
    assert r["gap_from_us"] == us(END - timedelta(days=1))
    v.t = (RUN + STEP).timestamp()
    v.trade(701, 10)
    run(v, RUN + STEP)
    assert reads(701) == [False, True]


def test_an_answer_without_the_stored_trades_is_a_gap():
    v = Venue()
    run(v)
    v.text["recentTrades #7000"] = "[]"
    run(v, RUN + STEP)
    assert reads(700) == [False, True]


def test_a_run_killed_before_its_trades_leaves_a_gap_or_reads_them_again(monkeypatch):
    v, append = Venue(), pit.append

    def killed(source, table, *a, **k):
        if table.startswith("trades"):
            raise KeyboardInterrupt
        return append(source, table, *a, **k)

    monkeypatch.setattr(pit, "append", killed)
    with pytest.raises(KeyboardInterrupt):
        run(v)
    monkeypatch.setattr(pit, "append", append)
    assert C.stored("trades", DAY).is_empty() and C.stored("reads", DAY).height == 4
    v.t = (RUN + STEP).timestamp()
    v.trade(700, 9)
    run(v, RUN + STEP)
    assert reads(700) == [False, True] and reads(701) == [False, False] and C.stored("trades", DAY).height == 10 + 9


# ---------------------------------------------------------------- 429, empty and odd answers

def test_a_429_waits_and_the_run_goes_on():
    v = Venue()
    v.fail = [None, None, None, (429, {"Retry-After": "75"})]
    code, doc = run(v)
    assert code == 0 and doc["errors"] == {} and "notes" not in doc
    assert v.asked == [*FULL[:4], *FULL[3:]] and v.at[4] - v.at[3] >= 75


def test_the_third_429_ends_the_run_keeps_what_was_read_and_the_next_run_reads_the_rest():
    v = Venue()
    v.fail = [None] * 4 + [(429, {})] * 3
    code, doc = run(v)
    assert code == 0 and doc["errors"] == {} and "429" in doc["notes"]["stopped"]
    assert v.t - RUN.timestamp() <= C.RUN_MAX_S
    assert C.stored("books", DAY)["outcome"].to_list() == [700] == C.stored("reads", DAY)["outcome"].to_list()
    run(v, RUN + STEP)
    assert v.asked == ["outcomeMeta", "metaAndAssetCtxs", LIGHT[0], *FULL[4:]]
    assert C.stored("books", DAY).height == 4 and C.stored("books", DAY)["slot_us"].n_unique() == 1


def test_a_429_from_the_first_request_on_is_a_failed_run():
    v = Venue()
    v.fail = [(429, {})] * 3
    code, doc = run(v)
    assert code == 1 and "429" in doc["notes"]["stopped"] and "BTC, ETH, SOL, HYPE" in doc["errors"]["list"]
    assert doc["tables"]["books"]["last_ts_us"] is None


@pytest.mark.parametrize("levels, n", [([[], []], 0), ([[], [{"px": "0.01", "sz": "5", "n": 1}]], 1)])
def test_an_empty_book_is_stored_as_empty_and_is_no_error(levels, n):
    v = Venue()
    v.text["l2Book #7000"] = json.dumps({"coin": "#7000", "time": int(v.t * 1000), "levels": levels})
    code, doc = run(v)
    assert code == 0 and doc["errors"] == {} and list(doc["notes"]) == ["BTC one side"]
    b = C.stored("books", DAY).filter(pl.col("outcome") == 700).row(0, named=True)
    assert b["bid_px"] == [] and len(b["ask_px"]) == n and b["mark"] == 43333.25
    row = next(r for r in latest()["coins"] if r["coin"] == "BTC")
    assert row["snapshots"] == 1 and row["spread, cents"] == "-"


@pytest.mark.parametrize("text", ["null", "[]", "{}", '{"coin": "#7010", "time": 1, "levels": [[], []]}',
                                  '{"coin": "#7000", "time": 1, "levels": [[{"px": "NaN", "sz": "1", "n": 1}], []]}',
                                  '{"coin": "#7000", "time": 1, "levels": [[{"px": "x0.7317", "sz": "1", "n": 1}], []]}'])
def test_a_book_in_another_form_stores_nothing_and_shows_no_value(text, capsys):
    v = Venue()
    v.text["l2Book #7000"] = text
    code, doc = run(v)
    assert code == 0 and list(doc["notes"]) == ["BTC book"] and 700 not in set(C.stored("books", DAY)["outcome"])
    assert PX not in capsys.readouterr().out + json.dumps(doc)
    assert 700 in set(C.stored("reads", DAY)["outcome"])                                 # its trades are read all the same


@pytest.mark.parametrize("what, text, note", [
    ("recentTrades #7000", "null", "BTC trades"), ("recentTrades #7000", '[{"coin": "#7000"}]', "BTC trades"),
    ("recentTrades #7000", '[{"coin": "#7010", "side": "B", "px": "1", "sz": "1", "time": 1, "tid": 1}]', "BTC trades"),
    ("metaAndAssetCtxs", "[]", "perps"), ("metaAndAssetCtxs", '[{"universe": []}, []]', "perps")])
def test_other_odd_answers_are_a_note(what, text, note):
    v = Venue()
    v.text[what] = text
    code, doc = run(v)
    assert code == 0 and doc["errors"] == {} and list(doc["notes"]) == [note]
    assert C.stored("books", DAY).height == 4 and C.stored("books", DAY)["mark"].null_count() == (4 if note == "perps" else 0)


@pytest.mark.parametrize("change", [{"expiry": "tomorrow"}, {"targetPrice": "0"}, {"targetPrice": "nan"}])
def test_a_daily_binary_without_its_fields_is_noted_and_the_others_are_read(change):
    v = Venue()
    v.list = [listed(700, "BTC", **change), *v.list[len(OTHERS) + 1:]]
    _, doc = run(v)
    assert "1 daily binaries" in doc["notes"]["unreadable"] and doc["errors"] == {"list": "no live daily binary of BTC"}
    assert set(C.stored("books", DAY)["outcome"]) == {701, 702, 703}


def test_a_changed_target_leaves_the_stored_contract_alone():
    v = Venue()
    run(v)
    before = C.stored("contracts")
    v.list = [listed(700, "BTC", targetPrice="1.5"), *v.list[len(OTHERS) + 1:]]
    _, doc = run(v, RUN + 3 * STEP)
    assert doc["notes"]["changed"].startswith("1 listed") and C.stored("contracts").equals(before)
    assert set(C.stored("books", DAY)["target"]) == {43210.5}


def test_an_unread_list_goes_on_with_the_stored_contracts():
    v = Venue()
    run(v)
    v.text["outcomeMeta"] = "null"
    code, doc = run(v, RUN + 3 * STEP)
    assert code == 0 and list(doc["notes"]) == ["list"] and C.stored("books", DAY).height == 8


# ---------------------------------------------------------------- the health rule

@pytest.mark.parametrize("broken, name", [("l2Book #7000", "BTC snapshot"), ("recentTrades #7000", "BTC read")])
def test_a_live_contract_without_a_snapshot_or_a_read_for_45_minutes_is_red(broken, name):
    v = Venue()
    run(v)
    v.broken = {broken}
    _, doc = run(v, RUN + 9 * STEP)
    assert doc["errors"] == {}
    _, doc = run(v, RUN + 10 * STEP)
    assert list(doc["errors"]) == [name] and "live contract 700" in doc["errors"][name]


def test_books_without_the_perps_mark_do_not_count_as_snapshots():
    v = Venue()
    run(v)
    v.text["metaAndAssetCtxs"] = "null"
    for k in (3, 6, 9, 12):
        _, doc = run(v, RUN + k * STEP)
    assert sorted(doc["errors"]) == sorted(f"{c} snapshot" for c in IDS)


def test_a_series_that_ends_is_red_after_45_minutes():
    v = Venue()
    run(v, END - timedelta(minutes=1))
    rolled(v)
    v.list = [c for c in v.list if "underlying:SOL" not in c["description"]]
    v.done = {i: ("1.0", "43300.5") for i in IDS.values()}
    _, doc = run(v, END + timedelta(minutes=44))
    assert doc["errors"] == {}
    _, doc = run(v, END + timedelta(minutes=49))
    assert doc["errors"] == {"list": "no live daily binary of SOL"}


# ---------------------------------------------------------------- the report

def test_the_report_shows_counts_only_and_comes_once_a_day(capsys):
    v = Venue()
    _, doc = run(v)
    d = latest()
    assert d["written"] == "2026-12-28" and d["headline"].startswith("4 contracts live, 0 of 0 expired ones settled; 4 snap")
    run(v, RUN + 3 * STEP)
    assert latest() == d                                                                # not again on the same day
    run(v, END - timedelta(minutes=1))
    assert latest() == d                                                                # the new day, before its settlement
    rolled(v)
    v.done = {i: ("1.0", "43300.5") for i in IDS.values()}
    _, doc = run(v, END + timedelta(minutes=64))
    d = latest()
    assert d["written"] == DAY and d["headline"].startswith("4 contracts live, 4 of 4 expired ones settled; 16 snapshots")
    assert d["days"][1]["slots"] == 384 and d["usable"] == 0 and d["status"] == "watch"  # 3 of 96 snapshots a contract
    assert d["days"][0]["spread, cents"] == "1.50"
    text = (report.REPORTS / "hip4/latest.md").read_text() + json.dumps(d) + json.dumps(doc) + capsys.readouterr().out
    for secret in (PX, "0.7467", "73.17", TARGET, "43,21", "43210", MARK, "43333", "43300", "0xbeef", "0xfeed"):
        assert secret not in text


def test_the_report_of_an_empty_store():
    C.write_report(us(RUN))
    assert latest()["status"] == "watch" and latest()["headline"].startswith("0 contracts live")


def test_a_day_over_the_budget_is_named(monkeypatch):
    run(Venue(), END - timedelta(minutes=1))
    monkeypatch.setattr(C, "BUDGET_MB", 0.001)
    assert "MB a day allowed" in C.health({}, {}, us(END), dry=True)["notes"]["disk"]


def test_a_dry_run_writes_nothing():
    code, _ = run(Venue(), args=["--dry-run"])
    assert code == 0 and not pit.FREE.exists() and not report.REPORTS.exists()


# ---------------------------------------------------------------- the job table

def test_the_feed_row_through_the_job_table(lake):
    t = jobs.load_table(REPO_TABLE)
    feed = next(f for f in t.feeds if f["name"] == "hip4")
    assert feed["status"] == "free/hip4/health.json" and feed["job"] == "free-hip4"
    t.data = lake
    v = Venue()

    def stamped(at: datetime) -> None:                                                  # write_health takes the real clock
        p = pit.FREE / "hip4/health.json"
        p.write_text(json.dumps({**json.loads(p.read_text()), "at": at.strftime("%Y-%m-%dT%H:%M:%SZ")}))

    run(v)
    stamped(RUN)
    assert jobs.feed_check(t, feed, RUN + timedelta(minutes=44))[1]
    assert not jobs.feed_check(t, feed, RUN + timedelta(minutes=46))[1]
    v.broken = {"l2Book #7000"}
    run(v, RUN + 10 * STEP)
    stamped(RUN + 10 * STEP)
    _, ok, why = jobs.feed_check(t, feed, RUN + 10 * STEP)
    assert not ok and "live contract 700 without a snapshot" in why


def test_the_job_its_minutes_and_its_rows():
    t = jobs.load_table(REPO_TABLE)
    job = t.jobs["free-hip4"]
    assert job["command"] == "python -m lab.collect.hip4" and job["enabled"] and not job.get("env_file")
    assert "heavy" not in job["locks"] and C.RUN_MAX_S < jobs.parse_duration("4m") < 5 * 60
    mine, at = set(), RUN
    for _ in range(12):
        at = job["cron"].next_after(at)
        mine.add(at.minute)
    assert mine == set(range(4, 60, 5))
    day = datetime(2026, 12, 28, tzinfo=timezone.utc)                                   # a Monday
    for name in ("free-hyperliquid", "free-hip3", "free-hl-leaders", "free-hl-candles", "free-hlp", "free-hlp-positions",
                 "free-perps-all", "free-hl-perps-1d", "free-hl-perps-1h", "perps-books", "upbit-quotes", "hl-live-watch",
                 "hl-live-send", "hlp-live", "paper-upbit-fade", "paper-m4-hl-small", "paper-m4-hl-5x5",
                 "paper-weekend-fade"):
        cron, x = t.jobs[name]["cron"], day - timedelta(minutes=1)
        while (x := cron.next_after(x)) and x < day + timedelta(days=1):
            assert x.minute not in mine, name
    ds = next(d for d in t.datasets if d["name"] == "hip4")
    assert ds["path"] == "free/hip4" and not ds.get("retention_days")
    assert C.BACKUP_LINE.strip("- ") == ds["path"]


def test_no_trial_is_declared():
    rows = [d for d in trial_audit.DECLARED if d[0] == "hip4_collector"]
    assert len(rows) == 1 and rows[0][2] == 0 and trial_audit.quote_ok(rows[0][3], rows[0][4])
