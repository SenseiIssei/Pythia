"""The Upbit listing watch (lab.collect.upbit_quotes, results/upbit_quotes_prereg.md) on recorded answers, no network:
Upbit's market list and Kraken Futures' tickers of 2026-12-24 (tests/fixtures/upbit_quotes, the list cut to the won
markets and five others), the venues' listings and books of C2's fixtures. Seeding, a new market, a short answer, a
coin without a perp, 429s, a watch over its 8 days, the feed row, the report, the job table.

Run from research/lab:  python -m pytest tests/test_upbit_quotes.py
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from email.message import Message
from pathlib import Path

import polars as pl
import pytest

from lab import report
from lab.collect import perps_books as pb
from lab.collect import pit
from lab.collect import upbit_quotes as uq
from lab.ops import jobs

FIX = Path(__file__).parent / "fixtures" / "upbit_quotes"
BOOKS = Path(__file__).parent / "fixtures" / "perps_books"
REPO_TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
UTC = timezone.utc
SLOT = uq.SLOT_US


def us(*a) -> int:
    return int(datetime(*a, tzinfo=UTC).timestamp() * 1e6)


T0 = us(2026, 12, 1, 10, 0, 3)          # the seed; the new market shows 5 minutes later
T1 = T0 + SLOT

_cache: dict[Path, object] = {}


def fix(p: Path):
    if p not in _cache:
        _cache[p] = json.loads(p.read_text())
    return _cache[p]


class Clock:
    def __init__(self, t_us: int):
        self.t, self.slept = t_us / 1e6, []

    def __call__(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        self.slept.append(s)
        self.t += s


class Answers:
    """The recorded answers. `hide`: markets missing from Upbit's list; `keep`: only its first won markets;
    `refuse`: {venue: how many 429s}; `down`: venues that fail."""

    def __init__(self, hide=(), keep: int | None = None, refuse: dict | None = None, down=(), upbit=None):
        self.hide, self.keep, self.refuse, self.down, self.upbit = set(hide), keep, dict(refuse or {}), set(down), upbit
        self.calls: list[str] = []

    def __call__(self, url: str, body: dict | None = None):
        venue = "upbit" if "upbit" in url else "kraken_futures" if "kraken" in url else "hyperliquid"
        self.calls.append(venue)
        if venue in self.down:
            raise urllib.error.URLError("down")
        if self.refuse.get(venue):
            self.refuse[venue] -= 1
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", Message(), io.BytesIO(b""))
        if venue == "upbit":
            assert url == uq.UPBIT_MARKETS and body is None
            if self.upbit is not None:
                return self.upbit
            out = [m for m in fix(FIX / "markets.json") if m["market"] not in self.hide]
            return out if self.keep is None else out[: self.keep]
        if url == pb.KF_INSTRUMENTS:
            return fix(BOOKS / "kf_instruments.json")
        if "/tickers/" in url:
            return fix(FIX / f"kf_ticker_{url.rsplit('/', 1)[1]}.json")
        if url.startswith("https://futures.kraken.com/derivatives/api/v3/orderbook"):
            return fix(BOOKS / f"kf_book_{url.split('symbol=')[1]}.json")
        if body == {"type": "metaAndAssetCtxs"}:
            return fix(BOOKS / "hl_meta.json")
        assert body["type"] == "l2Book"
        return fix(BOOKS / f"hl_book_{body['coin']}.json")


@pytest.fixture(autouse=True)
def lake(tmp_path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setattr(pit, "FREE", data / "free")
    monkeypatch.setattr(report, "REPORTS", data / "reports")
    monkeypatch.setenv("PYTHIA_PERPS_BOOKS", str(data / "perps_books"))
    return data


def one_run(t_us: int, answers: Answers | None = None):
    c, a = Clock(t_us), answers or Answers()
    return uq.run(fetch=a, sleep=c.sleep, clock=c), a, c


def seeded(*hide: str) -> dict:
    """The seed without these markets; they are new to the next full list."""
    return one_run(T0, Answers(hide=hide))[0]


def feed(lake: Path, now_us: int) -> tuple[bool, str]:
    t = jobs.load_table(REPO_TABLE)
    t.data = lake
    f = next(f for f in t.feeds if f["name"] == "upbit-quotes")
    _, ok, detail = jobs.feed_check(t, f, datetime.fromtimestamp(now_us / 1e6, UTC))
    return ok, detail


def books() -> pl.DataFrame:
    return pl.concat([pl.read_parquet(p) for p in sorted((pit.FREE / uq.SOURCE / "books").glob("*.parquet"))])


# ---------------------------------------------------------------- Upbit's list

def test_the_first_list_only_seeds(lake):
    doc = seeded()
    st = uq.load_state()
    won = [m["market"] for m in fix(FIX / "markets.json") if m["market"].startswith("KRW-")]
    assert sorted(st["seen"]) == sorted(won) and st["last_n"] == len(won) == 308      # BTC and USDT markets left out
    assert "watches" not in st and doc["exit"] == 0 and doc["errors"] == {}
    assert not pit.path(uq.SOURCE, "listings").exists() and not (pit.FREE / uq.SOURCE / "books").exists()
    ok, detail = feed(lake, T0)
    assert ok and detail.startswith("no listing being watched") and "308 rows" in detail
    _, a, _ = one_run(T1)
    assert a.calls == ["upbit"]                                   # nothing new: one call


def test_a_first_list_that_is_short_seeds_nothing():
    doc, _, _ = one_run(T0, Answers(keep=100))
    assert not uq.load_state().get("seen") and "too few to seed" in doc["notes"]["upbit list"]
    one_run(T1)
    assert len(uq.load_state()["seen"]) == 308 and "watches" not in uq.load_state()


def test_a_short_answer_never_reads_as_listings(lake):
    seeded()
    before = uq.load_state()
    doc, _, _ = one_run(T1, Answers(keep=200))
    st = uq.load_state()
    assert "200 won markets against 308" in doc["notes"]["upbit list"] and doc["errors"] == {}
    assert st["last_n"] == 308 and st["last_read_us"] == before["last_read_us"] and st["seen"] == before["seen"]
    one_run(T1 + SLOT)                                            # the full list again: nothing new
    assert "watches" not in uq.load_state()
    # a market that vanishes from an accepted list and comes back is not new either
    one_run(T1 + 2 * SLOT, Answers(hide=["KRW-DOGE"]))
    one_run(T1 + 3 * SLOT)
    assert "watches" not in uq.load_state()


def test_many_new_markets_at_once_are_a_bad_answer():
    seeded(*[m["market"] for m in fix(FIX / "markets.json") if m["market"].startswith("KRW-")][:uq.MAX_NEW + 1])
    doc, a, _ = one_run(T1)
    assert "11 new won markets at once" in doc["notes"]["upbit list"]
    assert "watches" not in uq.load_state() and a.calls == ["upbit"]


@pytest.mark.parametrize("bad,word", [(dict(down=["upbit"]), "not read"), (dict(keep=200), "skipped"),
                                      (dict(upbit={"error": "x"}), "not read")])
def test_a_list_not_read_for_two_hours_is_red(lake, bad, word):
    seeded()
    n = 2 * uq.HOUR_US // SLOT
    for k in range(1, n + 2):
        doc, _, _ = one_run(T0 + k * SLOT, Answers(**bad))
        ok, detail = feed(lake, T0 + k * SLOT)
        assert ok == (k <= n)
    assert word in doc["errors"]["Upbit list"] and "2 h old" in detail
    one_run(T0 + (n + 2) * SLOT)
    assert feed(lake, T0 + (n + 2) * SLOT)[0]


def test_an_unreadable_state_is_no_new_seed():
    seeded()
    uq.state_path().write_text("{")
    with pytest.raises(ValueError):
        one_run(T1)


# ---------------------------------------------------------------- a new market

def test_a_new_market_is_watched_on_both_venues_with_btc_beside(lake):
    seeded("KRW-DOGE")
    doc, a, _ = one_run(T1)
    w = uq.load_state()["watches"]["KRW-DOGE"]
    assert w["first_us"] == T1 and w["prev_us"] == T0 and w["end_us"] == T1 // SLOT * SLOT + 8 * uq.DAY_US
    assert w["symbols"] == {"hyperliquid": "DOGE", "kraken_futures": "PF_DOGEUSD"}
    # Upbit 1; Hyperliquid listing and marks 1, books 2; Kraken Futures listing 1, books 2, tickers 2
    assert [a.calls.count(v) for v in ("upbit", "hyperliquid", "kraken_futures")] == [1, 3, 5]
    df = books()
    assert sorted(df.select("venue", "symbol").iter_rows()) == [
        ("hyperliquid", "BTC"), ("hyperliquid", "DOGE"), ("kraken_futures", "PF_DOGEUSD"),
        ("kraken_futures", "PF_XBTUSD")]
    assert set(pit.PIT) <= set(df.columns) and df["slot_us"].unique().to_list() == [T1 // SLOT * SLOT]
    assert (df["known_us"] >= df["collected_us"]).all() and (df["collected_us"] >= T1).all()
    assert not df["backfilled"].any() and df["bid_px"].list.len().max() == pb.LEVELS
    r = df.row(by_predicate=pl.col("symbol") == "PF_DOGEUSD", named=True)
    assert (r["mark_px"], r["funding_rate"]) == (0.05022482438, 1.58403875e-05) and r["coin"] == "DOGE"
    ctx = dict(zip([u["name"] for u in fix(BOOKS / "hl_meta.json")[0]["universe"]], fix(BOOKS / "hl_meta.json")[1]))
    r = df.row(by_predicate=pl.col("symbol") == "DOGE", named=True)
    assert (r["mark_px"], r["funding_rate"]) == (float(ctx["DOGE"]["markPx"]), float(ctx["DOGE"]["funding"]))
    e = pit.read(uq.SOURCE, "listings").to_dicts()
    assert len(e) == 1 and e[0]["status"] == "watched" and e[0]["name"] == "Dogecoin" and e[0]["ts_us"] == T1
    assert feed(lake, T1) == (True, "watching DOGE, Upbit list 0 h old, 308 rows")
    assert not (lake / "perps_books").exists()                    # C2's own recording is never touched
    # the next runs: 8 calls (the listing is not asked again); a second run in a slot only reads Upbit's list
    _, a, _ = one_run(T1 + SLOT)
    assert len(a.calls) == 8 and books().height == 8
    _, a, _ = one_run(T1 + SLOT + 60_000_000)
    assert a.calls == ["upbit"] and books().height == 8


def test_a_thousands_perp_and_a_venue_without_the_coin():
    seeded("KRW-PEPE")
    one_run(T1)
    assert uq.load_state()["watches"]["KRW-PEPE"]["symbols"] == {"hyperliquid": "kPEPE", "kraken_futures": None}
    assert sorted(books()["symbol"]) == ["BTC", "kPEPE"] and set(books()["venue"]) == {"hyperliquid"}
    assert uq.hl_symbol("AITO", {"KAITO"}) is None and uq.kf_symbol("MATIC", {"POL": "PF_POLUSD"}) == "PF_POLUSD"


def test_two_watches_share_btc():
    seeded("KRW-DOGE", "KRW-SOL")
    one_run(T1, Answers(hide=["KRW-SOL"]))
    a = Answers()
    a.down = {"kraken_futures"}
    one_run(T1 + SLOT, a)
    df = books().filter((pl.col("slot_us") == (T1 + SLOT) // SLOT * SLOT) & (pl.col("venue") == "hyperliquid"))
    assert sorted(df["symbol"]) == ["BTC", "DOGE", "SOL"]


def test_a_coin_without_a_perp_is_one_row(lake):
    seeded("KRW-ZRX")
    one_run(T1)
    for k in range(1, 4):
        _, a, _ = one_run(T1 + k * SLOT)
        assert a.calls == ["upbit"]
    e = pit.read(uq.SOURCE, "listings").to_dicts()
    assert [(x["market"], x["status"], x["hyperliquid"], x["kraken_futures"]) for x in e] == [
        ("KRW-ZRX", "no perp", None, None)]
    assert not (pit.FREE / uq.SOURCE / "books").exists()
    ok, detail = feed(lake, T1 + 3 * SLOT)
    assert ok and detail.startswith("no listing being watched")
    md, _ = uq.render(uq.load_state(), T1 + 3 * SLOT)
    assert "| KRW-ZRX | 2026-12-01 10:05 | 2026-12-01 10:00 | no perp | no perp | none, no perp |" in md


# ---------------------------------------------------------------- failures

def test_a_429_is_backed_off_and_a_lasting_one_stops_the_venue(lake):
    seeded("KRW-DOGE")
    doc, a, c = one_run(T1, Answers(refuse={"kraken_futures": 2, "hyperliquid": 99}))
    assert a.calls.count("hyperliquid") == pb.TRIES_429 and [s for s in c.slept if s >= 2] == [2, 4, 8, 2, 4]
    assert "HTTP 429 from Hyperliquid (its rate limit)" in doc["notes"]["hyperliquid"]
    assert set(books()["venue"]) == {"kraken_futures"} and books().height == 2 and doc["exit"] == 0
    w = uq.load_state()["watches"]["KRW-DOGE"]
    assert "hyperliquid" not in w["symbols"] and not pit.path(uq.SOURCE, "listings").exists()
    # the unread venue counts as missing until it answers; its row and its books come with the next run
    assert uq.coverage(w, books(), 0, T1 + 1) == (2, 4)
    one_run(T1 + SLOT)
    assert uq.load_state()["watches"]["KRW-DOGE"]["symbols"]["hyperliquid"] == "DOGE"
    assert pit.read(uq.SOURCE, "listings")["ts_us"].to_list() == [T1]


def test_a_429_from_upbit_is_asked_once_and_the_watch_goes_on():
    seeded("KRW-DOGE")
    one_run(T1)
    doc, a, _ = one_run(T1 + SLOT, Answers(refuse={"upbit": 9}))
    assert a.calls.count("upbit") == 1 and len(a.calls) == 8 and doc["notes"]["upbit list"] == "not read, HTTP 429"
    assert books().height == 8 and doc["exit"] == 0


def test_a_missing_ticker_keeps_the_book_but_not_the_slot():
    seeded("KRW-DOGE")

    class NoTicker(Answers):
        def __call__(self, url, body=None):
            if "/tickers/PF_DOGE" in url:
                return {"result": "error"}
            return super().__call__(url, body)

    one_run(T1, NoTicker())
    r = books().row(by_predicate=pl.col("symbol") == "PF_DOGEUSD", named=True)
    assert r["funding_rate"] is None and len(r["bid_px"]) == pb.LEVELS
    assert uq.coverage(uq.load_state()["watches"]["KRW-DOGE"], books(), 0, T1 + 1) == (3, 4)


def test_no_new_call_after_the_deadline():
    seeded("KRW-DOGE")
    c, a = Clock(T1), Answers()

    def slow(url, body=None):
        c.t += 50
        return a(url, body)

    uq.run(fetch=slow, sleep=c.sleep, clock=c)
    assert a.calls == ["upbit", "hyperliquid", "hyperliquid"]     # at 50, 100 and 150 s; then nothing


# ---------------------------------------------------------------- the whole watch

def test_a_watch_ends_after_8_days(lake):
    """Every 5 minutes for 24 hours, then once a clock hour; a missed hour's first run is made up in the hour."""
    seeded("KRW-DOGE")
    w0 = T1 // SLOT * SLOT
    for k in range(288):
        one_run(T1 + k * SLOT)
    assert books().height == 4 * 288
    _, a, _ = one_run(T1 + 288 * SLOT)                            # 10:05 a day later: that hour is stored
    assert a.calls == ["upbit"]
    hour = us(2026, 12, 2, 11)
    for h in range(168):
        late = 20 * 60_000_000 if h % 7 == 3 else 0
        _, a, _ = one_run(hour + h * uq.HOUR_US + late + 3_000_000)
        assert len(a.calls) == 8
    df = books()
    assert df.height == 4 * (288 + 168) and df["slot_us"].max() == us(2026, 12, 9, 10) < w0 + 8 * uq.DAY_US
    assert df.group_by("venue", "symbol", "slot_us").len()["len"].max() == 1
    st = uq.load_state()
    w = st["watches"]["KRW-DOGE"]
    assert uq.coverage(w, df, 0, w["end_us"]) == (4 * 456, 4 * 456)
    ok, detail = feed(lake, us(2026, 12, 9, 10, 1))
    assert ok and detail.startswith("watching DOGE")
    # over: only Upbit's list, green, nothing being watched
    doc, a, _ = one_run(T1 + 8 * uq.DAY_US)
    assert a.calls == ["upbit"] and doc["errors"] == {} and books().height == df.height
    ok, detail = feed(lake, T1 + 8 * uq.DAY_US)
    assert ok and detail.startswith("no listing being watched")
    md, data = uq.render(uq.load_state(), T1 + 8 * uq.DAY_US)
    assert "| ended 2026-12-09 10:05 |" in md and "1 new since, no listing being watched" in md
    assert "| KRW-DOGE | Kraken Futures | 912 / 912 | 100.0 % |" in md
    # funding: one rate for each of the 192 finished hours, from the hour first seen
    f = data["listings"][0]["venues"]["kraken_futures"]["legs"]["coin"]["funding"]
    assert f["hours"] == f["of"] == 192 and f["bps"] == pytest.approx(192 * 1.58403875e-05 * 1e4)
    size = sum(p.stat().st_size for p in (pit.FREE / uq.SOURCE).rglob("*.parquet"))
    assert size < 5e6


