"""cb_small_capital on a fixture: no network, two days of journals per book."""

import json

import pytest

from lab.experiments import cb_small_capital as cb

PRODUCTS = [
    {"base_currency": "BTC", "quote_currency": "USD", "status": "online", "min_market_funds": "1"},
    {"base_currency": "ETH", "quote_currency": "USD", "status": "online", "min_market_funds": "1"},
    {"base_currency": "SOL", "quote_currency": "USD", "status": "online"},                       # no field: 1 USD
    {"base_currency": "OFF", "quote_currency": "USD", "status": "delisted", "min_market_funds": "1"},
    {"base_currency": "DIS", "quote_currency": "USD", "status": "online", "trading_disabled": True},
    {"base_currency": "EUROONLY", "quote_currency": "EUR", "status": "online"},
]
TICKERS = {"BTC": {"bid": "99.9", "ask": "100.1"}, "ETH": {"bid": "9.98", "ask": "10.02"}}   # 10 and 20 bps


def fake_fetch(url):
    if url.endswith("/products"):
        return PRODUCTS
    coin = url.split("/products/")[1].split("-USD")[0]
    if coin in TICKERS:
        return TICKERS[coin]
    raise OSError("no answer")


def write_book(root, book, rows):
    d = root / "paper" / book
    d.mkdir(parents=True)
    head = "date,equity,paper_cost_bps,turnover,weights\n"
    body = "".join(f"{r[0]},{r[1]},{r[2]},{r[3]},\"{json.dumps(r[4]).replace(chr(34), chr(34) * 2)}\"\n"
                   for r in rows)
    (d / "journal.csv").write_text(head + body, encoding="utf-8")


@pytest.fixture
def lake(tmp_path, monkeypatch):
    monkeypatch.setattr(cb, "BOOKS", ["a", "b", "c", "d"])
    # a: BTC 0.5 and ETH 0.01: ETH is 0.5 USD at 50 (under 1), 1 USD at 100: fits 100, need 100
    write_book(tmp_path, "a", [("2026-12-01", 10000, 10, 0.51, {"BTC": 0.5, "ETH": 0.01}),
                               ("2026-12-02", 10100, 5, 0.2, {"BTC": 0.3, "ETH": 0.01})])
    # b: an unlisted coin
    write_book(tmp_path, "b", [("2026-12-01", 10000, 0, 0.5, {"OFF": 0.5}),
                               ("2026-12-02", 10000, 0, 0.0, {"OFF": 0.5})])
    # c: a short leg takes it out
    write_book(tmp_path, "c", [("2026-12-01", 10000, 0, 0.5, {"BTC": -0.5})])
    # d: flat all along
    write_book(tmp_path, "d", [("2026-12-01", 10000, 0, 0, {}), ("2026-12-02", 10000, 0, 0, {})])
    return tmp_path


def test_listing_and_spread():
    lst = cb.cb_listing(PRODUCTS)
    assert lst == {"BTC": 1.0, "ETH": 1.0, "SOL": 1.0}
    assert cb.half_spread(TICKERS["BTC"]) == pytest.approx(0.001)
    assert cb.half_spread({"bid": "2", "ask": "1"}) is None


def test_study(lake):
    o = cb.study(lake, fetch=fake_fetch, pause=0)
    a, b, c, d = (o["books"][k] for k in "abcd")
    assert a["verdict"] == "fits 100 USD" and a["need"] == pytest.approx(100.0)
    c50 = next(x for x in a["cells"] if x["capital"] == 50.0)
    assert not c50["fits"] and c50["kept_min"] == pytest.approx(0.3 / 0.31)
    # trades: day 1 BTC 0.5 and ETH 0.01, day 2 BTC 0.2; at 50 only ETH's 0.01 (0.5 USD) is under 1 USD
    assert c50["small_trade_share"] == pytest.approx(0.01 / 0.71)
    rec = a["record"]
    hs = (0.7 * 0.001 + 0.01 * 0.002) / 0.71
    assert rec["half_spread"] == pytest.approx(hs)
    assert rec["paper_cost_year"] == pytest.approx(5 / 1e4 * 365)
    assert rec["cb_cost_year"]["taker"] == pytest.approx(0.2 * (0.005 + hs) * 365)
    assert rec["cb_return_year"]["maker"] == pytest.approx(0.01 * 365 + 5 / 1e4 * 365 - 0.2 * (0.0025 + hs) * 365)
    assert b["verdict"] == "never: unlisted (OFF)" and b["need"] is None and b["unlisted_share"] == 1.0
    assert c.get("out") and d["verdict"] == "no holdings in the record"
    assert o["snapshot"]["OFF"]["listed"] is False and o["trials"] == 0
    md = cb.markdown(o)
    assert "| a |" in md and "fits 100 USD" in md and chr(8212) not in md and chr(8211) not in md
    assert "Not measured: c (out" in md


def test_missing_ticker_gets_median(lake, monkeypatch):
    write_book(lake, "e", [("2026-12-01", 10000, 0, 0.5, {"SOL": 0.5}), ("2026-12-02", 10000, 0, 0.1, {"SOL": 0.4})])
    monkeypatch.setattr(cb, "BOOKS", ["a", "e"])
    o = cb.study(lake, fetch=fake_fetch, pause=0)
    assert o["snapshot"]["SOL"]["half_spread"] is None
    assert o["books"]["e"]["record"]["half_spread"] == pytest.approx(0.0015)    # median of 10 and 20 bps
