"""HLP with real money: the API wallet moves USDC between the owner's Hyperliquid account and HLP (vaultTransfer).

    python -m lab.paper.hlp_live              one run (the job hlp-live: daily 00:50 UTC, after paper-hlp)
    python -m lab.paper.hlp_live --dry-run    read and print the plan, sign and send nothing

Nothing happens without the owner's setup in /etc/pythia/hl-live (mounted read-only at HL_LIVE_DIR):
  hl-live.env   HL_LIVE_ADDRESS (the master account) and HL_LIVE_AGENT_KEY_FILE (the API wallet's key), as hl_live
  hlp.ack       the owner's own file: the line "I accept that I can lose all of it", date=YYYY-MM-DD, usd: <amount>
This module writes nothing there and never reads /etc/pythia/hl-wallet.

The target in HLP:
  0 when the ack is missing or broken, when the paper book lab.paper.hlp (H2, results/hlp_h2_prereg.md) is not
    `in` (a withdrawal rule held), or when <data>/paper/hlp/GO_FLAT exists;
  else the ack's usd, at most MAX_USD, and before FULL_FROM (H2's judging day) at most TEST_USD: the 10 USD round
    trip that shows the API wallet may sign vaultTransfer at all.
Deposit (target - equity) only from what the perp account holds above the pilot's allocation (hl-pilot.ack, read
only; 120 USD when unreadable) plus PILOT_BUFFER, and at most its withdrawable; nothing below MIN_TRANSFER. Withdraw
(equity - target) once HLP's lock-up (4 days after this module's last deposit) has passed. usd in the action is
micro USD (1,000,000 = 1 USD, as the SDK's example). State and log in <data>/paper/hlp/live/. Every
transfer that succeeded is appended to <data>/live/flows.jsonl ({"ts_ms", "usd": -X into HLP, +X back, "by"}), which
hl_live counts into its stop and day-loss start, so the pilot never reads a transfer as a loss.
"""

from __future__ import annotations

import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import hl_live as hl
from ..data import WRITE_ROOT

HLP = "0xdfc24b077bc1425ad1dea75bcb6f8158e10df303"
ACK_NAME = "hlp.ack"
MAX_USD = 100.0                 # never more in HLP without a code change
TEST_USD = 10.0
FULL_FROM = "2026-12-16"        # H2's judging day (results/hlp_h2_prereg.md)
MIN_TRANSFER = 5.0
PILOT_BUFFER = 5.0
LOCKUP_MS = 4 * 86_400_000
MICRO = 1_000_000


def ack_usd(path: Path, now_ms: int) -> tuple[float | None, str | None]:
    why = hl.ack_problem(path, now_ms)
    if why:
        return None, why
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        k, _, v = line.partition(":")
        if k.strip().lower() == "usd":
            try:
                x = float(v)
            except ValueError:
                return None, f"{path}: usd is not a number"
            return (x, None) if x >= 0 else (None, f"{path}: usd below 0")
    return None, f"{path}: no line usd: <amount>"


def target(ack: float | None, paper_status: str | None, flat: bool, today: str) -> tuple[float, str]:
    if ack is None:
        return 0.0, "no valid hlp.ack"
    if flat:
        return 0.0, "GO_FLAT in paper/hlp"
    if paper_status != "in":
        return 0.0, f"the paper book is {paper_status or 'missing'}"
    cap = MAX_USD if today >= FULL_FROM else TEST_USD
    return min(ack, cap), "test round trip" if today < FULL_FROM else "full"


def pilot_reserve(env: dict, pilot_file: Path, now_ms: int) -> float:
    book = env.get(hl.BOOK_VAR) or "m4_hl_5x5"
    usd = hl.pilot_usd(Path(book), pilot_file, now_ms)
    return usd if usd is not None else hl.PILOT_MAX_USD


def plan(tgt: float, equity: float, value: float, withdrawable: float, reserve: float, last_dep_ms: int | None,
         now_ms: int) -> tuple[str, float, str]:
    """('deposit' | 'withdraw' | 'hold', usd, why)."""
    if tgt > equity + 1:
        room = min(tgt - equity, value - reserve - PILOT_BUFFER, withdrawable)
        room = math.floor(room * 100) / 100
        if room < MIN_TRANSFER:
            return "hold", 0.0, (f"wants {tgt - equity:.2f} USD more, but the account holds only {value:.2f} USD with "
                                 f"{reserve:.2f} for the pilot and {PILOT_BUFFER:g} buffer")
        return "deposit", room, f"to {tgt:.2f} USD"
    if equity > tgt + 1:
        if last_dep_ms and now_ms < last_dep_ms + LOCKUP_MS:
            left = (last_dep_ms + LOCKUP_MS - now_ms) / 3_600_000
            return "hold", 0.0, f"lock-up, {left:.0f} h left"
        amt = equity if tgt == 0 else equity - tgt
        return "withdraw", math.floor(amt * 100) / 100, f"to {tgt:.2f} USD"
    return "hold", 0.0, "at target"


