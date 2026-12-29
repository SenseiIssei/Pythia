"""T12b's collector of every perp on Hyperliquid and Kraken Futures (lab.collect.perps_all) on recorded
answers (tests/fixtures/perps_all, taken from the public endpoints on 2026-10-28, trimmed; no network):
resume after a cut, no duplicate hours, a delisted coin keeps its last listed day, a coin before its
listing absent, the health file, the job table.

Run from research/lab:  python -m pytest tests/test_perps_all.py
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import polars as pl
import pytest

from lab import report
from lab.collect import perps_all as P
from lab.collect import pit
from lab.ops import jobs

FIX = Path(__file__).parent / "fixtures" / "perps_all"
REPO_TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
UTC = timezone.utc
H = pit.HOUR_US
NOW = int(datetime(2026, 10, 28, 19, tzinfo=UTC).timestamp() * 1e6)


def fx(name: str):
    return json.loads((FIX / name).read_text())


@pytest.fixture(autouse=True)
def lake(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path / "free")
    monkeypatch.setattr(P, "PAGE", 4)  # the recorded histories are short: page them by 4

    def no_net(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", no_net)
    return tmp_path / "free"


class HL:
    """Hyperliquid's info API over the recorded histories: fundingHistory from startTime, PAGE rows."""

    def __init__(self, meta=None, cut_after: int | None = None):
        self.meta = meta or fx("hl_meta.json")
        self.hist = {c: fx(f"hl_funding_{c.lower()}.json") for c in ("BTC", "MATIC", "XTEN")}
        self.calls: list[dict] = []
        self.cut_after = cut_after

    def __call__(self, url, body=None, text=False):
        if self.cut_after is not None and len(self.calls) >= self.cut_after:
            raise RuntimeError("connection cut")
        self.calls.append(body)
        if body["type"] == "meta":
            return self.meta
        rows = [r for r in self.hist[body["coin"]] if r["time"] >= body["startTime"]]
        return rows[:P.PAGE]


class KF:
    def __init__(self, instruments=None, refuse=(), answers=None):
        self.instruments = instruments or fx("kf_instruments.json")
        self.refuse = set(refuse)
        self.answers = answers or {}
        self.calls: list[str] = []

    def __call__(self, url, body=None, text=False):
        self.calls.append(url)
        if url == P.KF_INSTRUMENTS:
            return self.instruments
        sym = parse_qs(urlparse(url).query)["symbol"][0]
        if sym in self.refuse:
            raise urllib.error.HTTPError(url, 400, "Argument invalid: symbol", {}, None)
        return self.answers.get(sym) or fx(f"kf_funding_{sym.lower()}.json")


def coin_hours(venue, coin):
    return P.read_coin(venue, coin)["ts_us"].to_list()


