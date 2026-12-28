"""Where the large Hyperliquid accounts would be liquidated (lab.collect.hl_liq_levels, results/hl_liq_levels_prereg.md) on
made-up answers in the source's format, no network: the day's list, a null liquidation price, an account that closed
everything, a 429, a second run in the same hour, the cut, the report, the disk, the job table.

Run from research/lab:  python -m pytest tests/test_hl_liq_levels.py
"""

from __future__ import annotations

import io
import json
import random
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import polars as pl
import pytest

from lab import report
from lab.collect import hl_liq_levels as C
from lab.collect import pit
from lab.ops import jobs, trial_audit

REPO_TABLE = Path(__file__).resolve().parents[2] / "ops" / "jobs.yaml"
LIST = datetime(2026, 12, 29, 0, 18, tzinfo=timezone.utc)
RUN = LIST.replace(minute=55)
HOUR, DAY = timedelta(hours=1), "2026-12-29"
LIQ = "61234.5"                                                              # in no report, health file or log
WHO = [f"0x{i:040x}" for i in range(1, 13)]                                  # made-up accounts, the largest first
API_URL = "https://api.hyperliquid.xyz/info"


def held(coin: str, size: str, notional: str, liq: str | None = LIQ, mode: str = "cross") -> dict:
    return {"type": "oneWay", "position": {
        "coin": coin, "szi": size, "leverage": {"type": mode, "value": 20}, "entryPx": "71234.5", "positionValue": notional,
        "unrealizedPnl": "-61.8", "returnOnEquity": "0.1", "liquidationPx": liq, "marginUsed": "50.0", "maxLeverage": 40,
        "cumFunding": {"allTime": "1.0", "sinceOpen": "1.0", "sinceChange": "1.0"}}}


