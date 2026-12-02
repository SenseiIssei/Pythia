"""Coinbase executor for C1's stink bids (results/stinkbid_c1_prereg.md). BUILT FOR LIVE, NOT ARMED: its job cb-live
is in the table disabled, and every run refuses until the owner's files exist and the paper book has its 30 days.

    python -m lab.paper.cb_live            one gated step (the job cb-live, every 5 minutes, once enabled)
    python -m lab.paper.cb_live --check    read only: the gates, the key's rights, the fee tier, the portfolio

Gates, each refusal a line in live/log.jsonl and a card on the trades channel when the reasons change:

  env      CB_LIVE_DIR/cb-live.env names the key (CB_LIVE_KEY_NAME), the file with its ECDSA private key in PEM
           (CB_LIVE_KEY_FILE) and the portfolio the key is bound to (CB_LIVE_PORTFOLIO), and the key file exists
  ack      cb-live.ack holds ACK_LINE and a line date=YYYY-MM-DD not in the future
  record   the paper book lab.paper.stinkbid_cb has at least RECORD_DAYS days in its journal
  key      GET key_permissions: can_trade true, can_transfer false, the portfolio of the env file
  fees     GET transaction_summary: the account's maker and taker rates fit one of the book's schedules
  account  the portfolio's value in (0, MAX_ACCOUNT_USD]
  stop     the value above (1 - STOP_DRAWDOWN) of the value at the first armed run; once below, stopped for good
           (live/state.json, only the owner clears it); DAY_LOSS below the UTC day's first value sets GO_FLAT
  flat     no GO_FLAT in the book's folder nor in its live folder

The key is read only after env, ack and record hold, and never printed. On a refusal by stop, day or flat with every
other gate holding, the executor cancels its own open orders and sells at market only what its own bids bought.

What it may do, and nothing else: place post-only limit buys that expire at the hour's end, post-only limit sells,
market sells of its own fills, cancel its own orders. There is no call here that moves money between portfolios or
off Coinbase, and the key it is given has no Transfer right (the key gate refuses one that has).
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from decimal import ROUND_DOWN, Decimal
from pathlib import Path

from ..data import WRITE_ROOT
from ..experiments import stinkbid_s1 as s1
from . import stinkbid_cb as book
from .hl_live import ACK_LINE, ack_problem, read_env

CB_DIR = Path(os.environ.get("CB_LIVE_DIR") or "/etc/pythia/cb-live")
ENV_FILE = CB_DIR / "cb-live.env"
ACK_FILE = CB_DIR / "cb-live.ack"
KEY_NAME_VAR = "CB_LIVE_KEY_NAME"          # organizations/{org}/apiKeys/{id}
KEY_FILE_VAR = "CB_LIVE_KEY_FILE"          # the file holding the key's EC private key in PEM
PORTFOLIO_VAR = "CB_LIVE_PORTFOLIO"        # the uuid of the portfolio the key is bound to
FOLDER = WRITE_ROOT / "paper" / book.NAME
FLAT_FILE = "GO_FLAT"
RECORD_DAYS = 30
MAX_ACCOUNT_USD = 120.0
STOP_DRAWDOWN = 0.20
DAY_LOSS = 0.08
CLOSE_REASONS = ("flat:", "stop:", "day:")
HOST = "api.coinbase.com"
PREFIX = "/api/v3/brokerage"
QUOTE = "USDC"
PRODUCTS = {c: f"{c}-{QUOTE}" for c in s1.COINS}
HOUR_S = 3600
HOLD_S = s1.HOLD_MIN * 60


# ---------------------------------------------------------------- signing: a CDP key's ES256 JWT, one per request

def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def load_key(pem: str):
    """The EC P-256 private key of a CDP key file; a clear error (never the key) for anything else."""
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import load_pem_private_key
    text = pem.strip().replace("\\n", "\n")                    # a PEM copied out of Coinbase's JSON keeps its \n
    if "PRIVATE KEY" not in text:
        raise ValueError("the key file holds no PEM private key (Coinbase Advanced Trade needs an ECDSA key; an "
                         "Ed25519 key is a bare base64 line)")
    k = load_pem_private_key(text.encode(), password=None)
    if not isinstance(k, ec.EllipticCurvePrivateKey) or k.curve.name != "secp256r1":
        raise ValueError("the key is not ECDSA P-256; make the CDP key with the ECDSA signature algorithm")
    return k


def jwt(key_name: str, key, method: str, path: str, now: int | None = None, nonce: str | None = None) -> str:
    """Coinbase's CDP JWT: ES256 over header.claims, uri "{METHOD} api.coinbase.com{path}" (no query), two minutes.
    The same format as crates/pythia-core/src/connectors/sign.rs (cdp_jwt)."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    now = int(time.time()) if now is None else now
    header = {"alg": "ES256", "kid": key_name, "nonce": nonce or secrets.token_hex(16), "typ": "JWT"}
    claims = {"iss": "cdp", "sub": key_name, "nbf": now, "exp": now + 120,
              "uri": f"{method.upper()} {HOST}{path.split('?')[0]}"}
    msg = f"{_b64(json.dumps(header, separators=(',', ':')).encode())}." \
          f"{_b64(json.dumps(claims, separators=(',', ':')).encode())}"
    r, s = decode_dss_signature(key.sign(msg.encode(), ec.ECDSA(hashes.SHA256())))
    return f"{msg}.{_b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"


