"""Second program for m4h_hl_prices: both judged series again from the raw files, without importing the study or
anything it uses.

    PYTHIA_REPORTS=<the run's reports> python -m lab.experiments.m4h_hl_prices_check

Takes over the run's targets.parquet (per fill day the wanted sides, the cost rates and size decimals) and the study's
.json, which it checks. Prices come from Binance's raw hourly bars and Hyperliquid's candles, funding from the raw
settlements; the account is kept in dollars per coin. Prints, writes nothing, no trial.
"""

from __future__ import annotations

import json
import math
import os
import statistics
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import pyarrow.parquet as pq

RESULTS = Path(__file__).resolve().parents[2] / "results"
UTC = timezone.utc
LOCKBOX = datetime(2026, 7, 1, tzinfo=UTC)
DAY_US, HOUR_US = 86_400_000_000, 3_600_000_000
SAME = 1e-9


def us(d: datetime) -> int:
    return int(d.timestamp()) * 1_000_000


def spot_closes(base: Path, symbol: str, first: int) -> dict[int, float]:
    """{00:00 at the end of a day: the day's last hourly close}, days with fewer than 20 bars left out."""
    last, n = {}, defaultdict(int)
    folder = base / "hist/binance_spot/klines_1h" / f"symbol={symbol.split('~')[0]}"
    month = datetime.fromtimestamp(first // 1_000_000 - 86400 * 3, UTC).strftime("%Y-%m")
    seen = set()
    for f in sorted(folder.glob("*.parquet")):
        if not month <= f.stem[:7] < "2026-07":
            continue
        t = pq.read_table(f, columns=["open_time_us", "close"]).to_pydict()
        for at, c in zip(t["open_time_us"], t["close"]):
            if at in seen or at >= us(LOCKBOX):
                continue
            seen.add(at)
            end = (at // DAY_US + 1) * DAY_US
            n[end] += 1
            if end not in last or at > last[end][0]:
                last[end] = (at, float(c))
    return {e: c for e, (_, c) in last.items() if n[e] >= 20}


def venue_closes(base: Path) -> dict[str, dict[int, float]]:
    t = pq.read_table(base / "free/hl_perps_1d/candles.parquet", columns=["coin", "ts_us", "close"]).to_pydict()
    out: dict[str, dict[int, float]] = defaultdict(dict)
    for k, at, c in zip(t["coin"], t["ts_us"], t["close"]):
        if at < us(LOCKBOX):
            out[k][at + DAY_US] = c
    return out


def rates(base: Path, coin: str) -> list[tuple[int, float]]:
    t = pq.read_table(base / "free/perps_all/hyperliquid/funding" / f"{coin}.parquet",
                      columns=["ts_us", "funding_rate"]).to_pydict()
    return sorted({a: r or 0.0 for a, r in zip(t["ts_us"], t["funding_rate"]) if a < us(LOCKBOX)}.items())


def per_day(settled: list[tuple[int, float]]) -> dict[int, float]:
    """{00:00 a holding day starts at: the rates paid after it up to and with the next 00:00}."""
    out: dict[int, list[float]] = defaultdict(list)
    for at, r in settled:
        out[(at - 1) // DAY_US * DAY_US].append(r)
    return {k: math.fsum(v) for k, v in out.items()}


def binance_rate(base: Path, perp: str, at: int) -> float:
    """What the study's panel has where the venue has no settlement: Binance's from 01:00 to 01:00, to 12 decimals."""
    paid = {}
    for f in (base / "hist/binance_um/funding" / f"symbol={perp}").glob("*.parquet"):
        t = pq.read_table(f, columns=["funding_time_us", "funding_rate"]).to_pydict()
        paid |= {a: r for a, r in zip(t["funding_time_us"], t["funding_rate"]) if at + HOUR_US < a <= at + DAY_US + HOUR_US}
    return math.fsum(paid.values())


def replay(rows: dict[int, list[dict]], price, move, fund, start: float = 230.0) -> list[float]:
    """The account's daily returns: rows per fill day, price(coin row, at), move(coin row, at), fund(coin row, at)."""
    money, held, out = start, {}, []                       # held: symbol -> USD, minus for a short
    for at in sorted(rows):
        begin, spent = money, 0.0
        for r in rows[at]:
            have, side = held.get(r["symbol"], 0.0), r["side"]
            if side == 0:
                aim = 0.0
            elif have * side > 0:
                aim = side * min(abs(have), 0.10 * begin)
            else:
                aim = side * 0.05 * begin
            if r["dec"] is not None:
                p = price(r, at)
                aim = round(aim / p, r["dec"]) * p
            trade = abs(aim - have)
            if trade < 1e-12 or (aim != 0 and trade < 10):
                continue
            spent += trade * r["cost"]
            held[r["symbol"]] = aim
        by = {r["symbol"]: r for r in rows[at]}
        gain = -spent
        for s, v in list(held.items()):
            if v == 0:
                del held[s]
                continue
            m = move(by[s], at)
            gain += v * (m - fund(by[s], at))
            held[s] = v * (1 + m)
        money = begin + gain
        out.append(money / begin - 1)
    return out


def check(base: Path, table: list[dict], o: dict) -> dict:
    rows: dict[int, list[dict]] = defaultdict(list)
    for r in table:
        rows[r["fill_us"]].append(r)
    first = min(rows)
    spot = {s: spot_closes(base, s, first) for s in {r["symbol"] for r in table}}
    ven = venue_closes(base)
    pay = {c: per_day(rates(base, c)) for c in {r["coin"] for r in table}}
    unit = lambda r: 1000.0 if r["coin"][0] == "k" and r["coin"][1:].isupper() else 1.0          # noqa: E731
    gone: list[tuple[str, int]] = []

    def b_price(r, at):
        return spot[r["symbol"]][at] * unit(r)

    def b_move(r, at):
        s = spot[r["symbol"]]
        return s[at + DAY_US] / s[at] - 1

    def h_move(r, at):
        v = ven[r["coin"]]
        if at in v and at + DAY_US in v:
            return v[at + DAY_US] / v[at] - 1
        gone.append((r["symbol"].removesuffix("USDT"), at))
        return b_move(r, at)

    def fund(r, at):
        got = pay[r["coin"]].get(at)
        return binance_rate(base, r["perp"], at) if got is None else got

    B = replay(rows, b_price, b_move, fund)
    H = replay(rows, lambda r, at: ven[r["coin"]].get(at) or b_price(r, at), h_move, fund)
    diff = {k: max(abs(x - y) for x, y in zip(mine, o["returns"][k])) for k, mine in (("B", B), ("H", H))}
    year = 365 * (statistics.fmean(H) - statistics.fmean(B))
    sharpe = [statistics.fmean(x) / statistics.pstdev(x) * math.sqrt(365) for x in (B, H)]
    lost = [[s, datetime.fromtimestamp(at // 1_000_000, UTC).strftime("%Y-%m-%d")] for s, at in gone]
    ok = (len(B) == len(H) == len(o["returns"]["B"]) == len(o["returns"]["H"]) and max(diff.values()) <= SAME
          and lost == o["no_candle"] and abs(year - o["diff"]["mean_ann"]) <= SAME * 365
          and abs(sharpe[1] - sharpe[0] - o["diff"]["sharpe"]) <= 1e-6)
    return {"days": len(B), "diff": diff, "year": year, "sharpe": sharpe, "no_candle": lost, "same": ok}


def main() -> int:
    base = Path(os.environ.get("PYTHIA_DATA", "/data"))
    rep = Path(os.environ.get("PYTHIA_REPORTS", str(base / "reports"))) / "m4h_hl_prices"
    c = check(base, pq.read_table(rep / "targets.parquet").to_pylist(),
              json.loads((RESULTS / "m4h_hl_prices.json").read_text(encoding="utf-8")))
    print(f"{c['days']} days; largest daily difference B {c['diff']['B']:.2g}, H {c['diff']['H']:.2g}; H less B "
          f"{c['year'] * 100:+.4f} points a year, Sharpe {c['sharpe'][0]:.4f} and {c['sharpe'][1]:.4f}; no candle "
          f"{c['no_candle']}: {'the same' if c['same'] else 'DIFFERENT'}")
    return 0 if c["same"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
