"""cb_tape_t12 on synthetic minutes and trades, no network."""

import urllib.parse
from datetime import datetime, timezone

import numpy as np
import pytest

from lab.experiments import cb_perp_t5 as t5
from lab.experiments import cb_tape_t12 as t12
from lab.experiments import stinkbid_s1 as s1

DASHES = (chr(8212), chr(8211))
M, H, S = t12.MIN_US, t12.HOUR_US, t12.SEC_US
LO = t5.LO


def market(n: int, at: dict[int, float]) -> dict:
    """n flat minutes at 100; at: minute -> a single other price traded within it."""
    t = LO + np.arange(n, dtype=np.int64) * M
    c = np.full(n, 100.0)
    h, l = c.copy(), c.copy()
    for k, v in at.items():
        h[k], l[k] = max(100.0, v), min(100.0, v)
    return {"t": t, "h": h, "l": l, "c": c}


def tape_of(trades: dict[int, list[tuple[float, float, float]]]) -> t12.Tape:
    """minute index -> [(second, price, contracts)]; BTC only."""
    return t12.Tape(None, {("BTC", LO + k * M): np.array([(LO + k * M + s * S, p, q) for s, p, q in v], dtype=float)
                           for k, v in trades.items()})


def test_pages_back_and_drops_duplicates():
    base = 1_770_215_400
    rows = [{"trade_id": str(i), "price": "10", "size": "1",
             "time": datetime.fromtimestamp(base + i * 0.02, timezone.utc).isoformat().replace("+00:00", "Z")}
            for i in range(2500)]                           # 50 seconds, 50 trades a second

    def fetch(url):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        a, b = int(q["start"][0]), int(q["end"][0])
        return {"trades": [r for i, r in enumerate(rows) if a <= base + i * 0.02 <= b][::-1][:t12.PAGE]}
    x = t12.fetch_minute("BIP", base * S, fetch)
    assert len(x) == 2500 and (np.diff(x[:, 0]) >= 0).all() and x[:, 2].sum() == 2500
    with pytest.raises(ValueError):
        t12.fetch_minute("BIP", base * S, lambda url: [])
    same = [{**rows[0], "trade_id": str(i)} for i in range(t12.PAGE)]
    with pytest.raises(RuntimeError):
        t12.fetch_minute("BIP", base * S, lambda url: {"trades": same})


def test_entry_needs_the_contracts_and_the_delay():
    m = market(900, {60: 95.0, 65: 95.0})
    f = [{"coin": "BTC", **x} for x in s1.simulate(m, 0.04, None, 0.0)]
    assert len(f) == 1 and f[0]["fill_t"] == LO + 60 * M
    def at(tr, k=10):
        return t12.entry_time(f[0], m, tape_of(tr), k)
    assert at({60: [(5, 95.0, 100)], 65: [(1, 95.0, 1)]}) is None                 # before the order could be there
    assert at({60: [(20, 95.0, 4)], 65: [(1, 95.0, 5), (2, 95.9, 50), (3, 95.0, 1)]}) == LO + 65 * M + 3 * S
    assert at({60: [(20, 95.0, 4)], 65: [(1, 95.0, 5)]}) is None
    assert at({60: [(20, 95.0, 1)]}, 1) == LO + 60 * M + 20 * S


