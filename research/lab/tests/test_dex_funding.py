"""The dYdX v4 and Lighter funding collector (lab.collect.dex_funding) on recorded answers (tests/fixtures/dex_funding,
taken from the public endpoints on 2026-12-01, trimmed; no network): the backfill pages back (dYdX) and forward
(Lighter) to the same rows cut or not, a second run only appends, Lighter's sign and percent, the market lists, a
429 waits once and the second stops the venue, the health files, the job table.

Run from research/lab:  python -m pytest tests/test_dex_funding.py
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from lab.collect import dex_funding as D
from lab.collect import pit
from lab.ops import jobs

FIX = Path(__file__).parent / "fixtures" / "dex_funding"
REPO_TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
UTC = timezone.utc
H = pit.HOUR_US
NOW = int(datetime(2026, 11, 30, 13, 20, tzinfo=UTC).timestamp() * 1e6)
L0 = 1764003600 * 1_000_000 - H          # the hour before the first recorded Lighter row


def fx(name: str):
    return json.loads((FIX / name).read_text())


@pytest.fixture(autouse=True)
def lake(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path / "free")
    monkeypatch.setattr(D, "DYDX_PAGE", 3)            # the recorded histories are short: page them by 3
    monkeypatch.setattr(D, "LIGHTER_WINDOW", 2)       # and Lighter's by 2 hours
    monkeypatch.setattr(D, "LIGHTER_START_US", L0)

    def no_net(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", no_net)
    return tmp_path / "free"


class Dydx:
    """The indexer over recorded rows: newest first, at most `limit`, effectiveBeforeOrAt inclusive."""

    def __init__(self, cut_after: int | None = None):
        btc = fx("dydx_btc_recent.json")["historicalFunding"] + fx("dydx_btc_first.json")["historicalFunding"]
        self.hist = {"BTC-USD": btc, "ETH-USD": [], "MATIC-USD": []}
        self.calls: list[str] = []
        self.cut_after = cut_after

    def __call__(self, url):
        if self.cut_after is not None and len(self.calls) >= self.cut_after:
            raise RuntimeError("connection cut")
        self.calls.append(url)
        u = urlparse(url)
        if u.path.endswith("/perpetualMarkets"):
            return fx("dydx_markets.json")
        q = parse_qs(u.query)
        rows = self.hist[u.path.rsplit("/", 1)[1]]
        if "effectiveBeforeOrAt" in q:
            rows = [r for r in rows if D._ts(r["effectiveAt"]) <= D._ts(q["effectiveBeforeOrAt"][0])]
        return {"historicalFunding": rows[:int(q["limit"][0])]}


class Lighter:
    """Lighter's fundings over recorded rows: after start_timestamp up to end_timestamp, oldest first."""

    def __init__(self):
        btc = fx("lighter_btc.json")["fundings"]
        btc[1] = dict(btc[1], direction="short")       # one hour the shorts pay
        self.hist = {1: btc, 0: [], 4: [], 155: []}
        self.calls: list[str] = []

    def __call__(self, url):
        self.calls.append(url)
        u = urlparse(url)
        if u.path.endswith("/orderBooks"):
            return fx("lighter_orderbooks.json")
        q = {k: int(v[0]) for k, v in parse_qs(u.query).items() if k != "resolution"}
        rows = [r for r in self.hist[q["market_id"]] if q["start_timestamp"] < r["timestamp"] <= q["end_timestamp"]]
        return {"code": 200, "resolution": "1h", "fundings": rows[-749:]}


def hours(venue, coin):
    return D.read_coin(venue, coin)["ts_us"].to_list()


