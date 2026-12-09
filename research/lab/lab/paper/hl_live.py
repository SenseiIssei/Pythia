"""Hyperliquid executor for the M4H book, BUILT FOR LIVE BUT NOT ARMED. No job, cron or container runs its send path.

results/m4l.md (M4L, pre-registered in results/m4l_prereg.md). lab.paper.hl_dryrun builds the orders a bot would send
and lab.paper.m4_hl_small fills them on paper; this module is the rest of the way to real orders, for the day the
owner says yes (after at least 30 days of forward record, with an API wallet he makes himself on Hyperliquid):

  signing         Hyperliquid's L1 action (msgpack of the action, the nonce, no vault, keccak-256, the phantom
                  agent, EIP-712 typed data signed with secp256k1 by the API wallet), in plain Python (no new
                  dependency); tests/test_hl_live.py checks it against the test vectors of Hyperliquid's official
                  Python SDK, version 0.24.0 (tests/signing_test.py there)
  reconcile       read only, from the public info endpoint by the account's address (clearinghouseState,
                  openOrders, userFills): the held positions against the paper book's targets (its positions scaled
                  to the live account), the drift, the funding paid, the open orders, the last day's fills
  send            refuses unless every gate holds, each refusal a line in live/log.jsonl and a card:
                    env      ENV_FILE names the account's address (ADDRESS_VAR) and the API wallet's key file
                             (KEY_FILE_VAR), and that file exists
                    ack      ACK_FILE exists with ACK_LINE and a line date=YYYY-MM-DD not in the future
                    account  the account value at most MAX_ACCOUNT_USD (hl_dryrun's 250 USD)
                    gross    held and target gross at most MAX_GROSS (2x) of the account value
                    stop     the account above STOP_DRAWDOWN (-20 %) of the value at its first armed send; once
                             hit, stopped for good (live/state.json, only the owner clears it)
                    alloc    live/allocation.json from the capital allocator (lab.ops.capital, K1) gives the book
                             more than 0 USD; the book is sized on at most that
                    flat     no GO_FLAT in the book's folder (flat on paper too) nor in its live/ folder (the live
                             account only); the owner closes the positions in Hyperliquid's app
                    mode     the account in Manual mode (userAbstraction): in Unified mode the perp side's value is
                             not the account's, so no value, stop or day's loss is judged and nothing is opened
                    book     the paper book ran today (its state's last_run_ms), else its targets are yesterday's
                  A stop, a GO_FLAT or the day's loss close the open positions for real (reduce-only); a wrong mode or
                  a stale book neither starts nor holds back such a close. One send of a book at a time (a flock on
                  live/send.lock). A post without an answer reads the account's fills and says what landed.
                  then hl_dryrun.plan on the live positions (its own limits again), the orders signed and posted
                  to the exchange endpoint. The key is read only there, after every gate, and never printed.

Nothing here moves money out of the account: it signs order actions only (no transfer, no withdrawal; an API
wallet cannot withdraw). Variable names only in the repository; the owner fills the files on the server
(results/m4l.md has the runbook).

  python -m lab.paper.hl_live                 reconcile (read only); without ENV_FILE it does nothing
  python -m lab.paper.hl_live --send          the gated send path (no job calls it)
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from . import hl_dryrun as hx
from ..data import WRITE_ROOT
from .m4_hl_small import DIR as BOOK_DIR

# The owner's files. On the host /etc/pythia; a job mounts only /etc/pythia/hl-live read-only and sets HL_LIVE_DIR
# (research/ops/jobs.yaml), so no other secret of /etc/pythia reaches the lab container.
HL_DIR = Path(os.environ.get("HL_LIVE_DIR") or "/etc/pythia")
ENV_FILE = HL_DIR / "hl-live.env"
ACK_FILE = HL_DIR / "hl-live.ack"
ADDRESS_VAR = "HL_LIVE_ADDRESS"            # the account's public address (the master account, not the API wallet)
KEY_FILE_VAR = "HL_LIVE_AGENT_KEY_FILE"    # the path of the file holding the API wallet's private key (hex)
ACK_LINE = "I accept that I can lose all of it"
BOOK_VAR = "HL_LIVE_BOOK"                  # which paper book the account follows (default m4_hl_small)
BOOKS = ("m4_hl_small", "m4_hl_5x5")
PILOT_FILE = HL_DIR / "hl-pilot.ack"
PILOT_MAX_USD = 120.0                      # the owner's pilot (way 1, 2026-12-01): 100 EUR, never above this
DAY_LOSS = 0.08                            # a UTC day's loss that sets GO_FLAT in the live folder
CLOSE_REASONS = ("flat:", "stop:", "day:")
# Money moved in or out of the account by Pythia itself (lab.paper.hlp_live: into HLP negative, back positive), one
# JSON line {"ts_ms", "usd", "by"} each. The stop and the day's loss add these to their starts, so a move into the
# vault is not taken for a loss. The owner's own deposits are not in it: they only make the stop later, never earlier.
FLOWS_FILE = WRITE_ROOT / "live" / "flows.jsonl"
MAX_ACCOUNT_USD = hx.MAX_ACCOUNT_USD
MAX_GROSS = hx.MAX_GROSS
STOP_DRAWDOWN = hx.STOP_DRAWDOWN
HL_API = "https://api.hyperliquid.xyz"
MAINNET = True
DAY_MS = 86_400_000
# Hyperliquid's userAbstraction of an account in Manual mode. In Unified or portfolio-margin mode the collateral sits on
# the spot side and the perp side's marginSummary.accountValue is not the account's value (2026-12-02 the account
# switched to Unified once by itself): every value gate, the stop and the day's loss would read a wrong number.
MODE_OK = "disabled"
MODE_UNREAD = "could not be read"
AGENT_WARN_DAYS = 30                       # the API wallet's validUntil this close: a warning card once a day
# Reasons that do not stop a close on their own: a close needs no paper target and no account value.
SOFT_REASONS = ("mode:", "book:")
LOCK_FILE = "send.lock"
FILLS_BACK_MS = 60_000                     # after a send without an answer: the fills this far back are its fills

try:
    import fcntl
except ImportError:                        # Windows: no flock; the jobs run on Linux
    fcntl = None


# ---------------------------------------------------------------- keccak-256 (Ethereum's, padding 0x01)

_M64 = (1 << 64) - 1
_ROT = (0, 1, 62, 28, 27, 36, 44, 6, 55, 20, 3, 10, 43, 25, 39, 41, 45, 15, 21, 8, 18, 2, 61, 56, 14)


def _round_constants() -> list[int]:
    out, r = [], 1
    for _ in range(24):
        rc = 0
        for j in range(7):
            r = ((r << 1) ^ ((r >> 7) * 0x71)) % 256
            if r & 2:
                rc ^= 1 << ((1 << j) - 1)
        out.append(rc)
    return out


_RC = _round_constants()


def _rol(x: int, n: int) -> int:
    return ((x << n) | (x >> (64 - n))) & _M64 if n else x


def _permute(a: list[int]) -> list[int]:
    """Keccak-f[1600] on 25 lanes, lane (x, y) at x + 5y."""
    for rc in _RC:
        c = [a[x] ^ a[x + 5] ^ a[x + 10] ^ a[x + 15] ^ a[x + 20] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _rol(c[(x + 1) % 5], 1) for x in range(5)]
        a = [a[i] ^ d[i % 5] for i in range(25)]
        b = [0] * 25
        for x in range(5):
            for y in range(5):
                b[y + 5 * ((2 * x + 3 * y) % 5)] = _rol(a[x + 5 * y], _ROT[x + 5 * y])
        a = [b[i] ^ (~b[(i % 5 + 1) % 5 + 5 * (i // 5)] & b[(i % 5 + 2) % 5 + 5 * (i // 5)]) & _M64 for i in range(25)]
        a[0] ^= rc
    return a


def sponge256(data: bytes, pad: int) -> bytes:
    """A 256-bit Keccak sponge (rate 136 bytes): pad 0x01 is Ethereum's keccak-256, 0x06 is SHA3-256."""
    rate = 136
    msg = bytearray(data) + bytes([pad]) + bytes((-len(data) - 1) % rate)
    msg[-1] |= 0x80
    a = [0] * 25
    for off in range(0, len(msg), rate):
        for i in range(rate // 8):
            a[i] ^= int.from_bytes(msg[off + 8 * i:off + 8 * i + 8], "little")
        a = _permute(a)
    return b"".join(a[i].to_bytes(8, "little") for i in range(4))


def keccak256(data: bytes) -> bytes:
    return sponge256(data, 0x01)


# ---------------------------------------------------------------- msgpack (what msgpack.packb does by default)

def _head(n: int, fix: int | None, fix_max: int, tags: tuple) -> bytes:
    """A length header: the fix form below fix_max, else the 8 (None: none), 16 or 32 bit form."""
    if fix is not None and n < fix_max:
        return bytes([fix | n])
    for tag, size in zip(tags, (1, 2, 4)):
        if tag is not None and n < 1 << (8 * size):
            return bytes([tag]) + n.to_bytes(size, "big")
    raise ValueError(f"msgpack: {n} items is too long")


def packb(v) -> bytes:
    """msgpack of None, bools, ints, floats (as doubles), str, bytes, lists and dicts in their order."""
    if v is None:
        return b"\xc0"
    if v is True:
        return b"\xc3"
    if v is False:
        return b"\xc2"
    if isinstance(v, int):
        if 0 <= v < 128:
            return bytes([v])
        if -32 <= v < 0:
            return bytes([v & 0xFF])
        for lo, hi, tag, n in ((0, 1 << 8, 0xCC, 1), (0, 1 << 16, 0xCD, 2), (0, 1 << 32, 0xCE, 4),
                               (0, 1 << 64, 0xCF, 8), (-(1 << 7), 0, 0xD0, 1), (-(1 << 15), 0, 0xD1, 2),
                               (-(1 << 31), 0, 0xD2, 4), (-(1 << 63), 0, 0xD3, 8)):
            if lo <= v < hi:
                return bytes([tag]) + v.to_bytes(n, "big", signed=v < 0)
        raise ValueError(f"int out of msgpack's range: {v}")
    if isinstance(v, float):
        import struct
        return b"\xcb" + struct.pack(">d", v)
    if isinstance(v, str):
        b = v.encode("utf-8")
        return _head(len(b), 0xA0, 32, (0xD9, 0xDA, 0xDB)) + b
    if isinstance(v, (bytes, bytearray)):
        return _head(len(v), None, 0, (0xC4, 0xC5, 0xC6)) + bytes(v)
    if isinstance(v, (list, tuple)):
        return _head(len(v), 0x90, 16, (None, 0xDC, 0xDD)) + b"".join(packb(x) for x in v)
    if isinstance(v, dict):
        return _head(len(v), 0x80, 16, (None, 0xDE, 0xDF)) + b"".join(packb(k) + packb(x) for k, x in v.items())
    raise TypeError(f"msgpack: cannot pack {type(v).__name__}")


# ---------------------------------------------------------------- secp256k1, RFC 6979, Ethereum's (r, s, v)

_P = 2 ** 256 - 2 ** 32 - 977
_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
_G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
      0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)