def test_hyperliquid_backfills_every_coin_and_a_second_run_only_appends():
    f = HL()
    doc = P.run(("hyperliquid",), fetch_hl=f, now=NOW)
    assert doc["errors"] == {}
    lst = P.read_listings("hyperliquid")
    assert set(lst) == {"BTC", "MATIC", "XTEN"}
    for c in ("BTC", "XTEN"):
        hours = coin_hours("hyperliquid", c)
        assert len(hours) == len(f.hist[c]) and hours == sorted(set(hours))
        assert all(h % H == 0 for h in hours)  # settlement times floored to the hour
        assert lst[c]["caught_up"] and not lst[c]["delisted"] and lst[c]["last_day"] is None
    btc = P.read_coin("hyperliquid", "BTC")
    assert btc["backfilled"].all() and (btc["known_us"] == btc["ts_us"]).all()
    assert btc.columns == P.COLS
    h = doc["tables"]["hyperliquid"]
    assert (h["coins"], h["done"], h["left"], h["delisted"]) == (3, 3, 0, 1)
    assert json.loads((pit.FREE / "perps_all" / "health.json").read_text())["tables"]["hyperliquid"]["done"] == 3
    # an hour later: one page for each live coin, nothing for the closed MATIC, nothing stored twice
    f2 = HL()
    f2.hist["XTEN"] = f.hist["XTEN"] + [{"coin": "XTEN", "fundingRate": "0.0000125", "premium": "0.0001",
                                          "time": f.hist["XTEN"][-1]["time"] + H // 1000 - 3}]
    P.run(("hyperliquid",), fetch_hl=f2, now=NOW + H)
    assert [b.get("coin") for b in f2.calls] == [None, "BTC", "XTEN"]
    xten = P.read_coin("hyperliquid", "XTEN")
    assert xten.height == len(f.hist["XTEN"]) + 1 and xten["ts_us"].n_unique() == xten.height


def test_resume_after_a_cut_gives_the_same_table_without_duplicate_hours():
    whole = HL()
    P.run(("hyperliquid",), fetch_hl=whole, now=NOW)
    ref = {c: P.read_coin("hyperliquid", c).drop("collected_us") for c in ("BTC", "MATIC", "XTEN")}
    for p in (pit.FREE / "perps_all").rglob("*"):
        if p.is_file():
            p.unlink()
    # a request cap that stops inside BTC's backfill, then a connection that dies mid-run
    doc = P.run(("hyperliquid",), fetch_hl=HL(), now=NOW, hl_requests=2)
    assert doc["requests"]["hyperliquid"] == 2
    assert doc["tables"]["hyperliquid"]["left"] == 3
    assert len(coin_hours("hyperliquid", "BTC")) == P.PAGE
    doc = P.run(("hyperliquid",), fetch_hl=HL(cut_after=2), now=NOW)  # the list, one page, then the cut
    assert "hyperliquid" in doc["errors"]
    assert len(coin_hours("hyperliquid", "BTC")) == 2 * P.PAGE  # the page before the cut is kept
    assert P.read_listings("hyperliquid")["BTC"]["caught_up"] is False
    for _ in range(40):
        if P.run(("hyperliquid",), fetch_hl=HL(), now=NOW, hl_requests=3)["tables"]["hyperliquid"]["left"] == 0:
            break
    for c, df in ref.items():
        got = P.read_coin("hyperliquid", c).drop("collected_us")
        assert got.equals(df), c
        assert got["ts_us"].n_unique() == got.height
    assert P.read_listings("hyperliquid")["MATIC"]["closed"]


def test_a_delisted_coin_keeps_its_last_listed_day_and_is_not_fetched_again():
    f = HL()
    P.run(("hyperliquid",), fetch_hl=f, now=NOW)
    e = P.read_listings("hyperliquid")["MATIC"]
    last_live = int(datetime(2024, 9, 9, 8, tzinfo=UTC).timestamp() * 1e6)  # the last settlement not 0/0
    assert e["delisted"] and e["closed"]
    assert e["last_ts_us"] == last_live and e["last_day"] == "2024-09-09"
    m = P.read_coin("hyperliquid", "MATIC")
    assert int(m["ts_us"].max()) == last_live  # the 0/0 settlements after the delisting are not stored
    lst = P.read_listings("hyperliquid")
    assert "MATIC" in P.on_venue(lst, date(2024, 9, 8))
    assert "MATIC" not in P.on_venue(lst, date(2024, 9, 9))
    assert "MATIC" not in P.on_venue(lst, date(2026, 10, 1))
    g = HL()
    P.run(("hyperliquid",), fetch_hl=g, now=NOW + 3 * H)
    assert "MATIC" not in [b.get("coin") for b in g.calls]
    assert P.read_listings("hyperliquid")["MATIC"]["last_day"] == "2024-09-09"


def test_a_coin_delisted_after_its_backfill_is_closed_at_its_last_live_hour():
    meta = fx("hl_meta.json")
    live = {"universe": [dict(u, isDelisted=False) if u["name"] == "MATIC" else u for u in meta["universe"]]}
    first = HL(meta=live)
    first.hist["MATIC"] = first.hist["MATIC"][:-10]  # seen live up to its last settlement
    P.run(("hyperliquid",), fetch_hl=first, now=NOW)
    assert not P.read_listings("hyperliquid")["MATIC"]["delisted"]
    P.run(("hyperliquid",), fetch_hl=HL(), now=NOW + H)  # now listed as delisted, 0/0 rows since
    e = P.read_listings("hyperliquid")["MATIC"]
    assert e["delisted"] and e["closed"] and e["last_day"] == "2024-09-09"
    assert P.read_coin("hyperliquid", "MATIC").height == len(first.hist["MATIC"])


def test_a_coin_before_its_listing_is_absent():
    P.run(fetch_hl=HL(), fetch_kf=KF(), now=NOW)
    hl = P.read_listings("hyperliquid")
    assert hl["XTEN"]["first_day"] == "2026-10-27"
    assert "XTEN" not in P.on_venue(hl, date(2026, 10, 27))
    assert "XTEN" in P.on_venue(hl, date(2026, 10, 28))
    assert "BTC" not in P.on_venue(hl, date(2023, 5, 12)) and "BTC" in P.on_venue(hl, date(2023, 5, 13))
    assert P.on_venue(hl, date(2023, 1, 1)) == []
    kf = P.read_listings("kraken_futures")
    assert set(kf) == {"PF_XBTUSD", "PF_EWZUSD"}  # PI_ (inverse) contracts are not perps of the list
    ewz = kf["PF_EWZUSD"]
    first_rate = int(datetime(2026, 10, 21, 12, tzinfo=UTC).timestamp() * 1e6)
    assert ewz["base"] == "EWZ" and ewz["first_ts_us"] == first_rate > ewz["opening_us"]  # opened 11:26
    assert ewz["first_day"] == "2026-10-21"
    assert "PF_EWZUSD" not in P.on_venue(kf, date(2026, 10, 21))
    assert "PF_EWZUSD" in P.on_venue(kf, date(2026, 10, 22))


def test_kraken_merges_runs_refreshes_politely_and_closes_a_delisted_symbol():
    f = KF()
    doc = P.run(("kraken_futures",), fetch_kf=f, now=NOW)
    assert doc["errors"] == {} and doc["tables"]["kraken_futures"]["done"] == 2
    xbt = P.read_coin("kraken_futures", "PF_XBTUSD")
    assert xbt.height == 30 and xbt["ts_us"].n_unique() == 30 and xbt["premium"].is_null().all()
    assert xbt["funding_rate"][-1] == pytest.approx(4.073275e-06)
    # within KF_REFRESH_US nothing is fetched but the list
    g = KF()
    P.run(("kraken_futures",), fetch_kf=g, now=NOW + H)
    assert g.calls == [P.KF_INSTRUMENTS]
    # the endpoint's window moves on: the stored history keeps the old hours, no hour twice
    moved = fx("kf_funding_pf_xbtusd.json")
    moved["rates"] = moved["rates"][10:] + [{"timestamp": "2026-10-29T08:00:00Z", "fundingRate": 0.1,
                                             "relativeFundingRate": 1e-06}]
    P.run(("kraken_futures",), fetch_kf=KF(answers={"PF_XBTUSD": moved}), now=NOW + 14 * H)
    xbt = P.read_coin("kraken_futures", "PF_XBTUSD")
    assert xbt.height == 31 and xbt["ts_us"].n_unique() == 31
    # XBT leaves the list; the endpoint refuses it: closed with its stored history and last day
    ins = fx("kf_instruments.json")
    ins["instruments"] = [i for i in ins["instruments"] if i["symbol"] != "PF_XBTUSD"]
    k = KF(instruments=ins, refuse={"PF_XBTUSD"})
    doc = P.run(("kraken_futures",), fetch_kf=k, now=NOW + 40 * H)
    e = P.read_listings("kraken_futures")["PF_XBTUSD"]
    assert e["delisted"] and e["closed"] and e["last_day"] == "2026-10-29"
    assert P.read_coin("kraken_futures", "PF_XBTUSD").height == 31
    assert "PF_XBTUSD" in P.on_venue(P.read_listings("kraken_futures"), date(2026, 10, 28))
    k2 = KF(instruments=ins)
    P.run(("kraken_futures",), fetch_kf=k2, now=NOW + 60 * H)
    assert not any("PF_XBTUSD" in u for u in k2.calls)


def test_kraken_request_cap_spreads_the_first_pass_over_runs():
    f = KF()
    doc = P.run(("kraken_futures",), fetch_kf=f, now=NOW, kf_requests=2)
    assert len(f.calls) == 2 and doc["tables"]["kraken_futures"]["left"] == 1
    P.run(("kraken_futures",), fetch_kf=KF(), now=NOW + H, kf_requests=2)
    assert P.run(("kraken_futures",), fetch_kf=KF(), now=NOW + 2 * H)["tables"]["kraken_futures"]["left"] == 0


def test_dry_run_writes_nothing():
    P.run(fetch_hl=HL(), fetch_kf=KF(), now=NOW, dry=True)
    assert not (pit.FREE / "perps_all").exists()


def test_job_dataset_and_feed_are_in_the_table_and_the_feed_reads_the_health_file(tmp_path):
    t = jobs.load_table(REPO_TABLE)
    job = t.jobs["free-perps-all"]
    assert job["command"] == "python -m lab.collect.perps_all" and job["alert"] is False
    assert job["timeout_s"] >= P.HL_REQUESTS * P.PACE_HL + P.KF_REQUESTS * P.PACE_KF
    assert any(d["path"] == "free/perps_all" for d in t.datasets)
    feed = next(f for f in t.feeds if f["name"] == "perps-all")
    assert feed["status"] == "free/perps_all/health.json" and feed["job"] == "free-perps-all"
    P.run(fetch_hl=HL(), fetch_kf=KF(), now=NOW)
    t.data = pit.FREE.parent
    now = datetime.fromtimestamp(NOW / 1e6, UTC)
    name, ok, detail = jobs.feed_check(t, feed, now)
    assert name == "feed perps-all" and not ok  # BTC's recorded history ends in 2023: a dead coin shows
    assert detail.startswith("hyperliquid") and "kraken_futures" not in detail
    P.write_health({"kraken_futures": P.venue_health("kraken_futures", NOW)}, {}, {})
    name, ok, detail = jobs.feed_check(t, feed, now)
    assert ok and "kraken_futures 1 h old, 205 rows" in detail


# ---------------------------------------------------------------- the leverage limits (results/hl_margin_record_prereg.md)

def invented(**change) -> dict:
    """A `meta` answer in the venue's shape: a tiered table, a delisted perp on a listed one, two on implicit tables."""
    uni = [{"szDecimals": 5, "name": "BTC", "maxLeverage": 40, "marginTableId": 56},
           {"szDecimals": 1, "name": "MATIC", "maxLeverage": 10, "marginTableId": 51, "isDelisted": True},
           {"szDecimals": 0, "name": "XTEN", "maxLeverage": 3, "marginTableId": 3, "onlyIsolated": True,
            "marginMode": "strictIsolated"}]
    for u in uni:
        u.update(change.get(u["name"], {}))
    return {"universe": uni, "collateralToken": 0, "marginTables": change.get("tables", [
        [50, {"description": "", "marginTiers": [{"lowerBound": "0.0", "maxLeverage": 50}]}],
        [51, {"description": "tiered 10x", "marginTiers": [{"lowerBound": "0.0", "maxLeverage": 10},
                                                           {"lowerBound": "3000000.0", "maxLeverage": 5}]}],
        [56, {"description": "tiered 40x", "marginTiers": [{"lowerBound": "0.0", "maxLeverage": 40},
                                                           {"lowerBound": "150000000.0", "maxLeverage": 20}]}]])}


def go(meta, now=NOW, **kw):
    return P.run(("hyperliquid",), fetch_hl=HL(meta=meta), now=now, **kw)


D28, D29, D30 = date(2026, 10, 28), date(2026, 10, 29), date(2026, 10, 30)
DAY = pit.DAY_US


def test_margin_stores_every_row_once_from_the_same_answer_and_then_only_changes():
    f = HL(meta=invented())
    doc = P.run(("hyperliquid",), fetch_hl=f, now=NOW)
    assert doc["errors"] == {} and [b["type"] for b in f.calls].count("meta") == 1
    assert {b["type"] for b in f.calls} == {"meta", "fundingHistory"}
    df = P.read_margin()
    assert dict(df.schema) == P.MARGIN_SCHEMA and df.height == 6 and set(df["read_us"]) == {NOW}
    rows = {(r["kind"], r["name"]): r for r in df.iter_rows(named=True)}
    assert rows["perp", "MATIC"]["delisted"] and not rows["perp", "BTC"]["delisted"]
    assert rows["perp", "XTEN"]["only_isolated"] and rows["perp", "XTEN"]["margin_mode"] == "strictIsolated"
    assert rows["perp", "BTC"]["margin_mode"] is None and rows["perp", "BTC"]["only_isolated"] is False
    assert rows["table", "51"]["tiers"] == [{"lower_bound": 0.0, "max_leverage": 10},
                                            {"lower_bound": 3e6, "max_leverage": 5}]
    path = P.folder("hyperliquid") / "margin.parquet"
    before = path.read_bytes()
    doc = go(invented(), NOW + H)
    assert path.read_bytes() == before and doc["margin"]["new"] == 0
    assert doc["margin"]["read_at"] == "2026-10-28T20:00:00Z"  # that the answer was read shows in the health file
    # a limit goes down, another perp is delisted, a table gets another tier: three rows more, the old ones as they were
    tables = invented()["marginTables"]
    tables[2][1]["marginTiers"][1]["lowerBound"] = "100000000.0"
    new = invented(MATIC={"maxLeverage": 5, "marginTableId": 5}, XTEN={"isDelisted": True}, tables=tables)
    assert go(new, NOW + DAY)["margin"]["new"] == 3
    after = P.read_margin()
    assert after.head(6).equals(df) and after.height == 9
    assert set(zip(after["kind"][6:], after["name"][6:])) == {("perp", "MATIC"), ("perp", "XTEN"), ("table", "56")}
    # a perp and an unused table the answer no longer names keep their values, listed goes false, once
    less = {**new, "universe": new["universe"][:2], "marginTables": new["marginTables"][1:]}
    assert go(less, NOW + 2 * DAY)["margin"]["new"] == 2 and go(less, NOW + 3 * DAY)["margin"]["new"] == 0
    gone = P.read_margin().tail(2)
    assert gone["listed"].to_list() == [False, False] and set(gone["name"]) == {"XTEN", "50"}
    assert go(new, NOW + 4 * DAY)["margin"]["new"] == 2  # listed again


def test_margin_at_uses_the_venues_formula_and_the_limit_known_that_morning():
    go(invented())
    go(invented(XTEN={"maxLeverage": 5, "marginTableId": 5}), NOW + DAY)
    m = P.margin_at("BTC", D29, 1_000)
    assert m.share == pytest.approx(0.0125) and m.known and m.note == "" and m.max_leverage == 40
    # above the first tier: the rate of the higher tier less the venue's maintenance deduction
    n, low = 200e6, 150e6
    assert P.margin_at("BTC", D29, n).share == pytest.approx((n * 0.025 - low * (0.025 - 0.0125)) / n)
    assert P.margin_at("BTC", D29, low).share == pytest.approx(0.0125)
    assert P.margin_at("BTC", D29, 0).share == pytest.approx(0.0125)
    m = P.margin_at("MATIC", D29, 6e6)
    assert m.share == pytest.approx(0.075) and m.note == "delisted"
    # XTEN's change was read on the 29th at 19:00: known from the 30th on
    a, b = P.margin_at("XTEN", D29, 10), P.margin_at("XTEN", D30, 10)
    assert a.share == pytest.approx(1 / 6) and b.share == pytest.approx(0.1) and a.known and b.known
    assert "isolated margin only" in b.note
    with pytest.raises(KeyError, match="PEPE"):
        P.margin_at("PEPE", D29, 10)
    for wrong in (-1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            P.margin_at("BTC", D29, wrong)


def test_margin_at_says_so_when_the_day_lies_before_the_first_record():
    with pytest.raises(FileNotFoundError):
        P.margin_at("BTC", D29, 10)
    go(invented())
    go(invented(XTEN={"maxLeverage": 5, "marginTableId": 5}), NOW + DAY)
    for day in (date(2025, 10, 10), D28):  # on the 28th itself nothing was read by 00:00
        m = P.margin_at("XTEN", day, 10)
        assert m.share == pytest.approx(1 / 6) and not m.known  # the first record, not the newest
        assert f"{day} lies before the first record of 2026-10-28" in m.note and "not a known one" in m.note


def test_a_missing_margin_table_is_red_keeps_its_tiers_and_the_rest_is_stored():
    go(invented())
    tables = [t for t in invented()["marginTables"] if t[0] != 56]
    doc = go(invented(tables=tables, XTEN={"maxLeverage": 5, "marginTableId": 5}), NOW + H)
    assert "56" in doc["errors"]["hyperliquid_margin"] and doc["margin"]["new"] == 1  # XTEN's, no table marked gone
    assert doc["tables"]["hyperliquid"]["done"] == 3
    assert P.margin_at("BTC", D29, 200e6).share == pytest.approx(0.015625)
    assert "hyperliquid_margin" in go(invented(tables=[]), NOW + 2 * H)["errors"]
    assert go(invented(), NOW + 3 * H)["errors"] == {}


def test_a_table_never_recorded_gives_no_share_and_is_a_note_until_there_are_tables():
    doc = go(invented(tables=[]))
    assert doc["errors"] == {} and "51, 56" in doc["margin"]["notes"][0]
    m = P.margin_at("BTC", D29, 10)
    assert m.share is None and not m.known and "56 was never recorded" in m.note and m.max_leverage == 40
    assert P.margin_at("XTEN", D29, 10).share == pytest.approx(1 / 6)  # an id under 50 is its own single tier
    assert go(invented(), NOW + H)["errors"] == {}
    assert P.margin_at("BTC", D29, 10).share == pytest.approx(0.0125)


def test_a_failing_margin_part_leaves_the_funding_as_it_is_and_is_named(monkeypatch):
    go(invented())
    root = pit.FREE / "perps_all"
    names = ("listings.json", "funding/BTC.parquet", "funding/MATIC.parquet", "funding/XTEN.parquet")
    ref = {n: (P.folder("hyperliquid") / n).read_bytes() for n in names}
    for p in root.rglob("*"):
        if p.is_file():
            p.unlink()

    def broken(*a, **k):
        raise RuntimeError("no room")
    with monkeypatch.context() as m:
        m.setattr(P, "margin_rows", broken)
        doc = go(invented())
    assert doc["errors"] == {"hyperliquid_margin": "RuntimeError: no room"} and "margin" not in doc
    assert json.loads((root / "health.json").read_text())["errors"] == doc["errors"]
    assert {n: (P.folder("hyperliquid") / n).read_bytes() for n in names} == ref  # byte for byte
    assert P.read_margin() is None
    # one perp and one table without a usable limit: named, the others stored, nothing marked as gone
    go(invented(), NOW + H)
    tables = invented()["marginTables"]
    tables[0][1]["marginTiers"] = [{"lowerBound": "5.0", "maxLeverage": 50}]
    doc = go(invented(BTC={"maxLeverage": None}, XTEN={"maxLeverage": 5, "marginTableId": 5}, tables=tables), NOW + 2 * H)
    assert "perp BTC" in doc["errors"]["hyperliquid_margin"] and "table 50" in doc["errors"]["hyperliquid_margin"]
    assert doc["margin"]["new"] == 1 and P.read_margin()["listed"].all()


def test_a_margin_error_alone_does_not_fail_the_job_and_the_job_writes_the_report(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(pit, "paced", lambda pause: HL(meta=invented()))
    monkeypatch.setattr(pit, "now_us", lambda: NOW)
    assert P.main(["--venue", "hyperliquid"]) == 0
    md = (tmp_path / "reports/perps_all/latest.md").read_text()
    assert "| 3x | 16.67 % | 1 | 0 |" in md and "| 10x | 5.00 % | 0 | 1 |" in md
    assert "| BTC | 40x | 1.25 % | 5 % | too strict |" in md and "| kPEPE | not listed | unknown | 5 % | unknown |" in md
    assert "## Changes\n\nNone." in md
    monkeypatch.setattr(pit, "now_us", lambda: NOW + DAY)
    monkeypatch.setattr(pit, "paced", lambda pause: HL(meta=invented(BTC={"maxLeverage": 25, "marginTableId": 55})))
    assert P.main(["--venue", "hyperliquid"]) == 0  # table 55 is missing: red in the health file, not a failed job
    assert "55" in json.loads((pit.FREE / "perps_all/health.json").read_text())["errors"]["hyperliquid_margin"]
    md = (tmp_path / "reports/perps_all/latest.md").read_text()
    assert "| 2026-10-29 | perp BTC | max_leverage 40 to 25; margin_table_id 56 to 55 |" in md


def test_the_reports_coins_and_share_are_the_studies():
    from lab.experiments import stinkbid_capital as k, stinkbid_x17 as x17
    assert P.STINK_BIDS == tuple(x17.HL_NAME.get(c, c) for c in k.COINS) and P.STAND_IN == k.MAINT