class Api:
    """Signed calls to Advanced Trade. `call(method, path, query, body)` is the seam tests replace."""

    def __init__(self, key_name: str, key):
        self.key_name, self.key = key_name, key

    def call(self, method: str, path: str, query: dict | None = None, body: dict | None = None):
        full = PREFIX + path
        url = f"https://{HOST}{full}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
        headers = {"Authorization": f"Bearer {jwt(self.key_name, self.key, method, full)}",
                   "Content-Type": "application/json", "User-Agent": "pythia-lab cb_live"}
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"Coinbase {method} {path}: HTTP {e.code} {e.read()[:300]!r}") from None


def public(path: str, query: dict | None = None):
    url = f"https://{HOST}{PREFIX}/market{path}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
    req = urllib.request.Request(url, headers={"User-Agent": "pythia-lab cb_live"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


# ---------------------------------------------------------------- reads

def permissions(api) -> dict:
    return api.call("GET", "/key_permissions")


def fee_rates(api) -> tuple[float, float]:
    ft = api.call("GET", "/transaction_summary").get("fee_tier") or {}
    return float(ft["maker_fee_rate"]), float(ft["taker_fee_rate"])


def portfolio(api, uuid_: str) -> dict:
    """The portfolio's value in USD and what it holds per asset (available to trade, in coins)."""
    b = api.call("GET", f"/portfolios/{uuid_}", {"currency": "USD"}).get("breakdown") or {}
    total = float(((b.get("portfolio_balances") or {}).get("total_balance") or {}).get("value") or 0)
    held = {}
    for p in b.get("spot_positions") or []:
        held[p.get("asset")] = float(p.get("available_to_trade_crypto") or 0)
    return {"value": total, "held": held}


def order(api, order_id: str) -> dict:
    o = api.call("GET", f"/orders/historical/{order_id}").get("order") or {}
    return {"status": o.get("status", "UNKNOWN"), "filled": float(o.get("filled_size") or 0),
            "avg": float(o.get("average_filled_price") or 0), "fees": float(o.get("total_fees") or 0)}


def rules(product: str, pub=public) -> dict:
    p = pub(f"/products/{product}")
    return {"base": Decimal(p["base_increment"]), "price": Decimal(p.get("price_increment") or p["quote_increment"]),
            "min_base": Decimal(p.get("base_min_size") or "0"), "min_quote": Decimal(p.get("quote_min_size") or "0"),
            "ok": p.get("status") == "online" and not p.get("trading_disabled") and not p.get("cancel_only")}


def ref_close(product: str, hour_s: int, pub=public) -> float | None:
    """The close of the last minute before the hour within the hour before (S1's reference), None without one."""
    c = pub(f"/products/{product}/candles", {"start": hour_s - HOUR_S, "end": hour_s - 60,
                                             "granularity": "ONE_MINUTE"}).get("candles") or []
    c = [x for x in c if hour_s - HOUR_S <= int(x["start"]) < hour_s]
    return float(max(c, key=lambda x: int(x["start"]))["close"]) if c else None


# ---------------------------------------------------------------- writes (orders only)

def _floor(x: float | Decimal, step: Decimal) -> Decimal:
    return ((Decimal(str(x)) / step).to_integral_value(ROUND_DOWN) * step).quantize(step)


def _placed(answer: dict, what: str) -> str:
    if not answer.get("success"):
        er = answer.get("error_response") or {}
        raise RuntimeError(f"{what} refused: {er.get('preview_failure_reason') or er.get('error') or answer}")
    return (answer.get("success_response") or {})["order_id"]


def place_bid(api, product: str, price: Decimal, size: Decimal, end_s: int) -> str:
    cfg = {"limit_limit_gtd": {"base_size": str(size), "limit_price": str(price), "post_only": True,
                               "end_time": datetime.fromtimestamp(end_s, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}}
    return _placed(api.call("POST", "/orders", body={"client_order_id": str(uuid.uuid4()), "product_id": product,
                                                     "side": "BUY", "order_configuration": cfg}), f"bid {product}")


def place_tp(api, product: str, price: Decimal, size: Decimal) -> str:
    """A resting sell at the take profit; not post-only, so a price already above it sells at once, not refused."""
    cfg = {"limit_limit_gtc": {"base_size": str(size), "limit_price": str(price), "post_only": False}}
    return _placed(api.call("POST", "/orders", body={"client_order_id": str(uuid.uuid4()), "product_id": product,
                                                     "side": "SELL", "order_configuration": cfg}), f"sell {product}")


def sell_market(api, product: str, size: Decimal) -> str:
    cfg = {"market_market_ioc": {"base_size": str(size)}}
    return _placed(api.call("POST", "/orders", body={"client_order_id": str(uuid.uuid4()), "product_id": product,
                                                     "side": "SELL", "order_configuration": cfg}), f"exit {product}")


def cancel(api, ids: list[str]) -> None:
    if ids:
        api.call("POST", "/orders/batch_cancel", body={"order_ids": ids})


# ---------------------------------------------------------------- gates

def key_file(env: dict) -> Path | None:
    """The key file of the env file; inside a job's container the same file name under CB_DIR."""
    k = env.get(KEY_FILE_VAR)
    if not k:
        return None
    p = Path(k)
    return p if p.is_file() or not (CB_DIR / p.name).is_file() else CB_DIR / p.name


def record_days(root: Path | None = None) -> int:
    start = datetime.fromtimestamp(book.START_US / 1e6, timezone.utc).strftime("%Y-%m-%d")
    root = Path(root) if root is not None else WRITE_ROOT
    return len({r["day"] for r in book.read_journal(root) if r.get("day", "") >= start})


def flat(folder: Path) -> bool:
    return (folder / FLAT_FILE).exists() or (folder / "live" / FLAT_FILE).exists()


def pre_key_gates(env: dict, ack: str | None, days: int) -> list[str]:
    out = []
    for var in (KEY_NAME_VAR, PORTFOLIO_VAR):
        if not env.get(var):
            out.append(f"env: {var} is not set in {ENV_FILE}")
    k = key_file(env)
    if not k:
        out.append(f"env: {KEY_FILE_VAR} is not set in {ENV_FILE}")
    elif not k.is_file():
        out.append(f"env: {KEY_FILE_VAR} names no file")
    if ack:
        out.append(f"ack: {ack}")
    if days < RECORD_DAYS:
        out.append(f"record: the paper book has {days} of {RECORD_DAYS} days")
    return out


def key_gates(perm: dict, portfolio_uuid: str) -> list[str]:
    out = []
    if perm.get("can_transfer") is not False:
        out.append("key: the key can transfer (or does not say); make one with View and Trade only")
    if perm.get("can_trade") is not True:
        out.append("key: the key cannot trade")
    if perm.get("portfolio_uuid") != portfolio_uuid:
        out.append(f"key: the key is bound to portfolio {perm.get('portfolio_uuid')}, not {portfolio_uuid}")
    return out


def account_gates(live: dict, value: float, folder: Path, now_s: int) -> list[str]:
    """account, stop and the day's loss; updates `live` (stopped, the day's start) in place."""
    out = []
    if not 0 < value <= MAX_ACCOUNT_USD:
        out.append(f"account: value {value:.2f} USD is not in (0, {MAX_ACCOUNT_USD:.0f}] USD")
    start = live.get("start_usd")
    if start and value <= float(start) * (1 - STOP_DRAWDOWN):
        live["stopped"] = True
    if live.get("stopped"):
        out.append("stop: stopped for good (live/state.json; only the owner clears it)")
    today = datetime.fromtimestamp(now_s, timezone.utc).strftime("%Y-%m-%d")
    if live.get("day") != today or not live.get("day_start_usd"):
        live["day"], live["day_start_usd"] = today, value
    elif value <= float(live["day_start_usd"]) * (1 - DAY_LOSS):
        f = folder / "live" / FLAT_FILE
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(f"set by the day's loss limit on {today}: {value:.2f} USD from {live['day_start_usd']:.2f} USD\n")
        out.append(f"day: the value {value:.2f} USD is {DAY_LOSS:.0%} or more below the day's start "
                   f"{float(live['day_start_usd']):.2f} USD (GO_FLAT set)")
    return out


# ---------------------------------------------------------------- the step

def log_line(folder: Path, event: str, **kw) -> dict:
    row = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event, **kw}
    (folder / "live").mkdir(parents=True, exist_ok=True)
    with (folder / "live" / "log.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, default=str) + "\n")
    return row


def _card(emoji: str, title: str, sub: str, lines: list[str], card=None) -> None:
    from ..ops import notify
    c = notify.Card(emoji, f"C1 live (Coinbase): {title}", sub, [notify.Line(x) for x in lines],
                    footer="lab.paper.cb_live")
    if card is None:
        notify.send("trades", c)
    else:
        card(c)


def close_all(api, live: dict, held: dict, pub, folder: Path, save) -> int:
    """Cancel every order of the executor and sell at market what its own bids bought (never more than is held).
    A bid that filled since the last sync is a position too: its filled size is sold."""
    slots = live.get("slots") or {}
    cancel(api, [s[k] for s in slots.values() for k in ("bid_id", "tp_id") if s.get(k)])
    n = 0
    for key, s in list(slots.items()):
        coin = key.split(":")[0]
        size = float(s.get("size") or 0)
        if s.get("bid_id"):
            size = order(api, s["bid_id"])["filled"]
        elif s.get("tp_id"):
            size -= order(api, s["tp_id"])["filled"]
        size = _floor(min(size, held.get(coin, 0.0)), rules(PRODUCTS[coin], pub)["base"])
        if size > 0:
            sell_market(api, PRODUCTS[coin], size)
            n += 1
        del slots[key]
        save()
    log_line(folder, "closed", sells=n)
    return n


def sync(api, live: dict, now_s: int, pub, folder: Path, events: list[str], save=lambda: None) -> None:
    """Bring every slot (coin:level) up to date: bids filled or expired, take profits filled, time exits."""
    slots = live.setdefault("slots", {})
    for key, s in list(slots.items()):
        coin = key.split(":")[0]
        product = PRODUCTS[coin]
        if s.get("bid_id"):
            o = order(api, s["bid_id"])
            done = o["status"] in ("FILLED", "CANCELLED", "EXPIRED", "FAILED")
            if not done and now_s < int(s["end_s"]):
                continue
            if not done:
                cancel(api, [s["bid_id"]])
                o = order(api, s["bid_id"])
            if o["filled"] > 0:
                r = rules(product, pub)
                size = _floor(o["filled"], r["base"])
                tp = _floor(o["avg"] * (1 + s1.TP), r["price"])
                slots[key] = {"size": str(size), "entry": o["avg"], "fill_s": now_s, "entry_fees": o["fees"],
                              "tp_id": place_tp(api, product, tp, size), "tp_px": str(tp)}
                events.append(f"filled {key} {size} at {o['avg']}, sell at {tp}")
                log_line(folder, "filled", slot=key, size=str(size), entry=o["avg"], fees=o["fees"], tp=str(tp))
            else:
                del slots[key]
            save()
            continue
        if s.get("tp_id"):
            o = order(api, s["tp_id"])
            if o["status"] == "FILLED":
                pnl = float(s["size"]) * (o["avg"] - float(s["entry"])) - o["fees"] - float(s.get("entry_fees", 0))
                events.append(f"take profit {key}: {pnl:+.2f} USD")
                log_line(folder, "take profit", slot=key, exit=o["avg"], pnl_usd=round(pnl, 4))
                del slots[key]
                save()
                continue
            if now_s - int(s["fill_s"]) >= HOLD_S:
                cancel(api, [s["tp_id"]])
                o = order(api, s["tp_id"])
                left = _floor(float(s["size"]) - o["filled"], rules(product, pub)["base"])
                if left > 0:
                    sell_market(api, product, left)
                events.append(f"time exit {key}: {left} sold at market")
                log_line(folder, "time exit", slot=key, size=str(left), tp_filled=o["filled"])
                del slots[key]
                save()


def bids(api, live: dict, now_s: int, usdc: float, pub, folder: Path, events: list[str], save=lambda: None) -> None:
    """At a new hour: a post-only bid, expiring at the hour's end, for every coin and level without a slot."""
    hour = now_s - now_s % HOUR_S
    if int(live.get("bid_hour") or 0) >= hour:
        return
    live["bid_hour"] = hour
    slots = live.setdefault("slots", {})
    for coin, product in PRODUCTS.items():
        free = [d for d in s1.LEVELS if f"{coin}:{d}" not in slots]
        if not free:
            continue
        r = rules(product, pub)
        ref = ref_close(product, hour, pub)
        if not r["ok"] or ref is None:
            log_line(folder, "no bid", coin=coin, why="product not online" if not r["ok"] else "no reference minute")
            continue
        for d in free:
            px = _floor(ref * (1 - d), r["price"])
            size = _floor(Decimal(str(s1.ORDER_USD)) / px, r["base"])
            if size < r["min_base"] or size * px < r["min_quote"]:
                continue
            if usdc < float(size * px):
                log_line(folder, "no bid", coin=coin, level=d, why=f"{usdc:.2f} {QUOTE} free")
                continue
            oid = place_bid(api, product, px, size, hour + HOUR_S)
            usdc -= float(size * px)
            slots[f"{coin}:{d}"] = {"bid_id": oid, "bid_px": str(px), "size_bid": str(size), "end_s": hour + HOUR_S}
            save()
            log_line(folder, "bid", slot=f"{coin}:{d}", px=str(px), size=str(size), ref=ref)
    events.append(f"bids for the hour {datetime.fromtimestamp(hour, timezone.utc):%H:%M} UTC placed")


def step(folder: Path = FOLDER, env_file: Path = ENV_FILE, ack_file: Path = ACK_FILE, make_api=None, pub=public,
         card=None, now_s: int | None = None, root: Path | None = None) -> dict:
    """One gated run. Any gate that fails before the key: nothing read from the key file."""
    now_s = int(time.time()) if now_s is None else now_s
    folder = Path(folder)
    sf = folder / "live" / "state.json"
    live = json.loads(sf.read_text()) if sf.exists() else {}

    def save() -> None:                          # after every order, so a crash never forgets one
        sf.parent.mkdir(parents=True, exist_ok=True)
        sf.write_text(json.dumps(live, indent=2, default=str))

    env = read_env(env_file)
    why = pre_key_gates(env, ack_problem(ack_file, now_s * 1000), record_days(root))
    is_flat = flat(folder)
    if is_flat:
        why.append(f"flat: {FLAT_FILE} is set")
    hard = [w for w in why if not w.startswith(CLOSE_REASONS)]
    api, port = None, None
    if not hard:
        try:
            key = load_key(key_file(env).read_text(encoding="utf-8"))
            api = (make_api or Api)(env[KEY_NAME_VAR], key)
            del key
            why += key_gates(permissions(api), env[PORTFOLIO_VAR])
            if not [w for w in why if w.startswith("key:")]:
                maker, taker = fee_rates(api)
                sched = live.get("schedule") or book.pick(maker, taker)
                if sched is None or book.pick(maker, taker) is None:
                    why.append(f"fees: the account pays {maker:.2%} maker, {taker:.2%} taker, above every schedule")
                else:
                    live["schedule"], live["fees"] = sched, {"maker": maker, "taker": taker}
                port = portfolio(api, env[PORTFOLIO_VAR])
                why += account_gates(live, port["value"], folder, now_s)
        except Exception as e:  # noqa: BLE001 - an unread account is a refusal, not a crash
            why.append(f"account: {type(e).__name__}: {e}")
    events: list[str] = []
    out: dict = {"why": why}
    if why and api and port and all(w.startswith(CLOSE_REASONS) for w in why) and live.get("slots"):
        try:
            out["closed"] = close_all(api, live, port["held"], pub, folder, save)
            _card("🛑", "closed", f"{out['closed']} market sell(s), portfolio {port['value']:.2f} USD", why, card)
        except Exception as e:  # noqa: BLE001 - what is left stays in the state; the next run tries again
            out["error"] = f"{type(e).__name__}: {e}"
            log_line(folder, "error", where="close", error=out["error"])
            _card("⚠️", "closing failed", out["error"], why, card)
    elif why:
        if sorted(why) != sorted(live.get("last_why") or []):
            log_line(folder, "refused", why=why)
            _card("⛔", "nothing sent", f"{len(why)} gate(s) refused", why, card)
        live["last_why"] = why
    else:
        live["last_why"] = []
        live.setdefault("start_usd", port["value"])
        live.setdefault("start_s", now_s)
        try:
            sync(api, live, now_s, pub, folder, events, save)
            bids(api, live, now_s, port["held"].get(QUOTE, 0.0), pub, folder, events, save)
        except Exception as e:  # noqa: BLE001 - every order placed so far is saved; the next run goes on from there
            out["error"] = f"{type(e).__name__}: {e}"
            log_line(folder, "error", where="trade", error=out["error"])
            events.append(f"error: {out['error']}")
        trades = [e for e in events if not e.startswith("bids for")]
        if trades:
            _card("🎯", "orders", f"portfolio {port['value']:.2f} USD, schedule {live.get('schedule')}", trades, card)
        out["events"] = events
    if live or why:
        save()
    return out


def check(env_file: Path = ENV_FILE, ack_file: Path = ACK_FILE, make_api=None) -> dict:
    """Read only: what the gates say, and with the key what Coinbase says about it. Places nothing."""
    env = read_env(env_file)
    out = {"pre_key": pre_key_gates(env, ack_problem(ack_file), record_days()), "flat": flat(FOLDER),
           "ack_line": ACK_LINE}
    if env.get(KEY_NAME_VAR) and key_file(env) and key_file(env).is_file() and env.get(PORTFOLIO_VAR):
        api = (make_api or Api)(env[KEY_NAME_VAR], load_key(key_file(env).read_text(encoding="utf-8")))
        perm = permissions(api)
        maker, taker = fee_rates(api)
        port = portfolio(api, env[PORTFOLIO_VAR])
        out.update(key=key_gates(perm, env[PORTFOLIO_VAR]), fees={"maker": maker, "taker": taker,
                                                                   "schedule": book.pick(maker, taker)},
                   portfolio={"value": port["value"], "held": port["held"]})
    return out


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not ENV_FILE.exists():
        print(f"no {ENV_FILE}: the owner has not set the executor up, nothing to do")
        return 0
    if "--check" in argv:
        print(json.dumps(check(), indent=1, default=str))
        return 0
    res = step()
    print(json.dumps(res, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
