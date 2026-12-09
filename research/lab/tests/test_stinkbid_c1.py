"""C1 (results/stinkbid_c1_prereg.md) on fake minutes and a fake Coinbase: the recorder keeps closed minutes and goes
on from the newest stored one; the paper book charges Coinbase's fees per exit under every schedule; the executor
reads no key before env, ack and record hold, refuses a key that can transfer, bids post-only with an expiry at the
hour's end, sells a fill at +3 %, exits at market after 6 hours, closes only its own coins on a stop, and has no
call that moves money; the jobs, feed and dataset in the table. Nothing fetched.

Run from research/lab:  python -m pytest tests/test_stinkbid_c1.py
"""

from __future__ import annotations

import base64
import csv
import inspect
import json
from pathlib import Path

import numpy as np
import pytest

from lab.collect import cb_candles as rec, pit
from lab.experiments import stinkbid_s1 as s1
from lab.paper import cb_live as cb
from lab.paper import stinkbid_cb as book

M = s1.MIN_US
T0 = book.START_US
TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"


# ---------------------------------------------------------------- recorder

def test_recorder(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path)
    asked = []

    def f(url, body=None, text=False):
        asked.append(url)
        t =(T0 + 4 * M) // 1_000_000                       # the newest five minutes, newest first, the last one open
        return [[t - 60 * i, 0.5, 2, 1, 1.5, 3] for i in range(5)]

    now = T0 + 4 * M + 30_000_000                            # the minute at T0 + 4 min is still open
    res = rec.run(fetch=f, now=now)
    assert not res["errors"]
    df = pit.read("cb_candles", "m1")
    assert df.height == 12 and df.filter(df["coin"] == "BTC")["ts_us"].max() + M <= now
    assert df["low"][0] == 0.5 and df["high"][0] == 2.0 and df["open"][0] == 1.0
    assert all("granularity=60" in u and "-USD/" in u for u in asked)
    n = len(asked)
    rec.run(fetch=f, now=now + 2 * M)
    assert len(asked) == n + 3                               # one page a coin: it goes on after the newest minute


def test_recorder_pages_300_minutes():
    urls = []
    lo = T0
    hi = T0 + 700 * M
    while lo < hi:
        h = min(hi, lo + rec.PAGE * M)
        urls.append(rec.url("BTC", lo, h))
        lo = h
    assert len(urls) == 3 and "end=2026-12-03T04%3A59%3A00Z" in urls[0]


# ---------------------------------------------------------------- paper book

def minutes(prices, lows=None, highs=None, t0=T0 - s1.HOUR_US):
    n = len(prices)
    c = np.array(prices, float)
    return {"t": t0 + np.arange(n, dtype=np.int64) * M,
            "h": np.array(highs, float) if highs is not None else c * 1.0001,
            "l": np.array(lows, float) if lows is not None else c * 0.9999, "c": c}


def test_costs_and_pick():
    assert book.cost("tp", "eu_entry") == pytest.approx(0.005)
    assert book.cost("time", "eu_entry") == pytest.approx(0.0075)
    assert book.cost("time", "intro") == pytest.approx(0.018)
    assert book.pick(0.0025, 0.005) == "eu_entry"
    assert book.pick(0.004, 0.006) == "mid"
    assert book.pick(0.0035, 0.0055) == "mid"
    assert book.pick(0.006, 0.012) == "intro"
    assert book.pick(0.008, 0.012) is None


def test_book_take_profit_and_time_exit(tmp_path):
    n = 60 + 900
    p = [100.0] * n
    lows = [x * 0.9999 for x in p]
    highs = [x * 1.0001 for x in p]
    lows[70] = 95.5                                          # 4 % level of BTC: bid 96, filled, then +3 % at minute 100
    highs[100] = 99.5
    cbm = {"BTC": minutes(p, lows, highs)}
    p2 = [100.0] * 71 + [96.0] * (n - 71)
    lows2 = [x * 0.9999 for x in p2]
    lows2[70] = 95.5                                         # ETH fills too, stays at 96: a time exit at 96
    eth = minutes(p2, lows2)
    r = book.run(tmp_path, now=T0 + 900 * M, cb={**cbm, "ETH": eth}, twin={"BTC": minutes(p, lows, highs)})
    f = {x["coin"]: x for x in r["fills"] if x["venue"] == "coinbase"}
    assert f["BTC"]["how"] == "tp" and f["ETH"]["how"] == "time"
    assert f["BTC"]["net_eu_entry"] == pytest.approx(0.03 - 0.005)
    assert f["ETH"]["net_intro"] == pytest.approx(-0.018)
    row = r["row"]
    assert row["equity_usd_mid"] == pytest.approx(90 + 10 * (0.03 - 0.008) + 10 * (0 - 0.010))
    assert row["both"] == 1 and row["cb_only"] == 1 and row["twin_only"] == 0
    j = list(csv.DictReader((tmp_path / "paper" / "stinkbid_cb" / "journal.csv").open(encoding="utf-8")))
    assert len(j) == 1 and set(book.COLS) == set(j[0])