def _add(p, q):
    if p is None:
        return q
    if q is None:
        return p
    if p[0] == q[0] and (p[1] + q[1]) % _P == 0:
        return None
    if p == q:
        m = 3 * p[0] * p[0] * pow(2 * p[1], -1, _P) % _P
    else:
        m = (q[1] - p[1]) * pow(q[0] - p[0], -1, _P) % _P
    x = (m * m - p[0] - q[0]) % _P
    return x, (m * (p[0] - x) - p[1]) % _P


def _mul(k: int, p=_G):
    out = None
    while k:
        if k & 1:
            out = _add(out, p)
        p = _add(p, p)
        k >>= 1
    return out


def _rfc6979(d: int, h: bytes):
    """RFC 6979's deterministic nonces (HMAC-SHA256) for key d and digest h, as libsecp256k1 draws them."""
    x, z = d.to_bytes(32, "big"), (int.from_bytes(h, "big") % _N).to_bytes(32, "big")
    k, v = b"\x00" * 32, b"\x01" * 32
    k = hmac.new(k, v + b"\x00" + x + z, hashlib.sha256).digest()
    v = hmac.new(k, v, hashlib.sha256).digest()
    k = hmac.new(k, v + b"\x01" + x + z, hashlib.sha256).digest()
    v = hmac.new(k, v, hashlib.sha256).digest()
    while True:
        v = hmac.new(k, v, hashlib.sha256).digest()
        t = int.from_bytes(v, "big")
        if 1 <= t < _N:
            yield t
        k = hmac.new(k, v + b"\x00", hashlib.sha256).digest()
        v = hmac.new(k, v, hashlib.sha256).digest()


def sign_digest(digest: bytes, d: int) -> dict:
    """{"r", "s", "v"} of a 32-byte digest, s in the lower half and v 27 + the recovery id (eth_account's)."""
    if not 1 <= d < _N:
        raise ValueError("not a secp256k1 private key")
    e = int.from_bytes(digest, "big")
    for k in _rfc6979(d, digest):
        R = _mul(k)
        r = R[0] % _N
        if r == 0:
            continue
        s = pow(k, -1, _N) * (e + r * d) % _N
        if s == 0:
            continue
        rec = (R[1] & 1) | (2 if R[0] >= _N else 0)
        if s > _N // 2:
            s, rec = _N - s, rec ^ 1
        return {"r": hex(r), "s": hex(s), "v": 27 + rec}


