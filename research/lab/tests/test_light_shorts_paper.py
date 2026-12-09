"""The light_shorts paper book (results/light_shorts_paper_prereg.md) against a fake Alpaca, a made price set and made
FINRA files: only the paper endpoint, nothing without the session before, nothing twice, never above the wallet, the
decision equal to the study's, splits and dividends, the fixed looks. Nothing downloaded, nothing sent.

Run from research/lab:  python -m pytest tests/test_light_shorts_paper.py
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from lab import metrics
from lab.exec import alpaca_paper as A
from lab.exec import light_shorts_paper as L
from lab.experiments import equities_ranking as er
from lab.experiments import light_shorts as study

pl = pytest.importorskip("polars")
D = np.datetime64
HDR = {"APCA-API-KEY-ID": "PKFAKEKEY0123456789", "APCA-API-SECRET-KEY": "fakeSECRETvalue9876543210abcdef"}
N = 40
NAMES = [f"N{i}" for i in range(N - 1)] + ["BRK-B"]
DAYS = np.arange(D("2027-01-04"), D("2027-05-08"))
DAYS = DAYS[np.is_busday(DAYS)]


def frame(events=(), until="2027-05-08"):
    """Flat walks; events: (ticker, day, split, dividend), closes before a split divided as Yahoo does."""
    rng = np.random.default_rng(3)
    rows = []
    for j, n in enumerate([*NAMES, "SPY"]):
        c = 20.0 + j + np.cumsum(rng.normal(0, 0.05, len(DAYS)))
        adj, vol, sp, dv = c.copy(), np.full(len(DAYS), 1000.0), np.zeros(len(DAYS)), np.zeros(len(DAYS))
        for t, day, s, d in events:
            if t == n:
                k = int(np.searchsorted(DAYS, D(day)))
                sp[k], dv[k] = s, d
                if s > 0:
                    adj[k:], vol[:k] = adj[k:], vol[:k] * s      # the closes given here are already on the new count
        rows.append(pl.DataFrame({"date": DAYS.astype(object).tolist(), "ticker": [n] * len(DAYS), "close": c,
                                  "volume": vol, "adj_close": adj, "stock_splits": sp, "dividends": dv,
                                  "source": ["yahoo"] * len(DAYS)}))
    return pl.concat(rows).with_columns(pl.col("date").cast(pl.Date)).filter(pl.col("date") < D(until).astype(object))


MEM = pl.DataFrame({"ticker": NAMES, "start": [datetime(2020, 1, 1)] * N, "end": [None] * N},
                   schema_overrides={"end": pl.Datetime})


def share(sym: str, day: str) -> int:
    """Shares sold short of 1,000 a file: drawn per name and month, lowest for a moving handful."""
    return 100 + (NAMES.index(sym) * 37 + int(day[4:6]) * 211) % 800


def finra(gone=()):
    def get(url):
        day = url[-12:-4]
        if day in gone:
            return None
        return "".join(f"{day}|{n.replace('-', '/')}|{share(n, day) / 4}|0|250|Q\n" for n in NAMES)
    return get


class Fake:
    """Alpaca's paper API and its calendar; a clock that the fake sleep moves."""

    def __init__(self, at, px, lose=(), reject=(), mute=(), spread=0.0004):
        self.t, self.px, self.spread = datetime.fromisoformat(at).timestamp(), px, spread
        self.lose, self.reject, self.mute = set(lose), set(reject), set(mute)
        self.orders, self.positions, self.posts, self.times = {}, {}, [], []
        self.alias = {}

    now = lambda self: self.t

    def sleep(self, s):
        self.t += s

    def mid(self, sym):
        day = datetime.fromtimestamp(self.t, timezone(timedelta(hours=-5))).date()
        return self.px.filter((pl.col("ticker") == sym.replace(".", "-")) & (pl.col("date") == day))["close"][0]

    def __call__(self, method, url, headers, body=None):
        assert headers == HDR
        assert url.startswith(("https://paper-api.alpaca.markets/v2/", "https://data.alpaca.markets/v2/"))
        self.t += 0.1
        ny = datetime.fromtimestamp(self.t, timezone(timedelta(hours=-5)))
        path = url.split(".markets", 1)[1]
        if method == "POST":
            return self.post(body)
        if path == "/v2/clock":
            return 200, {"timestamp": ny.isoformat(), "is_open": 570 <= ny.hour * 60 + ny.minute < 960,
                         "next_close": f"{ny:%Y-%m-%d}T16:00:00-05:00"}
        if path.startswith("/v2/calendar"):
            a, b = (x.split("=")[1] for x in path.split("?")[1].split("&"))
            return 200, [{"date": str(d)} for d in DAYS if D(a) <= d <= D(b)]
        if path.startswith("/v2/assets/"):
            s = path.rsplit("/", 1)[1]
            s = self.alias.get(s, s.removeprefix("id-"))
            return 200, {"id": f"id-{s}", "symbol": s, "tradable": True, "fractionable": True}
        if path.startswith("/v2/positions/"):
            q = self.positions.get(path.rsplit("/", 1)[1], 0)
            return (200, {"qty": str(q)}) if q > 0 else (404, {})
        if path.startswith("/v2/stocks/quotes/latest"):
            syms = path.split("symbols=")[1].split("&")[0].split(",")
            return 200, {"quotes": {s: self.quote(s) for s in syms if s not in self.mute}}
        if path.startswith("/v2/stocks/"):
            s = path.split("/")[3]
            return (200, {"quote": self.quote(s)}) if s not in self.mute else (200, {"quote": {}})
        if path.startswith("/v2/orders:by_client_order_id"):
            o = [o for o in self.orders.values() if o["client_order_id"] == url.split("client_order_id=")[1]]
            return (200, o[0]) if o else (404, {})
        return 200, self.orders[path.rsplit("/", 1)[1]]

    def quote(self, s):
        m = self.mid(s)
        return {"bp": m * (1 - self.spread / 2), "ap": m * (1 + self.spread / 2), "t": "x"}

    def post(self, body):
        self.posts.append(body)
        ny = datetime.fromtimestamp(self.t, timezone(timedelta(hours=-5)))
        self.times.append(ny.hour * 60 + ny.minute)
        assert body["client_order_id"] not in [o["client_order_id"] for o in self.orders.values()]
        if body["symbol"] in self.reject:
            return 403, {"message": f"no {HDR['APCA-API-KEY-ID']}"}
        q = self.quote(body["symbol"])
        px = q["ap"] if body["side"] == "buy" else q["bp"]
        qty = float(body["notional"]) / px if "notional" in body else float(body["qty"])
        have = self.positions.get(body["symbol"], 0.0)
        assert body["side"] == "buy" or qty <= have + 1e-9
        self.positions[body["symbol"]] = have + (qty if body["side"] == "buy" else -qty)
        oid = f"o{len(self.orders)}"
        self.orders[oid] = {"id": oid, "client_order_id": body["client_order_id"], "status": "filled",
                            "filled_qty": f"{qty:.9f}", "filled_avg_price": str(px),
                            "filled_at": datetime.fromtimestamp(self.t, timezone.utc).isoformat()}
        if body["symbol"] in self.lose:
            self.lose.discard(body["symbol"])
            raise TimeoutError
        return 200, {"id": oid, "status": "accepted"}


