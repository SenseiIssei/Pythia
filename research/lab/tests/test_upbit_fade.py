"""The Upbit listing fade's paper book (lab.paper.upbit_fade) on a fake Hyperliquid, a fake Upbit and a small lake: no
event, an event without a contract, several at once, data gaps, a restart in the middle of the hold, funding, a
tripling, and that the (switched off) job and its feed know the book. Nothing fetched.

Run from research/lab:  python -m pytest tests/test_upbit_fade.py
"""

from __future__ import annotations

import json
import re
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import polars as pl
import pytest

from lab.paper import upbit_fade as B

D = date(2026, 12, 20)                                  # the listing day
H, DAY = B.HOUR_MS, B.DAY_MS
START = B.ms_of(D - timedelta(days=1)) + 12 * H         # the book's first run
SEEN = B.ms_of(D) + 3 * H                               # the collector sees the market
ENTRY = B.ms_of(D + timedelta(days=1)) + B.ENTRY_MS
EXIT = B.ms_of(D + timedelta(days=8)) + B.ENTRY_MS
SEEDED_US = (START - DAY) * 1000
EVENTS = ("NEWA", "NEWB", "NEWC", "NEWD", "NEWE")
CONTROLS = {"C1": 1.1e6, "C2": 0.9e6, "C3": 1.3e6, "C4": 0.7e6, "C5": 2.0e6, "C6": 0.45e6, "C7": 5e6, "C8": 0.1e6}


@pytest.fixture(autouse=True)
def no_net(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setattr(B.time, "sleep", lambda s: None)
    monkeypatch.delenv("PYTHIA_FREE", raising=False)


class Fake:
    """Hyperliquid and Upbit: flat prices but where `path` says, books +-1 bp deep, funding `rate` an hour."""

    def __init__(self):
        self.now = START
        self.lev = {"BTC": 40, **{c: 3 for c in EVENTS}, **{c: 5 for c in CONTROLS}}
        self.base = {"BTC": 100_000.0, **{c: 1.0 for c in EVENTS}, **{c: 2.0 for c in CONTROLS}}
        self.path, self.rate, self.gap, self.dead = {}, {}, set(), {}
        self.fail, self.calls = set(), []
        self.listed = {f"KRW-{c}": D for c in EVENTS}

    def px(self, coin, t):
        f = self.path.get(coin)
        return f(t) if f else self.base[coin]

    def __call__(self, body, tries=3):
        typ = body["type"]
        self.calls.append(typ)
        if typ in self.fail or "all" in self.fail:
            raise OSError("down")
        if typ == "metaAndAssetCtxs":
            names = sorted(self.lev)
            return [{"universe": [{"name": n, "maxLeverage": self.lev[n]} for n in names]},
                    [{"markPx": str(self.px(n, self.now))} for n in names]]
        if typ == "l2Book":
            p = self.px(body["coin"], self.now)
            return {"time": self.now + 50, "levels": [[{"px": str(p * 0.9999), "sz": "1e9"}],
                                                      [{"px": str(p * 1.0001), "sz": "1e9"}]]}
        if typ == "candleSnapshot":
            q = body["req"]
            step = DAY if q["interval"] == "1d" else H
            t0 = -(-q["startTime"] // step) * step
            out = []
            for t in range(t0, min(q["endTime"] + 1, self.now), step):
                if t + step > self.now or t in self.dead.get(q["coin"], ()):
                    continue
                o, c = self.px(q["coin"], t), self.px(q["coin"], t + step)
                out.append({"t": t, "o": str(o), "c": str(c), "h": str(max(o, c)), "l": str(min(o, c)), "v": "1000"})
            return out
        if typ == "fundingHistory":
            r = self.rate.get(body["coin"], 0.0)
            hours = range(body["startTime"] // H, min(body["endTime"], self.now) // H + 1)
            return [{"time": k * H + 20, "fundingRate": str(r)} for k in hours
                    if body["startTime"] < k * H + 20 <= min(body["endTime"], self.now) and k * H not in self.gap]
        raise AssertionError(body)

    def upbit(self, path, tries=3):
        if "upbit" in self.fail or "all" in self.fail:
            raise OSError("down")
        m = re.search(r"markets?=([A-Z0-9,-]+)", path).group(1)
        if path.startswith("/candles/days"):
            first, today = self.listed[m], B.day_of(self.now)
            return [{"market": m, "candle_date_time_utc": f"{first + timedelta(days=i)}T00:00:00"}
                    for i in range((today - first).days + 1)][:200]
        out = [{"market": "KRW-USDT", "trade_price": 1400.0}]
        for x in m.split(","):
            if x != "KRW-USDT":
                out.append({"market": x, "trade_price": 1400.0 * self.px(x.split("-", 1)[1], self.now)})
        return out


@pytest.fixture
def ex(monkeypatch):
    f = Fake()
    monkeypatch.setattr(B, "ask", f)
    monkeypatch.setattr(B, "upbit", f.upbit)
    return f


def lake(root: Path, perps=("NEWA",)) -> None:
    """Binance daily bars from 2026-09-01: the events' perps at 1M USD a day, the controls at their sizes, BTC."""
    sizes = {**{c: 1e6 for c in perps}, **CONTROLS, "BTC": 1e10}
    for c, qv in sizes.items():
        d0 = date(2026, 9, 1)
        days = [d0 + timedelta(days=i) for i in range((date(2026, 12, 26) - d0).days)]
        df = pl.DataFrame({"open_time_us": [B.ms_of(x) * 1000 for x in days], "quote_volume": [qv] * len(days)})
        p = root / "hist/binance_um/klines_1d" / f"symbol={c}USDT"
        p.mkdir(parents=True, exist_ok=True)
        for name, lo, hi in (("2026-09", date(2026, 9, 1), date(2026, 11, 1)),
                             ("2026-11", date(2026, 11, 1), date(2026, 12, 1)), ("2026-12", date(2026, 12, 1), None)):
            a = B.ms_of(lo) * 1000
            b = B.ms_of(hi) * 1000 if hi else 1 << 62
            df.filter(pl.col("open_time_us").is_between(a, b, closed="left")).write_parquet(p / f"{name}.parquet")


def collector(root: Path, now: int, seen: dict[str, int], fresh: bool = True) -> None:
    p = root / "free/upbit_quotes/state.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"seeded_us": SEEDED_US, "last_read_us": (now - 60_000 if fresh else now - 3 * H) * 1000,
                             "seen": {"KRW-BTC": SEEDED_US, **{m: t * 1000 for m, t in seen.items()}}}))


