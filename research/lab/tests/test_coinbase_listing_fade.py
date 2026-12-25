"""Fading Coinbase listings (results/coinbase_listing_fade_prereg.md): the event table's exclusions from coin and day
only, the flag apart from Upbit, the trade on hand-built bars, the clustered pass rule, controls kept away from both
exchanges' listings, and a whole run that registers its one trial first and never reads the lockbox.

Run from research/lab:  python -m pytest tests/test_coinbase_listing_fade.py
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import polars as pl
import pytest

from lab import metrics
from lab.collect import pit
from lab.experiments import coinbase_listing_fade as F
from lab.experiments import coinbase_listing_fade_check as K
from lab.experiments import upbit_fade_control as C
from lab.experiments import upbit_listing_fade as U

D = date(2025, 3, 3)
A, Z = D - timedelta(days=40), D + timedelta(days=20)


@pytest.fixture(autouse=True)
def reg(tmp_path, monkeypatch):
    p = tmp_path / "trials" / "registry.jsonl"
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(p))
    return p


def perp(root, symbol, first=A, last=Z, price=lambda d: 10.0, qv=1e6, rate=0.0, volume=lambda d: 5.0, high=None):
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    t, close = [pit.us_of(d) for d in days], [float(price(d)) for d in days]
    p = root / "hist/binance_um/klines_1d" / f"symbol={symbol}"
    p.mkdir(parents=True)
    pl.DataFrame({"open_time_us": t, "open": close, "high": [float(high(d)) for d in days] if high else close,
                  "close": close, "volume": [float(volume(d)) for d in days],
                  "quote_volume": [float(qv)] * len(t)}).write_parquet(p / "2025-01.parquet")
    f = root / "hist/binance_um/funding" / f"symbol={symbol}"
    f.mkdir(parents=True)
    ts = [x + h * C.HOUR_US + 3000 for x in t for h in (8, 16, 24)]          # stamped 3 ms late, as Binance does
    pl.DataFrame({"funding_time_us": ts, "funding_rate": [rate] * len(ts)}).write_parquet(f / "2025-01.parquet")


def lake(root, upbit, hl=()):
    """upbit: {coin: first won day}."""
    (root / "flow").mkdir(parents=True)
    pl.DataFrame([{"market": f"KRW-{c}", "day_us": pit.us_of(d) + i * U.DAY_US} for c, d in upbit.items()
                  for i in range(3)]).write_parquet(root / "flow/upbit_krw_1d.parquet")
    for sub, coins in (("hyperliquid", hl), ("kraken_futures", ())):
        p = root / "free/perps_all" / sub
        p.mkdir(parents=True)
        (p / "listings.json").write_text(json.dumps({c: {"base": c, "first_day": "2024-01-01", "last_day": None}
                                                     for c in coins}))


def test_every_exclusion_has_its_reason_and_upbit_is_flagged(tmp_path):
    lake(tmp_path, {"GOOD": D + timedelta(days=30), "FAR": D - timedelta(days=31), "POL": D}, hl=("JUP",))
    for s in ("GOODUSDT", "FARUSDT", "ALONEUSDT", "MATICUSDT", "METAUSDT", "1000PEPEUSDT", "JUPUSDT", "LUNAUSDT"):
        perp(tmp_path, s)
    perp(tmp_path, "YOUNGUSDT", first=D - timedelta(days=29))
    perp(tmp_path, "LATEUSDT", first=D + timedelta(days=1))
    perp(tmp_path, "DEADUSDT", volume=lambda d: 0.0 if d == D else 1.0)
    perp(tmp_path, "REUSEDUSDT", price=lambda d: 10.0 if d >= D else 2.0)
    coins = ("GOOD", "FAR", "ALONE", "MATIC", "META", "PEPE", "JUPITER", "WLUNA", "YOUNG", "LATE", "DEAD", "REUSED",
             "USDT", "POL")
    r = {x["coin"]: x for x in F.table(tmp_path, [(c, D) for c in coins] + [("AFTER", date(2026, 6, 24))])}
    assert {k: v["reason"] for k, v in r.items() if v["status"] == "out"} == {
        "META": "ticker clash", "WLUNA": "no perp", "YOUNG": "perp under 30 days old", "LATE": "perp under 30 days old",
        "DEAD": "perp dead or reused", "REUSED": "perp dead or reused", "USDT": "pegged", "POL": "renamed or migrated"}
    assert r["AFTER"]["status"] == "unread"
    assert {k: v["apart"] for k, v in r.items() if v["status"] == "event"} == {
        "GOOD": "no", "FAR": "yes", "ALONE": "yes", "MATIC": "no", "PEPE": "yes", "JUPITER": "yes"}
    assert r["PEPE"]["perp"] == "1000PEPEUSDT" and r["JUPITER"]["perp"] == "JUPUSDT"
    assert (r["JUPITER"]["hyperliquid"], r["GOOD"]["hyperliquid"]) == ("yes", "no")


def test_the_table_never_looks_at_a_price_after_d(tmp_path):
    got = []
    for i, after in enumerate((10.0, 90.0)):
        root = tmp_path / str(i)
        lake(root, {"X": D})
        perp(root, "XUSDT", price=lambda d, a=after: 10.0 if d <= D else a)
        got.append(F.table(root, [("X", D)]))
    assert got[0] == got[1] and got[0][0]["status"] == "event"


def test_only_coin_and_day_of_the_listing_study_are_read(tmp_path):
    p = tmp_path / "t7.json"
    p.write_text(json.dumps({"events": [{"coin": "B", "L": "2025-01-02", "ret": 1.0}, {"coin": "A", "L": "2025-01-02"},
                                        {"coin": "C", "L": "2024-01-02"}]}))
    assert F.listings(p) == [("C", date(2024, 1, 2)), ("A", date(2025, 1, 2)), ("B", date(2025, 1, 2))]


def _rows(nets, step=11, apart=True, per_day=1):
    return [{"market": f"M{i:03d}", "day": str(date(2024, 1, 5) + timedelta(days=step * (i // per_day))), "net": x,
             "reachable": True, "apart": apart, "coin_px": x, "btc_px": 0.0, "f_coin": 0.0, "f_btc": 0.0, "cost": 0.0,
             "peak": 0.0, "why": "hold"} for i, x in enumerate(nets)]


def _fails(s, stress=0.01):
    return [r["rule"] for r in F.reading(s, stress)["rules"] if not r["pass"]]


def test_the_pass_rule_needs_all_seven():
    s = F.summary(_rows([0.05, 0.03] * 35))
    assert F.reading(s, 0.036)["verdict"] == "pass"
    assert _fails(F.summary(_rows([0.05, 0.03] * 20))) == ["at least 60 events"]
    assert _fails(F.summary(_rows([0.016, 0.013] * 35))) == ["mean net above 150 bps"]
    assert _fails(F.summary(_rows([0.09, 0.07] * 20 + [-0.02, -0.01] * 20))) == ["both halves above 0"]
    assert _fails(s, 0.0) == ["mean at 80 bps above 0"]
    assert _fails(F.summary(_rows([0.05, 0.03] * 35, apart=False))) == ["the 0 events apart from Upbit above 0"]
    lost = _rows([0.05, 0.03] * 35)
    lost[0] |= {"net": -0.01, "apart": False}
    for r in lost[1:]:
        r["apart"] = False
    lost[1] |= {"net": -0.01, "apart": True}
    assert _fails(F.summary(lost)) == ["the 1 events apart from Upbit above 0"]


def test_events_of_one_day_count_as_one_in_t():
    nets = [0.17] * 4 + [-0.09] * 4
    one, many = F.summary(_rows(nets * 10)), F.summary(_rows(nets * 10, per_day=4))
    assert one["mean"] == pytest.approx(many["mean"]) and one["t"] == pytest.approx(2 * many["t"], rel=0.03)
    assert "t with days clustered above 3" in _fails(many)


def test_no_control_near_a_listing_on_either_exchange(tmp_path):
    for s in ("BTC", "EVENT", "GOOD", "UPSOON", "CBSOON", "CBFAR", "JUP"):
        perp(tmp_path, f"{s}USDT")
    upbit = [{"market": "KRW-UPSOON", "day": str(D + timedelta(days=30))}]
    listed = [("EVENT", D), ("CBSOON", D - timedelta(days=30)), ("CBFAR", D - timedelta(days=31)), ("JUPITER", D)]
    assert C.candidates(C.panel(tmp_path), D, F.near_days(tmp_path, upbit, listed)) == ["CBFARUSDT", "GOODUSDT"]


def _world(root):
    """Two events and seven controls; from the lockbox on every price is a thousand times higher."""
    late = date(2026, 6, 23)
    lake(root, {"X": D}, hl=("X",))
    lock = lambda f: lambda d: 1e4 if d > U.LAST_EXIT else f(d)  # noqa: E731
    first, last = date(2025, 1, 1), date(2026, 8, 31)
    perp(root, "XUSDT", first, last, lock(lambda d: 10.0 if d <= D else 8.0), rate=-0.001,
         high=lock(lambda d: 13.0 if d == D + timedelta(days=2) else 10.0))
    perp(root, "YUSDT", first, last, lock(lambda d: 10.0 if d <= late else 11.0))
    perp(root, "BTCUSDT", first, last, lock(lambda d: 100.0 if d < D + timedelta(days=7) else 105.0), rate=0.0001)
    for i in range(7):
        perp(root, f"C{i}USDT", first, last, lock(lambda d, i=i: 10.0 + 0.01 * i * (d.day % 2)), qv=1e6 * (1 + i))
    return [("X", D), ("Y", late)]


def test_the_trade_on_hand_built_bars_in_a_whole_run(tmp_path, reg, monkeypatch):
    listed = _world(tmp_path)
    seen, real = [], U.trade
    monkeypatch.setattr(U, "trade", lambda *a, **k: seen.append(len(metrics.read_registry(reg))) or real(*a, **k))
    o = F.run(root=tmp_path, events=F.table(tmp_path, listed), listed=listed, upbit=[])
    assert seen[0] == len(metrics.TRIAL_SEED) + 1, "registered before the first trade"
    assert json.loads(reg.read_text().splitlines()[-1])["id"] == "hand:coinbase_listing_fade:rule"
    x, y = (r["event"] for r in o["rows"])
    # short 10 to 8, BTC 100 to 105; 21 settlements after the entry close: two on the entry's price, the rest on 0.8
    f = -0.001 * (2 + 19 * 0.8)
    assert (x["exit"], x["coin_px"], x["btc_px"]) == (str(D + timedelta(days=7)), pytest.approx(0.2), pytest.approx(0.05))
    assert x["f_coin"] == pytest.approx(f) and x["f_btc"] == pytest.approx(-0.0001 * (20 + 1.05))
    assert x["net"] == pytest.approx(0.25 + f - 0.0001 * 21.05 - 0.004) and x["peak"] == pytest.approx(0.3)
    assert (x["apart"], x["reachable"], y["apart"], y["reachable"]) == (False, True, True, False)
    assert y["exit"] == "2026-06-30" and y["coin_px"] == pytest.approx(-0.1) and y["net"] < 0, "the lockbox is not read"
    s = o["summary"]
    assert s["mean"] == pytest.approx((x["net"] + y["net"]) / 2) and o["stress"]["mean"] == pytest.approx(s["mean"] - 0.004)
    assert s["apart"]["mean"] == pytest.approx(y["net"]) and o["reading"]["verdict"] == "fail"
    assert all(len(r["a"]) == 5 and not {r["perp"], "BTCUSDT"} & {c["perp"] for c in r["a"] + r["b"]} for r in o["rows"])
    assert o["a"]["diff"]["events"] == 2 and o["unpaid"] == 0
    md = F.markdown(json.loads(json.dumps(o)))
    assert "## Verdict: fail" in md and "| X | 2025-03-03 |" in md and chr(0x2014) not in md


def test_an_event_without_funding_stops_the_run(tmp_path):
    listed = _world(tmp_path)
    ev = F.table(tmp_path, listed)
    for p in (tmp_path / "hist/binance_um/funding/symbol=XUSDT").glob("*"):
        p.unlink()
    with pytest.raises(SystemExit, match="no funding"):
        F.run(register=False, root=tmp_path, events=ev, listed=listed, upbit=[])


def test_the_committed_table_holds_the_registered_rule():
    rows, listed = U.read_events(F.EVENTS), F.listings()
    assert list(rows[0]) == F.COLS and [(r["coin"], r["day"]) for r in rows] == [(c, str(d)) for c, d in listed]
    for r in rows:
        assert r["status"] in ("event", "out") and (r["reason"] == "") == (r["status"] == "event")
        if r["status"] == "event":
            assert "2021-01-01" <= r["day"] <= "2026-06-23" and int(r["age_days"]) >= U.MIN_AGE
            gap = abs((date.fromisoformat(r["upbit_day"]) - date.fromisoformat(r["day"])).days) if r["upbit_day"] else 999
            assert r["apart"] == ("yes" if gap > 30 else "no")


def test_the_second_program_agrees_and_sees_a_wrong_number(tmp_path):
    listed = _world(tmp_path)
    ev = F.table(tmp_path, listed)
    o = json.loads(json.dumps(F.run(register=False, root=tmp_path, events=ev, listed=listed, upbit=[])))
    t7 = [{"coin": "X", "L": str(D), "ret": 0.0}, {"coin": "Y", "L": "2026-06-23", "ret": 0.0}]
    base = tmp_path / "hist/binance_um"
    c = K.check(base, ev, o, t7)
    assert c["same"] and c["worst"] < 1e-12 and (c["events"], c["controls"]) == (2, 20)
    assert (c["compared"], c["far"]) == (1, []), "Y's 30 days end in the lockbox"
    t7[0]["ret"] = 0.4
    assert [x[0] for x in K.check(base, ev, o, t7)["far"]] == ["X"]
    o["rows"][0]["event"]["f_coin"] += 1e-6
    assert not K.check(base, ev, o, t7)["same"]
    with pytest.raises(SystemExit):
        K.check(base, ev[:1], o, t7)