def test_dydx_backfills_back_to_the_start_and_a_second_run_only_appends():
    f = Dydx()
    doc = D.run(("dydx",), fetch={"dydx": f}, now=NOW)["dydx"]
    assert doc["errors"] == {} and len(f.calls) == 1 + 4 + 1 + 1      # list, BTC 3+3+3+1, ETH, MATIC
    lst = D.read_listings("dydx")
    assert set(lst) == {"BTC", "ETH", "MATIC"} and all(e["complete"] for e in lst.values())
    assert lst["MATIC"]["delisted"] and lst["MATIC"]["status"] == "FINAL_SETTLEMENT" and not lst["BTC"]["delisted"]
    btc = D.read_coin("dydx", "BTC")
    assert btc.height == 10 and btc["ts_us"].is_sorted() and all(h % H == 0 for h in btc["ts_us"])
    assert hours("dydx", "BTC")[0] == int(datetime(2023, 10, 26, 19, tzinfo=UTC).timestamp() * 1e6)
    last = btc.row(-1, named=True)
    assert last["funding_rate"] == pytest.approx(-0.000003375) and last["price"] > 0
    old = btc.filter(D.pl.col("ts_us") < NOW - D.LIVE_LAG_US)                # 12:00 at 13:20 is live
    assert old.height == 9 and old["backfilled"].all() and (old["known_us"] == old["ts_us"]).all()
    assert btc["known_us"][-1] == NOW and not btc["backfilled"][-1]
    assert lst["BTC"]["first_ts_us"] == btc["ts_us"][0] and lst["BTC"]["last_ts_us"] == btc["ts_us"][-1]
    # a new settlement: the next run asks the list and one page of each live market, nothing of the delisted one
    f2 = Dydx()
    f2.hist["BTC-USD"] = [{"ticker": "BTC-USD", "rate": "0.00001", "price": "61000",
                           "effectiveAt": "2026-11-30T13:00:00.512Z"}] + f2.hist["BTC-USD"]
    D.run(("dydx",), fetch={"dydx": f2}, now=NOW)
    assert len(f2.calls) == 3 and not any("MATIC" in u for u in f2.calls)
    btc = D.read_coin("dydx", "BTC")
    assert btc.height == 11 and btc["funding_rate"][-1] == pytest.approx(0.00001) and not btc["backfilled"][-1]


def test_dydx_two_settlements_in_one_hour_do_not_end_the_backfill():
    f = Dydx()
    h = f.hist["BTC-USD"]
    # a second settlement of 2026-11-30 11:00 (as the chain sometimes writes): the first page holds 3 settlements
    # but 2 hours, which must not read as the short last page
    f.hist["BTC-USD"] = h[:1] + [dict(h[1], effectiveAt="2026-11-30T11:00:09.000Z")] + h[1:]
    D.run(("dydx",), fetch={"dydx": f}, now=NOW)
    assert hours("dydx", "BTC")[0] == int(datetime(2023, 10, 26, 19, tzinfo=UTC).timestamp() * 1e6)
    assert D.read_coin("dydx", "BTC").height == 10 and D.read_listings("dydx")["BTC"]["complete"]


def test_dydx_cut_run_resumes_to_the_same_rows():
    D.run(("dydx",), fetch={"dydx": Dydx()}, now=NOW)
    whole = D.read_coin("dydx", "BTC")["ts_us"].to_list()
    for p in pit.FREE.rglob("*"):
        if p.is_file():
            p.unlink()
    doc = D.run(("dydx",), fetch={"dydx": Dydx(cut_after=3)}, now=NOW)["dydx"]
    assert "dydx" in doc["errors"] and not D.read_listings("dydx")["BTC"].get("complete")
    D.run(("dydx",), fetch={"dydx": Dydx()}, now=NOW, requests={"dydx": 3})   # a small budget: not done yet
    D.run(("dydx",), fetch={"dydx": Dydx()}, now=NOW)
    assert hours("dydx", "BTC") == whole and D.read_listings("dydx")["BTC"]["complete"]