def step(root, ex, now, seen, fresh=True):
    ex.now = now
    collector(root, now, seen, fresh)
    return B.run(root, now=now)


def health(root):
    return json.loads((root / "paper/upbit_fade/health.json").read_text())


# ---------------------------------------------------------------- the cases

def test_constants_are_the_study_s():
    from lab.experiments import upbit_listing_fade as U
    assert (B.PEGGED, B.RENAMED, B.ALIAS, B.MULTIPLIERS) == (U.PEGGED, U.RENAMED, U.ALIAS, U.MULTIPLIERS)
    assert (B.HOLD, B.MIN_AGE, B.BREAK, B.CLASH) == (U.HOLD, U.MIN_AGE, U.BREAK, U.CLASH)
    assert B.BOUND * B.N * B.MAX_OPEN <= B.CASH


def test_no_event(tmp_path, ex):
    st = step(tmp_path, ex, START, {})
    st = step(tmp_path, ex, ENTRY, {})
    assert st["events"] == {} and not st["ended"]
    h = health(tmp_path)
    assert h["errors"] == {} and h["notes"] == {"book": "no event open"}
    assert set(ex.calls) == set()                                   # nothing asked of Hyperliquid


def test_old_list_turns_the_feed_red(tmp_path, ex):
    step(tmp_path, ex, START, {}, fresh=False)
    assert "upbit-quotes" in health(tmp_path)["errors"]


def test_event_without_a_contract(tmp_path, ex):
    lake(tmp_path)
    ex.listed["KRW-NOPE"] = D
    ex.base["NOPE"] = 1.0
    step(tmp_path, ex, START, {})
    seen = {"KRW-NOPE": SEEN}
    st = step(tmp_path, ex, SEEN + 300_000, seen)
    assert st["events"]["KRW-NOPE"]["status"] == "waiting" and st["events"]["KRW-NOPE"]["d"] == str(D)
    st = step(tmp_path, ex, ENTRY, seen)
    e = st["events"]["KRW-NOPE"]
    assert e["status"] == "out" and e["reason"] == "no live Hyperliquid perp"
    assert health(tmp_path)["errors"] == {}