def test_a_finished_day_under_90_percent_is_red(lake):
    seeded("KRW-DOGE")
    n = (us(2026, 12, 2) - T1 // SLOT * SLOT) // SLOT             # 167 slots to midnight
    for k in range(n):
        if k % 8 != 7:                                            # one run in eight lost: 147 of 167
            one_run(T1 + k * SLOT)
    assert feed(lake, us(2026, 12, 1, 23, 58))[0]                 # an unfinished day is not judged
    doc, _, _ = one_run(us(2026, 12, 2, 0, 0, 3))
    assert doc["errors"]["KRW-DOGE"] == "2026-12-01 88.0 % of 668 snapshots (under 90 %)"
    ok, detail = feed(lake, us(2026, 12, 2, 0, 1))
    assert not ok and "KRW-DOGE failed: 2026-12-01 88.0 %" in detail
    doc, _, _ = one_run(T1 + 8 * uq.DAY_US)                       # the watch is over: no longer judged
    assert doc["errors"] == {}


def test_storage_over_the_budget_is_red(monkeypatch):
    seeded("KRW-DOGE")
    one_run(T1)
    monkeypatch.setattr(uq, "BUDGET_MB", 0.001)
    doc, _, _ = one_run(T1 + uq.DAY_US)
    assert doc["errors"]["storage"].startswith("2026-12-01 0.0 MB (budget 0.001 MB a day)")


# ---------------------------------------------------------------- the report

def test_report_shows_costs_and_no_price_or_return(lake):
    seeded("KRW-DOGE")
    for k in range(20):
        one_run(T1 + k * SLOT)
    now = T1 + 19 * SLOT
    md = uq.write_report(uq.load_state(), now)
    assert (lake / "reports" / "upbit_quotes" / "latest.md").read_text() == md
    d = json.loads((lake / "reports" / "upbit_quotes" / "latest.json").read_text())
    leg = d["listings"][0]["venues"]["kraken_futures"]["legs"]["coin"]
    _, (bp, bs), (ap, _) = pb.parse_kraken(fix(BOOKS / "kf_book_PF_DOGEUSD.json"))
    mid = (bp[0] + ap[0]) / 2
    c = leg["costs"]["first sight"]
    assert c["half_spread"] == pytest.approx((ap[0] - bp[0]) / 2 / mid * 1e4)
    q, left, got = 2000 / mid, 2000 / mid, 0.0
    for p, s in zip(bp, bs):                                      # the coin is sold into the bids
        x = min(left, s)
        got, left = got + x * p, left - x
    assert left == 0 and c["cost"]["2000"] == pytest.approx((1 - got / q / mid) * 1e4)
    assert leg["costs"]["after 1 hour"]["taken_us"] >= T1 + uq.HOUR_US
    assert leg["costs"]["next 00:00 UTC"] == "not yet"
    assert leg["funding"]["hours"] == 1 and leg["funding"]["bps"] == pytest.approx(0.158403875)

    def keys(x) -> set:
        return (set(x) | set().union(*map(keys, x.values())) if isinstance(x, dict) and x
                else set().union(*map(keys, x)) if isinstance(x, list) and x else set())

    assert not {k for k in keys(d) if any(b in k.lower() for b in ("px", "price", "mark_", "return", "pnl", "profit"))}
    assert "0.0502" not in md and f"{bp[0]}" not in md and f"{ap[0]}" not in md


def test_a_missing_or_one_sided_moment_is_said():
    seeded("KRW-DOGE")
    one_run(T1)
    one_run(T1 + 26 * SLOT)
    r = uq.summary("KRW-DOGE", uq.load_state()["watches"]["KRW-DOGE"], T1 + 26 * SLOT)
    assert r["venues"]["hyperliquid"]["legs"]["coin"]["costs"]["after 1 hour"] == "missing"
    df = books().head(1).with_columns(ask_px=pl.lit([], dtype=uq.LEVEL), ask_sz=pl.lit([], dtype=uq.LEVEL))
    c = uq.costs_at(df, T1 // SLOT * SLOT, False)
    assert c["half_spread"] is None and "no two-sided book" in uq._cell(c)


def test_the_next_midnight_is_a_slot_of_every_watch():
    for m in (0, 5, 23 * 60 + 55):
        t = us(2026, 12, 1) + m * 60_000_000
        w = {"slot0_us": t, "end_us": t + 8 * uq.DAY_US, "symbols": {}}
        assert uq.moments(w)["next 00:00 UTC"] == us(2026, 12, 2)
        assert us(2026, 12, 2) in uq.slots(w, 0, w["end_us"]) and len(uq.slots(w, 0, w["end_us"])) == 456


# ---------------------------------------------------------------- the request and the table

def test_the_request_names_nobody(monkeypatch):
    seen = {}

    def fake(req, timeout):
        seen.update(ua=req.get_header("User-agent"), timeout=timeout)
        return io.BytesIO(b"[]")

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    assert uq.request(uq.UPBIT_MARKETS) == [] and seen == {"ua": "market-data-collector", "timeout": 20}


def test_job_dataset_and_feed_are_in_the_table():
    t = jobs.load_table(REPO_TABLE)
    job = t.jobs["upbit-quotes"]
    assert job["command"] == "python -m lab.collect.upbit_quotes" and job["schedule"] == "*/5 * * * *"
    assert job["locks"] == ["upbit-quotes"] and uq.DEADLINE_S < job["timeout_s"] < 300 and job["alert"] is False
    assert sum("upbit-quotes" in (j.get("locks") or []) for j in t.jobs.values()) == 1
    assert next(d for d in t.datasets if d["name"] == "upbit-quotes")["path"] == "free/upbit_quotes"
    f = next(f for f in t.feeds if f["name"] == "upbit-quotes")
    assert f["job"] == "upbit-quotes" and f["max_age_s"] == uq.LIST_MAX_AGE_US / 1e6
    assert timedelta(microseconds=uq.LIST_MAX_AGE_US) == timedelta(hours=2)
