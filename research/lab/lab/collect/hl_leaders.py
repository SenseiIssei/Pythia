"""C4: Hyperliquid's top traders by month P&L and their BTC, ETH and SOL positions, daily (results/hip3_leaders_prereg.md).

    python -m lab.collect.hl_leaders            one run (the job: 00:05 UTC)
    python -m lab.collect.hl_leaders --dry-run  fetch and print counts, write nothing

The stats leaderboard (`stats-data.hyperliquid.xyz/Mainnet/leaderboard`) and vault list (`.../vaults`), then
`clearinghouseState` for each selected account (one call a second). Selection: the SELECT rows with the highest month
P&L among accounts worth at least MIN_ACCOUNT USD, not a vault, with month volume at most MAX_TURNOVER times the
account value. Stored point in time (lab.collect.pit) in free/hl_leaders/, ts_us the run's UTC day:
  board.parquet      the BOARD rows with the highest month P&L: address, account, P&L, ROI and volume per window
  positions.parquet  address, coin, signed notional (USD), account value
  signal.parquet     per coin: summed signed notional over summed account value of the selection, mid, accounts read
Data only: nothing reads it until C4 is judged after 30 days.
"""

from __future__ import annotations

import argparse
import sys

import polars as pl

from . import pit

SOURCE = "hl_leaders"
API = "https://api.hyperliquid.xyz/info"
BOARD_URL = "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard"
VAULTS_URL = "https://stats-data.hyperliquid.xyz/Mainnet/vaults"
COINS = ("BTC", "ETH", "SOL")
SELECT = 50
BOARD = 500
MIN_ACCOUNT = 100_000.0
MAX_TURNOVER = 200.0
WINDOWS = ("day", "week", "month", "allTime")


def _f(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def flat(row: dict) -> dict:
    out = {"address": str(row.get("ethAddress") or "").lower(), "account": _f(row.get("accountValue"))}
    perf = dict(row.get("windowPerformances") or [])
    for w in WINDOWS:
        p = perf.get(w) or {}
        out[f"pnl_{w}"], out[f"roi_{w}"], out[f"vlm_{w}"] = _f(p.get("pnl")), _f(p.get("roi")), _f(p.get("vlm"))
    return out


def vault_addresses(doc) -> set[str]:
    out = set()
    for v in doc or []:
        a = ((v or {}).get("summary") or {}).get("vaultAddress")
        if a:
            out.add(str(a).lower())
    return out


def select(board: list[dict], vaults: set[str]) -> list[dict]:
    ok = [r for r in board if r["address"] and r["account"] >= MIN_ACCOUNT and r["address"] not in vaults
          and r["vlm_month"] <= MAX_TURNOVER * r["account"]]
    return sorted(ok, key=lambda r: -r["pnl_month"])[:SELECT]


def positions(cs: dict) -> tuple[float, dict[str, float]]:
    acc = _f(((cs or {}).get("marginSummary") or {}).get("accountValue"))
    pos = {}
    for a in (cs or {}).get("assetPositions") or []:
        p = a.get("position") or {}
        if p.get("coin") in COINS:
            szi = _f(p.get("szi"))
            pos[p["coin"]] = abs(_f(p.get("positionValue"))) * (1 if szi > 0 else -1 if szi < 0 else 0)
    return acc, pos


def signal(read: list[tuple[str, float, dict[str, float]]], mids: dict[str, float]) -> list[dict]:
    total = sum(acc for _, acc, _ in read if acc > 0)
    return [{"coin": c, "signal": (sum(p.get(c, 0.0) for _, _, p in read) / total) if total > 0 else None,
             "mid": mids.get(c), "accounts": len(read)} for c in COINS]


def run(dry: bool = False, fetch: pit.Fetch | None = None, now: int | None = None) -> dict:
    fetch = fetch or pit.paced(1.0)
    now = now or pit.now_us()
    day = now - now % pit.DAY_US
    errors: dict[str, str] = {}
    sel: list[dict] = []

    def do_board() -> None:
        doc = fetch(BOARD_URL)
        board = [flat(r) for r in (doc or {}).get("leaderboardRows") or []]
        if not board:
            raise ValueError("leaderboard: no rows")
        sel.extend(select(board, vault_addresses(fetch(VAULTS_URL))))
        top = sorted(board, key=lambda r: -r["pnl_month"])[:BOARD]
        pit.append(SOURCE, "board", pit.stamp(pl.DataFrame([{"ts_us": day, **r} for r in top]), now),
                   ["address", "ts_us"], dry)

    def do_positions() -> None:
        if not sel:
            raise RuntimeError("no selection (the board failed)")
        mids = {c: _f(v) for c, v in (fetch(API, {"type": "allMids"}) or {}).items() if c in COINS}
        read, prow = [], []
        for r in sel:
            try:
                acc, pos = positions(fetch(API, {"type": "clearinghouseState", "user": r["address"]}))
            except Exception:  # noqa: BLE001 - one unreadable account is left out and counted
                continue
            read.append((r["address"], acc, pos))
            prow += [{"ts_us": day, "address": r["address"], "coin": c, "notional": pos.get(c, 0.0), "account": acc}
                     for c in COINS]
        pit.append(SOURCE, "positions", pit.stamp(pl.DataFrame(prow), now), ["address", "coin", "ts_us"], dry)
        sig = [{"ts_us": day, **s} for s in signal(read, mids)]
        pit.append(SOURCE, "signal", pit.stamp(pl.DataFrame(sig, schema={"ts_us": pl.Int64, "coin": pl.Utf8,
                                                                          "signal": pl.Float64, "mid": pl.Float64,
                                                                          "accounts": pl.Int64}), now),
                   ["coin", "ts_us"], dry)

    pit.step(errors, "board", do_board)
    pit.step(errors, "positions", do_positions)
    tables = {"board": pit.table_health(SOURCE, "board", ["address", "account", "pnl_month"], pit.DAY_US, now),
              "signal": pit.table_health(SOURCE, "signal", ["coin", "signal", "mid", "accounts"], pit.DAY_US, now,
                                         by="coin")}
    return pit.write_health(SOURCE, tables, errors, dry)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="fetch and print counts, write nothing")
    a = ap.parse_args(argv)
    print(f"hl_leaders -> {pit.FREE / SOURCE}", flush=True)
    return pit.exit_code(run(a.dry_run)["errors"], 2)


if __name__ == "__main__":
    sys.exit(main())