def test_listing_before_the_book_or_seen_late(tmp_path, ex):
    step(tmp_path, ex, START, {})
    ex.listed["KRW-NEWA"] = D - timedelta(days=10)                  # traded long before the collector saw it
    st = step(tmp_path, ex, SEEN + 300_000, {"KRW-NEWA": SEEN})
    assert st["events"]["KRW-NEWA"]["status"] == "out"
    # seen before the book's first run: not the book's
    st = step(tmp_path, ex, SEEN + 600_000, {"KRW-NEWA": SEEN, "KRW-NEWB": START - H})
    assert "KRW-NEWB" not in st["events"]


def test_one_event_round_trip_with_funding(tmp_path, ex):
    lake(tmp_path)
    ex.rate = {"NEWA": 1e-5, "BTC": 2e-6}
    seen = {"KRW-NEWA": SEEN}
    step(tmp_path, ex, START, {})
    st = step(tmp_path, ex, ENTRY - 10 * B.MIN_MS, seen)            # before 00:30: waits
    assert st["events"]["KRW-NEWA"]["status"] == "waiting"
    st = step(tmp_path, ex, ENTRY, seen)
    e = st["events"]["KRW-NEWA"]
    assert e["status"] == "open" and e["coin_in"] == pytest.approx(0.9999) and e["btc_in"] == pytest.approx(100_010)
    assert e["max_lev"] == 3 and e["perp"] == "NEWAUSDT"
    assert [c["perp"] for c in e["controls"]] == ["C1USDT", "C2USDT", "C3USDT", "C4USDT", "C5USDT"]
    st = step(tmp_path, ex, EXIT, seen)
    e = st["events"]["KRW-NEWA"]
    assert e["status"] == "closed" and not e["liquidated"] and e["fund_missing"] == 0
    coin_px, btc_px = -(1.0001 / 0.9999 - 1), 0.9999 / 1.0001 - 1
    f_coin, f_btc = 168 * 1e-5 / 0.9999, -168 * 2e-6 / 1.0001
    fees = B.FEE * (1 + 1.0001 / 0.9999) + B.FEE * (2 + btc_px)
    assert e["f_coin"] == pytest.approx(f_coin) and e["f_btc"] == pytest.approx(f_btc)
    assert e["net"] == pytest.approx(coin_px + btc_px + f_coin + f_btc - fees)
    assert e["net_flat"] == pytest.approx(168 * 1e-5 / 0.9999 - 168 * 2e-6 / 1.0001 - B.FLAT)
    assert e["cost"] == pytest.approx(-(4e-4 * 0.99995) - fees, abs=2e-6)
    for c in e["controls"]:                                         # flat at 2.0, no funding, the same BTC leg
        assert c["net"] == pytest.approx(-(1.0001 / 0.9999 - 1) - B.FEE * (1 + 1.0001 / 0.9999)
                                         + btc_px + f_btc - B.FEE * (2 + btc_px))
    row = (tmp_path / "paper/upbit_fade/journal.csv").read_text().splitlines()
    assert row[0].startswith("day,market,status,equity_usd") and len(row) == 2
    lt = json.loads((tmp_path / "paper/upbit_fade/latest.json").read_text())
    assert lt["summary"]["counts"]["entered"] == 1 and lt["open"] == []