def action(kind: str, usd: float) -> dict:
    return {"type": "vaultTransfer", "vaultAddress": HLP, "isDeposit": kind == "deposit", "usd": int(round(usd * MICRO))}


def vault_equity(address: str, fetch) -> float:
    return sum(float(v.get("equity") or 0) for v in fetch({"type": "userVaultEquities", "user": address}) or []
               if str(v.get("vaultAddress", "")).lower() == HLP)


def run(root: Path | None = None, now_ms: int | None = None, fetch=hl.info, post=hl.exchange, dry: bool = False,
        card=None) -> dict:
    from ..ops import notify
    root_given = root
    root = Path(root) if root is not None else notify.data_root()
    now_ms = now_ms or int(time.time() * 1000)
    today = datetime.fromtimestamp(now_ms / 1000, timezone.utc).strftime("%Y-%m-%d")
    env = hl.read_env(hl.HL_DIR / "hl-live.env")
    address = env.get(hl.ADDRESS_VAR)
    kf = hl.key_file(env)
    if not address or kf is None:
        return {"done": "nothing to do: no hl-live.env with address and key file"}
    book = root / "paper" / "hlp"
    paper = (notify.read_json(book / "latest.json") or {}).get("state") or {}
    ack, why_ack = ack_usd(hl.HL_DIR / ACK_NAME, now_ms)
    tgt, why_t = target(ack, paper.get("status"), (book / "GO_FLAT").exists(), today)
    cs = fetch({"type": "clearinghouseState", "user": address})
    value = float((cs.get("marginSummary") or {}).get("accountValue") or 0)
    withdrawable = float(cs.get("withdrawable") or 0)
    equity = vault_equity(address, fetch)
    live_dir = book / "live"
    st = notify.read_json(live_dir / "state.json") or {}
    reserve = pilot_reserve(env, hl.PILOT_FILE, now_ms)
    kind, usd, why = plan(tgt, equity, value, withdrawable, reserve, st.get("last_deposit_ms"), now_ms)
    out = {"day": today, "target": tgt, "target_why": why_ack or why_t, "equity": equity, "value": value,
           "withdrawable": withdrawable, "pilot_reserve": reserve, "plan": kind, "usd": usd, "why": why}
    if kind == "hold" or dry:
        return out
    act = action(kind, usd)
    nonce = max(now_ms, int(st.get("last_nonce") or 0) + 1)
    d = int(kf.read_text(encoding="utf-8").strip().removeprefix("0x"), 16)
    sig = hl.sign_l1_action(d, act, nonce)
    answer = post({"action": act, "nonce": nonce, "signature": sig, "vaultAddress": None, "expiresAfter": None})
    ok = isinstance(answer, dict) and answer.get("status") == "ok"
    st.update(last_nonce=nonce, last_answer=answer)
    if ok and kind == "deposit":
        st["last_deposit_ms"] = now_ms
    if ok:                                                   # the pilot counts these (hl_live): not a loss
        flows = (WRITE_ROOT if root_given is None else root) / "live" / "flows.jsonl"
        flows.parent.mkdir(parents=True, exist_ok=True)
        with flows.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts_ms": now_ms, "usd": -usd if kind == "deposit" else usd, "by": "hlp_live"}) + "\n")
    live_dir.mkdir(parents=True, exist_ok=True)
    notify.write_json(live_dir / "state.json", st)
    with (live_dir / "log.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({**out, "nonce": nonce, "ok": ok, "answer": answer}) + "\n")
    verb = "eingezahlt" if kind == "deposit" else "abgezogen"
    c = notify.Card("", f"HLP: {usd:.2f} USD {verb}" if ok else f"HLP: {kind} abgelehnt",
                    f"Ziel {tgt:.2f} USD ({why_ack or why_t}), vorher im Vault {equity:.2f} USD, Konto {value:.2f} USD"
                    + ("" if ok else f"; Antwort: {str(answer)[:200]}"), [], "lab.paper.hlp_live")
    (card or (lambda x: notify.send("trades", x)))(c)
    return {**out, "ok": ok, "answer": answer}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    r = run(dry="--dry-run" in argv)
    print("hlp_live:", json.dumps(r, default=str), flush=True)
    return 0 if r.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