def test_open_fill_is_marked_less_the_entry_fee():
    n = 60 + 120
    p = [100.0] * 70 + [95.0] * (n - 70)
    lows = [x * 0.9999 for x in p]
    lows[70] = 95.5
    fills, books = book.replay({"SOL": minutes(p, lows)}, T0 + 120 * M)
    assert len(fills) == 1 and fills[0]["open"]
    assert books["eu_entry"]["equity"] == pytest.approx(90 + 10 * (95 / 96 - 1 - 0.0025))


# ---------------------------------------------------------------- executor

NOW = 1_799_366_400                                          # 2027-01-08 00:00 UTC, a full hour, after 30 paper days
PORT = "11111111-2222-3333-4444-555555555555"


def pem() -> str:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    k = ec.generate_private_key(ec.SECP256R1())
    return k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                           serialization.NoEncryption()).decode()


def setup_owner(tmp_path, days=30, ack=True):
    d = tmp_path / "cb-live"
    d.mkdir()
    (d / "cb.pem").write_text(pem())
    (d / "cb-live.env").write_text(f"CB_LIVE_KEY_NAME=organizations/o/apiKeys/k\nCB_LIVE_KEY_FILE={d / 'cb.pem'}\n"
                                   f"CB_LIVE_PORTFOLIO={PORT}\n")
    if ack:
        (d / "cb-live.ack").write_text(f"{cb.ACK_LINE}\ndate=2027-01-07\n")
    j = tmp_path / "paper" / book.NAME
    j.mkdir(parents=True)
    with (j / "journal.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["day"])
        w.writeheader()
        w.writerows({"day": f"2026-12-{3 + i:02d}"} for i in range(days))
    return d


class FakeApi:
    def __init__(self, perm=None, maker=0.004, taker=0.006, value=100.0, usdc=100.0, coins=None):
        self.perm = perm or {"can_view": True, "can_trade": True, "can_transfer": False, "portfolio_uuid": PORT}
        self.maker, self.taker, self.value, self.usdc, self.coins = maker, taker, value, usdc, coins or {}
        self.calls, self.orders, self.n = [], {}, 0

    def __call__(self, key_name, key):                       # the make_api seam
        assert key_name == "organizations/o/apiKeys/k"
        return self

    def call(self, method, path, query=None, body=None):
        self.calls.append((method, path, body))
        if path == "/key_permissions":
            return self.perm
        if path == "/transaction_summary":
            return {"fee_tier": {"maker_fee_rate": str(self.maker), "taker_fee_rate": str(self.taker)}}
        if path == f"/portfolios/{PORT}":
            pos = [{"asset": "USDC", "available_to_trade_crypto": str(self.usdc)}]
            pos += [{"asset": c, "available_to_trade_crypto": str(v)} for c, v in self.coins.items()]
            return {"breakdown": {"portfolio_balances": {"total_balance": {"value": str(self.value)}},
                                  "spot_positions": pos}}
        if path == "/orders" and method == "POST":
            self.n += 1
            oid = f"o{self.n}"
            self.orders[oid] = {"status": "OPEN", "filled_size": "0", "average_filled_price": "0", "total_fees": "0",
                                "body": body}
            return {"success": True, "success_response": {"order_id": oid}}
        if path.startswith("/orders/historical/"):
            return {"order": self.orders[path.rsplit("/", 1)[1]]}
        if path == "/orders/batch_cancel":
            for i in body["order_ids"]:
                if self.orders[i]["status"] == "OPEN":
                    self.orders[i]["status"] = "CANCELLED"
            return {"results": []}
        raise AssertionError(f"unexpected call {method} {path}")

    def placed(self, side=None):
        return [o["body"] for o in self.orders.values() if side is None or o["body"]["side"] == side]


def pub(path, query=None):
    if path.endswith("/candles"):
        return {"candles": [{"start": str(query["end"]), "close": "100.00"},
                            {"start": str(query["end"] - 60), "close": "99.00"}]}
    return {"base_increment": "0.00000001", "price_increment": "0.01", "base_min_size": "0.00000001",
            "quote_min_size": "1", "status": "online", "trading_disabled": False}


def run(tmp_path, d, api, now=NOW, cards=None):
    return cb.step(tmp_path / "paper" / book.NAME, d / "cb-live.env", d / "cb-live.ack", make_api=api, pub=pub,
                   card=(cards.append if cards is not None else (lambda c: None)), now_s=now, root=tmp_path)


def test_jwt_is_es256_and_verifies():
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    k = cb.load_key(pem().replace("\n", "\\n"))              # as pasted out of Coinbase's JSON
    t = cb.jwt("organizations/o/apiKeys/k", k, "get", "/api/v3/brokerage/accounts?limit=5", now=1000, nonce="ab")
    h, c, s = t.split(".")
    dec = lambda x: json.loads(base64.urlsafe_b64decode(x + "=" * (-len(x) % 4)))  # noqa: E731
    assert dec(h) == {"alg": "ES256", "kid": "organizations/o/apiKeys/k", "nonce": "ab", "typ": "JWT"}
    assert dec(c) == {"iss": "cdp", "sub": "organizations/o/apiKeys/k", "nbf": 1000, "exp": 1120,
                      "uri": "GET api.coinbase.com/api/v3/brokerage/accounts"}
    raw = base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    sig = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
    k.public_key().verify(sig, f"{h}.{c}".encode(), ec.ECDSA(hashes.SHA256()))


def test_an_ed25519_key_is_refused_by_name_not_content():
    with pytest.raises(ValueError, match="ECDSA"):
        cb.load_key(base64.b64encode(b"x" * 64).decode())


def test_no_key_read_before_env_ack_and_record(tmp_path):
    d = setup_owner(tmp_path, days=29, ack=False)

    def never(*a):
        raise AssertionError("the key was used")
    cards = []
    out = run(tmp_path, d, never, cards=cards)
    assert any(w.startswith("ack:") for w in out["why"]) and any("29 of 30" in w for w in out["why"])
    assert len(cards) == 1
    run(tmp_path, d, never, now=NOW + 300, cards=cards)
    assert len(cards) == 1                                   # the same reasons: no second card


def test_a_key_that_can_transfer_is_refused(tmp_path):
    d = setup_owner(tmp_path)
    api = FakeApi(perm={"can_trade": True, "can_transfer": True, "portfolio_uuid": PORT})
    out = run(tmp_path, d, api)
    assert any("can transfer" in w for w in out["why"])
    assert not api.placed() and all(p != f"/portfolios/{PORT}" for _, p, _ in api.calls)


def test_wrong_portfolio_and_dear_fees_are_refused(tmp_path):
    d = setup_owner(tmp_path)
    out = run(tmp_path, d, FakeApi(perm={"can_trade": True, "can_transfer": False, "portfolio_uuid": "other"}))
    assert any("portfolio other" in w for w in out["why"])
    out = run(tmp_path, d, FakeApi(maker=0.008, taker=0.016))
    assert any(w.startswith("fees:") for w in out["why"])


def test_bids_fill_sell_and_time_exit(tmp_path):
    d = setup_owner(tmp_path)
    api = FakeApi()
    out = run(tmp_path, d, api)
    assert out["why"] == []
    bids = api.placed("BUY")
    assert len(bids) == 9
    b = bids[0]["order_configuration"]["limit_limit_gtd"]
    assert b["post_only"] is True and b["end_time"] == "2027-01-08T01:00:00Z"
    assert {x["product_id"] for x in bids} == {"BTC-USDC", "ETH-USDC", "SOL-USDC"}
    assert b["limit_price"] == "96.00" and float(b["base_size"]) * 96 <= 10.0
    live = json.loads((tmp_path / "paper" / book.NAME / "live" / "state.json").read_text())
    assert live["schedule"] == "mid" and live["start_usd"] == 100.0
    run(tmp_path, d, api, now=NOW + 300)
    assert len(api.placed("BUY")) == 9                       # one round of bids an hour
    oid = live["slots"]["BTC:0.04"]["bid_id"]
    api.orders[oid].update(status="FILLED", filled_size="0.10416666", average_filled_price="96", total_fees="0.04")
    out = run(tmp_path, d, api, now=NOW + 600)
    sells = api.placed("SELL")
    assert len(sells) == 1 and sells[0]["order_configuration"]["limit_limit_gtc"]["limit_price"] == "98.88"
    assert sells[0]["order_configuration"]["limit_limit_gtc"]["base_size"] == "0.10416666"
    run(tmp_path, d, api, now=NOW + 3600)                    # the next hour: the BTC 4 % slot holds a position
    assert len(api.placed("BUY")) == 9 + 8
    run(tmp_path, d, api, now=NOW + 600 + 6 * 3600)
    exits = [o for o in api.placed("SELL") if "market_market_ioc" in o["order_configuration"]]
    assert len(exits) == 1 and exits[0]["order_configuration"]["market_market_ioc"]["base_size"] == "0.10416666"


def test_take_profit_frees_the_slot(tmp_path):
    d = setup_owner(tmp_path)
    api = FakeApi()
    run(tmp_path, d, api)
    sf = tmp_path / "paper" / book.NAME / "live" / "state.json"
    oid = json.loads(sf.read_text())["slots"]["ETH:0.07"]["bid_id"]
    api.orders[oid].update(status="FILLED", filled_size="0.1", average_filled_price="93", total_fees="0.04")
    run(tmp_path, d, api, now=NOW + 300)
    tp = json.loads(sf.read_text())["slots"]["ETH:0.07"]["tp_id"]
    api.orders[tp].update(status="FILLED", filled_size="0.1", average_filled_price="95.79", total_fees="0.04")
    run(tmp_path, d, api, now=NOW + 600)
    assert "ETH:0.07" not in json.loads(sf.read_text())["slots"]
    log = (tmp_path / "paper" / book.NAME / "live" / "log.jsonl").read_text()
    assert '"take profit"' in log


def test_stop_closes_only_its_own_coins_and_stays_stopped(tmp_path):
    d = setup_owner(tmp_path)
    api = FakeApi(coins={"BTC": 0.5})                        # the owner's own BTC in the portfolio: never sold
    run(tmp_path, d, api)
    sf = tmp_path / "paper" / book.NAME / "live" / "state.json"
    oid = json.loads(sf.read_text())["slots"]["BTC:0.04"]["bid_id"]
    api.orders[oid].update(status="FILLED", filled_size="0.1", average_filled_price="96", total_fees="0.04")
    run(tmp_path, d, api, now=NOW + 300)
    api.value = 79.0                                         # below 80 % of the 100 USD start
    cards = []
    out = run(tmp_path, d, api, now=NOW + 600, cards=cards)
    assert out.get("closed") == 1 and any(w.startswith("stop:") for w in out["why"])
    exits = [o for o in api.placed("SELL") if "market_market_ioc" in o["order_configuration"]]
    assert len(exits) == 1 and exits[0]["order_configuration"]["market_market_ioc"]["base_size"] == "0.10000000"
    assert all(o["status"] != "OPEN" for o in api.orders.values() if o["body"]["side"] == "BUY")
    api.value = 100.0
    n = len(api.placed())
    out = run(tmp_path, d, api, now=NOW + 3600 * 3)
    assert any(w.startswith("stop:") for w in out["why"]) and len(api.placed()) == n


def test_go_flat_closes(tmp_path):
    d = setup_owner(tmp_path)
    api = FakeApi()
    run(tmp_path, d, api)
    (tmp_path / "paper" / book.NAME / cb.FLAT_FILE).write_text("owner\n")
    out = run(tmp_path, d, api, now=NOW + 300)
    assert out.get("closed") == 0 and all(o["status"] == "CANCELLED" for o in api.orders.values())


def test_no_call_moves_money():
    src = inspect.getsource(cb)
    for s in ("move_funds", "withdraw", "/transactions", "allocate", "sweeps", "/convert", "/deposits", "/send"):
        assert s not in src


def test_main_does_nothing_without_the_owners_files(tmp_path, monkeypatch):
    monkeypatch.setattr(cb, "ENV_FILE", tmp_path / "missing.env")
    assert cb.main([]) == 0 and cb.main(["--check"]) == 0


def test_jobs_feed_dataset_in_the_table():
    t = TABLE.read_text(encoding="utf-8")
    for s in ("name: free-cb-candles", "python -m lab.collect.cb_candles", "name: paper-stinkbid-cb",
              "python -m lab.paper.stinkbid_cb", "status: free/cb_candles/health.json", "path: free/cb_candles"):
        assert s in t
    live = t.split("  - name: cb-live\n", 1)[1].split("\n\n", 1)[0]
    assert "command: python -m lab.paper.cb_live\n" in live and "enabled: false" in live
    assert "volumes: [/etc/pythia/cb-live:/cb-live:ro]" in live and "env: {CB_LIVE_DIR: /cb-live}" in live
    assert t.count("python -m lab.paper.cb_live") == 1                  # no other job runs the executor
    assert "import cb_live" not in inspect.getsource(book) and "cb_live import" not in inspect.getsource(book)