@pytest.fixture(autouse=True)
def lake(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "FREE", tmp_path / "free")
    monkeypatch.setattr(report, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(C, "CANDIDATES", 10)
    monkeypatch.setattr(C, "FOLLOWED", 4)
    monkeypatch.delenv("PYTHIA_RESULTS", raising=False)

    def no_net(*a, **k):
        raise AssertionError("no network in tests")

    monkeypatch.setattr(urllib.request, "urlopen", no_net)
    return tmp_path


class Venue:
    """Both hosts behind a clock of its own. `held` each account's positions; `text` an account's (or a type's) whole answer;
    `fail` the errors of the next requests (None: normally); `broken` accounts, types and files that always answer 500."""

    def __init__(self):
        self.t = LIST.timestamp()
        self.board = [(a, 1e6 * (20 - i), i * 1e5) for i, a in enumerate(WHO)]   # address, value, P&L (the reverse order)
        self.vaults = [WHO[2]]
        self.held = {WHO[0]: [held("BTC", "-0.5", "60000.5"), held("ETH", "3", "9000", None)],
                     WHO[2]: [held("BTC", "9", "900000", None)],
                     WHO[4]: [held("SOL", "700", "70000", "0.5", "isolated")],
                     WHO[5]: [held("BTC", "0.001", "80")], WHO[7]: [held("ETH", "100", "300000")],
                     WHO[11]: [held("BTC", "99", "9900000")]}                     # not among the ten largest
        self.text: dict[str, str] = {}
        self.fail: list[tuple[int, dict] | None] = []
        self.broken: set[str] = set()
        self.asked: list[str] = []
        self.weights: list[tuple[float, int]] = []

    def sleep(self, s):
        self.t += s

    def __call__(self, req, timeout):
        if req.full_url == API_URL:
            body = json.loads(req.data)
            what = body.get("user") or body["type"]
            self.weights.append((self.t, 2 if body["type"] == "clearinghouseState" else 20))
        else:
            assert req.get_method() == "GET"
            what = req.full_url.rsplit("/", 1)[1]
        assert "github" not in req.get_header("User-agent").lower()
        self.asked.append(what)
        f = self.fail.pop(0) if self.fail else (500, {}) if what in self.broken else None
        if f:
            raise urllib.error.HTTPError(req.full_url, f[0], "no", f[1], None)
        return io.BytesIO((self.text.get(what) or json.dumps(self.answer(what))).encode())

    def answer(self, what: str):
        if what == "leaderboard":
            return {"leaderboardRows": [{"ethAddress": a, "accountValue": str(v), "windowPerformances": [
                ["month", {"pnl": str(p), "roi": "0.1", "vlm": "0"}]]} for a, v, p in reversed(self.board)]}
        if what == "vaults":
            return [{"summary": {"vaultAddress": a.upper().replace("0X", "0x")}} for a in self.vaults]
        if what == "metaAndAssetCtxs":
            return [{"universe": [{"name": "BTC"}, {"name": "ETH"}, {"name": "SOL"}, {"name": "OLD", "isDelisted": True}]},
                    [{"markPx": "100000", "openInterest": "10"}, {"markPx": "3000", "openInterest": "100"},
                     {"markPx": "100", "openInterest": "1000"}, {"markPx": None, "openInterest": "0"}]]
        pos = self.held.get(what, [])
        total = str(sum(float(p["position"]["positionValue"]) for p in pos))
        return {"marginSummary": {"accountValue": "5000.0" if pos else "0.0", "totalNtlPos": total, "totalMarginUsed": "1"},
                "assetPositions": pos, "time": int(self.t * 1000) - 400}


def call(v: Venue, *args: str, at: datetime | None = None) -> tuple[int, dict]:
    """main() at a time, and health.json after it."""
    if at is not None:
        v.t = at.timestamp()
    v.asked.clear()
    with pytest.MonkeyPatch.context() as m:
        m.setattr(pit, "now_us", lambda: int(v.t * 1e6))
        api = C.Api(opener=v, sleep=v.sleep, clock=lambda: v.t, max_s=C.LIST_MAX_S if "list" in args else C.RUN_MAX_S)
        code = C.main(list(args), api)
    p = pit.FREE / "hl_liq_levels/health.json"
    return code, json.loads(p.read_text()) if p.exists() else {}


def listed(v: Venue | None = None) -> Venue:
    v = v or Venue()
    assert call(v, "list", at=LIST)[0] == 0
    return v


def number(i: int) -> int:
    return C.addresses()[WHO[i]]


def table(name: str, day: str = DAY) -> pl.DataFrame:
    return C.stored(name, day)


def us(t: datetime) -> int:
    return int(t.timestamp() * 1e6)


def latest() -> dict:
    return json.loads((report.REPORTS / "hl_liq_levels/latest.json").read_text())


# ---------------------------------------------------------------- the day's list

def test_the_list_takes_the_largest_accounts_and_of_them_the_largest_notional_never_the_profit():
    v = listed()
    assert v.asked == ["leaderboard", "vaults", *WHO[:10]]
    by = {n: a for a, n in C.addresses().items()}
    d = table("lists").sort("rank")
    assert [by[n] for n in d["account"]] == [WHO[2], WHO[7], WHO[4], WHO[0]]                # WHO[5] is the fifth
    assert d["vault"].to_list() == [True, False, False, False] and set(d["day"]) == {DAY}
    assert d["notional"].to_list() == [900000, 300000, 70000, 69000.5] and d["board_value"][0] == 18e6
    assert (d["known_us"] == d["collected_us"]).all() and (d["known_us"] > us(LIST)).all() and not d["backfilled"].any()


def test_a_day_has_one_list_and_a_number_stays_with_its_account():
    v = listed()
    before = C.addresses()
    code, _ = call(v, "list", at=LIST + HOUR)
    assert code == 0 and v.asked == []
    v.held[WHO[8]] = [held("BTC", "8", "800000")]
    del v.held[WHO[2]]
    assert call(v, "list", at=LIST + timedelta(days=1))[0] == 0
    after = C.addresses()
    assert before.items() <= after.items() and after[WHO[8]] == 5 and len(set(after.values())) == len(after)
    assert table("lists", "2026-12-30").sort("rank")["account"].to_list() == [after[WHO[i]] for i in (8, 7, 4, 0)]


def test_fewer_accounts_with_a_position_make_a_shorter_list():
    v = Venue()
    v.held = {WHO[3]: [held("BTC", "1", "10")]}
    listed(v)
    assert table("lists").height == 1


@pytest.mark.parametrize("change", [
    lambda v: v.broken.add("leaderboard"), lambda v: v.broken.add("vaults"), lambda v: v.text.update(leaderboard="null"),
    lambda v: v.text.update(leaderboard='{"leaderboardRows": [null]}'), lambda v: v.text.update(vaults="[]"),
    lambda v: v.board.__delitem__(slice(9, None)), lambda v: v.broken.update(WHO[:2]), lambda v: v.held.clear(),
    lambda v: v.fail.extend([None, None, *[(429, {})] * 3])])
def test_a_list_that_cannot_be_trusted_is_not_stored_and_made_up_an_hour_later(change):
    v = Venue()
    change(v)
    assert call(v, "list", at=LIST)[0] == 1
    assert not (pit.FREE / "hl_liq_levels").exists()
    assert call(Venue(), "list", at=LIST + HOUR)[0] == 0 and table("lists").height == 4


def test_one_candidate_of_ten_without_an_answer_is_enough():
    v = Venue()
    v.broken = {WHO[9]}
    listed(v)
    assert table("lists").height == 4


# ---------------------------------------------------------------- a normal run

def test_a_run_stores_the_accounts_the_positions_and_the_marks():
    v = listed()
    code, doc = call(v, at=RUN)
    assert code == 0 and doc["errors"] == {} and "notes" not in doc
    assert v.asked == ["metaAndAssetCtxs", WHO[2], WHO[7], WHO[4], WHO[0]]
    slot = us(RUN.replace(minute=0))
    p = {(r["account"], r["coin"]): r for r in table("positions").iter_rows(named=True)}
    assert set(p) == {(number(0), "BTC"), (number(2), "BTC"), (number(4), "SOL"), (number(7), "ETH")}
    r = p[number(0), "BTC"]
    assert (r["size"], r["entry"], r["notional"], r["leverage"], r["margin"], r["liq"]) == (-0.5, 71234.5, 60000.5, 20, "cross",
                                                                                          61234.5)
    assert p[number(4), "SOL"]["margin"] == "isolated"
    a = {r["account"]: r for r in table("accounts").iter_rows(named=True)}[number(0)]
    assert (a["list_day"], a["account_value"], a["positions"], a["notional"], a["with_liq"], a["stored"],
            a["stored_notional"]) == (DAY, 5000, 2, 69000.5, 1, 1, 60000.5)
    assert table("marks").select("coin", "mark", "oi").sort("coin").rows() == [("BTC", 1e5, 10), ("ETH", 3e3, 100),
                                                                              ("SOL", 100, 1000)]
    for t in ("accounts", "positions", "marks"):
        d = table(t)
        assert set(d["slot_us"]) == {slot} and not d["backfilled"].any()
        assert (d["known_us"] == d["collected_us"]).all() and (d["known_us"] >= d["ts_us"]).all()
    assert (table("accounts")["ts_us"] < table("accounts")["collected_us"]).all()              # the venue's own time
    assert C.full_hours(DAY) == {slot}


def test_a_null_liquidation_price_stays_null():
    v = listed()
    call(v, at=RUN)
    liq = dict(table("positions").select("account", "liq").iter_rows())
    assert liq[number(2)] is None and liq[number(7)] == 61234.5
    assert dict(table("accounts").select("account", "with_liq").iter_rows())[number(2)] == 0


def test_an_account_that_closed_everything_is_stored_with_no_position():
    v = listed()
    v.held[WHO[2]] = []
    code, doc = call(v, at=RUN)
    assert code == 0 and doc["errors"] == {}
    a = {r["account"]: r for r in table("accounts").iter_rows(named=True)}[number(2)]
    assert (a["positions"], a["notional"], a["with_liq"], a["stored"]) == (0, 0, 0, 0)
    assert number(2) not in set(table("positions")["account"]) and len(C.full_hours(DAY)) == 1


def test_a_second_run_in_the_same_hour_adds_nothing():
    v = listed()
    call(v, at=RUN)
    before = {t: table(t) for t in C.KEYS}
    v.held[WHO[2]] = [held("ETH", "9", "990000")]
    code, doc = call(v, at=RUN + timedelta(minutes=4))
    assert code == 0 and doc["errors"] == {} and v.asked == []
    assert all(table(t).equals(before[t]) for t in C.KEYS)
    call(v, at=RUN + HOUR)
    assert table("accounts").height == 8
    assert table("positions").filter(pl.col("slot_us") == us(RUN.replace(minute=0))).equals(before["positions"])


def test_a_second_run_in_the_hour_reads_what_the_first_one_lacks():
    v = listed()
    v.broken = {WHO[7], "metaAndAssetCtxs"}
    code, doc = call(v, at=RUN)
    assert code == 0 and set(doc["errors"]) == {"accounts", "marks"} and doc["errors"]["accounts"].startswith("3 of 4 ")
    assert doc["notes"]["failed"].startswith("1 accounts: 1 HTTPError") and C.full_hours(DAY) == set()
    v.broken = set()
    _, doc = call(v, at=RUN + timedelta(minutes=3))
    assert v.asked == ["metaAndAssetCtxs", WHO[7]] and doc["errors"] == {} and len(C.full_hours(DAY)) == 1


def test_the_days_first_hours_use_the_last_list_and_are_red():
    v = listed()
    code, doc = call(v, at=RUN + timedelta(days=1))
    assert code == 0 and doc["errors"] == {"list": f"no list of 2026-12-30, the one of {DAY} is used"}
    assert set(table("accounts", "2026-12-30")["list_day"]) == {DAY} and len(C.full_hours("2026-12-30")) == 1


def test_without_any_list_nothing_is_asked():
    v = Venue()
    code, doc = call(v, at=RUN)
    assert code == 1 and list(doc["errors"]) == ["list"] and v.asked == []


# ---------------------------------------------------------------- the cut

def test_only_positions_over_the_floor_and_the_largest_of_a_run_are_stored_the_rest_is_counted(monkeypatch):
    monkeypatch.setattr(C, "MAX_ROWS", 2)
    v = listed()
    v.held[WHO[4]] = [held("SOL", "500", "50000")]                                            # not over it
    v.broken = {WHO[2]}
    call(v, at=RUN)
    assert table("positions")["notional"].sort().to_list() == [60000.5, 300000]
    v.broken = set()
    call(v, at=RUN + timedelta(minutes=3))                                                     # the hour's room is used up
    assert table("positions").height == 2
    a = table("accounts")
    assert a["positions"].sum() == 5 and a["stored"].sum() == 2
    d = C.day_row(DAY, C.first_slot())
    assert d["positions left out"] == "60.0 %" and d["notional left out"] == f"{959000 / 1319000.5 * 100:.1f} %"


# ---------------------------------------------------------------- 429, pace, cut and odd answers

def test_a_429_waits_and_the_run_goes_on():
    v = listed()
    v.fail = [None, None, (429, {"Retry-After": "75"})]
    code, doc = call(v, at=RUN)
    assert code == 0 and doc["errors"] == {} and v.asked == ["metaAndAssetCtxs", WHO[2], WHO[7], WHO[7], WHO[4], WHO[0]]
    t = [t for t, _ in v.weights]
    assert t[-3] - t[-4] >= 75


def test_the_third_429_stops_the_run_and_keeps_what_was_read():
    v = listed()
    v.fail = [None, None, *[(429, {})] * 3]
    code, doc = call(v, at=RUN)
    assert code == 0 and v.asked == ["metaAndAssetCtxs", WHO[2], *[WHO[7]] * 3]
    assert doc["errors"]["accounts"].startswith("1 of 4 accounts") and "429" in doc["errors"]["accounts"]
    assert "3 of 4 accounts not read" in doc["notes"]["stopped"] and table("accounts").height == 1
    assert table("positions").height == 1


def test_a_429_from_the_first_request_on_is_a_failed_run():
    v = listed()
    v.fail = [(429, {})] * 3
    code, doc = call(v, at=RUN)
    assert code == 1 and set(doc["errors"]) == {"accounts", "marks"} and "429" in doc["errors"]["accounts"]
    assert doc["tables"]["accounts"]["last_ts_us"] is None


def test_a_full_run_and_a_full_list_stay_under_300_weight_in_any_minute_and_in_their_time(monkeypatch):
    monkeypatch.undo()                                                                         # the real sizes and paths
    who = [f"0x{i:040x}" for i in range(2000)]
    for kind, what, end in (("metaAndAssetCtxs", who[:500], RUN + timedelta(minutes=4, seconds=8)),
                            (None, who, LIST + timedelta(minutes=16, seconds=30))):
        v = Venue()
        v.t = (RUN if kind else LIST).timestamp()
        api = C.Api(opener=v, sleep=v.sleep, clock=lambda: v.t, max_s=C.RUN_MAX_S if kind else C.LIST_MAX_S)
        if kind:
            api(API_URL, {"type": kind})
        assert C.ask_all(api, what, lambda a, s: None) == {}
        assert v.t <= end.timestamp()
        lo, total = 0, 0
        for t, w in v.weights:
            total += w
            while v.weights[lo][0] <= t - 60:
                total -= v.weights[lo][1]
                lo += 1
            assert total < 300


def test_the_run_ends_itself():
    v = listed()
    v.fail = [None, None, (429, {"Retry-After": "590"})]
    code, doc = call(v, at=RUN)
    assert code == 0 and "9 minutes are up" in doc["notes"]["stopped"] and v.t - RUN.timestamp() <= C.RUN_MAX_S


def odd(**change) -> str:
    doc = Venue().answer(WHO[0])
    p = doc["assetPositions"][1]["position"]
    p.update(change)
    return json.dumps({**doc, "assetPositions": [{"position": {k: x for k, x in p.items() if x != "gone"}}]})


@pytest.mark.parametrize("text", ["null", "[]", "{}", '{"assetPositions": [], "time": 1}', '{"assetPositions": [',
                                  odd(szi=None), odd(entryPx="NaN"), odd(leverage=None), odd(liquidationPx=f"x{LIQ}"),
                                  odd(liquidationPx="gone"), odd(leverage={"type": "other", "value": 1})])
def test_an_account_in_another_form_stores_nothing_of_it_and_shows_no_value(text, capsys):
    v = listed()
    v.text[WHO[0]] = text
    code, doc = call(v, at=RUN)
    assert code == 0 and doc["errors"]["accounts"].startswith("3 of 4") and "1 accounts: 1 " in doc["notes"]["failed"]
    assert number(0) not in set(table("positions")["account"]) | set(table("accounts")["account"])
    assert LIQ not in capsys.readouterr().out + json.dumps(doc)


@pytest.mark.parametrize("text", ["null", "[]", "{}", "[{}, []]", '[{"universe": [{"name": "BTC"}]}, []]',
                                  '[{"universe": [{"name": "BTC"}]}, [{"markPx": null, "openInterest": "1"}]]'])
def test_unread_marks_are_red_and_the_accounts_are_still_read(text):
    v = listed()
    v.text["metaAndAssetCtxs"] = text
    _, doc = call(v, at=RUN)
    assert list(doc["errors"]) == ["marks"] and table("accounts").height == 4 and table("marks").is_empty()


# ---------------------------------------------------------------- report and disk

def test_the_report_shows_counts_and_shares_only_and_comes_once_a_day(capsys):
    v = listed()
    _, doc = call(v, at=RUN)
    d = latest()
    row = d["days"][0]
    assert d["headline"].startswith(f"{DAY}: 1 of 1 hours, 4 accounts followed, 5 positions a run, 60.0 % with a liquidation")
    # 1,339,000.5 USD read of twice 1.4 million
    assert row["open interest covered"] == "47.8 %" and row["positions left out"] == "20.0 %" and row["mb"] == 0.02
    call(v, at=RUN + HOUR)
    assert latest() == d                                                                # not again on the same day
    assert call(v, "list", at=LIST + timedelta(days=1))[0] == 0
    _, doc = call(v, at=RUN + timedelta(days=1))
    d = latest()
    assert (d["days"][0]["day"], d["days"][0]["hours"], d["days"][0]["expected"]) == (DAY, 2, 24)
    assert d["status"] == "watch" and d["full_days"] == 0
    text = (report.REPORTS / "hl_liq_levels/latest.md").read_text() + json.dumps(d) + json.dumps(doc) + capsys.readouterr().out
    for secret in (*WHO, LIQ, "61,234", "71234", "60000", "900000", "900,000", "1339000", "2800000", "0x"):
        assert secret not in text


def test_the_address_is_in_one_file_only():
    v = listed()
    call(v, at=RUN)
    root = pit.FREE / "hl_liq_levels"
    for p in root.rglob("*.parquet"):
        d = pl.read_parquet(p)
        found = any(d[c].str.contains("0x").any() for c in d.columns if d[c].dtype == pl.Utf8)
        assert found == (p.name == "addresses.parquet"), p


def test_the_report_of_an_empty_store_and_a_day_without_an_hour():
    C.write_report(us(RUN))
    assert latest()["status"] == "watch" and latest()["days"][0]["with a liquidation price"] == "none"
    v = listed()
    call(v, at=RUN)
    call(v, "report", at=RUN + timedelta(days=2))
    d = latest()
    assert [(r["day"], r["hours"]) for r in d["days"]] == [("2026-12-30", 0), (DAY, 1)]


def test_a_full_day_counts_with_22_of_24_hours():
    v = listed()
    for k in range(24):
        if k not in (3, 9):
            call(v, at=LIST.replace(minute=55) + k * HOUR)
    assert C.hours(DAY, C.first_slot()) == (22, 24)
    call(v, "report", at=RUN + timedelta(days=1))
    assert latest()["full_days"] == 1 and latest()["status"] == "ok"


def test_the_worst_day_stays_under_the_budget_and_a_larger_one_is_named(monkeypatch):
    r, per, coins = random.Random(7), 16, [f"C{i}" for i in range(177)]
    assert per * 500 == C.MAX_ROWS                                                      # every number new in every hour
    lo = us(RUN) // pit.DAY_US * pit.DAY_US
    pos, acc, mk = [], [], []
    for h in range(24):
        slot = lo + h * C.SLOT_US
        for a in range(1, 501):
            ts = slot + 3_300_000_000 + a * 480_000 + r.randrange(1000) * 1000
            acc.append({"ts_us": ts, "slot_us": slot, "account": a, "list_day": DAY, "account_value": r.uniform(1e5, 1e9),
                        "positions": r.randrange(200), "notional": r.uniform(1e5, 1e9), "with_liq": r.randrange(200),
                        "stored": per, "stored_notional": r.uniform(1e5, 1e9)})
            for c in r.sample(coins, per):
                pos.append({"ts_us": ts, "slot_us": slot, "account": a, "coin": c, "size": round(r.uniform(-1e5, 1e5), 2),
                            "entry": float(f"{r.uniform(0, 1e3):.6g}"), "notional": r.uniform(5e4, 1e7),
                            "leverage": float(r.randrange(1, 41)), "margin": r.choice(["cross", "isolated"]),
                            "liq": r.uniform(0, 1e3)})
        mk += [{"ts_us": slot, "slot_us": slot, "coin": c, "mark": r.uniform(0, 1e3), "oi": r.uniform(0, 1e6)} for c in coins]
    for t, rows in (("positions", pos), ("accounts", acc), ("marks", mk)):
        df = pl.DataFrame(rows, schema=C.SCHEMA[t])
        pit.append("hl_liq_levels", f"{t}/{DAY}", pit.stamp(df, 0, pl.col("ts_us") + 300_000).with_columns(
            collected_us=pl.col("known_us")), C.KEYS[t])
    assert 3 < C.day_mb(DAY) < C.BUDGET_MB
    print(f"{C.day_mb(DAY):.2f} MB")
    monkeypatch.setattr(C, "BUDGET_MB", 1.0)
    assert "over the 1 MB" in C.health({}, {}, us(RUN) + pit.DAY_US, dry=True)["notes"]["disk"]


def test_a_dry_run_writes_nothing():
    v = Venue()
    assert call(v, "list", "--dry-run", at=LIST)[0] == 0 and not pit.FREE.exists()
    listed(v)
    code, _ = call(v, "--dry-run", at=RUN)
    assert code == 0 and not (pit.FREE / "hl_liq_levels/accounts").exists() and not report.REPORTS.exists()


# ---------------------------------------------------------------- the job table

def test_the_feed_row_through_the_job_table(lake):
    t = jobs.load_table(REPO_TABLE)
    feed = next(f for f in t.feeds if f["name"] == "hl-liq-levels")
    assert feed["status"] == "free/hl_liq_levels/health.json" and feed["job"] == "free-hl-liq-levels"
    t.data = lake

    def stamped(at: datetime) -> None:                                                  # write_health takes the real clock
        p = pit.FREE / "hl_liq_levels/health.json"
        p.write_text(json.dumps({**json.loads(p.read_text()), "at": at.strftime("%Y-%m-%dT%H:%M:%SZ")}))

    v = listed()
    call(v, at=RUN)
    stamped(RUN)
    assert jobs.feed_check(t, feed, RUN + timedelta(hours=2, minutes=59))[1]
    assert not jobs.feed_check(t, feed, RUN + timedelta(hours=3, minutes=1))[1]
    v.broken = {WHO[7]}
    call(v, at=RUN + HOUR)
    stamped(RUN + HOUR)
    _, ok, why = jobs.feed_check(t, feed, RUN + HOUR)
    assert not ok and "3 of 4 accounts answered" in why


def test_the_jobs_their_minutes_and_their_rows():
    t = jobs.load_table(REPO_TABLE)
    run, lst = t.jobs["free-hl-liq-levels"], t.jobs["free-hl-liq-list"]
    assert run["command"] == "python -m lab.collect.hl_liq_levels" and lst["command"] == run["command"] + " list"
    for j, m, most in ((run, 55, C.RUN_MAX_S), (lst, 18, C.LIST_MAX_S)):
        at = j["cron"].next_after(RUN)
        assert at.minute == m and j["cron"].next_after(at) - at == HOUR and j["enabled"] and not j.get("env_file")
        assert j["locks"] == ["hl-liq-levels"] and most < jobs.parse_duration("12m" if m == 55 else "30m")
    assert 18 * 60 + C.LIST_MAX_S < 55 * 60 and C.RUN_MAX_S <= 13 * 60                         # neither runs into the other
    day = datetime(2026, 12, 28, tzinfo=timezone.utc)                                   # a Monday
    for name in ("free-hyperliquid", "free-hip3", "free-perps-all", "free-hip4", "free-hlp-positions", "free-hlp",
                 "free-hl-candles", "free-hl-leaders", "free-hl-perps-1d", "hl-live-watch", "hl-live-send", "hlp-live"):
        cron, x = t.jobs[name]["cron"], day - timedelta(minutes=1)
        while (x := cron.next_after(x)) and x < day + timedelta(days=1):
            assert x.minute not in (18, 55, 56, 57, 58), name                                  # the hourly run's four minutes
    ds = next(d for d in t.datasets if d["name"] == "hl-liq-levels")
    assert ds["path"] == "free/hl_liq_levels" == C.BACKUP_LINE.strip("- ") and not ds.get("retention_days")


def test_no_trial_is_declared():
    rows = [d for d in trial_audit.DECLARED if d[0] == "hl_liq_levels"]
    assert len(rows) == 1 and rows[0][2] == 0 and trial_audit.quote_ok(rows[0][3], rows[0][4])
