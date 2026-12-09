"""R5: the past TWAP orders of Hyperliquid's largest accounts, its public endpoints only, once
(results/hl_twap_flow_r5_prereg.md).

    python -I lab/collect/hl_twaps.py <folder> [accounts]      default 5,000 accounts; a second start goes on where it stopped

Standard library only, so it runs on any machine: it must not run on the server, whose address the running jobs share.
The accounts with the largest all-time volume on the public leaderboard (never chosen by profit) are kept once in
<folder>/accounts.json; then `twapHistory` per account, one request every PAUSE seconds (about 27 of the 1,200 weight a
minute each). One line per account in <folder>/twaps.jsonl, written as it comes: [rank, rows the endpoint gave, oldest
start, rows], a row [coin, start_ms, side, size, minutes, status, status_s]. Orders started at or after the cut and
statuses dated after it are dropped before anything is written; spot orders too. The address is not in the lines.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

API = "https://api.hyperliquid.xyz/info"
BOARD = "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard"
CUT_MS = 1782864000000                              # 2026-07-01 00:00 UTC, the lockbox
PAUSE = 1.4
TRIES = 8


def ask(body: dict, tries: int = TRIES) -> object:
    req = urllib.request.Request(API, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    for k in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except (OSError, ValueError):
            if k == tries - 1:
                raise
            time.sleep(min(120, 5 * 2 ** k))


def biggest(board: dict, n: int) -> list[str]:
    """The n addresses with the largest all-time volume."""
    rows = [(float(dict(r["windowPerformances"])["allTime"]["vlm"]), r["ethAddress"]) for r in board["leaderboardRows"]]
    return [a for _, a in sorted(rows, reverse=True)[:n]]


def keep(history: list) -> list[list]:
    """The perp rows started and dated before the cut, oldest first."""
    out = []
    for x in history:
        s = x["state"]
        if s["timestamp"] < CUT_MS and x["time"] * 1000 < CUT_MS and s["coin"][0] != "@" and "/" not in s["coin"]:
            out.append([s["coin"], s["timestamp"], s["side"], s["sz"], s["minutes"], x["status"]["status"], x["time"]])
    return sorted(out, key=lambda r: (r[6], r[1]))


def run(folder: Path, n: int = 5000, get=ask, board=None, pause: float = PAUSE) -> int:
    folder.mkdir(parents=True, exist_ok=True)
    acc, out = folder / "accounts.json", folder / "twaps.jsonl"
    if not acc.exists():
        if board is None:
            with urllib.request.urlopen(BOARD, timeout=120) as r:
                board = json.load(r)
        acc.write_text(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                   "accounts": biggest(board, n)}), encoding="utf-8")
        del board
    users = json.loads(acc.read_text(encoding="utf-8"))["accounts"]
    done = 0
    if out.exists():                                                 # a half written last line is cut off
        good = 0
        with out.open("rb") as fh:
            for line in fh:
                if not line.endswith(b"\n"):
                    break
                good, done = good + len(line), done + 1
        with out.open("rb+") as fh:
            fh.truncate(good)
    with out.open("a", encoding="utf-8", newline="\n") as fh:
        for i in range(done, len(users)):
            h = get({"type": "twapHistory", "user": users[i]})
            oldest = min((x["state"]["timestamp"] for x in h), default=None)
            fh.write(json.dumps([i, len(h), oldest, keep(h)], separators=(",", ":")) + "\n")
            fh.flush()
            if (i + 1) % 250 == 0:
                print(f"{i + 1} of {len(users)}", flush=True)
            time.sleep(pause)
    return len(users)


if __name__ == "__main__":
    print(run(Path(sys.argv[1]), *(int(x) for x in sys.argv[2:3])), "accounts done", flush=True)