def test_exits():
    tp = 96 * 1.03 * 1.002
    m = market(900, {60: 95.0, 100: tp + 0.5, 421: 97.0})
    f = {"coin": "BTC", **s1.simulate(m, 0.04, None, 0.0)[0]}
    assert f["how"] == "tp" and f["exit_t"] == LO + 60 * M + M          # flat 100 is already above the target
    m["h"][61:] = 98.0
    m["h"][100] = tp + 0.5
    m["c"][61:] = 98.0
    m["l"][61:] = np.minimum(m["l"][61:], 98.0)
    f = {"coin": "BTC", **s1.simulate(m, 0.04, None, 0.0)[0]}
    assert f["how"] == "tp" and f["exit_t"] == LO + 100 * M
    at = LO + 60 * M + 20 * S
    good = t12.strict_exit(f, m, tape_of({100: [(1, tp + 0.5, 10)]}), at, 10, True)
    assert good["how"] == "tp" and good["gross"] == pytest.approx(0.03)
    thin = tape_of({100: [(1, tp + 0.5, 9)]})
    late = t12.strict_exit(f, m, thin, at, 10, True)
    assert late["how"] == "time" and late["exit_t"] == LO + 421 * M and late["exit"] == 97.0
    assert t12.strict_exit(f, m, thin, at, 10, False)["exit"] == 98.0


def test_a_longer_hold_takes_the_next_place():
    m = market(900, {})
    f1 = {"coin": "BTC", "level": 0.04, "fill_t": LO + 60 * M, "entry": 96.0, "exit_t": LO + 70 * M, "how": "tp", "gross": 0.03}
    f2 = {**f1, "fill_t": LO + 130 * M, "exit_t": LO + 140 * M}
    m["l"][[60, 130]] = 95.0
    tape = tape_of({60: [(20, 95.0, 10)], 130: [(20, 95.0, 10)]})
    m["h"][:] = 98.0
    out, seen = t12.replay([f1, f2], {"BTC": m}, tape)
    assert len(out) == 1 and seen["place still taken"] == 1
    assert len(t12.replay([f1, f2], {"BTC": m}, tape, 10, "t5")[0]) == 2


def world():
    n = 6 * 24 * 60
    dips = {k: 95.5 for k in range(90, n, 24 * 60)}
    ms = {c: market(n, dips) for c in t5.PRODUCTS}

    def fetch(url):
        u = urllib.parse.urlparse(url)
        q = urllib.parse.parse_qs(u.query)
        k = int((int(q["start"][0]) * S - LO) // M)
        ts = datetime.fromtimestamp(int(q["start"][0]) + 30, timezone.utc).isoformat().replace("+00:00", "Z")
        ps = [100.0] + ([95.5] if k in dips else [])
        return {"trades": [{"trade_id": str(k * 10 + i), "price": str(p), "size": "20", "time": ts}
                           for i, p in enumerate(ps)]}
    return ms, t12.Tape(fetch)


def test_study_round_trip(tmp_path, monkeypatch):
    ms, tape = world()
    raw = s1.run_all(ms, 0.0)
    t12.warm(raw, ms, tape)
    t12.save(tmp_path / "x.npz", ms, tape)
    ms2, tape2 = t12.load(tmp_path / "x.npz")
    assert set(tape2.have) == set(tape.have) and np.array_equal(ms2["ETH"]["l"], ms["ETH"]["l"])
    o = t12.study(ms2, tape2)
    assert o["pass"] is None and "Nothing is judged" in t12.markdown(o)        # not T5's fills: the gate holds
    monkeypatch.setattr(t12, "T5_FILLS", len(raw))
    monkeypatch.setattr(t12, "T5_NET", 290.0)
    o = t12.study(ms2, tape2, {c: market(len(ms[c]["t"]), {}) for c in ms})
    assert o["tape"]["share"] == 1.0 and o["seen"]["same minute"] == len(raw) == 18
    assert o["strict"]["pooled"]["net_bps"] == pytest.approx(290) and not o["pass"]      # 18 fills are too few
    assert o["others"]["50"]["fills"] == 0 and o["shared"]["the perps only"]["strict"] == 18
    md = t12.markdown(o)
    assert "DOES NOT STAND" in md and not any(d in md + t12.HEAD for d in DASHES)


def test_gate_sees_a_hole_in_the_tape():
    ms, tape = world()
    t12.warm(s1.run_all(ms, 0.0), ms, tape)
    k = next(iter(tape.have))
    tape.have[k] = tape.have[k][:0]
    assert t12.tape_gate(tape, ms)["differ"] == 1