@pytest.fixture(autouse=True)
def registry(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHIA_TRIALS_REGISTRY", str(tmp_path / "trials" / "registry.jsonl"))


def go(tmp_path, at="2027-01-29T15:30:00-05:00", px=None, fake=None, get=None, until=None, **kw):
    px = frame() if px is None else px
    f = fake or Fake(at, px, **kw)
    f.t = datetime.fromisoformat(at).timestamp()
    seen = px.filter(pl.col("date") < D(until or at[:10]).astype(object))
    r = L.rebalance(A.Client(HDR, send=f), tmp_path / "state.json", get_prices=lambda since, folder: (seen, MEM),
                    get=get or finra(), now=f.now, sleep=f.sleep, log=lambda m: None)
    return f, r, L.load(tmp_path / "state.json")


def study_low(px, day):
    """The study's own path over the whole panel."""
    P = er.build_panel(px, MEM, start=DAYS[0])
    ends, win = study.decisions(P.dates)
    i = [str(P.dates[e]) for e in ends].index(day)
    syms = sorted({study.key(t) for n in P.names for t in study.tickers(n)})
    sv = study.fetch(P.dates[win[i]], syms, finra())
    vol = study.shares(px, P.dates[win[i]], P.names)
    sig = study.signal(P.names, P.dates[win[i][-1]], sv, vol, {s: j for j, s in enumerate(syms)})
    return [P.names[j] for j in study.groups(P, sig, ends[i])[0]]


def test_only_the_paper_endpoint():
    with pytest.raises(A.Refused):
        A.Client(HDR, base="https://api.alpaca.markets")
    with pytest.raises(A.Refused):
        A.base_url({"APCA_API_BASE_URL": "https://api.alpaca.markets"})
    src = open(L.__file__, encoding="utf-8").read()
    assert "api.alpaca" not in src and "urlopen" in src and src.count("cl.submit(") == 1


def test_the_decision_is_the_studys():
    px = frame([("N3", "2027-03-10", 4.0, 0.0)])
    for day in ("2027-01-29", "2027-02-26", "2027-03-31"):
        before = str(DAYS[np.searchsorted(DAYS, D(day)) - 1])
        d = L.decide(px, MEM, day, before, finra())
        assert d["low"] == study_low(px, day) and len(d["low"]) == 4 and d["read_to"] == before
        cut = px.filter(pl.col("date") < D(day).astype(object))                # what is known on the day
        if day != "2027-02-26":                                                # a later split only rescales the set
            assert L.decide(cut, MEM, day, before, finra())["low"] == d["low"]


def test_first_rebalance(tmp_path):
    f, r, st = go(tmp_path)
    low = study_low(frame(), "2027-01-29")
    assert r == {"sent": 4, "why": None} and sorted(b["symbol"] for b in f.posts) == sorted(map(L.symbol, low))
    assert all(945 <= t < 955 for t in f.times) and all(b["side"] == "buy" and b["type"] == "market" for b in f.posts)
    assert sum(float(b["notional"]) for b in f.posts) <= L.WALLET and st["marks"][0]["cash"] >= 0
    assert all(b["client_order_id"].startswith("ls11-2027-01-29-") for b in f.posts)
    c = L.costs(st["orders"])
    assert c["share"] == 1 and c["bps"] == pytest.approx(2.0, abs=0.01)         # half of the 4 bps quote
    ids = [x["id"] for x in metrics._read(metrics.registry_path())]
    assert ids.count("hand:light_shorts_paper:book") == 1
    f2, r2, _ = go(tmp_path, fake=f)                                           # a second run the same day
    assert r2["sent"] is None and len(f.posts) == 4


@pytest.mark.parametrize("at", ["2027-01-28T15:40:00-05:00", "2027-01-29T14:30:00-05:00", "2027-01-29T15:56:00-05:00",
                                "2027-01-29T16:30:00-05:00"])
def test_nothing_on_another_day_or_hour(tmp_path, at):
    f, r, _ = go(tmp_path, at=at)
    assert r["why"] == "nothing due" and not f.posts and not (tmp_path / "state.json").exists()


def test_nothing_without_the_session_before(tmp_path):
    with pytest.raises(L.NoData):
        go(tmp_path, until="2027-01-28")                                       # the price set is a day behind
    with pytest.raises(L.NoData):
        go(tmp_path, get=finra(gone=("20270128",)))
    st = L.load(tmp_path / "state.json")
    assert not st["orders"] and not st["marks"] and st["start"] == "2027-01-29"
    f, r, _ = go(tmp_path, get=finra(gone=("20270126",)))                      # an earlier day is left out, as studied
    assert r["sent"] == 4


def test_a_lost_answer_and_a_rejection(tmp_path):
    low = [L.symbol(n) for n in study_low(frame(), "2027-01-29")]
    f, r, st = go(tmp_path, lose=low[:1], reject=low[1:2], mute=low[2:3])
    by = {o["symbol"]: o for o in st["orders"]}
    assert len(f.posts) == 3 and by[low[0]]["status"] == "filled" and by[low[1]]["status"] == "rejected"
    assert by[low[2]]["why"] == "no quote" and low[2] not in st["marks"][0]["held"]
    assert HDR["APCA-API-KEY-ID"] not in (tmp_path / "state.json").read_text()
    assert L.costs(st["orders"])["share"] == 0.5


def test_a_run_cut_short_goes_on_without_sending_twice(tmp_path):
    px = frame()
    f = Fake("2027-01-29T15:30:00-05:00", px)
    real, n = f.post, []

    def post(body):
        n.append(1)
        if len(n) == 3:
            raise KeyboardInterrupt
        return real(body)
    f.post = post
    with pytest.raises(KeyboardInterrupt):
        go(tmp_path, px=px, fake=f)
    f.post = real
    _, r, st = go(tmp_path, at="2027-01-29T15:50:00-05:00", px=px, fake=f)
    assert len(f.posts) == len({b["client_order_id"] for b in f.posts}) == 3   # the third was in the ledger: not again
    assert len(st["decisions"]) == len(st["marks"]) == 1
    assert sum(o["status"] == "filled" for o in st["orders"]) == 3


def test_second_month_split_dividend_rename(tmp_path):
    low = [L.symbol(n) for n in study_low(frame(), "2027-01-29")]
    ev = [(low[0].replace(".", "-"), "2027-02-10", 2.0, 0.0), (low[1].replace(".", "-"), "2027-01-29", 0.0, 9.0),
          (low[2].replace(".", "-"), "2027-02-12", 0.0, 0.5)]
    px = frame(ev)
    f, _, st = go(tmp_path, px=px)
    held = st["marks"][0]["held"]
    f.positions[low[0]] *= 2
    f.posts.clear()
    f, r, st2 = go(tmp_path, at="2027-02-26T15:35:00-05:00", px=px, fake=f)
    ev2 = {(e["symbol"], e["what"]): e for e in st2["events"]}
    assert set(ev2) == {(low[0], "split 2"), (low[2], "dividend")}              # bought on the ex day: no dividend
    assert ev2[low[2], "dividend"]["usd"] == pytest.approx(0.5 * held[low[2]])
    assert st2["decisions"][1]["before"][low[0]] == pytest.approx(2 * held[low[0]])
    new = [L.symbol(n) for n in study_low(px, "2027-02-26")]
    assert set(st2["marks"][1]["held"]) == set(new) and st2["marks"][1]["cash"] >= -1e-9
    side = [b["side"] for b in f.posts]
    assert side == sorted(side, reverse=True) and "sell" in side                # sells first
    # booked once: the same stretch again changes nothing
    b = {"cash": 1.0, "held": dict(held), "traded": {}, "asset": {}}
    assert L.corporate(b, st["marks"][0], px, "2027-02-25", "2027-02-25") == [] and b["cash"] == 1.0
    f.alias["id-X"] = "Y"
    b = {"cash": 0, "held": {"X": 2.0}, "traded": {"X": 1}, "asset": {"X": "id-X"}}
    L.follow_names(A.Client(HDR, send=f), b, f.sleep)
    assert b["held"] == {"Y": 2.0} and b["asset"] == {"Y": "id-X"}


def test_a_split_of_today_is_left_alone():
    q = {"A": {"bid": 24.9, "ask": 25.1, "mid": 25.0}, "B": {"bid": 99, "ask": 101, "mid": 100.0}}
    todo = L.plan({"cash": 0.0, "held": {"A": 1.0, "B": 1.0}}, ["B"], q, {"A": 100.0, "B": 100.0})
    by = {o["symbol"]: o for o in todo}
    assert by["A"]["why"] == "price jump" and by["B"]["side"] == "buy"
    assert L.size_price({"bid": 10, "ask": 90, "mid": 50.0}, 100.0) == (100.0, None)    # a wide quote: the last close
    assert L.size_price(None, None)[1] == "no quote" and L.size_price(None, 5.0) == (5.0, None)


def test_evaluate(tmp_path):
    px = frame()
    f = None
    for at in ("2027-01-29T15:30:00-05:00", "2027-02-26T15:30:00-05:00", "2027-04-30T15:30:00-05:00"):   # March missed
        f, r, _ = go(tmp_path, at=at, px=px, fake=f)
        assert r["sent"]
    res = L.evaluate(tmp_path / "state.json", lambda since, folder: (px, MEM), finra(), log=lambda m: None)
    m = res["months"]
    assert [x["to"] for x in m] == ["2027-02-26", "2027-03-31", "2027-04-30"] and res["missed"] == 1
    assert m[0]["gap"] is not None and abs(m[0]["gap"]) < 0.002 and m[1]["gap"] is None and m[2]["gap"] is None
    assert res["rules"] == {"six": None, "twelve": None, "last": None} and res["stopped"] is None
    assert res["reread"][0]["moved"] == 0 and res["reread"][0]["names_kept"] == 4
    # D by hand for the first month: equal weight from close to close, 5 bps on what is traded
    low = study_low(px, "2027-01-29")
    c = lambda d: px.filter((pl.col("date") == D(d).astype(object)) & pl.col("ticker").is_in(low)).sort("ticker")
    x = (c("2027-02-26")["close"].to_numpy() / c("2027-01-29")["close"].to_numpy()).mean() * (1 - 0.0005) - 1
    assert m[0]["D"] == pytest.approx(x, abs=1e-9)
    md = L.markdown({**res})
    assert "| 2027-01-29 | 2027-02-26 |" in md and "1 missed" in md


HIST = {"net": {"n": 203, "mean": 0.0019, "t": 2.27}, "gross": {"mean": 0.00263}}


def books(d, a=0.0, spy=0.0, n=24):
    z = np.arange(n) % 2 * 0.002 - 0.001
    return {"D": z + d, "A": np.full(n, a), "SPY": np.full(n, spy)}


def test_the_looks():
    six = lambda bps=5.0, share=1.0, gap=0.0, missed=0: {"cost": {"bps": bps, "share": share}, "gap": gap,
                                                         "missed": missed}
    J = lambda s, F=None, C=None, c=5.0: L.judge(s, F or books(0, n=3), C or F or books(0, n=3), c, HIST)
    assert all(J(six())["six"].values()) and J(None) == {"six": None, "twelve": None, "last": None}
    assert not J(six(6.6))["six"]["cost"] and J(six(6.5))["six"]["cost"] and not J(six(share=.979))["six"]["filled"]
    assert not J(six(gap=-.0011))["six"]["gap"] and not J(six(missed=2))["six"]["missed"]
    assert not J(six(None))["six"]["cost"]
    assert not J(None, books(-0.002, n=12))["twelve"]["goes_on"] and J(None, books(0.0, n=12))["twelve"]["goes_on"]
    assert J(None, books(0.002))["last"]["pass"] and not J(None, books(0.002, spy=0.01))["last"]["pass"]
    assert not J(None, books(-0.0001))["last"]["pass"]
    h = L.with_history(np.zeros(0), 5.0, HIST)
    assert h["t"] == pytest.approx(2.27) and h["mean"] == pytest.approx(0.0019)
    assert L.with_history(np.zeros(0), 10, HIST)["t"] < 1.5