def recover(digest: bytes, sig: dict):
    """The public key (x, y) that made sig over digest."""
    r, s, rec = int(sig["r"], 16), int(sig["s"], 16), int(sig["v"]) - 27
    x = r + (_N if rec & 2 else 0)
    y = pow((x ** 3 + 7) % _P, (_P + 1) // 4, _P)
    if (y & 1) != (rec & 1):
        y = _P - y
    e = int.from_bytes(digest, "big")
    ri = pow(r, -1, _N)
    return _add(_mul(s * ri % _N, (x, y)), _mul((-e * ri) % _N))


def address_of(pub) -> str:
    """The Ethereum address (lower case) of a public key."""
    return "0x" + keccak256(pub[0].to_bytes(32, "big") + pub[1].to_bytes(32, "big"))[-20:].hex()


# ---------------------------------------------------------------- Hyperliquid's L1 action

def action_hash(action, nonce: int, vault: str | None = None, expires_after: int | None = None) -> bytes:
    data = packb(action) + int(nonce).to_bytes(8, "big")
    data += b"\x00" if vault is None else b"\x01" + bytes.fromhex(vault[2:] if vault.startswith("0x") else vault)
    if expires_after is not None:
        data += b"\x00" + int(expires_after).to_bytes(8, "big")
    return keccak256(data)


def phantom_agent(h: bytes, mainnet: bool = MAINNET) -> dict:
    return {"source": "a" if mainnet else "b", "connectionId": h}


def _domain_separator() -> bytes:
    t = keccak256(b"EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)")
    return keccak256(t + keccak256(b"Exchange") + keccak256(b"1") + (1337).to_bytes(32, "big") + bytes(32))


def l1_digest(agent: dict) -> bytes:
    """EIP-712's digest of the phantom agent: domain Exchange, version 1, chain 1337, the zero contract."""
    t = keccak256(b"Agent(string source,bytes32 connectionId)")
    struct = keccak256(t + keccak256(agent["source"].encode()) + agent["connectionId"])
    return keccak256(b"\x19\x01" + _domain_separator() + struct)


def sign_l1_action(d: int, action, nonce: int, mainnet: bool = MAINNET, vault: str | None = None,
                   expires_after: int | None = None) -> dict:
    return sign_digest(l1_digest(phantom_agent(action_hash(action, nonce, vault, expires_after), mainnet)), d)


def float_to_wire(x) -> str:
    """The SDK's float_to_wire: at most 8 decimals, no trailing zeros; a value that would round raises."""
    rounded = f"{float(x):.8f}"
    if abs(float(rounded) - float(x)) >= 1e-12:
        raise ValueError(f"float_to_wire would round {x}")
    if rounded == "-0":
        rounded = "0"
    return f"{Decimal(rounded).normalize():f}"


def order_wire(asset: int, is_buy: bool, px, sz, reduce_only: bool, tif: str = "Ioc", cloid: str | None = None) -> dict:
    w = {"a": int(asset), "b": bool(is_buy), "p": float_to_wire(px), "s": float_to_wire(sz), "r": bool(reduce_only),
         "t": {"limit": {"tif": tif}}}
    if cloid is not None:
        w["c"] = cloid
    return w


def order_action(wires: list[dict]) -> dict:
    return {"type": "order", "orders": wires, "grouping": "na"}


def plan_action(orders: list[dict], assets: dict[str, int]) -> dict:
    """hl_dryrun.plan's orders as one order action (IOC limits, reduce-only where the plan says)."""
    return order_action([order_wire(assets[o["coin"]], o["side"] == "buy", o["limit_px"], o["size"], o["reduce_only"],
                                    o.get("tif", "Ioc")) for o in orders])


# ---------------------------------------------------------------- the owner's files

def read_env(path: Path = ENV_FILE) -> dict[str, str]:
    """KEY=VALUE lines (comments and blanks skipped, quotes stripped); {} without the file."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return {}
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip().removeprefix("export ").strip()] = v.strip().strip("'\"")
    return out


def ack_problem(path: Path = ACK_FILE, now_ms: int | None = None) -> str | None:
    """None when the ack file holds ACK_LINE and a line date=YYYY-MM-DD not after today, else why not."""
    try:
        lines = [x.strip() for x in Path(path).read_text(encoding="utf-8").splitlines()]
    except OSError:
        return f"no ack file {path}"
    if ACK_LINE not in lines:
        return f"the ack file lacks the line '{ACK_LINE}'"
    dates = [m.group(1) for m in (re.fullmatch(r"date=(\d{4}-\d{2}-\d{2})", x) for x in lines) if m]
    if not dates:
        return "the ack file lacks a line date=YYYY-MM-DD"
    try:
        day = datetime.strptime(dates[-1], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return f"the ack file's date {dates[-1]} is not a date"
    now = datetime.fromtimestamp((now_ms or time.time() * 1000) / 1000, timezone.utc)
    if day > now:
        return f"the ack file's date {dates[-1]} is in the future"
    return None


# ---------------------------------------------------------------- read only: the account against the book

def info(body: dict):
    req = urllib.request.Request(HL_API + "/info", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def account(address: str, fetch=info, now_ms: int | None = None) -> dict:
    """The account by its address: value, positions (signed units), their notional, the funding they paid since
    opened (Hyperliquid's cumFunding.sinceOpen), open orders and the last day's fills."""
    now_ms = now_ms or int(time.time() * 1000)
    cs = fetch({"type": "clearinghouseState", "user": address})
    pos, ntl, fund = {}, {}, {}
    for a in cs.get("assetPositions") or []:
        p = a.get("position") or {}
        u = float(p.get("szi") or 0)
        if u:
            pos[p["coin"]] = u
            ntl[p["coin"]] = abs(float(p.get("positionValue") or 0))
            fund[p["coin"]] = float((p.get("cumFunding") or {}).get("sinceOpen") or 0)
    orders = fetch({"type": "openOrders", "user": address}) or []
    fills = [f for f in fetch({"type": "userFills", "user": address}) or [] if int(f.get("time", 0)) > now_ms - DAY_MS]
    ms = cs.get("marginSummary") or {}
    return {"value": float(ms.get("accountValue") or 0), "positions": pos, "notional": ntl,
            "gross": sum(ntl.values()), "funding_since_open": fund, "funding_paid": sum(fund.values()),
            "open_orders": len(orders), "fills_24h": len(fills),
            "fees_24h": sum(float(f.get("fee") or 0) for f in fills)}


def mode_problem(address: str, fetch=info) -> str | None:
    """None when the account is in Manual mode (userAbstraction MODE_OK), else why not. A mode not read is a problem
    too: the value it would decide on cannot be trusted."""
    try:
        m = fetch({"type": "userAbstraction", "user": address})
    except Exception as e:  # noqa: BLE001
        return f"mode: the account's mode {MODE_UNREAD} ({type(e).__name__})"
    if m != MODE_OK:
        return (f"mode: the account is in mode {m!r}, not Manual: its value cannot be read, so nothing is traded and "
                "no stop is judged; set it back to Manual in Hyperliquid's app")
    return None


def agent_warning(address: str, fetch=info, now_ms: int | None = None) -> str | None:
    """A line when the account's API wallets (extraAgents) all expire within AGENT_WARN_DAYS or have expired, else
    None (also when they cannot be read: the hourly read carries on). The account has one API wallet ("API HL"), so
    the latest validUntil is its."""
    now_ms = now_ms or int(time.time() * 1000)
    try:
        agents = fetch({"type": "extraAgents", "user": address}) or []
    except Exception:  # noqa: BLE001
        return None
    until = max((int(a.get("validUntil") or 0) for a in agents if isinstance(a, dict)), default=0)
    if until <= now_ms:
        return "Keine gültige API-Wallet mehr: Pythia kann weder handeln noch schließen. Neue API-Wallet anlegen."
    days = (until - now_ms) / DAY_MS
    if days <= AGENT_WARN_DAYS:
        day = datetime.fromtimestamp(until / 1000, timezone.utc).strftime("%d.%m.%Y")
        return f"Die API-Wallet läuft in {days:.0f} Tagen ab ({day}); rechtzeitig eine neue anlegen."
    return None


def utc_day(ms: int | float) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")


def book_problem(book: dict, now_ms: int) -> str | None:
    """None when the paper book ran today (UTC, its state's last_run_ms), else why: the send would trade on an older
    target (2026-12-01 the paper job ran two hours late behind a lock)."""
    ms = book.get("last_run_ms")
    if not ms:
        return "book: the paper book has no run time (state.json last_run_ms): nothing new sent"
    if utc_day(int(ms)) != utc_day(now_ms):
        return f"book: the paper book last ran on {utc_day(int(ms))}, not today: nothing new sent"
    return None


def key_file(env: dict) -> Path | None:
    """The API wallet's key file named in the env file; inside a job's container the same file name under HL_DIR."""
    k = env.get(KEY_FILE_VAR)
    if not k:
        return None
    p = Path(k)
    return p if p.is_file() or not (HL_DIR / p.name).is_file() else HL_DIR / p.name


def book_dir(env: dict) -> Path:
    """The paper book this account follows: HL_LIVE_BOOK in the env file, one of BOOKS, default m4_hl_small."""
    name = (env.get(BOOK_VAR) or "m4_hl_small").strip()
    if name not in BOOKS:
        raise ValueError(f"{BOOK_VAR}={name!r} is not one of {', '.join(BOOKS)}")
    return BOOK_DIR if name == "m4_hl_small" else WRITE_ROOT / "paper" / name


def pilot_usd(folder: Path, path: Path = PILOT_FILE, now_ms: int | None = None) -> float | None:
    """The owner's pilot allocation (way 1, past K1): /etc/pythia/hl-pilot.ack, written by the owner, with the line
    ACK_LINE, `book: <name>` naming this folder's book, `usd: <amount>` (at most PILOT_MAX_USD) and a date line
    (YYYY-MM-DD, not in the future). None when any of it is missing."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return None
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    if ACK_LINE not in lines:
        return None
    kv = {}
    for x in lines:
        if ":" in x:
            k, _, v = x.partition(":")
            kv[k.strip().lower()] = v.strip()
    if kv.get("book") != Path(folder).name:
        return None
    days = [x for x in lines if re.fullmatch(r"\d{4}-\d{2}-\d{2}", x)]
    now = datetime.fromtimestamp((now_ms or int(time.time() * 1000)) / 1000, timezone.utc).strftime("%Y-%m-%d")
    if not days or max(days) > now:
        return None
    try:
        usd = float(kv.get("usd", ""))
    except ValueError:
        return None
    return min(usd, PILOT_MAX_USD) if usd > 0 else None


def allocation_usd(folder: Path, pilot: Path = PILOT_FILE) -> float | None:
    """The USD this book may trade on: the capital allocator's (lab.ops.capital, K1) live/allocation.json, else the
    owner's pilot ack; None without either."""
    try:
        v = float(json.loads((Path(folder) / "live" / "allocation.json").read_text(encoding="utf-8")).get("usd"))
        if v == v:
            return v
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return pilot_usd(folder, pilot)


def book_targets(book: dict, value: float, alloc: float | None = None) -> dict[str, float]:
    """The paper book's positions (after today's fill) scaled from its equity to the live account's value, at most
    the allocator's allocation when one is given."""
    eq = float(book.get("equity_usd") or 0)
    base = hx.sizing_equity(value if alloc is None else min(value, alloc))
    scale = base / eq if eq > 0 else 0.0
    return {c: float(u) * scale for c, u in (book.get("units") or {}).items()}


def drift(positions: dict[str, float], targets: dict[str, float], mids: dict[str, float], value: float) -> float:
    """Half the sum of |live weight - target weight| over every coin either holds."""
    if not value > 0:
        return 0.0
    coins = set(positions) | set(targets)
    return 0.5 * sum(abs(positions.get(c, 0.0) - targets.get(c, 0.0)) * mids.get(c, 0.0) for c in coins) / value


def reconcile(env: dict, book: dict, mids: dict[str, float], fetch=info, now_ms: int | None = None,
              alloc: float | None = None) -> dict | None:
    """Read only: the live account against the paper book's targets; None without the address (nothing done)."""
    addr = env.get(ADDRESS_VAR)
    if not addr:
        return None
    acc = account(addr, fetch, now_ms)
    tgt = book_targets(book, acc["value"], alloc)
    return {**acc, "targets": tgt, "drift": drift(acc["positions"], tgt, mids, acc["value"]),
            "missing": sorted(c for c in tgt if c not in acc["positions"]),
            "extra": sorted(c for c in acc["positions"] if c not in tgt)}


# ---------------------------------------------------------------- the send path, behind every gate

def gates(env: dict, ack: str | None, acc: dict | None, target_gross: float, live: dict, flat: bool,
          alloc: float | None = 1.0, mode: str | None = None) -> list[str]:
    """Every reason not to send (empty: send). acc None: the account could not be read. alloc: the capital
    allocator's USD for this book (None or 0: refused). mode: mode_problem's reason; then no gate that reads the
    account's value is judged, only the ones that do not (a stop already set, GO_FLAT)."""
    out = []
    if alloc is None or not alloc > 0:
        out.append("allocation: the capital allocator (lab.ops.capital) gives this book no money (live/allocation.json)")
    if not env.get(ADDRESS_VAR):
        out.append(f"env: {ADDRESS_VAR} is not set in {ENV_FILE}")
    key = key_file(env)
    if not key:
        out.append(f"env: {KEY_FILE_VAR} is not set in {ENV_FILE}")
    elif not key.is_file():
        out.append(f"env: {KEY_FILE_VAR} names no file")
    if ack:
        out.append(f"ack: {ack}")
    if mode:
        out.append(mode)
        if live.get("stopped"):
            out.append("stop: stopped for good (live/state.json; only the owner clears it)")
        if flat:
            out.append(f"flat: {hx.FLAT_FILE} is set")
        return out
    if acc is None:
        out.append("account: not read")
        return out
    v = acc["value"]
    if not 0 < v <= MAX_ACCOUNT_USD:
        out.append(f"account: value {v:.2f} USD is not in (0, {MAX_ACCOUNT_USD:.0f}] USD")
    if v > 0 and (acc["gross"] > MAX_GROSS * v + 1e-9 or target_gross > MAX_GROSS * v + 1e-9):
        out.append(f"gross: held {acc['gross']:.2f} or target {target_gross:.2f} USD above {MAX_GROSS:.0f}x "
                   f"the value {v:.2f} USD")
    start = stop_base(live)
    if live.get("stopped"):
        out.append("stop: stopped for good (live/state.json; only the owner clears it)")
    elif start and v <= start * (1 - STOP_DRAWDOWN):
        out.append(f"stop: the value {v:.2f} USD is at or below {1 - STOP_DRAWDOWN:.0%} of the start {start:.2f} USD")
    if flat:
        out.append(f"flat: {hx.FLAT_FILE} is set")
    return out


def refusal_card(why: list[str]):
    from ..ops import notify
    return notify.Card("⛔", "M4 live (Hyperliquid): nothing sent", f"{len(why)} gate(s) refused the send",
                       [notify.Line(w) for w in why], footer="lab.paper.hl_live")


def post_card(c, card=None, urgent: bool = False) -> None:
    """A card to the owner: Telegram (category "trades") and Discord (#konten and a DM, the real-money fills' route).
    Quiet hours hold the Telegram post back; Discord gets it anyway, so the record there is complete. `card(c)`
    replaces both (tests). Never raises: a failed post never stops the executor."""
    if card is not None:
        card(c)
        return
    try:
        from ..ops import notify
        res = notify.send("trades", c, urgent=urgent, discord="fills")
        if res.get("reason") == "quiet":
            notify.send_discord("fills", [c])
    except Exception as e:  # noqa: BLE001
        print(f"card not posted: {type(e).__name__}", file=sys.stderr)


def _usd(x: float) -> str:
    return f"{x:+.2f}".replace("-0.00", "+0.00")


def answer_ok(answer) -> bool:
    """Hyperliquid took the action (it may still have filled none of its orders: see each order's status)."""
    return isinstance(answer, dict) and answer.get("status") == "ok"


def order_lines(orders: list[dict], answer) -> tuple[list, int, int]:
    """One card line per order from the exchange's answer: (lines, filled in full, filled in part). An IOC order
    that matched only some of its size is a part fill: its rest is cancelled, not left in the book."""
    from ..ops import notify
    statuses = []
    if isinstance(answer, dict) and isinstance(answer.get("response"), dict):
        statuses = (answer["response"].get("data") or {}).get("statuses") or []
    lines, full, part = [], 0, 0
    for i, o in enumerate(orders):
        s = statuses[i] if i < len(statuses) else {}
        f = s.get("filled") if isinstance(s, dict) else None
        side = "Kauf" if o.get("side") == "buy" else "Verkauf"
        tag = " (reduziert)" if o.get("reduce_only") else ""
        if f:
            try:
                short = float(f.get("totalSz") or 0) < float(o.get("size") or 0) - 1e-12
            except (TypeError, ValueError):
                short = False
            if short:
                part += 1
                lines.append(notify.Line(f"{side} nur {f.get('totalSz')} von {o.get('size')} zu {f.get('avgPx')}{tag}",
                                         o["coin"]))
            else:
                full += 1
                lines.append(notify.Line(f"{side} {f.get('totalSz')} zu {f.get('avgPx')}{tag}", o["coin"]))
        elif isinstance(s, dict) and s.get("resting"):
            lines.append(notify.Line(f"{side} {o.get('size')} offen im Buch{tag}", o["coin"]))
        else:
            err = s.get("error") if isinstance(s, dict) else s
            lines.append(notify.Line(f"{side} {o.get('size')}{tag} nicht ausgeführt: {str(err)[:80]}", o["coin"]))
    return lines, full, part


def sent_card(orders: list[dict], answer, value: float, live: dict):
    """The daily card after a send: each order with its fill, the account against the first send's start. An
    action the exchange refused as a whole says so with its answer."""
    from ..ops import notify
    lines, full, part = order_lines(orders, answer)
    start = stop_base(live)
    since = f", seit Start {_usd(value - start)} USD ({(value / start - 1):+.2%})" if start else ""
    if not isinstance(answer, dict) or answer.get("status", "ok") != "ok":
        said = answer.get("response", answer) if isinstance(answer, dict) else answer
        return notify.Card("⚠️", "Hyperliquid live: Sendung abgelehnt",
                           f"Hyperliquid hat nichts angenommen: {str(said)[:160]}; Konto {value:.2f} USD",
                           lines, footer="lab.paper.hl_live")
    ok = full == len(orders)
    teil = f", {part} nur teilweise" if part else ""
    return notify.Card("📈" if ok else "⚠️", "Hyperliquid live: umgeschichtet",
                       f"{full} von {len(orders)} Orders gefüllt{teil}, Konto {value:.2f} USD{since}",
                       lines, footer="lab.paper.hl_live")


def no_answer_card(orders: list[dict], error: str, fills: list[dict] | None, value: float, close: bool = False):
    """The post raised (a timeout, a dropped connection): the orders may or may not have reached the exchange. The
    account's fills since just before the send say what did; None when those could not be read either."""
    from ..ops import notify
    if fills is None:
        lines = [notify.Line("Fills nicht lesbar: bitte im Hyperliquid-Konto nachsehen")]
        got = "unbekannt"
    else:
        by = {}
        for f in fills:
            c = by.setdefault(f.get("coin"), [0.0, 0.0, f.get("side")])
            c[0] += float(f.get("sz") or 0)
            c[1] += float(f.get("sz") or 0) * float(f.get("px") or 0)
        lines = [notify.Line(f"{'Kauf' if s == 'B' else 'Verkauf'} {sz:g} zu {px / sz:.6g}", coin)
                 for coin, (sz, px, s) in sorted(by.items()) if sz]
        got = f"{len(by)} Münze(n) mit Fills"
    what = "Notfall-Schließung" if close else "Sendung"
    return notify.Card("⚠️", f"Hyperliquid live: {what} ohne Antwort",
                       f"{len(orders)} Order(s) gesendet, keine Antwort ({error[:80]}); gefunden: {got}; "
                       f"Konto {value:.2f} USD", lines, footer="lab.paper.hl_live")


def quiet_day_card(value: float, live: dict):
    """The daily card when the account already matches the book: nothing traded."""
    from ..ops import notify
    start = stop_base(live)
    since = f", seit Start {_usd(value - start)} USD ({(value / start - 1):+.2%})" if start else ""
    return notify.Card("📊", "Hyperliquid live: nichts zu tun",
                       f"Konto passt schon zum Plan, {value:.2f} USD{since}", [], footer="lab.paper.hl_live")


def log_line(folder: Path, event: str, **kw) -> dict:
    row = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event, **kw}
    (folder / "live").mkdir(parents=True, exist_ok=True)
    with (folder / "live" / "log.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
    return row


def exchange(payload: dict):
    req = urllib.request.Request(HL_API + "/exchange", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


@contextlib.contextmanager
def send_lock(folder: Path):
    """An exclusive flock on <book>/live/send.lock around one send: a second send of the same book at the same time
    (a start by hand beside the job, the hourly watch's close beside the daily send) finds it busy and sends nothing.
    Yields True when held. Without fcntl (Windows) it always yields True; the jobs run on Linux."""
    if fcntl is None:
        yield True
        return
    p = Path(folder) / "live" / LOCK_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(p, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def send(folder: Path = BOOK_DIR, env_file: Path = ENV_FILE, ack_file: Path = ACK_FILE, fetch=info, post=exchange,
         card=None, now_ms: int | None = None, once_a_day: bool = False) -> dict:
    """The gated send: the live positions to the paper book's targets through hl_dryrun.plan, signed and posted.
    Any gate that fails: nothing read from the key file, nothing signed or sent, a log line and a card (with
    once_a_day, as the hourly watch calls it, the same refusal only once a UTC day). One send of a book at a time
    (send_lock)."""
    folder = Path(folder)
    with send_lock(folder) as held:
        if not held:
            why = ["busy: another send of this book is running"]
            log_line(folder, "busy", why=why)
            return {"sent": False, "why": why}
        return _send(folder, env_file, ack_file, fetch, post, card, now_ms, once_a_day)


def _post_orders(env: dict, orders: list[dict], assets: dict[str, int], live: dict, now_ms: int, post, fetch):
    """The orders signed with the API wallet's key (read here, after every gate, never printed) and posted:
    (nonce, answer, error, fills). When the post raises, answer is None, error says why, and fills are the account's
    fills since just before the send (None when those cannot be read either): they show what reached the exchange."""
    d = int(key_file(env).read_text(encoding="utf-8").strip().removeprefix("0x"), 16)
    nonce = max(now_ms, int(live.get("last_nonce") or 0) + 1)
    action = plan_action(orders, assets)
    sig = sign_l1_action(d, action, nonce)
    del d
    try:
        answer, error = post({"action": action, "nonce": nonce, "signature": sig, "vaultAddress": None,
                              "expiresAfter": None}), None
    except Exception as e:  # noqa: BLE001 - the orders may have landed: look, do not crash
        answer, error = None, f"{type(e).__name__}: {e}"
    fills = None
    if error:
        try:
            fills = [f for f in fetch({"type": "userFillsByTime", "user": env[ADDRESS_VAR],
                                       "startTime": now_ms - FILLS_BACK_MS}) or [] if isinstance(f, dict)]
        except Exception:  # noqa: BLE001
            fills = None
    return nonce, answer, error, fills


def _save(sf: Path, live: dict) -> None:
    sf.parent.mkdir(parents=True, exist_ok=True)
    sf.write_text(json.dumps(live, indent=2))


def _send(folder: Path, env_file: Path, ack_file: Path, fetch, post, card, now_ms: int | None,
          once_a_day: bool) -> dict:
    now_ms = now_ms or int(time.time() * 1000)
    sf = folder / "live" / "state.json"
    live = json.loads(sf.read_text()) if sf.exists() else {}
    live["send_ms"] = now_ms                         # the hourly watch's drift waits for this after a paper run
    env = read_env(env_file)
    book = json.loads((folder / "state.json").read_text()) if (folder / "state.json").exists() else {}
    acc, plan, assets, mids, dec, why, mode = None, None, {}, {}, {}, [], None
    if env.get(ADDRESS_VAR):
        try:
            meta, ctxs = fetch({"type": "metaAndAssetCtxs"})
            uni = meta.get("universe") or []
            assets = {u["name"]: i for i, u in enumerate(uni)}
            mids = {u["name"]: float(c.get("midPx") or c.get("markPx")) for u, c in zip(uni, ctxs)
                    if not u.get("isDelisted") and (c.get("midPx") or c.get("markPx"))}
            dec = {u["name"]: int(u.get("szDecimals", 0)) for u in uni}
            acc = account(env[ADDRESS_VAR], fetch, now_ms)
        except Exception as e:  # noqa: BLE001 - an unread account is a refusal, not a crash
            why.append(f"account: {type(e).__name__}: {e}")
        if acc is not None:
            mode = mode_problem(env[ADDRESS_VAR], fetch)
    alloc = allocation_usd(folder)
    valued = acc is not None and not mode           # the account's value can be trusted
    tgt = book_targets(book, acc["value"], alloc) if valued else {}
    tgross = sum(abs(u) * mids.get(c, float("inf")) for c, u in tgt.items())
    if valued:
        day_problem = day_loss(folder, live, acc["value"], now_ms)
        if day_problem:
            why.append(day_problem)
    flat = hx.flat_switch(folder) or hx.flat_switch(folder / "live")      # the book's switch, or the live one only
    why += gates(env, ack_problem(ack_file, now_ms), acc, tgross, live, flat, alloc, mode)
    if valued:
        stale = book_problem(book, now_ms)
        if stale:
            why.append(stale)
    if acc and not why:
        start = float(stop_base(live) or acc["value"])
        plan = hx.plan(acc["positions"], tgt, mids, dec, acc["value"], start, flat=flat,
                       stopped=bool(live.get("stopped")))
        if plan["mode"] != "trade":
            why.append(f"plan: {plan['mode']}: {plan['why']}")
        elif any(o["coin"] not in assets for o in plan["orders"]):
            why.append("plan: an order for a coin Hyperliquid does not list")
    if valued and stop_base(live) and acc["value"] <= stop_base(live) * (1 - STOP_DRAWDOWN):
        live["stopped"] = True
    # A stop, a GO_FLAT or the day's loss do not only block new orders: when every other gate holds (env, key, ack,
    # account read), the open positions are closed for real, reduce-only. A stale paper book or an account in the wrong
    # mode does not hold a close back (a close needs neither a target nor the value), but neither starts one.
    closing = (acc is not None and acc["positions"] and any(w.startswith(CLOSE_REASONS) for w in why)
               and all(w.startswith(CLOSE_REASONS + SOFT_REASONS) for w in why))
    if why and closing:
        base = float(stop_base(live) or 0) or (acc["value"] if valued else 0.0)
        start = min(base, MAX_ACCOUNT_USD) if base > 0 else MAX_ACCOUNT_USD
        close = hx.plan(acc["positions"], {}, mids, dec, acc["value"], start, flat=True)
        orders = [o for o in close["orders"] if o.get("reduce_only") and o["coin"] in assets]
        if orders:
            nonce, answer, error, fills = _post_orders(env, orders, assets, live, now_ms, post, fetch)
            first = acc["value"] if valued else None
            live.update(start_usd=live.get("start_usd") or first,
                        start_ms=live.get("start_ms") or (now_ms if first else None),
                        last_nonce=nonce, stopped=bool(live.get("stopped")))
            _save(sf, live)
            if error:
                log_line(folder, "close_error", why=why, orders=len(orders), nonce=nonce, value=acc["value"],
                         error=error, fills=fills)
                post_card(no_answer_card(orders, error, fills, acc["value"], close=True), card, urgent=True)
                return {"sent": True, "closed": True, "orders": len(orders), "why": why, "answer": None,
                        "error": error}
            log_line(folder, "closed", why=why, orders=len(orders), nonce=nonce, value=acc["value"], answer=answer)
            post_card(close_card(why, orders, answer, acc["value"]), card, urgent=True)
            return {"sent": True, "closed": True, "orders": len(orders), "why": why, "answer": answer}
    if why:
        log_line(folder, "refused", why=why)
        kinds = "|".join(sorted({w.split(":", 1)[0] for w in why}))
        seen = {"day": utc_day(now_ms), "why": kinds}
        if not (once_a_day and live.get("refused") == seen):
            post_card(refusal_card(why), card, urgent=bool(mode))
        if once_a_day:
            live["refused"] = seen
        if live:
            _save(sf, live)
        return {"sent": False, "why": why}
    if not plan["orders"]:
        log_line(folder, "nothing to send", value=acc["value"])
        if live:
            _save(sf, live)
        post_card(quiet_day_card(acc["value"], live), card)
        return {"sent": False, "why": [], "orders": 0}
    nonce, answer, error, fills = _post_orders(env, plan["orders"], assets, live, now_ms, post, fetch)
    live.update(start_usd=live.get("start_usd") or acc["value"], start_ms=live.get("start_ms") or now_ms,
                last_nonce=nonce, stopped=bool(live.get("stopped")))
    _save(sf, live)
    if error:
        log_line(folder, "send_error", orders=len(plan["orders"]), nonce=nonce, value=acc["value"], error=error,
                 fills=fills)
        post_card(no_answer_card(plan["orders"], error, fills, acc["value"]), card, urgent=True)
        return {"sent": True, "orders": len(plan["orders"]), "answer": None, "error": error}
    if not answer_ok(answer):
        log_line(folder, "rejected", orders=len(plan["orders"]), nonce=nonce, value=acc["value"], answer=answer)
        post_card(sent_card(plan["orders"], answer, acc["value"], live), card, urgent=True)
        return {"sent": False, "why": [f"exchange: {str(answer)[:200]}"], "answer": answer}
    log_line(folder, "sent", orders=len(plan["orders"]), nonce=nonce, value=acc["value"], answer=answer)
    post_card(sent_card(plan["orders"], answer, acc["value"], live), card)
    return {"sent": True, "orders": len(plan["orders"]), "answer": answer}


def flows_since(since_ms: int | None, path: Path | None = None) -> float:
    """The USD Pythia moved in (+) or out (-) of the account since `since_ms` (FLOWS_FILE); 0 without the file."""
    if not since_ms:
        return 0.0
    try:
        text = Path(path or FLOWS_FILE).read_text(encoding="utf-8")
    except OSError:
        return 0.0
    total = 0.0
    for line in text.splitlines():
        try:
            row = json.loads(line)
            if int(row["ts_ms"]) >= since_ms:
                total += float(row["usd"])
        except (ValueError, KeyError, TypeError):
            continue
    return total


def stop_base(live: dict, flows=flows_since) -> float | None:
    """The stop's start: the first send's value plus what Pythia moved since (a move into HLP lowers it)."""
    start = live.get("start_usd")
    if not start:
        return None
    return float(start) + flows(live.get("start_ms"))


def day_loss(folder: Path, live: dict, value: float, now_ms: int, flows=flows_since) -> str | None:
    """The UTC day's loss: the first value seen on a day is its start; at DAY_LOSS below it, GO_FLAT is set in the
    live folder (only the owner removes it) and the reason is returned. Updates `live` in place."""
    today = datetime.fromtimestamp(now_ms / 1000, timezone.utc).strftime("%Y-%m-%d")
    if live.get("day") != today or not live.get("day_start_usd"):
        live["day"], live["day_start_usd"], live["day_start_ms"] = today, value, now_ms
        return None
    start = float(live["day_start_usd"]) + flows(live.get("day_start_ms"))
    if start > 0 and value <= start * (1 - DAY_LOSS):
        f = Path(folder) / "live" / hx.FLAT_FILE
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(f"set by the day's loss limit on {today}: {value:.2f} USD from {start:.2f} USD\n")
        return f"day: the value {value:.2f} USD is {DAY_LOSS:.0%} or more below the day's start {start:.2f} USD (GO_FLAT set)"
    return None


def close_card(why: list[str], orders: list[dict], answer, value: float):
    """The close's card: why, then each reduce-only order with what it filled. A close that left something open says
    so in its summary: the hourly watch tries again."""
    from ..ops import notify
    lines, full, part = order_lines(orders, answer)
    left = ("" if full == len(orders) else
            f", {len(orders) - full} nicht ganz geschlossen (nächster Versuch in einer Stunde)")
    return notify.Card("🛑", "M4 live (Hyperliquid): positions closed",
                       f"{len(orders)} reduce-only order(s), account {value:.2f} USD{left}",
                       [notify.Line(w) for w in why] + lines, footer="lab.paper.hl_live")


def watch(env: dict, folder: Path, fetch=info, now_ms: int | None = None, card=None) -> dict:
    """The hourly read: reconcile the account, and when the stop, the day's loss or a GO_FLAT applies while positions
    are open, the gated send (which then closes them). Nothing is read from the key otherwise. Short of that, a
    warning card (watch_warnings) once a UTC day per kind; a calm hour posts nothing.

    An account not in Manual mode (mode_problem): its value is not judged at all (no day's start, no stop), an urgent
    card once a UTC day, and a close only for a stop already set or a GO_FLAT. Once a UTC day the API wallet's expiry
    (agent_warning)."""
    now_ms = now_ms or int(time.time() * 1000)
    meta, ctxs = fetch({"type": "metaAndAssetCtxs"})
    mids = {u["name"]: float(c.get("midPx") or c.get("markPx") or 0) for u, c in zip(meta.get("universe") or [], ctxs)}
    book = json.loads((folder / "state.json").read_text()) if (folder / "state.json").exists() else {}
    rec = reconcile(env, book, mids, fetch, now_ms, alloc=allocation_usd(folder))
    (folder / "live").mkdir(parents=True, exist_ok=True)
    (folder / "live" / "reconcile.json").write_text(json.dumps(rec, indent=2))
    out = {"value": rec["value"], "drift": rec["drift"], "positions": len(rec["positions"])}
    sf = folder / "live" / "state.json"
    live = json.loads(sf.read_text()) if sf.exists() else {}
    today = utc_day(now_ms)
    mode = mode_problem(env[ADDRESS_VAR], fetch)
    flat = hx.flat_switch(folder) or hx.flat_switch(folder / "live")
    if mode:
        out["mode"] = mode
        if rec["positions"] and (live.get("stopped") or flat):
            out["send"] = send(folder, fetch=fetch, card=card, now_ms=now_ms, once_a_day=True)
            return out
        unread = MODE_UNREAD in mode
        warn = [("mode", "Kontomodus nicht lesbar: Pythia prüft in dieser Stunde keinen Stopp." if unread else
                 "Konto steht nicht auf Manual: Pythia kann den Kontowert nicht lesen, handelt nicht und prüft keinen "
                 "Stopp. In der Hyperliquid-App auf Manual zurückstellen.")]
    else:
        breach = day_loss(folder, live, rec["value"], now_ms)
        _save(sf, live)
        start = stop_base(live)
        stopped = bool(live.get("stopped")) or bool(start and rec["value"] <= start * (1 - STOP_DRAWDOWN))
        if rec["positions"] and (breach or stopped or flat):
            out["send"] = send(folder, fetch=fetch, card=card, now_ms=now_ms, once_a_day=True)
            return out
        # The paper book ran after the last send (06:15 before 06:40): its new targets are not sent yet, so a drift
        # from them is the day's rebalance, not a fault.
        pending = int(book.get("last_run_ms") or 0) > int(live.get("send_ms") or 0)
        warn = watch_warnings(rec, live, start, book_pending=pending)
    if live.get("agent_day") != today:
        live["agent_day"] = today
        a = agent_warning(env[ADDRESS_VAR], fetch, now_ms)
        if a:
            warn.append(("agent", a))
    told = (live.get("warned") or {}).get(today) or []
    new = [w for w in warn if w[0] not in told]
    if new:
        live["warned"] = {today: told + [k for k, _ in new]}           # once a UTC day per kind, not every hour
        urgent = bool(mode) and MODE_UNREAD not in mode and any(k == "mode" for k, _ in new)
        post_card(warning_card([t for _, t in new], rec["value"]), card, urgent=urgent)
        out["warned"] = [k for k, _ in new]
    _save(sf, live)
    return out


WATCH_DRIFT = 0.25          # live positions this far from the plan between two sends: worth a look


def watch_warnings(rec: dict, live: dict, start: float | None, book_pending: bool = False) -> list[tuple[str, str]]:
    """What the hourly read reports without acting: (kind, text). Half the day's loss limit, three quarters of the
    way to the stop, a large drift from the plan (not while the paper book's new targets wait for the day's send) or
    orders left open. Empty when all is calm."""
    out, v = [], rec["value"]
    if not rec.get("positions"):
        return out
    day0 = float(live.get("day_start_usd") or 0) + flows_since(live.get("day_start_ms"))
    if day0 > 0 and v <= day0 * (1 - DAY_LOSS / 2):
        out.append(("day", f"Heute {v / day0 - 1:+.1%} (Grenze {-DAY_LOSS:.0%}, dann schließt Pythia alles)"))
    if start and v <= start * (1 - STOP_DRAWDOWN * 0.75):
        out.append(("stop", f"Seit Start {v / start - 1:+.1%} (Stopp bei {-STOP_DRAWDOWN:.0%})"))
    if rec.get("drift", 0) > WATCH_DRIFT and not book_pending:
        out.append(("drift", f"Positionen weichen {rec['drift']:.0%} vom Plan ab"))
    if rec.get("open_orders"):
        out.append(("orders", f"{rec['open_orders']} Order(s) hängen offen im Buch"))
    return out


def warning_card(texts: list[str], value: float):
    from ..ops import notify
    return notify.Card("⚠️", "Hyperliquid live: auffällig", f"Konto {value:.2f} USD, nur ein Hinweis, Pythia schließt noch nichts",
                       [notify.Line(t) for t in texts], footer="lab.paper.hl_live")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not ENV_FILE.exists():
        print(f"no {ENV_FILE}: the owner has not set the executor up, nothing to do")
        return 0
    env = read_env()
    try:
        folder = book_dir(env)
    except ValueError as e:
        print(str(e))
        return 1
    if "--send" in argv:
        res = send(folder)
        print(json.dumps(res))
        if res.get("error"):                         # sent without an answer: the job's alert too
            return 1
        return 0 if res.get("sent") or not res.get("why") else 1
    if not env.get(ADDRESS_VAR):
        print(f"no {ADDRESS_VAR} in {ENV_FILE}: nothing to do")
        return 0
    if "--watch" in argv:
        print(json.dumps(watch(env, folder), default=str))
        return 0
    meta, ctxs = info({"type": "metaAndAssetCtxs"})
    mids = {u["name"]: float(c.get("midPx") or c.get("markPx") or 0) for u, c in zip(meta.get("universe") or [], ctxs)}
    book = json.loads((folder / "state.json").read_text()) if (folder / "state.json").exists() else {}
    rec = reconcile(env, book, mids, alloc=allocation_usd(folder))
    (folder / "live").mkdir(parents=True, exist_ok=True)
    (folder / "live" / "reconcile.json").write_text(json.dumps(rec, indent=2))
    print(json.dumps({k: rec[k] for k in ("value", "gross", "drift", "funding_paid", "open_orders", "fills_24h",
                                          "missing", "extra")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