def test_lighter_markets_sign_and_forward_windows():
    lm = D.lighter_markets(fx("lighter_orderbooks.json"))
    assert set(lm) == {"BTC", "ETH", "1000PEPE", "MAGS"}                       # the spot market left out
    assert lm["1000PEPE"]["base"] == "PEPE" and lm["MAGS"]["delisted"] and not lm["BTC"]["delisted"]
    assert lm["BTC"]["market_id"] == 1 and lm["BTC"]["taker_fee"] == 0 and lm["BTC"]["min_quote"] == 10
    now = L0 + 5 * H + 20 * 60_000_000
    f = Lighter()
    doc = D.run(("lighter",), fetch={"lighter": f}, now=now)["lighter"]
    assert doc["errors"] == {} and len(f.calls) == 1 + 3 * 3   # list, 3 windows each (MAGS opened later: none)
    btc = D.read_coin("lighter", "BTC")
    assert hours("lighter", "BTC") == [L0 + k * H for k in range(1, 6)]
    assert btc["funding_rate"].to_list() == pytest.approx([0.000012, -0.000012, 0.000008, 0.000008, 0.000007])
    assert btc["price"].is_null().all()
    lst = D.read_listings("lighter")
    assert lst["BTC"]["caught_up"] and lst["1000PEPE"]["caught_up"]
    assert not lst["MAGS"].get("caught_up") and lst["MAGS"].get("first_ts_us") is None
    # an hour later: each live market goes on from its newest row or its cursor (the hours within LIVE_LAG_US of
    # the last run read again: BTC one window, ETH and 1000PEPE without rows two of 2 hours here, one of 720 on the
    # venue), never from its start; MAGS opens later
    f.hist[1].append({"timestamp": (L0 + 6 * H) // 1_000_000, "rate": "0.0010", "direction": "long"})
    f.calls.clear()
    D.run(("lighter",), fetch={"lighter": f}, now=now + H)
    assert len(f.calls) == 1 + 1 + 2 * 2 and all(f"start_timestamp={L0 // 1_000_000}&" not in u for u in f.calls)
    assert hours("lighter", "BTC")[-1] == L0 + 6 * H


class Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_polite_waits_once_on_a_429_and_stops_at_the_second():
    slept: list[float] = []
    codes = [429, 200, 429, 429]

    def opener(req, timeout):
        c = codes.pop(0)
        if c != 200:
            raise urllib.error.HTTPError(req.full_url, c, "Too Many Requests", {"Retry-After": "45"}, None)
        return Answer(b'{"ok": 1}')

    fetch = D.polite(1.0, opener=opener, sleep=slept.append, clock=lambda: 0.0)
    assert fetch("https://x/a") == {"ok": 1} and 45.0 in slept           # waited Retry-After, then answered
    with pytest.raises(D.Limited):
        fetch("https://x/b")                                              # the next 429 stops the venue

    def bad(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)

    with pytest.raises(urllib.error.HTTPError):
        D.polite(0.0, opener=bad, sleep=slept.append)("https://x/c")      # a 4xx is not tried again


def test_a_429_is_a_note_not_a_failure_and_the_next_run_continues():
    f = Dydx()

    def limited(url):
        if "historicalFunding/ETH" in url:
            raise D.Limited("HTTP 429 at /v4/historicalFunding/ETH-USD")
        return f(url)

    doc = D.run(("dydx",), fetch={"dydx": limited}, now=NOW)["dydx"]
    assert doc["errors"] == {} and "rate limited" in doc["notes"]["dydx"]
    lst = D.read_listings("dydx")
    assert lst["BTC"]["complete"] and not lst["ETH"].get("complete") and not lst["MATIC"].get("complete")


def test_dry_run_writes_nothing():
    D.run(fetch={"dydx": Dydx(), "lighter": Lighter()}, now=NOW, dry=True)
    assert not pit.FREE.exists() or not any(p.is_file() for p in pit.FREE.rglob("*"))


def test_job_datasets_and_feeds_are_in_the_table_and_the_feeds_read_the_health_files():
    t = jobs.load_table(REPO_TABLE)
    job = t.jobs["free-dex-funding"]
    assert job["command"] == "python -m lab.collect.dex_funding" and job["alert"] is False
    assert job["timeout_s"] >= sum(D.REQUESTS[v] * D.PACE[v] for v in D.VENUES) + 2 * D.WAIT_429
    now = datetime.fromtimestamp(NOW / 1e6, UTC)
    D.run(("dydx",), fetch={"dydx": Dydx()}, now=NOW)
    D.run(("lighter",), fetch={"lighter": Lighter()}, now=L0 + 5 * H + 20 * 60_000_000)
    t.data = pit.FREE.parent
    for v in D.VENUES:
        assert any(d["path"] == f"free/{v}" for d in t.datasets)
        feed = next(f for f in t.feeds if f["name"] == v)
        assert feed["status"] == f"free/{v}/health.json" and feed["job"] == "free-dex-funding"
        name, ok, detail = jobs.feed_check(t, feed, now)
        assert name == f"feed {v}"
        assert ok == (v == "dydx"), detail           # Lighter's recorded rows end in 2025: a dead coin shows
    h = json.loads((pit.FREE / "dydx" / "health.json").read_text())
    assert h["tables"]["funding"]["done"] == 3 and h["tables"]["funding"]["rows"] == 10 and h["requests"] == 7
