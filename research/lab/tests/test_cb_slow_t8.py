"""cb_slow_t8 on synthetic candles, no network."""

import urllib.parse
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest

from lab.experiments import cb_listing_t7 as t7
from lab.experiments import cb_slow_t8 as t8
from lab.experiments import fam_breakout
from lab.experiments import fam_common as fc

DASHES = (chr(8212), chr(8211))
N = t7.idx(t8.HI)


def venue(coins: dict):
    """fetch() over {coin: (first day index, prices from there, volume in coins or an array)}."""
    def fetch(url):
        if url == t7.API:
            return [{"base_currency": c, "quote_currency": "USD"} for c in coins]
        u = urllib.parse.urlparse(url)
        q = urllib.parse.parse_qs(u.query)
        first, px, vol = coins[u.path.split("/")[2].removesuffix("-USD")]
        a, b = (t7.idx(date.fromisoformat(q[k][0][:10])) for k in ("start", "end"))
        assert 0 <= a <= b < N and b - a < t7.PAGE
        out = []
        for i in range(b, a - 1, -1):
            k = i - first
            if 0 <= k < len(px):
                ts = int(datetime.combine(t7.day(i), datetime.min.time(), timezone.utc).timestamp())
                v = vol[k] if isinstance(vol, np.ndarray) else vol
                out.append([ts, px[k] * 0.99, px[k] * 1.01, px[k], px[k], v])
        return out
    return fetch


def walk(seed: int, drift: float, vol: float = 0.03) -> np.ndarray:
    return 100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(drift, vol, N)))


def test_daily_rows_and_segments():
    vol = np.full(200, 5.0)
    vol[60:63] = 0.0                                        # three quiet days: the same coin
    vol[100:104] = 0.0                                      # four: a new one
    x = t8.fetch_daily("X", venue({"X": (10, np.arange(1.0, 201.0), vol)}))
    assert len(x) == 193 and (np.diff(x[:, 0]) > 0).all()
    assert list(x[0, 1:]) == pytest.approx([1.0, 1.01, 0.99, 5.0])
    f = t8.frames_of("X", x)
    assert list(f) == ["XUSDT~0", "XUSDT"] and f["XUSDT~0"].height == 97 and f["XUSDT"].height == 96
    assert t8.frames_of("X", x[:20]) == {}
    assert not t8.liquid_once(f["XUSDT"])


def test_the_panel_drops_only_coins_the_rule_can_never_pick():
    coins = {"BTC": (0, walk(1, 0.001), 1e6), "BIG": (0, walk(2, 0.001), 1e6), "TINY": (0, walk(3, 0.001), 1.0)}
    P, info = t8.load(venue(coins))
    assert P.names == ["BIGUSDT", "BTCUSDT"] and info["kept"] == 2 and info["segments"] == 3
    assert P.eligible[60:].all() and not P.eligible[:60].any()


def test_targets_are_the_paper_books_rule():
    coins = {"BTC": (0, walk(1, 0.001), 1e6)} | {f"C{i}": (0, walk(10 + i, 0.0005, 0.05), 1e6) for i in range(12)}
    P, _ = t8.load(venue(coins))
    W = t8.targets(P)
    top = P.top_liquid(10)
    want = fam_breakout.breakout_weights(P, np.flatnonzero(top.any(0)), top, 20, 10, regime=False)
    assert np.array_equal(W, want, equal_nan=True)
    assert np.nanmax(W) <= 0.1 + 1e-12 and np.nansum(W) > 0


def test_study_charges_costs_and_judges():
    coins = {"BTC": (0, walk(1, 0.0, 0.03), 1e6)} | {f"C{i}": (0, walk(30 + i, 0.004, 0.02), 1e6) for i in range(6)}
    P, info = t8.load(venue(coins))
    o = t8.study(P, info)
    j = o["windows"]["judged"]
    assert (j["from"], j["to"]) == ("2024-01-01", "2026-06-30") and [y["year"] for y in j["years"]] == ["2024", "2025", "2026"]
    c = j["costs"]
    assert c["maker"]["book"]["total"] > c["taker"]["book"]["total"] > c["stress"]["book"]["total"]
    assert c["taker"]["cost_year"] == pytest.approx(0.0055 * j["turnover_year"])
    m = t8.cut(P, t8.WINDOWS["judged"])
    b = P.close[:, P.btc]
    k = np.flatnonzero(m)
    assert j["hold"]["total"] == pytest.approx(b[k[-1]] / b[k[0] - 1] - 1)
    assert len(o["rules"]) == 5 and o["pass"] == all(r["pass"] for r in o["rules"])
    md = t8.markdown(o)
    assert "Verdict" in md and not any(d in md + t8.HEAD for d in DASHES)


def test_flat_market_fails():
    coins = {"BTC": (0, np.full(N, 100.0), 1e6), "A": (0, np.full(N, 5.0), 1e7)}
    P, info = t8.load(venue(coins))
    o = t8.study(P, info)
    assert not o["pass"] and o["windows"]["judged"]["orders"] == 0
    assert fc.MIN_ADV_USD == 1_000_000 and t8.markdown(o)
