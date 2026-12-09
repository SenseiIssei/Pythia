"""cb_listing_t7 on synthetic candles, no network."""

import urllib.error
import urllib.parse
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest

from lab.experiments import cb_listing_t7 as t7

DASHES = (chr(8212), chr(8211))


def ts(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())


class Venue:
    """Daily candles from {coin: (first day, price of day k after it, traded on day k)}."""

    def __init__(self, coins, broken=()):
        self.coins, self.broken, self.urls = coins, broken, []

    def __call__(self, url):
        self.urls.append(url)
        if url == t7.API:
            return [{"base_currency": c, "quote_currency": "USD", "status": "online"} for c in self.coins] + \
                   [{"base_currency": "USDT", "quote_currency": "USD"}, {"base_currency": "BTC", "quote_currency": "EUR"}]
        u = urllib.parse.urlparse(url)
        q = urllib.parse.parse_qs(u.query)
        coin = u.path.split("/")[2].removesuffix("-USD")
        if coin in self.broken:
            raise urllib.error.HTTPError(url, 404, "gone", None, None)
        first, px, traded = self.coins[coin]
        a, b = (date.fromisoformat(q[k][0][:10]) for k in ("start", "end"))
        assert (b - a).days < t7.PAGE and b < t7.HI
        out = []
        for i in range((b - a).days, -1, -1):
            k = (a + timedelta(days=i) - first).days
            if k >= 0:
                out.append([ts(a + timedelta(days=i)), 0, 0, 0, px(k), 5.0 if traded(k) else 0.0])
        return out


OLD = {c: (date(2019, 1, 1), lambda k: 100.0, lambda k: True) for c in ["BTC"] + [f"OLD{i}" for i in range(11)]}


def test_products_leave_out_stablecoins_and_other_quotes():
    v = Venue(OLD)
    assert t7.products(v(t7.API)) == sorted(OLD)
    with pytest.raises(ValueError):
        t7.products({})


def test_row_carries_the_last_price_and_starts_at_the_first_trade():
    lo, first = date(2020, 1, 1), date(2020, 1, 3)
    v = Venue({"X": (first, lambda k: 10.0 + k, lambda k: k not in (0, 3))})
    c, tr = np.full(400, np.nan), np.zeros(400, dtype=bool)
    t7.fill_row("X", v, c, tr, lo)
    assert np.isnan(c[:3]).all() and c[3] == 11.0 and tr[3] and not tr[2] and not tr[5]
    assert c[399] == 10.0 + 397 and len(v.urls) == 2


def test_excess_is_against_older_coins_that_trade():
    n = 500
    close, traded = np.full((13, n), 100.0), np.ones((13, n), dtype=bool)
    close[0, 430:] = 50.0                                   # the new coin halves
    close[1, 430:] = 112.0                                  # one older coin gains 12 %
    close[12, 430:], traded[12, 400:] = 900.0, False        # halted at the entry: not a comparison
    first = np.array([399] + [0] * 12)
    r = t7.excess(0, 400, 30, close, traded, first)
    assert r["n_old"] == 11 and r["excess"] == pytest.approx(-0.5 - 0.12 / 11)
    assert t7.excess(0, 480, 30, close, traded, first) is None
    first[1:4] = 300                                        # only eight a year old
    assert t7.excess(0, 400, 30, close, traded, first) is None


def coins(n: int, drop: float, later: float) -> dict:
    """n listings from 2021 on: the price goes to `drop` in the first month and loses `later` in the fourth."""
    out = dict(OLD)
    for i in range(n):
        d = drop + 0.02 * (i % 3)
        out[f"N{i}"] = (date(2021, 2, 1) + timedelta(days=15 * i),
                        lambda k, d=d: (100.0 if k <= 1 else 100.0 * d) * (later if k > 91 else 1.0), lambda k: True)
    return out


def test_study_passes_when_only_the_first_month_falls():
    v, seen = Venue(coins(120, 0.8, 1.0)), []
    o = t7.study(v, lambda r: seen.append((list(r), len(v.urls))), binance={"N0": date(2019, 1, 1)})
    assert seen == [([t7.TRIAL], 0)]                        # registered before the first request
    assert o["pass"] and o["pooled"]["n"] == 120 and o["unseen"]["n"] == 119 and o["seen"]["n"] == 1
    assert o["pooled"]["mean"] == pytest.approx(-0.18) and o["pair_later"]["mean"] == pytest.approx(0.0)
    assert o["buyer"]["mean"] < o["raw"]["mean"]
    md = t7.markdown(o)
    assert "**Verdict: PASS**" in md and not any(d in md + t7.HEAD for d in DASHES)


def test_study_fails_when_the_fourth_month_is_worse():
    o = t7.study(Venue(coins(120, 0.8, 0.5)), binance={})
    assert not o["pass"] and [r["pass"] for r in o["rules"]] == [True, True, True, True, False]


def test_new_tickers_are_no_events_and_too_many_failures_stop_it():
    c = {**coins(3, 0.8, 1.0), "POL": (date(2024, 9, 4), lambda k: 1.0, lambda k: True)}
    o = t7.study(Venue(c), binance={})
    assert o["left_out"]["new ticker"] == ["POL"] and o["pooled"]["n"] == 3 and not o["pass"]
    with pytest.raises(RuntimeError):
        t7.study(Venue(c, broken=("N0", "N1")), binance={})
