"""lab.paper.hl_live, the Hyperliquid executor built for live but not armed: keccak-256, msgpack, secp256k1 with
RFC 6979, the L1 action against the test vectors of Hyperliquid's official Python SDK 0.24.0
(tests/signing_test.py there), the read-only reconciliation, and every gate of the send path. No network: every
call to Hyperliquid is a stub; the keys are the SDK's published test key and throwaway keys made here.

Run from research/lab:  python -m pytest tests/test_hl_live.py
"""

from __future__ import annotations

import hashlib
import inspect
import json
import secrets

import pytest

from lab.paper import hl_dryrun as hx
from lab.paper import hl_live as hl

# The SDK tests' wallet: the digits 0 to 9 repeated to 64 hex digits, a published test value, never a real one.
SDK_TEST = int(("0123456789" * 7)[:64], 16)
NOW = 1_793_600_000_000                                  # 2026-11-02, ms


@pytest.fixture(autouse=True)
def _no_week_card(monkeypatch):
    """NOW is a Monday: the weekly cost card stays out of the tests that count cards (its own tests set WEEK_HOUR)."""
    monkeypatch.setattr(hl, "WEEK_HOUR", 99)


# ---------------------------------------------------------------- hashing and encoding

def test_keccak256_is_ethereums_and_the_sponge_is_sha3():
    assert hl.keccak256(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    for n in (0, 1, 55, 135, 136, 137, 271, 272, 500):
        m = secrets.token_bytes(n)
        assert hl.sponge256(m, 0x06) == hashlib.sha3_256(m).digest()


def test_packb_matches_msgpacks_defaults():
    assert hl.packb({"a": 1, "b": True}) == b"\x82\xa1a\x01\xa1b\xc3"
    assert hl.packb([None, False, -1, -33, 200, 70_000, 1 << 40]) == (
        b"\x97\xc0\xc2\xff\xd0\xdf\xcc\xc8\xce\x00\x01\x11\x70\xcf\x00\x00\x01\x00\x00\x00\x00\x00")
    assert hl.packb("x" * 40)[:2] == b"\xd9\x28" and hl.packb(1.5) == b"\xcb?\xf8\x00\x00\x00\x00\x00\x00"
    with pytest.raises(TypeError):
        hl.packb({1, 2})


def test_float_to_wire_as_the_sdk():
    assert hl.float_to_wire(0.0147) == "0.0147" and hl.float_to_wire(100) == "100"
    assert hl.float_to_wire("1670.1") == "1670.1" and hl.float_to_wire(0.0) == "0"
    with pytest.raises(ValueError):
        hl.float_to_wire(0.000012312312)


# ---------------------------------------------------------------- the SDK's vectors

def test_phantom_agent_matches_production():
    action = hl.order_action([hl.order_wire(4, True, 1670.1, 0.0147, False, "Ioc")])
    h = hl.action_hash(action, 1677777606040)
    assert hl.phantom_agent(h, True)["connectionId"].hex() == (
        "0fcbeda5ae3c4950a548021552a4fea2226858c4453571bf3f24ba017eac2908")


SDK_VECTORS = [
    # (action, mainnet r, s, v, testnet r, s, v)
    ({"type": "dummy", "num": 100_000_000_000},
     "0x53749d5b30552aeb2fca34b530185976545bb22d0b3ce6f62e31be961a59298",
     "0x755c40ba9bf05223521753995abb2f73ab3229be8ec921f350cb447e384d8ed8", 27,
     "0x542af61ef1f429707e3c76c5293c80d01f74ef853e34b76efffcb57e574f9510",
     "0x17b8b32f086e8cdede991f1e2c529f5dd5297cbe8128500e00cbaf766204a613", 28),
    (hl.order_action([hl.order_wire(1, True, 100, 100, False, "Gtc")]),
     "0xd65369825a9df5d80099e513cce430311d7d26ddf477f5b3a33d2806b100d78e",
     "0x2b54116ff64054968aa237c20ca9ff68000f977c93289157748a3162b6ea940e", 28,
     "0x82b2ba28e76b3d761093aaded1b1cdad4960b3af30212b343fb2e6cdfa4e3d54",
     "0x6b53878fc99d26047f4d7e8c90eb98955a109f44209163f52d8dc4278cbbd9f5", 27),
    (hl.order_action([hl.order_wire(1, True, 100, 100, False, "Gtc", "0x00000000000000000000000000000001")]),
     "0x41ae18e8239a56cacbc5dad94d45d0b747e5da11ad564077fcac71277a946e3",
     "0x3c61f667e747404fe7eea8f90ab0e76cc12ce60270438b2058324681a00116da", 27,
     "0xeba0664bed2676fc4e5a743bf89e5c7501aa6d870bdb9446e122c9466c5cd16d",
     "0x7f3e74825c9114bc59086f1eebea2928c190fdfbfde144827cb02b85bbe90988", 28),
    # tests/signing_test.py test_l1_action_signing_tpsl_order_matches: a stop-market trigger order
    (hl.order_action([hl.order_wire(1, True, 100, 100, False, trigger={"triggerPx": 103, "isMarket": True,
                                                                         "tpsl": "sl"})]),
     "0x98343f2b5ae8e26bb2587daad3863bc70d8792b09af1841b6fdd530a2065a3f9",
     "0x6b5bb6bb0633b710aa22b721dd9dee6d083646a5f8e581a20b545be6c1feb405", 27,
     "0x971c554d917c44e0e1b6cc45d8f9404f32172a9d3b3566262347d0302896a2e4",
     "0x206257b104788f80450f8e786c329daa589aa0b32ba96948201ae556d5637eac", 28),
    ({"type": "scheduleCancel"},
     "0x6cdfb286702f5917e76cd9b3b8bf678fcc49aec194c02a73e6d4f16891195df9",
     "0x6557ac307fa05d25b8d61f21fb8a938e703b3d9bf575f6717ba21ec61261b2a0", 27,
     "0xc75bb195c3f6a4e06b7d395acc20bbb224f6d23ccff7c6a26d327304e6efaeed",
     "0x342f8ede109a29f2c0723bd5efb9e9100e3bbb493f8fb5164ee3d385908233df", 28),
    ({"type": "scheduleCancel", "time": 123456789},
     "0x609cb20c737945d070716dcc696ba030e9976fcf5edad87afa7d877493109d55",
     "0x16c685d63b5c7a04512d73f183b3d7a00da5406ff1f8aad33f8ae2163bab758b", 28,
     "0x4e4f2dbd4107c69783e251b7e1057d9f2b9d11cee213441ccfa2be63516dc5bc",
     "0x706c656b23428c8ba356d68db207e11139ede1670481a9e01ae2dfcdb0e1a678", 27),
]


@pytest.mark.parametrize("vec", SDK_VECTORS)
def test_l1_action_signing_matches_the_sdk(vec):
    action, mr, ms, mv, tr, ts, tv = vec
    assert hl.sign_l1_action(SDK_TEST, action, 0, mainnet=True) == {"r": mr, "s": ms, "v": mv}
    assert hl.sign_l1_action(SDK_TEST, action, 0, mainnet=False) == {"r": tr, "s": ts, "v": tv}


def test_a_throwaway_key_signs_and_recovers():
    d = secrets.randbelow(hl._N - 1) + 1
    action = hl.order_action([hl.order_wire(3, False, "0.2762", "41", True)])
    digest = hl.l1_digest(hl.phantom_agent(hl.action_hash(action, NOW)))
    sig = hl.sign_l1_action(d, action, NOW)
    assert int(sig["s"], 16) <= hl._N // 2 and sig["v"] in (27, 28)
    assert hl.recover(digest, sig) == hl._mul(d)
    assert hl.address_of(hl.recover(digest, sig)).startswith("0x") and len(hl.address_of(hl._mul(d))) == 42
    assert hl.sign_l1_action(d, action, NOW) == sig                                  # RFC 6979: deterministic
    assert hl.sign_l1_action(d, action, NOW + 1) != sig                              # the nonce is signed


def test_plan_action_carries_the_dry_runs_orders():
    p = hx.plan({"MET": -41.0}, {"XPL": -143.0}, {"MET": 0.28, "XPL": 0.081}, {"MET": 0, "XPL": 0}, 230.0, 230.0)
    a = hl.plan_action(p["orders"], {"MET": 7, "XPL": 9})
    assert a["type"] == "order" and a["grouping"] == "na"
    assert a["orders"][0] == {"a": 7, "b": True, "p": p["orders"][0]["limit_px"], "s": "41", "r": True,
                              "t": {"limit": {"tif": "Ioc"}}}
    assert a["orders"][1]["b"] is False and a["orders"][1]["r"] is False


def test_it_signs_orders_only_and_moves_no_money():
    src = inspect.getsource(hl)
    for word in ("withdraw3", "usdSend", "usdClassTransfer", "spotSend", "sendAsset", "vaultTransfer", "approveAgent",
                 "subAccountTransfer", "HyperliquidSignTransaction"):
        assert word not in src
    assert '"type": "order"' in src


# ---------------------------------------------------------------- the owner's files

def test_read_env_and_nothing_without_it(tmp_path):
    assert hl.read_env(tmp_path / "missing.env") == {}
    p = tmp_path / "hl.env"
    p.write_text(f"# comment\n{hl.ADDRESS_VAR}=0xabc\nexport {hl.KEY_FILE_VAR}='/x/y'\n")
    assert hl.read_env(p) == {hl.ADDRESS_VAR: "0xabc", hl.KEY_FILE_VAR: "/x/y"}
    assert hl.reconcile({}, {}, {}, fetch=lambda b: pytest.fail("no call without an address")) is None


def test_ack_needs_the_line_and_a_date_not_in_the_future(tmp_path):
    p = tmp_path / "ack"
    assert "no ack file" in hl.ack_problem(p, NOW)
    p.write_text("date=2026-11-01\n")
    assert "lacks the line" in hl.ack_problem(p, NOW)
    p.write_text(f"{hl.ACK_LINE}\n")
    assert "lacks a line date" in hl.ack_problem(p, NOW)
    p.write_text(f"{hl.ACK_LINE}\ndate=2026-13-01\n")
    assert "not a date" in hl.ack_problem(p, NOW)
    p.write_text(f"{hl.ACK_LINE}\ndate=2026-12-01\n")
    assert "future" in hl.ack_problem(p, NOW)
    p.write_text(f"{hl.ACK_LINE}\ndate=2026-11-01\n")
    assert hl.ack_problem(p, NOW) is None


# ---------------------------------------------------------------- read only

META = [{"universe": [{"name": "BTC", "szDecimals": 5}, {"name": "ETH", "szDecimals": 4},
                      {"name": "MET", "szDecimals": 0}]},
        [{"midPx": "60000.0"}, {"midPx": "3000.0"}, {"midPx": "0.25"}]]


def stub(value=230.0, positions=(("BTC", 0.0002), ("MET", -46.0)), fills=(), calls=None, mode="disabled",
         agent_until=NOW + 200 * 86_400_000, stops=(), status=None):
    """Hyperliquid's info endpoint, read only. positions may be a list the test changes between calls; stops: resting
    trigger orders as frontendOpenOrders lists them; status: {oid: orderStatus status}."""
    def fetch(body):
        if calls is not None:
            calls.append(body["type"])
        mids = {"BTC": 60000.0, "ETH": 3000.0, "MET": 0.25}
        if body["type"] == "metaAndAssetCtxs":
            return META
        if body["type"] == "clearinghouseState":
            return {"marginSummary": {"accountValue": str(value)},
                    "assetPositions": [{"position": {"coin": c, "szi": str(u), "positionValue": str(abs(u) * mids[c]),
                                                     "entryPx": str(mids[c]), "cumFunding": {"sinceOpen": "0.01"}}}
                                       for c, u in positions]}
        if body["type"] == "frontendOpenOrders":
            return [{"coin": "BTC", "isTrigger": False, "orderType": "Limit"}] + list(stops)
        if body["type"] == "orderStatus":
            return {"status": "order", "order": {"status": (status or {}).get(body["oid"], "canceled")}}
        if body["type"] in ("userFills", "userFillsByTime"):
            return list(fills)
        if body["type"] == "userAbstraction":
            if isinstance(mode, Exception):
                raise mode
            return mode
        if body["type"] == "extraAgents":
            return [{"name": "API HL", "address": "0xagent", "validUntil": agent_until}]
        raise AssertionError(body)
    return fetch


def test_reconcile_reads_the_account_against_the_books_targets():
    book = {"equity_usd": 230.0, "units": {"BTC": 0.0002, "ETH": 0.004}}
    fills = [{"time": NOW - 1000, "fee": "0.005"}, {"time": NOW - 2 * hl.DAY_MS, "fee": "1"}]
    r = hl.reconcile({hl.ADDRESS_VAR: "0xabc"}, book, {"BTC": 60000.0, "ETH": 3000.0, "MET": 0.25},
                     fetch=stub(fills=fills), now_ms=NOW)
    assert r["value"] == 230.0 and r["positions"] == {"BTC": 0.0002, "MET": -46.0}
    assert r["targets"] == {"BTC": pytest.approx(0.0002), "ETH": pytest.approx(0.004)}
    assert r["drift"] == pytest.approx(0.5 * (12.0 + 11.5) / 230.0)
    assert r["missing"] == ["ETH"] and r["extra"] == ["MET"]
    assert r["funding_paid"] == pytest.approx(0.02) and r["open_orders"] == 1
    assert r["fills_24h"] == 1 and r["fees_24h"] == pytest.approx(0.005)


def test_targets_scale_to_the_live_account_and_its_cap():
    book = {"equity_usd": 200.0, "units": {"BTC": 0.001}}
    assert hl.book_targets(book, 100.0)["BTC"] == pytest.approx(0.0005)
    assert hl.book_targets(book, 400.0)["BTC"] == pytest.approx(0.00125)               # sized on 250 at most
    assert hl.book_targets({}, 100.0) == {}


# ---------------------------------------------------------------- the send path: every gate

def armed(tmp_path, value=230.0, ack=True, env=True, key=True, positions=(("BTC", 0.0002),), book_units=None,
          live=None, flat=False, alloc=230.0, mode="disabled", book_ms=NOW - 1500_000, fills=()):
    folder = tmp_path / "book"
    folder.mkdir()
    if alloc is not None:
        (folder / "live").mkdir()
        (folder / "live" / "allocation.json").write_text(json.dumps({"usd": alloc}))
    (folder / "state.json").write_text(json.dumps({"equity_usd": 230.0, "last_run_ms": book_ms,
                                                   "units": book_units or {"BTC": 0.0002, "ETH": 0.004}}))
    if live is not None:
        (folder / "live").mkdir(exist_ok=True)
        (folder / "live" / "state.json").write_text(json.dumps(live))
    if flat:
        (folder / hx.FLAT_FILE).write_text("")
    kf = tmp_path / "agent.hex"
    if key:
        kf.write_text(hex(secrets.randbelow(hl._N - 1) + 1))
    envf = tmp_path / "hl.env"
    if env:
        envf.write_text(f"{hl.ADDRESS_VAR}=0xabc\n{hl.KEY_FILE_VAR}={kf}\n")
    ackf = tmp_path / "hl.ack"
    if ack:
        ackf.write_text(f"{hl.ACK_LINE}\ndate=2026-11-01\n")
    sent, cards = [], []
    kw = dict(folder=folder, env_file=envf, ack_file=ackf, fetch=stub(value, positions, fills=fills, mode=mode),
              post=lambda p: sent.append(p) or filled(p), card=cards.append, now_ms=NOW, stops=False)
    return kw, sent, cards, folder


def filled(payload):
    """The exchange's answer when every order of an order action filled in full."""
    if payload["action"]["type"] != "order":
        return {"status": "ok", "response": {"type": "default"}}
    return {"status": "ok", "response": {"type": "order", "data": {"statuses": [
        {"filled": {"totalSz": o["s"], "avgPx": o["p"], "oid": 1000 + i}}
        for i, o in enumerate(payload["action"]["orders"])]}}}


def refused(tmp_path, word, **arm):
    kw, sent, cards, folder = armed(tmp_path, **arm)
    res = hl.send(**kw)
    assert not res["sent"] and not sent and any(word in w for w in res["why"]), res
    log = [json.loads(x) for x in (folder / "live" / "log.jsonl").read_text().splitlines()]
    assert log[-1]["event"] == "refused" and any(word in w for w in log[-1]["why"])
    assert len(cards) == 1 and any(word in getattr(p, "text", "") for p in cards[0].parts)
    return res, folder


def test_all_gates_hold_signs_and_posts_once(tmp_path):
    kw, sent, cards, folder = armed(tmp_path)
    res = hl.send(**kw)
    assert res["sent"] and res["orders"] == 1 and len(sent) == 1
    assert len(cards) == 1 and cards[0].title == "Hyperliquid live: umgeschichtet"     # the daily card
    p = sent[0]
    assert p["nonce"] == NOW and p["vaultAddress"] is None and set(p["signature"]) == {"r", "s", "v"}
    assert p["action"]["orders"] == [{"a": 1, "b": True, "p": hx.limit_price(3000.0, True, 4), "s": "0.004",
                                      "r": False, "t": {"limit": {"tif": "Ioc"}}}]
    st = json.loads((folder / "live" / "state.json").read_text())
    assert st["start_usd"] == 230.0 and st["last_nonce"] == NOW and not st["stopped"]
    assert hl.send(**kw)["sent"] and sent[1]["nonce"] == NOW + 1                      # the nonce only rises


def test_gate_allocation(tmp_path):
    """K1: no allocation from the capital allocator, or 0 USD, refuses; nothing is read from the key."""
    refused(tmp_path, "allocation:", alloc=None)
    (tmp_path / "zero").mkdir()
    refused(tmp_path / "zero", "allocation:", alloc=0.0)


def test_allocation_caps_the_sizing():
    book = {"equity_usd": 230.0, "units": {"BTC": 0.0002}}
    assert hl.book_targets(book, 230.0)["BTC"] == pytest.approx(0.0002)
    assert hl.book_targets(book, 230.0, 115.0)["BTC"] == pytest.approx(0.0001)      # half the allocation, half the size
    assert hl.book_targets(book, 100.0, 115.0)["BTC"] == pytest.approx(0.0002 * 100 / 230)   # the account is smaller


def test_gate_env_address(tmp_path):
    kw, sent, cards, folder = armed(tmp_path, env=False)
    res = hl.send(**kw)
    assert not res["sent"] and not sent and any(hl.ADDRESS_VAR in w for w in res["why"])
    assert any(hl.KEY_FILE_VAR in w for w in res["why"]) and len(cards) == 1


def test_gate_env_key_file(tmp_path):
    refused(tmp_path, "names no file", key=False)


def test_gate_ack(tmp_path):
    refused(tmp_path, "ack:", ack=False)


def test_gate_account_value(tmp_path):
    refused(tmp_path, "account: value 250.01", value=250.01)
    (tmp_path / "zero").mkdir()
    refused(tmp_path / "zero", "account: value 0.00", value=0.0)


def test_gate_gross_held(tmp_path):
    refused(tmp_path, "gross:", positions=(("BTC", 0.008),))                          # 480 USD on 230


def test_gate_gross_target(tmp_path):
    refused(tmp_path, "gross:", book_units={"BTC": 0.008})


def closed(tmp_path, word, **arm):
    """A stop, a GO_FLAT or the day's loss with every other gate holding: the open positions are closed for real,
    reduce-only, once; a card says so."""
    kw, sent, cards, folder = armed(tmp_path, **arm)
    res = hl.send(**kw)
    assert res["sent"] and res.get("closed") and any(word in w for w in res["why"]), res
    assert len(sent) == 1 and all(o["r"] for o in sent[0]["action"]["orders"])
    assert sent[0]["action"]["orders"][0]["b"] is False                    # the long BTC is sold
    log = [json.loads(x) for x in (folder / "live" / "log.jsonl").read_text().splitlines()]
    assert log[-1]["event"] == "closed" and len(cards) == 1
    return res, folder


def test_gate_stop_closes_and_it_sticks(tmp_path):
    res, folder = closed(tmp_path, "stop:", value=184.0, live={"start_usd": 230.0})
    assert json.loads((folder / "live" / "state.json").read_text())["stopped"] is True
    (tmp_path / "again").mkdir()
    closed(tmp_path / "again", "stopped for good", live={"start_usd": 230.0, "stopped": True})


def test_gate_stop_without_positions_is_a_refusal(tmp_path):
    refused(tmp_path, "stop:", value=184.0, live={"start_usd": 230.0}, positions=())


def test_gate_go_flat_closes(tmp_path):
    closed(tmp_path, "flat:", flat=True)


def test_gate_go_flat_in_the_live_folder_leaves_the_paper_book(tmp_path):
    kw, sent, cards, folder = armed(tmp_path, live={})
    (folder / "live" / hx.FLAT_FILE).write_text("")
    res = hl.send(**kw)
    assert res.get("closed") and any("flat:" in w for w in res["why"])
    assert not hx.flat_switch(folder)                                        # the paper book keeps trading


def test_a_close_needs_every_other_gate(tmp_path):
    """No ack: a GO_FLAT closes nothing and reads no key (the owner closes in the app)."""
    refused(tmp_path, "ack:", flat=True, ack=False)


def test_the_days_loss_sets_go_flat_and_closes(tmp_path):
    kw, sent, cards, folder = armed(tmp_path, value=200.0, live={"start_usd": 230.0, "day": "2026-11-02",
                                                                 "day_start_usd": 220.0})
    res = hl.send(**kw)
    assert res.get("closed") and any(w.startswith("day:") for w in res["why"])
    assert hx.flat_switch(folder / "live") and len(sent) == 1


def test_a_new_day_starts_the_days_loss_over(tmp_path):
    live = {"day": "2026-11-01", "day_start_usd": 260.0}
    assert hl.day_loss(tmp_path, live, 200.0, NOW) is None and live["day"] == "2026-11-02"
    assert live["day_start_usd"] == 200.0


def test_the_owners_pilot_ack(tmp_path):
    folder = tmp_path / "m4_hl_5x5"
    folder.mkdir()
    ack = tmp_path / "pilot.ack"
    assert hl.pilot_usd(folder, ack, NOW) is None
    ack.write_text(f"{hl.ACK_LINE}\nbook: m4_hl_5x5\nusd: 108\n2026-11-01\n")
    assert hl.pilot_usd(folder, ack, NOW) == 108.0
    assert hl.allocation_usd(folder, ack) is not None
    ack.write_text(f"{hl.ACK_LINE}\nbook: m4_hl_5x5\nusd: 5000\n2026-11-01\n")
    assert hl.pilot_usd(folder, ack, NOW) == hl.PILOT_MAX_USD                # capped
    ack.write_text(f"{hl.ACK_LINE}\nbook: m4_hl_small\nusd: 108\n2026-11-01\n")
    assert hl.pilot_usd(folder, ack, NOW) is None                            # another book
    ack.write_text(f"book: m4_hl_5x5\nusd: 108\n2026-11-01\n")
    assert hl.pilot_usd(folder, ack, NOW) is None                            # without the line
    ack.write_text(f"{hl.ACK_LINE}\nbook: m4_hl_5x5\nusd: 108\n2026-12-24\n")
    assert hl.pilot_usd(folder, ack, NOW) is None                            # a future date
    (folder / "live").mkdir()
    (folder / "live" / "allocation.json").write_text(json.dumps({"usd": 50}))
    assert hl.allocation_usd(folder, ack) == 50.0                            # K1's allocation first


def test_the_book_is_chosen_in_the_env_file():
    assert hl.book_dir({}) == hl.BOOK_DIR
    assert hl.book_dir({hl.BOOK_VAR: "m4_hl_5x5"}).name == "m4_hl_5x5"
    with pytest.raises(ValueError):
        hl.book_dir({hl.BOOK_VAR: "../etc"})


def test_an_unread_account_is_a_refusal(tmp_path):
    kw, sent, cards, folder = armed(tmp_path)

    def down(body):
        raise OSError("down")
    res = hl.send(**{**kw, "fetch": down})
    assert not res["sent"] and not sent and any("account:" in w for w in res["why"]) and len(cards) == 1


def test_the_key_is_read_only_after_every_gate(tmp_path, monkeypatch):
    kw, sent, cards, folder = armed(tmp_path, ack=False)
    read = []
    real = hl.Path.read_text

    def spy(self, *a, **k):
        read.append(self.name)
        return real(self, *a, **k)
    monkeypatch.setattr(hl.Path, "read_text", spy)
    hl.send(**kw)
    assert "agent.hex" not in read and not sent


def test_the_jobs_mount_only_the_owners_folder_and_do_nothing_without_it(tmp_path, monkeypatch):
    """The pilot (2026-12-01) runs the executor as jobs: only /etc/pythia/hl-live, read-only; without the owner's env
    file main() does nothing, and the paper books never import the executor."""
    from pathlib import Path
    from lab.ops import jobs as table
    root = Path(hl.__file__).resolve().parents[4]
    jobs = table.load_table(root / "research" / "ops" / "jobs.yaml").jobs.values()
    live = [j for j in jobs if "hl_live" in j.get("command", "")]
    assert {j["name"] for j in live} == {"hl-live-send", "hl-live-watch"}
    for j in live:
        assert j["volumes"] == ["/etc/pythia/hl-live:/hl-live:ro"] and j["env"]["HL_LIVE_DIR"] == "/hl-live"
    assert "hl_live" not in inspect.getsource(__import__("lab.paper.m4_hl_small", fromlist=["x"]))
    monkeypatch.setattr(hl, "ENV_FILE", tmp_path / "missing.env")
    assert hl.main(["--send"]) == 0 and hl.main(["--watch"]) == 0


def test_the_daily_card_lists_each_fill_and_the_account_since_its_start():
    orders = [{"coin": "ETH", "side": "buy", "size": "0.004"}, {"coin": "WIF", "side": "sell", "size": "79"},
              {"coin": "XRP", "side": "sell", "size": "11", "reduce_only": True}]
    answer = {"status": "ok", "response": {"type": "order", "data": {"statuses": [
        {"filled": {"totalSz": "0.004", "avgPx": "1667.7"}}, {"filled": {"totalSz": "79.0", "avgPx": "0.13782"}},
        {"error": "Order could not immediately match"}]}}}
    c = hl.sent_card(orders, answer, 157.2, {"start_usd": 150.0})
    texts = [(p.lead, p.text) for p in c.parts]
    assert texts[0] == ("ETH", "Kauf 0.004 zu 1667.7") and texts[1] == ("WIF", "Verkauf 79.0 zu 0.13782")
    assert texts[2][0] == "XRP" and "nicht ausgeführt" in texts[2][1] and "(reduziert)" in texts[2][1]
    assert c.emoji == "⚠️" and "2 von 3 Orders" in c.summary and "+7.20 USD (+4.80%)" in c.summary
    ok = hl.sent_card(orders[:2], {"response": {"data": {"statuses": answer["response"]["data"]["statuses"][:2]}}},
                      150.0, {})
    assert ok.emoji == "📈" and "seit Start" not in ok.summary          # the first send has no start yet


def test_nothing_to_send_still_posts_the_days_card(tmp_path):
    kw, sent, cards, folder = armed(tmp_path, positions=(("BTC", 0.0002), ("ETH", 0.004)))
    res = hl.send(**kw)
    assert not res["sent"] and res["orders"] == 0 and not sent
    assert len(cards) == 1 and cards[0].title == "Hyperliquid live: nichts zu tun"


def test_the_hourly_watch_warns_once_a_day_and_is_quiet_otherwise(tmp_path):
    """Half the day's loss limit or orders left open: one warning card, the same kind not again that UTC day; a calm
    account posts nothing."""
    from datetime import datetime, timezone
    today = datetime.fromtimestamp(NOW / 1000, timezone.utc).strftime("%Y-%m-%d")
    folder = tmp_path / "book"
    (folder / "live").mkdir(parents=True)
    (folder / "state.json").write_text(json.dumps({"equity_usd": 230.0, "units": {"BTC": 0.0002, "ETH": 0.004}}))
    (folder / "live" / "state.json").write_text(json.dumps({"day": today, "day_start_usd": 240.0,
                                                             "day_start_ms": NOW - 1000}))
    env, cards = {hl.ADDRESS_VAR: "0xabc"}, []
    out = hl.watch(env, folder, fetch=stub(230.0), now_ms=NOW, card=cards.append)
    assert "send" not in out and out["warned"] == ["day", "orders"] and len(cards) == 1
    assert any("Heute -4.2%" in p.text for p in cards[0].parts)
    out = hl.watch(env, folder, fetch=stub(229.0), now_ms=NOW + 3_600_000, card=cards.append)
    assert "warned" not in out and len(cards) == 1                       # an hour later: nothing new
    calm = {"value": 230.0, "positions": {"BTC": 1}, "drift": 0.01, "open_orders": 0}
    assert hl.watch_warnings(calm, {"day_start_usd": 231.0}, 232.0) == []
    assert hl.watch_warnings({**calm, "drift": 0.3}, {}, None)[0][0] == "drift"
    assert hl.watch_warnings({**calm, "value": 190.0}, {}, 230.0)[0][0] == "stop"     # -17 %, the stop at -20 %
    assert hl.watch_warnings({**calm, "positions": {}, "drift": 0.9}, {}, None) == []  # nothing held, nothing to say


def test_cards_go_to_telegram_and_discord_and_discord_even_in_quiet_hours(monkeypatch):
    from lab.ops import notify
    calls = []
    monkeypatch.setattr(notify, "send", lambda cat, c, urgent=False, discord=None: calls.append(
        ("send", cat, urgent, discord)) or {"reason": "quiet"})
    monkeypatch.setattr(notify, "send_discord", lambda kind, cards: calls.append(("discord", kind)) or {})
    hl.post_card(hl.warning_card(["x"], 1.0), urgent=True)
    assert calls == [("send", "trades", True, "fills"), ("discord", "fills")]
    monkeypatch.setattr(notify, "send", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    hl.post_card(hl.warning_card(["x"], 1.0))                             # a failed post never raises


def test_pythias_own_moves_are_not_losses(tmp_path):
    """A move into HLP (lab.paper.hlp_live writes it to flows.jsonl) lowers the stop's and the day's start, so the
    pilot is not closed for it; a real loss on top still stops it."""
    f = tmp_path / "flows.jsonl"
    f.write_text(json.dumps({"ts_ms": NOW - 1000, "usd": -50.0, "by": "hlp_live"}) + "\n"
                 + json.dumps({"ts_ms": NOW - 10 * hl.DAY_MS, "usd": -999.0, "by": "before the start"}) + "\n")
    flows = lambda since: hl.flows_since(since, f)
    live = {"start_usd": 160.0, "start_ms": NOW - hl.DAY_MS}
    assert hl.stop_base(live, flows) == 110.0
    assert hl.stop_base({}, flows) is None
    day = {"day": "2026-11-02", "day_start_usd": 160.0, "day_start_ms": NOW - 2000}
    assert hl.day_loss(tmp_path, dict(day), 108.0, NOW, flows) is None              # 160 - 50 = 110 -> 108 is -2 %
    assert hl.day_loss(tmp_path, dict(day), 100.0, NOW, flows).startswith("day:")   # -9 % after the move
    assert hl.flows_since(None, f) == 0.0 and hl.flows_since(NOW, tmp_path / "none") == 0.0


# ---------------------------------------------------------------- 2026-12-09: mode, paper book, lock, answers


def test_an_account_in_unified_mode_judges_no_value_and_sends_nothing(tmp_path):
    """2026-12-02 the account switched to Unified by itself: the perp side then shows a value near 0. No stop is set
    for good, no day's start is taken from it, no GO_FLAT is written, nothing is sent; one card says why."""
    live = {"start_usd": 230.0, "start_ms": NOW - hl.DAY_MS}
    res, folder = refused(tmp_path, "mode:", value=0.4, live=live, mode="unifiedAccount")
    assert not any(w.startswith(("stop:", "day:", "gross:", "account:")) for w in res["why"]), res["why"]
    st = json.loads((folder / "live" / "state.json").read_text())
    assert not st.get("stopped") and "day_start_usd" not in st and not hx.flat_switch(folder / "live")


def test_an_unread_mode_is_a_refusal_too(tmp_path):
    refused(tmp_path, "mode:", mode=OSError("down"))


def test_unified_mode_still_closes_on_go_flat_or_a_stop_already_set(tmp_path):
    res, _ = closed(tmp_path, "flat:", flat=True, value=0.4, mode="unifiedAccount", live={"start_usd": 230.0})
    assert any(w.startswith("mode:") for w in res["why"])
    (tmp_path / "stopped").mkdir()
    closed(tmp_path / "stopped", "stopped for good", value=0.4, mode="unifiedAccount",
           live={"start_usd": 230.0, "stopped": True})


def test_a_paper_book_that_did_not_run_today_sends_nothing(tmp_path):
    refused(tmp_path, "book:", book_ms=NOW - hl.DAY_MS)
    (tmp_path / "none").mkdir()
    refused(tmp_path / "none", "book:", book_ms=None)


def test_a_stale_paper_book_does_not_hold_a_close_back(tmp_path):
    res, _ = closed(tmp_path, "stop:", value=184.0, live={"start_usd": 230.0}, book_ms=NOW - hl.DAY_MS)
    assert any(w.startswith("book:") for w in res["why"])


def test_a_second_send_at_the_same_time_sends_nothing(tmp_path, monkeypatch):
    import contextlib
    kw, sent, cards, folder = armed(tmp_path)

    @contextlib.contextmanager
    def busy(_folder):
        yield False
    monkeypatch.setattr(hl, "send_lock", busy)
    res = hl.send(**kw)
    assert not res["sent"] and res["why"][0].startswith("busy:") and not sent and not cards
    log = [json.loads(x) for x in (folder / "live" / "log.jsonl").read_text().splitlines()]
    assert log[-1]["event"] == "busy"


@pytest.mark.skipif(hl.fcntl is None, reason="flock: Linux only, as the jobs")
def test_the_send_lock_is_a_real_flock(tmp_path):
    kw, sent, cards, folder = armed(tmp_path)
    with hl.send_lock(folder) as held:
        assert held
        res = hl.send(**kw)
    assert res["why"][0].startswith("busy:") and not sent
    assert hl.send(**kw)["sent"] and len(sent) == 1                       # free again


def test_a_post_without_an_answer_reads_the_fills_and_says_so(tmp_path):
    fills = [{"coin": "ETH", "side": "B", "sz": "0.004", "px": "3001.5", "time": NOW + 500}]
    kw, sent, cards, folder = armed(tmp_path, fills=fills)

    def timeout(payload):
        sent.append(payload)
        raise TimeoutError("read timed out")
    res = hl.send(**{**kw, "post": timeout})
    assert res["sent"] and res["error"].startswith("TimeoutError") and len(sent) == 1
    log = [json.loads(x) for x in (folder / "live" / "log.jsonl").read_text().splitlines()]
    assert log[-1]["event"] == "send_error" and log[-1]["fills"] == fills
    assert len(cards) == 1 and "ohne Antwort" in cards[0].title
    assert [(p.lead, p.text) for p in cards[0].parts] == [("ETH", "Kauf 0.004 zu 3001.5")]
    st = json.loads((folder / "live" / "state.json").read_text())
    assert st["last_nonce"] == NOW                                         # the next nonce still rises


def test_a_post_without_an_answer_fails_the_job(tmp_path, monkeypatch):
    monkeypatch.setattr(hl, "ENV_FILE", tmp_path / "hl.env")
    (tmp_path / "hl.env").write_text(f"{hl.ADDRESS_VAR}=0xabc\n")
    monkeypatch.setattr(hl, "send", lambda folder: {"sent": True, "error": "TimeoutError"})
    assert hl.main(["--send"]) == 1



SEND = hl.send                                                           # the real one, before any test patches it


def parked_run(tmp_path, monkeypatch, value=0.0, positions=(), orders=(), flat=True, **arm):
    """hl-live-send on 2026-12-15 (its log): the owner set GO_FLAT in live/, the watch closed everything, the owner
    paid the account out; state.json stopped by the empty value. main(["--send"]) on that account: (exit, result)."""
    kw, sent, cards, folder = armed(tmp_path, value=value, positions=positions,
                                    live={"start_usd": 157.2, "start_ms": NOW - 20 * hl.DAY_MS, "stopped": True,
                                          "day": "2026-11-02", "day_start_usd": 0.0, "day_start_ms": NOW - 3600_000},
                                    **arm)
    if flat:
        (folder / "live" / hx.FLAT_FILE).write_text("owner 2026-12-14: close everything, pay out\n")
    base = kw["fetch"]
    kw["fetch"] = lambda b: list(orders) if b["type"] == "frontendOpenOrders" else base(b)
    out = {}
    monkeypatch.setattr(hl, "ENV_FILE", kw["env_file"])
    monkeypatch.setattr(hl, "book_dir", lambda env: folder)
    monkeypatch.setattr(hl, "send", lambda f: out.setdefault("res", SEND(**kw)))
    code = hl.main(["--send"])
    assert not sent and len(cards) == 1                                  # nothing sent, the refusal still carded
    return code, out["res"]


def test_an_account_the_owner_parked_does_not_fail_the_send_job(tmp_path, monkeypatch):
    code, res = parked_run(tmp_path, monkeypatch)
    assert code == 0 and res["parked"] and not res["sent"]
    assert any("stopped for good" in w for w in res["why"]) and any("flat:" in w for w in res["why"])


def test_parked_only_when_flat_empty_and_nothing_else_refuses(tmp_path, monkeypatch):
    """Money left, a position or an order left, no GO_FLAT, a missing ack: still a failed job."""
    for i, arm in enumerate([dict(value=5.0), dict(flat=False), dict(ack=False),
                             dict(orders=[{"coin": "BTC", "isTrigger": False, "orderType": "Limit"}]),
                             dict(mode="unifiedAccount")]):
        (tmp_path / str(i)).mkdir()
        code, res = parked_run(tmp_path / str(i), monkeypatch, **arm)
        assert code == 1 and not res.get("parked"), arm


def test_an_action_the_exchange_refuses_is_logged_as_refused_not_sent(tmp_path):
    kw, sent, cards, folder = armed(tmp_path)
    res = hl.send(**{**kw, "post": lambda p: sent.append(p) or {"status": "err",
                                                                   "response": "User or API Wallet does not exist"}})
    assert not res["sent"] and res["why"][0].startswith("exchange:") and len(sent) == 1
    log = [json.loads(x) for x in (folder / "live" / "log.jsonl").read_text().splitlines()]
    assert log[-1]["event"] == "rejected"
    assert cards[0].title == "Hyperliquid live: Sendung abgelehnt" and "API Wallet" in cards[0].summary


def test_part_fills_are_named_on_the_card():
    orders = [{"coin": "ETH", "side": "buy", "size": "0.004"}, {"coin": "WIF", "side": "sell", "size": "79"}]
    answer = {"status": "ok", "response": {"data": {"statuses": [
        {"filled": {"totalSz": "0.002", "avgPx": "3000"}}, {"filled": {"totalSz": "79.0", "avgPx": "0.13"}}]}}}
    c = hl.sent_card(orders, answer, 150.0, {})
    assert c.parts[0].text == "Kauf nur 0.002 von 0.004 zu 3000" and c.emoji == "⚠️"
    assert "1 von 2 Orders gefüllt, 1 nur teilweise" in c.summary
    close = hl.close_card(["stop: x"], [{"through": 0.01, "orders": orders, "answer": answer, "error": None,
                                         "fills": None}], 150.0)
    assert "1 nicht ganz geschlossen" in close.summary and len(close.parts) == 4


def _watched(tmp_path, live, book_ms):
    folder = tmp_path / "book"
    (folder / "live").mkdir(parents=True)
    (folder / "state.json").write_text(json.dumps({"equity_usd": 230.0, "last_run_ms": book_ms,
                                                   "units": {"BTC": 0.0002, "ETH": 0.05}}))
    (folder / "live" / "state.json").write_text(json.dumps(live))
    return folder


def test_the_watch_waits_with_the_drift_until_the_days_send(tmp_path):
    """06:15 the paper book has new targets, 06:17 the watch reads them before the 06:40 send: no drift warning
    (2026-12-09 it came anyway). After the send a drift is worth a word again."""
    from datetime import datetime, timezone
    today = datetime.fromtimestamp(NOW / 1000, timezone.utc).strftime("%Y-%m-%d")
    live = {"day": today, "day_start_usd": 230.0, "day_start_ms": NOW - 1000, "send_ms": NOW - hl.DAY_MS}
    folder = _watched(tmp_path, live, book_ms=NOW - 120_000)
    env, cards = {hl.ADDRESS_VAR: "0xabc"}, []
    fetch = stub(230.0, positions=(("BTC", 0.0002),))
    out = hl.watch(env, folder, fetch=fetch, now_ms=NOW, card=cards.append)
    assert out["drift"] > hl.WATCH_DRIFT and "drift" not in out.get("warned", [])
    st = json.loads((folder / "live" / "state.json").read_text())
    st["send_ms"] = NOW - 60_000                                             # the day's send ran after the book
    (folder / "live" / "state.json").write_text(json.dumps(st))
    out = hl.watch(env, folder, fetch=fetch, now_ms=NOW + 3_600_000, card=cards.append)
    assert "drift" in out["warned"]


def test_the_watch_in_unified_mode_warns_once_a_day_and_judges_nothing(tmp_path):
    live = {"start_usd": 230.0, "start_ms": NOW - hl.DAY_MS, "day": "2026-11-01", "day_start_usd": 230.0}
    folder = _watched(tmp_path, live, book_ms=NOW - 120_000)
    env, cards = {hl.ADDRESS_VAR: "0xabc"}, []
    fetch = stub(0.4, positions=(("BTC", 0.0002),), mode="unifiedAccount")
    out = hl.watch(env, folder, fetch=fetch, now_ms=NOW, card=cards.append)
    assert out["mode"].startswith("mode:") and "send" not in out and out["warned"] == ["mode"] and len(cards) == 1
    assert "Manual" in cards[0].parts[0].text
    st = json.loads((folder / "live" / "state.json").read_text())
    assert not st.get("stopped") and st["day"] == "2026-11-01" and st["day_start_usd"] == 230.0
    hl.watch(env, folder, fetch=fetch, now_ms=NOW + 3_600_000, card=cards.append)
    assert len(cards) == 1                                                  # once a UTC day


def test_the_watch_warns_of_the_api_wallets_end_once_a_day(tmp_path):
    from datetime import datetime, timezone
    today = datetime.fromtimestamp(NOW / 1000, timezone.utc).strftime("%Y-%m-%d")
    live = {"day": today, "day_start_usd": 230.0, "day_start_ms": NOW - 1000, "send_ms": NOW}
    folder = _watched(tmp_path, live, book_ms=NOW - 120_000)
    env, cards = {hl.ADDRESS_VAR: "0xabc"}, []
    fetch = stub(230.0, positions=(("BTC", 0.0002), ("ETH", 0.05)), agent_until=NOW + 10 * hl.DAY_MS)
    out = hl.watch(env, folder, fetch=fetch, now_ms=NOW, card=cards.append)
    assert "agent" in out["warned"] and any("in 10 Tagen" in p.text for p in cards[0].parts)
    out = hl.watch(env, folder, fetch=fetch, now_ms=NOW + 3_600_000, card=cards.append)
    assert "warned" not in out
    assert hl.agent_warning("0xabc", stub(agent_until=NOW - 1), NOW).startswith("Keine gültige API-Wallet")
    assert hl.agent_warning("0xabc", stub(), NOW) is None


def test_a_refusal_from_the_watch_is_posted_once_a_day(tmp_path):
    """Stopped with positions but no ack: the watch calls the send every hour, the refusal card comes once a day."""
    kw, sent, cards, folder = armed(tmp_path, ack=False, live={"start_usd": 230.0, "stopped": True})
    for h in range(3):
        res = hl.send(**{**kw, "now_ms": NOW + h * 3_600_000}, once_a_day=True)
        assert not res["sent"]
    assert len(cards) == 1 and not sent


def test_the_send_lock_holds_and_frees_with_a_stand_in_flock(tmp_path, monkeypatch):
    """The lock's logic on any system (the real flock above runs on Linux only): busy while held, free after."""
    class Flock:
        LOCK_EX, LOCK_NB, LOCK_UN = 2, 4, 8
        held = False

        def flock(self, fd, op):
            if op & self.LOCK_UN:
                self.held = False
            elif self.held:
                raise BlockingIOError("busy")
            else:
                self.held = True
    fake = Flock()
    monkeypatch.setattr(hl, "fcntl", fake)
    kw, sent, cards, folder = armed(tmp_path)
    with hl.send_lock(folder) as held:
        assert held and fake.held
        assert hl.send(**kw)["why"][0].startswith("busy:") and not sent
    assert not fake.held and hl.send(**kw)["sent"] and len(sent) == 1 and not fake.held



# ---------------------------------------------------------------- 2026-12-09: stops at the exchange, close retries

def _stop(coin, oid, side, sz, trigger):
    return {"coin": coin, "isTrigger": True, "reduceOnly": True, "orderType": "Stop Market", "oid": oid,
            "side": side, "sz": sz, "triggerPx": trigger}


def test_each_position_wants_a_reduce_only_stop_against_its_entry():
    acc = {"positions": {"BTC": 0.0002, "MET": -46.0}, "entry": {"BTC": 60000.0, "MET": 0.25}, "stops": {}}
    mids, dec, assets = {"BTC": 61000.0, "MET": 0.26}, {"BTC": 5, "MET": 0}, {"BTC": 0, "MET": 2}
    orders, cancels, kept = hl.stop_orders(acc, mids, dec, assets)
    by = {o["coin"]: o for o in orders}
    assert by["BTC"] == {"coin": "BTC", "side": "sell", "size": "0.0002", "trigger_px": "36000", "limit_px": "32400",
                         "reduce_only": True}                                   # a long: 40 % below its entry
    assert by["MET"]["side"] == "buy" and by["MET"]["trigger_px"] == "0.35" and by["MET"]["limit_px"] == "0.385"
    assert cancels == [] and kept == {}
    a = hl.stop_action(orders, assets)
    assert a["grouping"] == "na" and a["orders"][0] == {"a": 0, "b": False, "p": "32400", "s": "0.0002", "r": True,
                                                        "t": {"trigger": {"isMarket": True, "triggerPx": "36000",
                                                                          "tpsl": "sl"}}}


def test_a_matching_stop_is_kept_and_any_other_cancelled():
    acc = {"positions": {"BTC": 0.0002, "MET": -46.0}, "entry": {"BTC": 60000.0, "MET": 0.25},
           "stops": {"BTC": [_stop("BTC", 11, "A", "0.0002", "36100")],                  # within 1 %: kept
                     "MET": [_stop("MET", 12, "B", "40", "0.35")],                       # the size changed
                     "ETH": [_stop("ETH", 13, "A", "0.004", "1800")]}}                  # no position any more
    mids, dec, assets = {"BTC": 1.0, "MET": 1.0, "ETH": 1.0}, {"BTC": 5, "MET": 0, "ETH": 4}, {"BTC": 0, "MET": 2,
                                                                                               "ETH": 1}
    orders, cancels, kept = hl.stop_orders(acc, mids, dec, assets)
    assert kept == {"BTC": 11} and sorted(cancels) == [("ETH", 13), ("MET", 12)]
    assert [o["coin"] for o in orders] == ["MET"]
    assert hl.cancel_action(cancels, assets) == {"type": "cancel", "cancels": [{"a": 2, "o": 12}, {"a": 1, "o": 13}]}


def test_the_send_places_the_stops_and_the_next_look_keeps_them(tmp_path):
    kw, sent, cards, folder = armed(tmp_path)
    res = hl.send(**{**kw, "stops": True})
    assert res["sent"] and res["stops"]["placed"] == 1 and len(sent) == 2
    stop = sent[1]["action"]["orders"][0]
    assert stop["r"] is True and stop["b"] is False and stop["t"]["trigger"]["tpsl"] == "sl"
    assert sent[1]["nonce"] == sent[0]["nonce"] + 1                                  # one nonce after the other
    st = json.loads((folder / "live" / "state.json").read_text())
    assert st["stops"] == {"BTC": 1000} and st["last_nonce"] == sent[1]["nonce"]
    resting = stub(230.0, (("BTC", 0.0002),), stops=[_stop("BTC", 1000, "A", "0.0002", "36000")])
    out = hl.protect(folder, kw["env_file"], kw["ack_file"], resting, kw["post"], cards.append, NOW + 1000)
    assert out == {"placed": 0, "cancelled": 0, "kept": 1, "fired": [], "errors": []} and len(sent) == 2


def test_protect_needs_the_owners_files_and_reads_no_key_without_them(tmp_path, monkeypatch):
    kw, sent, cards, folder = armed(tmp_path, ack=False)
    read = []
    real = hl.Path.read_text
    monkeypatch.setattr(hl.Path, "read_text", lambda self, *a, **k: read.append(self.name) or real(self, *a, **k))
    assert "skipped" in hl.protect(folder, kw["env_file"], kw["ack_file"], kw["fetch"], kw["post"], cards.append, NOW)
    assert not sent and "agent.hex" not in read


def test_a_stale_stop_is_cancelled(tmp_path):
    kw, sent, cards, folder = armed(tmp_path)
    fetch = stub(230.0, (("BTC", 0.0002),), stops=[_stop("BTC", 1000, "A", "0.0002", "36000"),
                                                    _stop("MET", 77, "B", "46", "0.35")])
    out = hl.protect(folder, kw["env_file"], kw["ack_file"], fetch, kw["post"], cards.append, NOW)
    assert out["cancelled"] == 1 and out["kept"] == 1 and out["placed"] == 0
    assert sent[0]["action"] == {"type": "cancel", "cancels": [{"a": 2, "o": 77}]}


def test_a_stop_that_fired_is_told_at_once(tmp_path):
    kw, sent, cards, folder = armed(tmp_path, live={"stops": {"MET": 55, "BTC": 1000}})
    fetch = stub(230.0, (("BTC", 0.0002),), stops=[_stop("BTC", 1000, "A", "0.0002", "36000")],
                 status={55: "filled"})
    out = hl.protect(folder, kw["env_file"], kw["ack_file"], fetch, kw["post"], cards.append, NOW)
    assert out["fired"] == ["MET"] and len(cards) == 1 and "ausgelöst" in cards[0].title and "MET" in cards[0].summary
    log = [json.loads(x) for x in (folder / "live" / "log.jsonl").read_text().splitlines()]
    assert log[0]["event"] == "stop_fired"
    assert json.loads((folder / "live" / "state.json").read_text())["stops"] == {"BTC": 1000}
    hl.protect(folder, kw["env_file"], kw["ack_file"], fetch, kw["post"], cards.append, NOW + 1000)
    assert len(cards) == 1                                                           # told once


def test_a_stop_the_exchange_refuses_is_said_once_a_day(tmp_path):
    kw, sent, cards, folder = armed(tmp_path)
    no = lambda p: sent.append(p) or {"status": "ok", "response": {"type": "order", "data": {"statuses": [
        {"error": "Invalid TP/SL price"}]}}}
    for h in range(2):
        out = hl.protect(folder, kw["env_file"], kw["ack_file"], kw["fetch"], no, cards.append, NOW + h * 3_600_000)
        assert out["errors"] == ["BTC: Invalid TP/SL price"]
    assert len(sent) == 2 and len(cards) == 1 and "nicht vollständig" in cards[0].title


def test_a_close_that_does_not_fill_tries_again_further_through(tmp_path, monkeypatch):
    """IOC at 1 % through the mid found nothing in a fast market: the positions are read again and closed 3 %, then
    8 % through; reduce-only every time."""
    monkeypatch.setattr(hl, "CLOSE_PAUSE_S", 0)
    kw, sent, cards, folder = armed(tmp_path, flat=True)
    nothing = lambda p: sent.append(p) or {"status": "ok", "response": {"type": "order", "data": {"statuses": [
        {"error": "Order could not immediately match"}]}}}
    res = hl.send(**{**kw, "post": nothing})
    assert res["closed"] and res["attempts"] == 3 and len(sent) == 3
    pxs = [p["action"]["orders"][0]["p"] for p in sent]
    assert pxs == [hx.limit_price(60000.0, False, 5, t) for t in (0.01, 0.03, 0.08)]
    assert all(o["r"] for p in sent for o in p["action"]["orders"])
    assert "3 Versuch(en)" in cards[0].summary and "1 nicht ganz geschlossen" in cards[0].summary


def test_a_close_stops_trying_once_nothing_is_left(tmp_path, monkeypatch):
    monkeypatch.setattr(hl, "CLOSE_PAUSE_S", 0)
    positions = [("BTC", 0.0002)]
    kw, sent, cards, folder = armed(tmp_path, flat=True)
    kw["fetch"] = stub(230.0, positions)

    def half(p):
        sent.append(p)
        positions.clear()                                         # the first attempt's part fill, the rest gone
        return {"status": "ok", "response": {"type": "order", "data": {"statuses": [
            {"filled": {"totalSz": "0.0001", "avgPx": "59500"}}]}}}
    res = hl.send(**{**kw, "post": half})
    assert res["attempts"] == 1 and len(sent) == 1


def test_the_hourly_watch_keeps_the_stops(tmp_path):
    kw, sent, cards, folder = armed(tmp_path, positions=(("BTC", 0.0002), ("ETH", 0.004)))
    out = hl.watch({hl.ADDRESS_VAR: "0xabc"}, folder, fetch=kw["fetch"], now_ms=NOW, card=cards.append,
                   env_file=kw["env_file"], ack_file=kw["ack_file"], post=kw["post"])
    assert out["stops"]["placed"] == 2 and len(sent) == 1 and all(o["r"] for o in sent[0]["action"]["orders"])



# ---------------------------------------------------------------- 2026-12-09: what the real orders cost

def test_each_order_gets_a_cost_line_and_the_card_says_it_against_the_model(tmp_path):
    kw, sent, cards, folder = armed(tmp_path)
    (folder / "orders").mkdir(exist_ok=True)
    (folder / "orders" / f"{hl.utc_day(NOW)}.json").write_text(json.dumps({"orders": [
        {"coin": "BTC", "slip_bps": 8.0}, {"coin": "ETH", "slip_bps": 6.0}]}))
    fills = [{"oid": 1000, "fee": "0.0045"}, {"oid": 1001, "fee": "0.002"}]
    base = kw["fetch"]
    kw["fetch"] = lambda b: fills if b["type"] == "userFillsByTime" else base(b)

    def at(p):                                   # filled 2 bps worse than the order's limit, the limit 1 % past mid
        sent.append(p)
        return filled(p)
    hl.send(**{**kw, "post": at})
    rows = [json.loads(x) for x in (folder / "live" / "costs.jsonl").read_text().splitlines()]
    assert len(rows) == len(sent[0]["action"]["orders"]) and all(r["kind"] == "send" for r in rows)
    r = rows[0]
    assert r["fee_usd"] == 0.0045 and r["mid"] and r["slip_bps"] is not None and r["notional"] > 0
    assert r["fee_bps"] == round(0.0045 / r["notional"] * 1e4, 2)
    assert any(getattr(p, "lead", None) == "Kosten" for p in cards[-1].parts) and "Modell 8,9 bps" in str(
        [getattr(p, "text", "") for p in cards[-1].parts])


def test_cost_rows_sign_the_slippage_as_paid():
    orders = [{"coin": "A", "side": "buy", "size": "10"}, {"coin": "B", "side": "sell", "size": "5"},
              {"coin": "C", "side": "buy", "size": "1"}]
    answer = {"status": "ok", "response": {"type": "order", "data": {"statuses": [
        {"filled": {"totalSz": "10", "avgPx": "1.001", "oid": 1}},          # bought 10 bps above mid: paid
        {"filled": {"totalSz": "4", "avgPx": "2.001", "oid": 2}},           # sold 5 bps above mid: earned
        {"error": "Order could not immediately match"}]}}}
    rows = hl.cost_rows(orders, answer, {"A": 1.0, "B": 2.0, "C": 3.0}, {1: 0.0045}, {"A": 8.0}, "send", NOW)
    assert rows[0]["slip_bps"] == 10.0 and rows[1]["slip_bps"] == -5.0 and rows[2]["filled"] == 0.0
    assert rows[1]["fee_usd"] is None and rows[2]["error"].startswith("Order could not")
    c = hl.cost_summary(rows)
    assert c["orders"] == 3 and c["full"] == 1 and c["part"] == 1 and c["none"] == 1
    assert c["fee_usd"] == 0.0045 and c["fee_bps"] == round(0.0045 / 10.01 * 1e4, 2)
    assert abs(c["slip_bps"] - (10 * 10.01 - 5 * 8.004) / 18.014) < 1e-9 and c["paper_slip_bps"] == 8.0


def test_the_cost_log_stays_bounded(tmp_path, monkeypatch):
    monkeypatch.setattr(hl, "COSTS_KEEP", 5)
    orders = [{"coin": "A", "side": "buy", "size": "1"}]
    answer = {"status": "ok", "response": {"data": {"statuses": [{"filled": {"totalSz": "1", "avgPx": "1"}}]}}}
    for i in range(40):
        hl.log_costs(tmp_path, {hl.ADDRESS_VAR: "0xabc"}, orders, answer, {"A": 1.0}, lambda b: [], NOW + i, "send")
    assert len((tmp_path / "live" / hl.COSTS_FILE).read_text().splitlines()) <= 5 + 4


def test_a_cost_that_cannot_be_logged_stops_nothing(tmp_path):
    assert hl.log_costs(tmp_path, {}, [{"coin": "A"}], None, {}, lambda b: 1 / 0, NOW, "send") is not None


def test_monday_brings_the_week_against_the_model_once(tmp_path, monkeypatch):
    monkeypatch.setattr(hl, "WEEK_HOUR", 7)
    monday = NOW + 3_600_000                                                      # 2026-11-02 07:13 UTC
    kw, sent, cards, folder = armed(tmp_path)
    (folder / "live" / "costs.jsonl").write_text("\n".join(json.dumps(r) for r in [
        {"ts_ms": monday - 86_400_000, "kind": "send", "coin": "BTC", "size": 1, "filled": 1, "notional": 10.0,
         "fee_usd": 0.0045, "fee_bps": 4.5, "slip_bps": 3.0, "paper_slip_bps": 8.0},
        {"ts_ms": monday - 9 * 86_400_000, "kind": "send", "coin": "BTC", "size": 1, "filled": 1, "notional": 99.0,
         "fee_usd": 1.0, "fee_bps": 4.5, "slip_bps": 3.0}]) + "\n")
    with (folder / "journal.csv").open("w") as fh:
        fh.write("date,equity_usd,funding_pct\n2026-10-25,200,-9\n2026-10-30,210,-0.05\n2026-11-02,220,-1\n")
    base = kw["fetch"]
    funding = [{"time": monday - 3_600_000, "delta": {"usdc": "-0.12"}}]
    fetch = lambda b: funding if b["type"] == "userFunding" else base(b)
    env = {hl.ADDRESS_VAR: "0xabc"}
    for h in (0, 1):
        hl.watch(env, folder, fetch=fetch, now_ms=monday + h * 3_600_000, card=cards.append,
                 env_file=kw["env_file"], ack_file=kw["ack_file"], post=kw["post"])
    week = [c for c in cards if "Woche" in c.title]
    assert len(week) == 1
    text = " ".join(getattr(p, "text", "") for p in week[0].parts)
    assert "1 Orders, 10.00 USD" in text and "Schlupf 3,0 bps" in text and "8,0 bps" in text
    assert "echt -0.12 USD, Papier -0.10 USD" in text                 # -0.05 % of the day before's 200 USD
    assert hl.week_key(monday - 2 * 3_600_000) is None and hl.week_key(monday + 86_400_000) is None