def test_funding_gap_is_filled_with_the_mean(tmp_path, ex):
    lake(tmp_path)
    ex.rate = {"NEWA": 1e-5}
    ex.gap = {ENTRY // H * H + k * H for k in (5, 6, 7)}         # both legs: 3 each
    seen = {"KRW-NEWA": SEEN}
    step(tmp_path, ex, START, {})
    step(tmp_path, ex, ENTRY, seen)
    e = step(tmp_path, ex, EXIT, seen)["events"]["KRW-NEWA"]
    assert e["fund_missing"] == 6 and e["f_coin"] == pytest.approx(168 * 1e-5 / 0.9999)


def test_several_at_once(tmp_path, ex):
    lake(tmp_path, EVENTS)
    seen = {f"KRW-{c}": SEEN + i for i, c in enumerate(EVENTS)}
    step(tmp_path, ex, START, {})
    st = step(tmp_path, ex, ENTRY, seen)
    status = {m: e["status"] for m, e in st["events"].items()}
    assert sorted(status.values()) == ["open"] * 4 + ["skipped"]
    assert status["KRW-NEWE"] == "skipped" and st["events"]["KRW-NEWE"]["reason"] == "4 events open"
    for e in st["events"].values():                                 # no event coin is another's control
        assert not {c["perp"] for c in e.get("controls", [])} & {f"{c}USDT" for c in EVENTS}
    st = step(tmp_path, ex, EXIT, seen)
    assert B.counts(st)["entered"] == 4 and B.counts(st)["open"] == 0


def test_data_gap_in_the_daily_candles_is_no_event(tmp_path, ex):
    lake(tmp_path)
    ex.dead["NEWA"] = {B.ms_of(D - timedelta(days=12))}
    step(tmp_path, ex, START, {})
    e = step(tmp_path, ex, ENTRY, {"KRW-NEWA": SEEN})["events"]["KRW-NEWA"]
    assert e["status"] == "out" and e["reason"].startswith("Hyperliquid perp dead or reused: 1 of 31 days")


def test_down_through_the_window_is_missed(tmp_path, ex):
    lake(tmp_path)
    seen = {"KRW-NEWA": SEEN}
    step(tmp_path, ex, START, {})
    step(tmp_path, ex, SEEN + 300_000, seen)
    ex.fail = {"all"}
    for k in range(4):                                              # 00:30 to 03:30, every run fails
        st = step(tmp_path, ex, ENTRY + k * H, seen)
        assert st["events"]["KRW-NEWA"]["status"] == "waiting"
        assert "KRW-NEWA" in health(tmp_path)["errors"]
    ex.fail = set()
    st = step(tmp_path, ex, ENTRY + DAY, seen)
    e = st["events"]["KRW-NEWA"]
    assert e["status"] == "missed" and e["eligible"] is True
    assert health(tmp_path)["errors"]["KRW-NEWA"].startswith("missed")
    assert B.counts(st)["missed_eligible"] == 1


def test_restart_in_the_middle_of_the_hold(tmp_path, ex):
    lake(tmp_path)
    ex.rate = {"NEWA": 1e-5}
    seen = {"KRW-NEWA": SEEN}
    step(tmp_path, ex, START, {})
    step(tmp_path, ex, ENTRY, seen)
    st = step(tmp_path, ex, ENTRY + 3 * DAY, seen)                  # a new process reads the record
    assert st["events"]["KRW-NEWA"]["status"] == "open"
    assert st["events"]["KRW-NEWA"]["checked"] == str(D + timedelta(days=4))
    n = len(ex.calls)
    step(tmp_path, ex, ENTRY + 3 * DAY + H, seen)                   # checked once a day
    assert len(ex.calls) == n
    ex.fail = {"all"}
    st = step(tmp_path, ex, EXIT, seen)                             # the exit run fails: still open, red
    assert st["events"]["KRW-NEWA"]["status"] == "open" and "KRW-NEWA" in health(tmp_path)["errors"]
    ex.fail = set()
    st = step(tmp_path, ex, EXIT + H, seen)
    e = st["events"]["KRW-NEWA"]
    assert e["status"] == "closed" and e["late_ms"] == H
    assert e["f_coin"] == pytest.approx((168 + 1) * 1e-5 / 0.9999)


def tripling(top, rate=0.0):
    def f(t):
        return 1.0 + (top - 1.0) * min(1.0, max(0.0, (t - ENTRY) / (3 * DAY)))
    return f, rate


def test_a_tripling_with_f_s_funding_survives(tmp_path, ex):
    lake(tmp_path)
    ex.path["NEWA"], _ = tripling(3.0)
    # F paid 56 % of N: the hourly rate that pays that on this path's closes
    closes = sum(ex.path["NEWA"](ENTRY // H * H + (k + 1) * H) for k in range(168))
    ex.rate = {"NEWA": -0.56 / closes * 0.9999}
    seen = {"KRW-NEWA": SEEN}
    step(tmp_path, ex, START, {})
    step(tmp_path, ex, ENTRY, seen)
    for k in range(1, 8):
        st = step(tmp_path, ex, ENTRY + k * DAY, seen)
    e = st["events"]["KRW-NEWA"]
    assert e["status"] == "closed" and not e["liquidated"]
    assert e["f_coin"] == pytest.approx(-0.56, abs=0.01) and e["coin_px"] == pytest.approx(-2.0, abs=0.01)
    assert e["peak"] == pytest.approx(2.0, abs=0.01)
    assert B.equity(st) == pytest.approx(B.CASH + B.N * e["net"]) and not st["ended"]


def test_a_rise_to_four_times_is_liquidated_and_two_end_the_book(tmp_path, ex):
    lake(tmp_path, ("NEWA", "NEWB"))
    ex.path["NEWA"], _ = tripling(4.0)
    seen = {"KRW-NEWA": SEEN}
    step(tmp_path, ex, START, {})
    step(tmp_path, ex, ENTRY, seen)
    st = step(tmp_path, ex, ENTRY + 4 * DAY, seen)                  # found at the daily check
    e = st["events"]["KRW-NEWA"]
    assert e["status"] == "closed" and e["liquidated"]
    # (h - 1) + h / 6 >= 3.2 first at h = 3.6: 0.8667 of the 72 hours' rise, the hour that ends after it
    assert e["exit_ms"] == -(-(ENTRY + 0.8667 * 3 * DAY) // H) * H
    assert e["net"] == pytest.approx(-3.2 - B.FEE + e["btc_px"] + e["f_btc"] - B.FEE * (2 + e["btc_px"]))
    assert st["ended"] is None
    # a second one, three weeks later
    d2 = D + timedelta(days=21)
    ex.listed["KRW-NEWB"] = d2
    e2 = B.ms_of(d2 + timedelta(days=1)) + B.ENTRY_MS
    ex.path["NEWB"] = lambda t: 1.0 + 3.0 * min(1.0, max(0.0, (t - e2) / (3 * DAY)))
    seen["KRW-NEWB"] = B.ms_of(d2) + 3 * H
    step(tmp_path, ex, e2, seen)
    st = step(tmp_path, ex, e2 + 4 * DAY, seen)
    assert st["ended"] == "not passed: a second liquidated short, the margin rule does not hold"
    n = len(ex.calls)
    st = step(tmp_path, ex, e2 + 5 * DAY, seen)                     # an ended book asks nothing
    assert len(ex.calls) == n


def test_judgement_rules():
    def ev(i, net, ctl):
        d = date(2027, 1, 1) + timedelta(days=9 * i)
        return {"market": f"KRW-X{i}", "status": "closed", "d": str(d), "net": net, "exit_ms": B.ms_of(d) + 8 * DAY,
                "peak": 0.1, "controls": [{"net": ctl}]}
    st = {"start_ms": 0, "ended": None,
          "events": {f"KRW-X{i}": ev(i, 0.05 + (0.02 if i % 2 else -0.02), 0.0) for i in range(40)}}
    assert all(r["pass"] for r in B.judge(st))
    assert B.ended(st, date(2028, 1, 1)) == "passed: a proposal to the owner, nothing more"
    for i in range(30):
        st["events"][f"KRW-M{i}"] = {"market": f"KRW-M{i}", "status": "missed", "eligible": True}
    bad = [r["rule"] for r in B.judge(st) if not r["pass"]]
    assert bad == ["at least 40 events, at most 20 % of the eligible missed"]


def test_fill_marks_a_thin_book():
    px, thin = B.fill([(1.0, 10.0), (1.1, 10.0)], 50.0)
    assert thin and px == pytest.approx(50.0 / (10 + 10 + 29 / 1.1))
    assert B.fill([(2.0, 100.0)], 50.0) == (2.0, False)


def test_names():
    uni = {"kPEPE": {}, "BTC": {}, "MET": {}, "POL": {}}
    assert B.hl_of("PEPE", uni) == "kPEPE" and B.hl_of("MET2", uni) == "MET" and B.hl_of("XYZ", uni) is None
    assert B.coin_of("1000PEPEUSDT") == "PEPE" and B.coin_of("MATICUSDT") == "POL"
    assert B.hl_of_binance("1000PEPEUSDT", uni) == "kPEPE" and B.hl_of_binance("MATICUSDT", uni) == "POL"


def test_job_feed_and_trial():
    root = Path(__file__).resolve().parents[2]
    jobs = (root / "ops/jobs.yaml").read_text(encoding="utf-8")
    block = jobs.split("- name: paper-upbit-fade\n", 1)[1].split("\n\n", 1)[0]
    assert "command: python -m lab.paper.upbit_fade" in block and "enabled: false" in block
    assert 'schedule: "30 0-3 * * *"' in block
    assert "status: paper/upbit_fade/health.json" in jobs.split("- name: upbit-fade\n", 1)[1].split("\n  -", 1)[0]
    from lab.ops import trial_audit
    assert any(r[0] == "upbit_fade" and r[2] == 1 for r in trial_audit.DECLARED)
