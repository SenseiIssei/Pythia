"""The circulating supply collector (lab.collect.supply, results/supply_collector_prereg.md) on made-up answers in the
source's format (no real value is in this repository, no network): a normal day, a missing coin, a jump and a changed
unit, a 429 and a 418, the second run of the day, the health row, the coin map, the job table.

Run from research/lab:  python -m pytest tests/test_supply.py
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

from lab.collect import pit
from lab.collect import supply as S
from lab.ops import jobs

REPO_TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
UTC = timezone.utc
DAY = S.DAY_US
COINS = ["AAA", "BBB", "CCC", "DDD", "1000EEE"]
SYMBOLS = [f"{c}USDT" for c in COINS]


def us(*a) -> int:
    return int(datetime(*a, tzinfo=UTC).timestamp() * 1e6)


def at(d: int, h: int = 1, m: int = 45) -> datetime:
    return datetime(2027, 1, d, h, m, tzinfo=UTC)


D1, D2, D3, D4, D5 = (us(2027, 1, d) for d in range(1, 6))


@pytest.fixture(autouse=True)
def lake(tmp_path, monkeypatch):
    """Five mapped coins; the 5 most liquid with a bar of 3 (100 and 60 in the module)."""
    monkeypatch.setattr(pit, "FREE", tmp_path / "free")
    monkeypatch.setattr(S, "MAP", {f"{c}USDT": S.unit_of(c) for c in COINS})
    monkeypatch.setattr(S, "N_LIQUID", 5)
    monkeypatch.setattr(S, "MIN_LIQUID", 3)

    def no_net(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", no_net)
    return tmp_path


class Binance:
    """The three endpoints behind a clock of their own. `values` holds per symbol {day: raw text}; `fail` answers the
    next statistics requests with these errors (None: normally)."""

    def __init__(self, now: datetime, values: dict[str, dict[int, str]] | None = None):
        self.t = now.timestamp()
        self.values = values or {s: {D1: "1000.00000000", D2: "1010.00000000"} for s in SYMBOLS}
        self.info = {"symbols": [self.perp(s) for s in SYMBOLS]
                     + [self.perp("GOLDUSDT", contractType="TRADIFI_PERPETUAL", underlyingType="COMMODITY"),
                        self.perp("DOMUSDT", underlyingType="INDEX"), self.perp("AAAUSDC", quoteAsset="USDC"),
                        self.perp("OLDUSDT", status="SETTLING")]}
        self.volume = {"GOLDUSDT": 9e9, "OLDUSDT": 8e9, **{s: 1e6 - i for i, s in enumerate(SYMBOLS)}}
        self.calls: list[str] = []
        self.limits: list[str] = []
        self.at: list[float] = []
        self.slept: list[float] = []
        self.fail: list[tuple[int, dict] | None] = []
        self.fail_lists = False

    @staticmethod
    def perp(symbol, **kw):
        return {"symbol": symbol, "status": "TRADING", "quoteAsset": "USDT", "contractType": "PERPETUAL",
                "underlyingType": "COIN", **kw}

    def sleep(self, s):
        self.slept.append(s)
        self.t += s

    def __call__(self, req, timeout):
        u = urlparse(req.full_url)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        name = u.path.rsplit("/", 1)[1]
        self.calls.append(q.get("symbol", name))
        self.at.append(self.t)
        assert u.netloc == "fapi.binance.com" and req.get_method() == "GET"
        if name == "exchangeInfo" or u.path.endswith("ticker/24hr"):
            if self.fail_lists:
                raise urllib.error.HTTPError(req.full_url, 400, "no", {}, None)
            body = self.info if name == "exchangeInfo" else [{"symbol": s, "quoteVolume": str(v)}
                                                             for s, v in self.volume.items()]
            return io.BytesIO(json.dumps(body).encode())
        assert u.path == "/futures/data/openInterestHist" and q["period"] == "1d"
        self.limits.append(q["limit"])
        if self.fail and (f := self.fail.pop(0)):
            raise urllib.error.HTTPError(req.full_url, f[0], "no", f[1], None)
        rows = [{"symbol": q["symbol"], "sumOpenInterest": "5.0", "sumOpenInterestValue": "5.0",
                 "CMCCirculatingSupply": raw, "timestamp": ts // 1000}
                for ts, raw in sorted(self.values.get(q["symbol"], {}).items()) if ts <= self.t * 1e6]
        return io.BytesIO(json.dumps(rows[-int(q["limit"]):]).encode())


def run(b: Binance, *argv) -> dict:
    b.rc = S.main(list(argv), S.Api(opener=b, sleep=b.sleep, clock=lambda: b.t))
    p = pit.FREE / S.SOURCE / "health.json"
    if not p.exists():
        return {}
    # pit.write_health stamps the wall clock; the feed row is judged on this test's
    doc = {**json.loads(p.read_text()), "at": datetime.fromtimestamp(b.t, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}
    p.write_text(json.dumps(doc))
    return doc


def rows() -> dict[tuple[str, int], dict]:
    return {(r["symbol"], r["ts_us"]): r for r in S.stored().iter_rows(named=True)}


def flags() -> list[tuple]:
    df = pit.read(S.SOURCE, "jumps")
    return [(r["symbol"], r["ts_us"], r["raw_before"], r["raw_after"], r["kind"]) for r in df.iter_rows(named=True)]


def feed(now: datetime) -> tuple[str, bool, str]:
    t = jobs.load_table(REPO_TABLE)
    t.data = pit.FREE.parent
    return jobs.feed_check(t, next(f for f in t.feeds if f["name"] == "supply"), now)


# ---------------------------------------------------------------- a normal day

def test_a_normal_day_stores_one_row_a_coin_and_day_with_the_raw_text():
    doc = run(b := Binance(at(2)))
    got = rows()
    assert set(got) == {(s, d) for s in SYMBOLS for d in (D1, D2)}
    r = got["AAAUSDT", D2]
    assert (r["raw"], r["supply"], r["coin"], r["unit"]) == ("1010.00000000", 1010.0, "AAA", 1)
    # the run's day is live, known when collected; the day before was not seen live and counts as known a day later
    assert r["known_us"] == r["collected_us"] >= us(2027, 1, 2, 1, 45) and not r["backfilled"]
    old = got["AAAUSDT", D1]
    assert old["backfilled"] and old["known_us"] == D2 and old["collected_us"] > D2
    # the contract's unit is kept beside the value, the value is not multiplied
    assert (got["1000EEEUSDT", D2]["coin"], got["1000EEEUSDT", D2]["unit"]) == ("EEE", 1000)
    assert got["1000EEEUSDT", D2]["supply"] == 1010.0
    assert b.rc == 0 and doc["errors"] == {} and flags() == []
    h = doc["tables"]["supply"]
    assert (h["mapped"], h["have"], h["liquid"], h["liquid_have"], h["last_ts_us"], h["gaps"]) == (5, 5, 5, 5, D2, 0)
    assert doc["notes"] == {"coverage": "5 of 5 mapped coins, 5 of the 5 most liquid coin perps"}
    assert feed(at(2, 2)) == ("feed supply", True, "supply 3 h old, 10 rows")


def test_the_pace_is_one_request_a_second_and_a_known_coin_asks_for_four_days():
    run(b := Binance(at(2)))
    assert all(y - x >= S.PACE_S for x, y in zip(b.at, b.at[1:])) and b.limits == ["30"] * 5
    assert b.calls == [*SYMBOLS, "exchangeInfo", "24hr"]
    b = Binance(at(3), {s: {D1: "1000", D2: "1010.00000000", D3: "1011"} for s in SYMBOLS})
    run(b)
    assert b.limits == ["4"] * 5
    # 515 coins stay far under the endpoint's 1,000 in 5 minutes, and the run's end is far enough away
    assert 300 / S.PACE_S <= 1000 / 3 and len(S.COINS) * S.PACE_S < S.RUN_MAX_S / 2


def test_no_value_is_printed_or_put_into_the_health_file(capsys):
    run(Binance(at(2), {s: {D1: "123456789.5", D2: "987654321.5"} for s in SYMBOLS}))
    text = capsys.readouterr().out + (pit.FREE / S.SOURCE / "health.json").read_text()
    assert "jump, not judged: 5 coins" in text and "123456789" not in text and "987654321" not in text


def test_a_dry_run_writes_nothing(lake):
    run(Binance(at(2)), "--dry-run")
    assert not (lake / "free").exists()


# ---------------------------------------------------------------- a missing coin

def test_a_missing_coin_has_no_row_and_is_named():
    v = Binance(at(2)).values
    v["BBBUSDT"] = {}                                          # an empty list: no statistics
    doc = run(b := Binance(at(2), v))
    assert not any(s == "BBBUSDT" for s, _ in rows())
    assert b.rc == 0 and doc["errors"] == {}                   # 4 of 5 is 80 %, not under it
    assert doc["notes"]["missing"] == "1 coins without a value today: BBBUSDT"
    v["CCCUSDT"] = {D1: "1000", D2: "0.00000000"}              # a 0 is no supply, not a supply of 0
    pit.path(S.SOURCE, "supply").unlink()
    doc = run(Binance(at(2), v))
    assert ("CCCUSDT", D1) in rows() and ("CCCUSDT", D2) not in rows() and flags() == []
    assert doc["errors"] == {"coins": "2027-01-02 3 of 5 coins (under 80 %)"}
    assert not feed(at(2, 2))[1]


def test_under_the_bar_of_the_most_liquid_perps_is_red():
    b = Binance(at(2))
    # three new coins the map lacks are the most liquid ones; gold, an index and a settling perp never count
    b.info["symbols"] += [b.perp(f"NEW{i}USDT") for i in range(3)]
    b.volume |= {f"NEW{i}USDT": 5e6 for i in range(3)}
    doc = run(b)
    assert doc["errors"] == {"liquid": "2027-01-02 2 of the 5 most liquid coin perps (under 3)"}
    assert doc["notes"]["unmapped"] == "3 trading coin perps not in the map: NEW0USDT, NEW1USDT, NEW2USDT"
    ok, detail = feed(at(2, 2))[1:]
    assert not ok and "2 of the 5 most liquid" in detail


def test_lists_that_cannot_be_read_are_red_and_the_supply_is_kept():
    b = Binance(at(2))
    b.fail_lists = True
    doc = run(b)
    assert len(rows()) == 10 and "liquid" in doc["errors"] and doc["tables"]["supply"]["liquid_have"] is None
    assert not feed(at(2, 2))[1]


def test_a_mapped_coin_that_no_longer_trades_is_named():
    b = Binance(at(2))
    b.info["symbols"][3]["status"] = "SETTLING"
    b.info["symbols"].append(b.perp("FFFUSDT"))
    b.volume["FFFUSDT"] = 1.0
    assert run(b)["notes"]["not_trading"] == "1 mapped coins no longer trade: DDDUSDT"


def test_an_answer_in_another_form_fails_that_coin_only():
    v = Binance(at(2)).values
    v["AAAUSDT"] = {D1 + 3_600_000_000: "1000"}                # not a day's stamp
    doc = run(Binance(at(2), v))
    assert doc["notes"]["failed"] == "1 coins, AAAUSDT ValueError: not a daily row of AAAUSDT"
    assert {s for s, _ in rows()} == set(SYMBOLS) - {"AAAUSDT"}


# ---------------------------------------------------------------- jumps

def test_a_jump_is_flagged_with_both_raw_values_and_no_row_changes():
    v = {s: {D1: "1000.00000000", D2: "1010.00000000"} for s in SYMBOLS}
    v["BBBUSDT"][D2] = "2180.50000000"
    v["CCCUSDT"][D2] = "700.00000000"
    v["DDDUSDT"][D2] = "1200.00000000"                         # exactly 20 % is not over 20 %
    v["1000EEEUSDT"][D2] = "1001000.00000000"                  # the unit changed: times 1,000, near enough
    doc = run(Binance(at(2), v))
    assert flags() == [("1000EEEUSDT", D2, "1000.00000000", "1001000.00000000", "power of ten, not judged"),
                       ("BBBUSDT", D2, "1000.00000000", "2180.50000000", "jump, not judged"),
                       ("CCCUSDT", D2, "1000.00000000", "700.00000000", "jump, not judged")]
    assert rows()["BBBUSDT", D2]["raw"] == "2180.50000000" and rows()["BBBUSDT", D1]["raw"] == "1000.00000000"
    assert doc["errors"] == {} and doc["notes"]["jumps"] == "jump, not judged: 2 coins today, BBBUSDT, CCCUSDT"
    assert doc["notes"]["powers_of_ten"] == "power of ten, not judged: 1 coins today, 1000EEEUSDT"
    j = pit.read(S.SOURCE, "jumps").filter(S.pl.col("symbol") == "BBBUSDT").row(0, named=True)
    assert (j["prev_ts_us"], j["ratio"], j["known_us"]) == (D1, 2.1805, rows()["BBBUSDT", D2]["known_us"])
    # the next day nothing new happens: the flags stay, once
    for s in SYMBOLS:
        v[s][D3] = v[s][D2]
    assert "jumps" not in run(Binance(at(3), v))["notes"] and len(flags()) == 3


def test_the_kinds_at_their_edges():
    J, T = S.KIND_JUMP, S.KIND_TEN
    assert [S.kind_of(x) for x in (1.0, 1.2, 0.8, 1.21, 0.79)] == [None, None, None, J, J]
    assert [S.kind_of(x) for x in (10, 1000, 1e6, 0.1, 0.001, 9.81, 10.19)] == [T] * 7
    assert [S.kind_of(x) for x in (9.7, 10.3, 2, 5, 0.5, 500)] == [J] * 6


# ---------------------------------------------------------------- 429 and 418

def test_a_429_waits_and_the_third_stops_the_run_with_what_it_has():
    b = Binance(at(2))
    b.fail = [None, (429, {"Retry-After": "45"})]
    doc = run(b)
    assert 45.0 in b.slept and len(rows()) == 10 and doc["errors"] == {}
    pit.path(S.SOURCE, "supply").unlink()
    b = Binance(at(2))
    b.fail = [None, None, (429, {}), (429, {}), (429, {})]
    doc = run(b)
    assert b.slept.count(30.0) == 2 and {s for s, _ in rows()} == set(SYMBOLS[:2])
    assert b.calls == [*SYMBOLS[:2], *[SYMBOLS[2]] * 3]        # nothing more is asked, not even the lists
    assert "HTTP 429 from Binance (its rate limit), number 3" in doc["errors"]["coins"]
    assert doc["notes"]["stopped"].endswith("3 of 5 coins not asked") and "liquid" in doc["errors"]
    ok, detail = feed(at(2, 2))[1:]
    assert not ok and "2 of 5 coins (under 80 %); HTTP 429" in detail
    # the next run of the day asks for the rest only and the row is green again
    b = Binance(at(2, 3))
    doc = run(b)
    assert b.calls[:3] == SYMBOLS[2:] and doc["errors"] == {} and feed(at(2, 4))[1]


def test_a_ban_or_a_long_wait_stops_at_once_and_a_run_without_a_value_fails():
    for f in ((418, {}), (403, {}), (429, {"Retry-After": "3600"})):
        b = Binance(at(2))
        b.fail = [f]
        run(b)
        assert b.calls == ["AAAUSDT"] and b.rc == 1 and rows() == {} and not feed(at(2, 2))[1], f


def test_the_run_ends_itself(monkeypatch):
    monkeypatch.setattr(S, "RUN_MAX_S", 2.5)
    doc = run(b := Binance(at(2)))
    assert b.calls == SYMBOLS[:3] and "minutes are up; 2 of 5 coins not asked" in doc["notes"]["stopped"]


# ---------------------------------------------------------------- the second run, a missed one

def test_a_second_run_on_the_same_day_asks_no_coin_and_changes_nothing():
    run(Binance(at(2)))
    p, j = pit.path(S.SOURCE, "supply"), pit.path(S.SOURCE, "jumps")
    before = p.read_bytes(), j.read_bytes()
    b = Binance(at(2, 5), {s: {D1: "7", D2: "7"} for s in SYMBOLS})
    doc = run(b)
    assert b.calls == ["exchangeInfo", "24hr"] and (p.read_bytes(), j.read_bytes()) == before
    assert b.rc == 0 and doc["errors"] == {} and doc["tables"]["supply"]["have"] == 5


def test_a_stored_day_the_source_rewrites_is_counted_and_stays():
    run(Binance(at(2)))
    v = {s: {D1: "1000.00000000", D2: "1010.00000000", D3: "1011.00000000"} for s in SYMBOLS}
    v["CCCUSDT"][D2] = "1009.00000000"
    doc = run(Binance(at(3), v))
    assert rows()["CCCUSDT", D2]["raw"] == "1010.00000000" and len(rows()) == 15
    assert doc["notes"]["rewritten"].endswith("stored day of 1 coins, the stored one stays: CCCUSDT")


def test_a_missed_run_is_red_and_then_filled_as_backfilled():
    run(Binance(at(2)))
    assert feed(at(3, 2, 50))[1] and not feed(at(3, 3, 10))[1]
    v = {s: {D1: "1000", D2: "1010.00000000", D3: "1011", D4: "1012"} for s in SYMBOLS}
    doc = run(Binance(at(4), v))
    r = rows()["AAAUSDT", D3]
    assert r["backfilled"] and r["known_us"] == D4 and doc["tables"]["supply"]["gaps"] == 0 and feed(at(4, 2))[1]


def test_a_day_that_stayed_under_the_bar_is_a_gap():
    v = {s: {D1: "1000", D2: "1010", D3: "1011", D4: "1012"} for s in SYMBOLS}
    for s in SYMBOLS[:2]:
        del v[s][D3]
    doc = run(Binance(at(4), v))
    assert doc["errors"] == {} and doc["tables"]["supply"]["gaps"] == 1
    assert "supply 1 gaps in 7 days" in feed(at(4, 2))[2]


# ---------------------------------------------------------------- the map and the job table

def test_the_map_is_code_and_names_the_units_apart():
    assert len(S.COINS) == len(set(S.COINS)) == 515
    units = {b: S.unit_of(b) for b in S.COINS if S.unit_of(b)[1] > 1}
    assert units["1000PEPE"] == ("PEPE", 1000) and units["1000000MOG"] == ("MOG", 1_000_000)
    assert units["1MBABYDOGE"] == ("BABYDOGE", 1_000_000) and len(units) == 12
    assert S.unit_of("1INCH") == ("1INCH", 1) and S.unit_of("BTC") == ("BTC", 1)
    assert not list(Path(S.__file__).parent.glob("supply*.json"))


def test_the_job_the_dataset_and_the_feed():
    t = jobs.load_table(REPO_TABLE)
    job = t.jobs["free-supply"]
    assert job["command"] == "python -m lab.collect.supply" and job["schedule"] == "45 1 * * *"
    assert job["kind"] == "lab" and job["image"] == "pythia-lab" and "heavy" not in job["locks"] and job["enabled"]
    assert S.RUN_MAX_S < jobs.parse_duration("40m")
    f = next(f for f in t.feeds if f["name"] == "supply")
    assert (f["status"], f["job"], f["max_gaps"]) == ("free/supply/health.json", "free-supply", 0)
    # over the age of the day's stamp when the next run is through, under a second missed one
    assert 24 * 3600 + 105 * 60 + S.RUN_MAX_S < f["max_age_s"] == 27 * 3600
    assert next(d for d in t.datasets if d["name"] == "supply")["path"] == "free/supply"
