"""R1: realistic paper for pump.fun, the paper books executed the way the live bot is. PAPER ONLY.

    python -m lab.pumpfun_rt.realistic                  the daily job: refit from the live orders, the calibration
                                                        line, reports/pumpfun_rt/realistic.{json,md}
    python -m lab.pumpfun_rt.realistic run --out DIR    R1's replay: the headline strategies ideal and realistic

The old paper model (curve.Costs: a buy lands 0.4 to 3 s after the signal, 0.1 SOL a trade) made +78 % per trade on
P_pool0_wait while the live bot with the same strategy lost money: its gains were spikes sold within seconds at
prices live never got (live buys land a median 9.8 s after the signal, sales 3.9 s after their decision). The
realistic model, the default of every pipeline paper book since R1 (live.Shadow):

  latency   the buy (signal to landing), the sale (decision to landing) and the buy's send to landing drawn per trade
            from the live bot's own newest FIT_N fills of any age (<data>/live/pumpfun_rt/measured.jsonl, what
            execution.json is made of; results/pumpfun_realistic_fit_window.md, a 7-day window left nothing once the
            live bot was paused): their empirical quantiles, one uniform per key (strategy, coin, side, leg) as
            curve.Costs hashes it, so a replay draws the same; a field with fewer than FIT_N live orders takes the
            fixed fallback (lognormal around the measured 9.8 s and 3.9 s). Each field says its source, count and
            newest order. Refitted daily by this job.
  fills     at the pool or curve state of the first recorded trade at or after the landing (that trade included:
            we are not first in our slot), else FILL_WAIT_MS later on the state as it stands; the stake's own price
            impact on those reserves (curve.py arithmetic and fees); a pool buy accepts down to the quote / 1.60
            (live_exec.LIVE_POOL_BUY_TOL) and is checked against the reserves at its send (landing less the drawn
            send time): a price already run away is the live pre-send skip "price ran away (+x %)", no fee; at the
            landing a pool buy under its bound is "price ran away on landing" (6040) and pays the fee. Curve buys
            keep their cost limit, sales their min_out (0 for a protective exit), as live.
  failures  "not landed", "simulation failed" and any other live buy failure drawn at the live rates per buy, each
            with its live fee; 6040 is not drawn, it comes from the bound above (the job reports both rates).
  costs     the live median network fee (base and priority) per transaction plus the Helius Sender tip, which a
            failed transaction does not pay; the pump/PumpSwap fees from the coin's own trades.
  stake     the live bot's sizing (sizing.sized) on a paper wallet of START_SOL (0.55 SOL, about 50 EUR) per book: the
            share, limits=wallet or not, the brake and the floor from the owner's control file, the open slots from
            the app's settings, the fee reserve kept (live_exec.RESERVE_SOL), a buy refused when the paper wallet
            cannot pay it. A wallet that can no longer pay one trade is topped up to START_SOL once nothing is open
            (counted), so the book keeps trading and its P&L runs on. The owner's pause stops only the live bot.

R2 (results/pumpfun_smallwallet_r2.md): the small-wallet search's picks (SMALL) run as realistic books of their own,
each on its own START_SOL paper wallet with its sizing fixed as picked (FixedSizing, not the owner's settings); the
daily job writes their wallets in SOL and euro into realistic.md and the daily card shows them.

F3 (factory.py): the factory's winners (<data>/pumpfun_rt/factory/books.json, at most five) run the same way as books
F3_<id> (factory_books), each on its own START_SOL paper wallet with its sizing fixed as found; their wallets in SOL and
euro, against P_pool5_top30t_sw10o3n since their start, in realistic.md and on the daily card.

P3 (results/ten_eur_p3_prereg.md): 10 EUR on pump.fun. The rules the live bot has run (TEN) as books <rule>_10eur
(ten_books), each on its own TEN_SOL paper wallet (TenWallet: never topped up; a token account's rent RENT_L leaves
the wallet when a buy lands and comes back only when the last sale sells everything, a stuck exit loses it; a buy is
refused when the wallet cannot pay stake, reserve and rent) with the live sizing (share 0.5, one open, the brake).
The daily job writes their wallets in EUR, trades, mean and median per trade after all costs, the bootstrap band,
days and the gate for real money into realistic.md (`ten`); the readiness ladder shows them.

The pool state fix (results/pumpfun_pool_state_fix.md): the shadow fills on the newest pool state by slot
(sim.Engine(fresh_pool=True)); the ledger rows of the restated books that filled on a stale one before it (STALE_PATH,
stale) are skipped and counted by P3's, R2's and E1's tables and the ladder, as P1's tainted rows. P3's and R2's
wallets are replayed from the kept rows, every stake from the replayed wallet (replay,
results/ten_eur_replay_prereg.md), not the collector's wallet less the left-out rows' P&L.

The fit window (results/pumpfun_realistic_fit_window.md): the live bot is idle since its last order on 2026-10-30, so a
7-day window left every field on the fallback; the fit takes the newest FIT_N live orders per field of any age, and
realistic.md says per field its source, count and newest order. `window` replays the ladder's window on the fallback
and on the new fit (P_pool0 and P_pool0_wait, R7's band) and checks that the recorder's receive lag is counted once.

    python -m lab.pumpfun_rt.realistic window --fit fallback|new --json OUT.json        one replay (heavy: flock)
    python -m lab.pumpfun_rt.realistic window --before A.json --after B.json [--out MD]   the report

The old books run on as `<name>_ideal` twins until IDEAL_UNTIL (two weeks), then go. The calibration line compares
the live bot with the realistic paper twin P_pool0_wait on the same coins (entry and exit price, P&L in points);
calibrated when the median P&L difference per matched trade is within CALIB_POINTS over 7 full days. Nothing here
holds a wallet, reads a key, signs or sends; the live bot's files are only read and the live bot is unchanged.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import hashlib
import json
import math
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import curve as C
from . import pipeline as P
from . import sizing as Z

FIT_N = 50                                # the newest live orders per field the fit takes, of any age
MIN_ORDERS = 30                           # the live twin's windowed fit: a field with fewer takes the fallback
DAY_MS = 86_400_000
LAT_LO_MS, LAT_HI_MS = 0.0, 120_000.0      # a draw's range: a landing at or before the signal is the signal's slot
FILL_WAIT_MS = 2_000                      # no trade of the coin this long after the landing: the state as it stands
STUCK_MS = 10 * 60_000                    # a sale with no pool to go to is given up after this (as PaperExecutor)
START_SOL = 0.55                          # the paper wallet of every realistic book, about 50 EUR
# The live executor's numbers (tests keep them equal to live_exec's and txbuild's).
POOL_BUY_TOL = 0.60                       # live_exec.LIVE_POOL_BUY_TOL
RESERVE_SOL = 0.01                        # live_exec.RESERVE_SOL
TIP_L = 5_000                             # Helius Sender's minimum tip, live_exec.sender_tip_lamports' default
RAN_AWAY = "price ran away"               # live_exec.RAN_AWAY
RAN_AWAY_LANDING = "price ran away on landing"
# The fallback when a side has fewer than MIN_ORDERS live fills: lognormal around what the live bot measured up to
# 2026-10-23 (buys a median 9.8 s after the signal, sales 3.9 s after their decision, the send 0.5 s to landing,
# 10 to 90 % of the buys 0.75 to 28 s), and its median network fee.
FALLBACK = {"buy": (9_800.0, 1.4), "sell": (3_900.0, 1.4), "send": (530.0, 0.8)}
FALLBACK_FEE_L = 215_000
FALLBACK_FAIL = {"not landed": 0.03}
FAIL_FEE = {"not landed": 0, "simulation failed": 0}
IDEAL_UNTIL_MS = int(datetime(2026, 11, 6, tzinfo=timezone.utc).timestamp() * 1000)
IDEAL = "_ideal"
TWIN = "P_pool0_wait"                     # the live strategy, whose realistic paper twin the calibration compares
CALIB_POINTS = 5.0
CALIB_DAYS = 7
MIN_MATCHED = 10
MATCH_MS = 10 * 60_000                    # a live and a paper entry of the same coin within this are one trade
# R2 (results/pumpfun_smallwallet_r2.md): the small-wallet search's picks as paper books from its deploy, each with its
# own START_SOL paper wallet and its sizing fixed as picked (limits=wallet, floor 0), not the owner's settings:
# (book, strategy, share of the wallet, max open, brake)
SMALL = (("P_pool5_top30t_sw10o3n", "P_pool5_top30t", 0.10, 3, False),
         ("P_pool5_top30t_sw10o2n", "P_pool5_top30t", 0.10, 2, False),
         ("P_pool5_top30t_sw10o1n", "P_pool5_top30t", 0.10, 1, False))
# P3 (results/ten_eur_p3_prereg.md): 10 EUR, one realistic book per rule the live bot has run, each on its own TEN_SOL
# paper wallet (TenWallet: no top-up, the token account's rent) with the live sizing fixed: (book, strategy)
TEN = (("P_pool0_wait_10eur", "P_pool0_wait"), ("P_pool0_10eur", "P_pool0"), ("P_cmig_model_10eur", "P_cmig_model"))
TEN_SOL = 0.109                           # 10 EUR at 91.68 EUR a SOL
TEN_SHARE, TEN_OPEN, TEN_BRAKE = 0.5, 1, True     # the live ack's share, the live settings' one slot, the brake on
RENT_L = 2_039_280                        # a token account's rent (165 bytes, rent-exempt), about 0.002 SOL
TEN_PREREG = "results/ten_eur_p3_prereg.md"
TEN_DAYS, TEN_MIN_TRADES, TEN_GAP_PTS = 30, 10, 2.0   # the gate; TEN_GAP_PTS is selection_p2.GATE_PTS
TEN_DRAWS, TEN_SEED = 2_000, 0


def u_of(key: tuple) -> float:
    """The uniform of a draw's key (curve.Costs.latency hashes the same way)."""
    h = hashlib.blake2b(repr(key).encode(), digest_size=8).digest()
    return (int.from_bytes(h, "big") + 0.5) / 2 ** 64


def _q(xs, q: float) -> float | None:
    return float(np.quantile(np.asarray(xs, dtype=float), q)) if len(xs) else None


# ---------------------------------------------------------------- distributions

@dataclass(frozen=True)
class Empirical:
    """The measured values' quantile function (linear between the sorted points), clipped to the draw's range."""
    ms: tuple

    def quantile(self, u: float) -> float:
        s = self.ms
        x = float(np.interp(u, (np.arange(len(s)) + 0.5) / len(s), s))
        return min(LAT_HI_MS, max(LAT_LO_MS, x))

    def to_json(self) -> dict:
        return {"kind": "empirical", "ms": list(self.ms)}


@dataclass(frozen=True)
class Lognormal:
    median_ms: float
    sigma: float

    def quantile(self, u: float) -> float:
        return min(LAT_HI_MS, max(LAT_LO_MS, self.median_ms * math.exp(self.sigma * C._norm_ppf(u))))

    def to_json(self) -> dict:
        return {"kind": "lognormal", "median_ms": self.median_ms, "sigma": self.sigma}


def dist_of(d: dict | None, side: str):
    if d and d.get("kind") == "empirical" and d.get("ms"):
        return Empirical(tuple(sorted(float(x) for x in d["ms"])))
    if d and d.get("kind") == "lognormal":
        return Lognormal(float(d["median_ms"]), float(d["sigma"]))
    return Lognormal(*FALLBACK[side])


def describe(dist) -> dict:
    """p10, median and p90 of a distribution's draws, ms."""
    return {k: dist.quantile(q) for k, q in (("p10", 0.1), ("median", 0.5), ("p90", 0.9))}


# ---------------------------------------------------------------- the fit

def fail_kind(why) -> str | None:
    """A live buy failure's kind: 6040 (the price ran on to the landing), not landed, simulation failed, other."""
    w = str(why or "").lower()
    if "6040" in w or "ran away" in w:
        return "6040"
    if "not landed" in w:
        return "not landed"
    if "simulation failed" in w:
        return "simulation failed"
    if w.startswith("refused"):
        return None
    return "other"


@dataclass
class Fit:
    buy: object = field(default_factory=lambda: Lognormal(*FALLBACK["buy"]))
    sell: object = field(default_factory=lambda: Lognormal(*FALLBACK["sell"]))
    send: object = field(default_factory=lambda: Lognormal(*FALLBACK["send"]))
    fee_l: int = FALLBACK_FEE_L               # network fee per transaction (base and priority), as live paid
    tip_l: int = TIP_L                        # the Sender tip of every transaction that lands without an error
    fail: dict = field(default_factory=lambda: dict(FALLBACK_FAIL))     # drawn buy failures: kind -> rate per buy
    fail_fee: dict = field(default_factory=lambda: dict(FAIL_FEE))      # kind -> lamports, as live paid
    live: dict = field(default_factory=dict)  # what the fit saw (counts, sources, the live 6040 rate, window)

    def tx_l(self) -> int:
        return int(self.fee_l) + int(self.tip_l)

    def failed_l(self, kind: str | None = None) -> int:
        """A failed transaction's fee: the kind's live fee, else one that landed with an error (no tip)."""
        return int(self.fail_fee.get(kind, self.fee_l)) if kind is not None else int(self.fee_l)

    def draw_fail(self, u: float) -> str | None:
        acc = 0.0
        for k in sorted(self.fail):
            acc += float(self.fail[k])
            if u < acc:
                return k
        return None

    def to_json(self) -> dict:
        return {"buy": self.buy.to_json(), "sell": self.sell.to_json(), "send": self.send.to_json(),
                "fee_l": int(self.fee_l), "tip_l": int(self.tip_l), "fail": self.fail, "fail_fee": self.fail_fee,
                "live": self.live}

    @classmethod
    def from_json(cls, d: dict | None) -> "Fit":
        d = d or {}
        return cls(dist_of(d.get("buy"), "buy"), dist_of(d.get("sell"), "sell"), dist_of(d.get("send"), "send"),
                   int(d.get("fee_l") or FALLBACK_FEE_L), int(d.get("tip_l") if d.get("tip_l") is not None else TIP_L),
                   {k: float(v) for k, v in (d.get("fail") if d.get("fail") is not None else FALLBACK_FAIL).items()},
                   {**FAIL_FEE, **{k: int(v) for k, v in (d.get("fail_fee") or {}).items()}}, d.get("live") or {})


def fit(rows: list[dict], now_ms: int, days: int | None = None, n: int | None = FIT_N) -> Fit:
    """The model from the live executor's measured.jsonl rows (test or full mode) at or before now_ms: per field the
    newest `n` live orders of any age (results/pumpfun_realistic_fit_window_prereg.md), a field with fewer takes the
    fallback; each side's landing latencies, the buy's send to landing, the median fee per transaction, the buy
    failures per kind over the buy orders and their fees. With `days` (the live twin's leave-one-day-out) all orders
    of the last `days` days, a field under MIN_ORDERS the fallback, as before. live["fields"]: per field its source,
    count and newest order's time."""
    lo = now_ms - days * DAY_MS if days else None
    rows = sorted((r for r in rows if (lo is None or lo <= int(r.get("t") or 0)) and int(r.get("t") or 0) <= now_ms
                   and r.get("mode") in ("test", "full")), key=lambda r: int(r.get("t") or 0))
    k = None if days else n
    need = k or MIN_ORDERS

    def last(xs):
        return xs[-k:] if k else xs
    fills = [r for r in rows if r.get("what") == "fill" and r.get("lat_ms") is not None]
    buys = last([r for r in fills if r.get("side") == "buy"])
    sells = last([r for r in fills if r.get("side") == "sell"])
    send = last([r for r in fills if r.get("side") == "buy" and r.get("send_to_land_ms") is not None])
    fees = last([r for r in rows if r.get("what") == "fee" and r.get("fee_l")])
    orders = last([r for r in rows if r.get("side") == "buy" and (
        (r.get("what") == "fill" and r.get("lat_ms") is not None)
        or (r.get("what") == "failed" and fail_kind(r.get("why")) is not None))])
    failed = [(fail_kind(r.get("why")), int(r.get("fee_l") or 0)) for r in orders if r.get("what") == "failed"]
    f = Fit()
    src, fields = {}, {}
    for side, xs, val in (("buy", buys, lambda r: float(r["lat_ms"])), ("sell", sells, lambda r: float(r["lat_ms"])),
                          ("send", send, lambda r: max(0.0, float(r["send_to_land_ms"])))):
        ok = len(xs) >= need
        src[side] = "live" if ok else "fallback"
        if ok:
            setattr(f, side, Empirical(tuple(sorted(val(r) for r in xs))))
    if len(fees) >= need:
        f.fee_l = int(np.median([int(r["fee_l"]) for r in fees]))
    kinds = sorted({x for x, _ in failed})
    if len(orders) >= need:
        f.fail = {x: sum(1 for y, _ in failed if y == x) / len(orders) for x in kinds if x != "6040"}
        src["fail"] = "live"
    else:
        src["fail"] = "fallback"
    for x in kinds:
        f.fail_fee[x] = int(np.median([v for y, v in failed if y == x]))
    src["fee"] = "live" if len(fees) >= need else "fallback"
    for name, xs in (("buy", buys), ("sell", sells), ("send", send), ("fee", fees), ("fail", orders)):
        fields[name] = {"source": src[name], "n": len(xs), "newest_ms": int(xs[-1]["t"]) if xs else None}
    f.live = {"from_ms": lo if lo is not None else (int(orders[0]["t"]) if orders else None), "to_ms": now_ms,
              "days": days, "n": k, "buys": len(buys), "sells": len(sells), "buy_orders": len(orders),
              "fees": len(fees), "source": src, "fields": fields,
              "failed": {x: sum(1 for y, _ in failed if y == x) for x in kinds},
              "rate_6040": (sum(1 for x, _ in failed if x == "6040") / len(orders)) if orders else None}
    return f


# ---------------------------------------------------------------- files

def reports_dir() -> Path:
    from .. import report
    return report.REPORTS / "pumpfun_rt"


def fit_path() -> Path:
    return reports_dir() / "realistic.json"


def read_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def load_fit(path: Path | None = None) -> Fit:
    """The daily job's fit, the fallback before its first run."""
    d = read_json(path or fit_path())
    return Fit.from_json(d.get("fit") if isinstance(d, dict) else None)


@dataclass(frozen=True)
class LiveConfig:
    """The live bot's sizing settings the paper wallets follow: limits=wallet or not (the live status's ack), the
    stake's share, the brake and the floor (the owner's control.json), the open slots and a stake ceiling (the app's
    live_settings.json). Without the files the sizing's defaults."""
    wallet: bool = False
    share: float = Z.SHARE
    brake: bool = True
    floor_sol: float | None = None
    max_open: int = P.HARD_MAX_OPEN
    ceiling_sol: float = P.HARD_STAKE_SOL

    @classmethod
    def load(cls, d: Path | None = None) -> "LiveConfig":
        d = d or reports_dir()
        ctl = read_json(d / "control.json") or {}
        st = read_json(d / "live_settings.json") or {}
        ack = (read_json(d / "live_status.json") or {}).get("ack") or {}
        wallet = ack.get("limits") == "wallet"

        def num(x, lo, hi):
            try:
                v = float(x)
            except (TypeError, ValueError):
                return None
            return min(hi, max(lo, v)) if math.isfinite(v) else None
        share = Z.SHARE
        own = num(ctl.get("share"), 0.01, Z.WALLET_MAX_SHARE)
        if wallet:
            share = own if own is not None else (num(ack.get("stake_share"), 0.01, Z.ACK_MAX_SHARE) or Z.SHARE)
        elif own is not None:
            share = min(own, Z.SHARE)
        mo = num(st.get("max_open"), 0, P.HARD_MAX_OPEN)
        max_open = int(mo) if mo is not None else P.HARD_MAX_OPEN
        top = num(st.get("max_trade_sol"), 0.0, math.inf)
        ceiling = (top if top is not None else math.inf) if wallet else min(P.HARD_STAKE_SOL, top or math.inf)
        return cls(wallet, share, bool(ctl.get("brake", True)) if wallet else True,
                   num(ctl.get("floor_sol"), 0.0, 10.0) if wallet else None, max_open, ceiling)

    def to_json(self) -> dict:
        return {**dataclasses.asdict(self), "ceiling_sol": None if math.isinf(self.ceiling_sol) else self.ceiling_sol}


class Model:
    """The fit and the live settings every realistic book reads; reload() takes the day's new ones."""

    def __init__(self, fit_: Fit | None = None, cfg: LiveConfig | None = None):
        self.fit = fit_ if fit_ is not None else load_fit()
        self.cfg = cfg if cfg is not None else LiveConfig.load()

    def reload(self) -> None:
        self.fit, self.cfg = load_fit(), LiveConfig.load()


class FixedSizing:
    """R2's small-wallet books: the day's fit of `model` (which the collector reloads), the sizing settings fixed."""

    def __init__(self, model: Model, cfg: LiveConfig):
        self.model, self.cfg = model, cfg

    @property
    def fit(self) -> Fit:
        return self.model.fit

    def reload(self) -> None:
        pass


def small_cfg(share: float, max_open: int, brake: bool) -> LiveConfig:
    """A small-wallet book's sizing: limits=wallet, the share, the brake, floor 0, the slots, no ceiling."""
    return LiveConfig(True, float(share), bool(brake), 0.0, int(max_open), math.inf)


@dataclass(frozen=True)
class RealCosts(C.Costs):
    """curve.Costs of a realistic book (Engine.rule_costs): the fit's draws and its fee with the tip."""
    model: object = field(default=None, compare=False, hash=False)

    def latency(self, *key) -> float:
        f = self.model.fit
        return (f.sell if "sell" in key else f.buy).quantile(u_of(key))

    def tx_lamports(self) -> int:
        return self.model.fit.tx_l()


# ---------------------------------------------------------------- the paper wallet

@dataclass
class PaperWallet:
    """A realistic book's money: the start, every realised result (closed trades, failed buys' fees), the peak of
    the realised P&L for the brake, and the closed trades' count and mean return for the sizing's proof rule. A wallet
    that can no longer pay one trade and holds nothing is topped up to START_SOL (as the owner tops up the live one),
    counted in `refills` and `topped_l`; its P&L runs on, so a book that loses keeps saying so and keeps trading."""
    start_l: int = int(START_SOL * C.LAMPORTS)
    pnl_l: int = 0
    peak_l: int = 0
    n: int = 0
    ret_sum: float = 0.0
    refills: int = 0
    topped_l: int = 0
    NEED_L = 0                                # what a buy needs beyond its stake and the reserve (P3: the rent)

    def top_up(self) -> bool:
        """Back to START_SOL when the wallet (nothing open) holds less; True when it did."""
        add = int(START_SOL * C.LAMPORTS) - self.cash_l(0)
        if add <= 0:
            return False
        self.start_l += add
        self.topped_l += add
        self.refills += 1
        return True

    def book(self, pnl_l: int, ret: float | None = None) -> None:
        self.pnl_l += int(pnl_l)
        self.peak_l = max(self.peak_l, self.pnl_l)
        if ret is not None:
            self.n += 1
            self.ret_sum += float(ret)

    def cash_l(self, open_l: int) -> int:
        """What the wallet holds in SOL: the start and the realised P&L less what the open positions cost."""
        return self.start_l + self.pnl_l - int(open_l)

    def limits(self, open_l: int, cfg: LiveConfig) -> tuple[P.Limits, str | None]:
        """The Risk limits for the next buy as the live executor sizes them (LiveExecutor.sized), and the pause's
        reason when the stake is 0."""
        bal, held = self.cash_l(open_l) / C.LAMPORTS, open_l / C.LAMPORTS
        base = bal + held
        room = max(0.0, bal - RESERVE_SOL - self.NEED_L / C.LAMPORTS) / (1 + C.SLIP_TOL) if cfg.wallet else None
        sol, why = Z.sized(balance_sol=bal, open_cost_sol=held, peak_pnl_sol=self.peak_l / C.LAMPORTS,
                           pnl_sol=self.pnl_l / C.LAMPORTS, live_trades=self.n,
                           live_mean=self.ret_sum / self.n if self.n else None, ceiling_sol=cfg.ceiling_sol,
                           share=cfg.share, wallet=cfg.wallet, room_sol=room, brake=cfg.brake, floor_sol=cfg.floor_sol)
        exp = max(0.0, base - RESERVE_SOL) if cfg.wallet else P.HARD_MAX_EXPOSURE_SOL
        loss = math.inf if cfg.wallet else min(P.HARD_MAX_DAILY_LOSS_SOL, Z.DAILY_LOSS_SHARE * base)
        return P.Limits(sol, cfg.max_open, exp, loss), (None if sol > 0 else why)

    def to_json(self) -> dict:
        return dataclasses.asdict(self)

    @classmethod
    def from_json(cls, d: dict | None) -> "PaperWallet":
        w = cls()
        for k in ("start_l", "pnl_l", "peak_l", "n", "refills", "topped_l"):
            if isinstance((d or {}).get(k), (int, float)):
                setattr(w, k, int(d[k]))
        if isinstance((d or {}).get("ret_sum"), (int, float)):
            w.ret_sum = float(d["ret_sum"])
        return w


@dataclass
class TenWallet(PaperWallet):
    """P3's paper wallet: TEN_SOL, never topped up (a wallet that cannot pay a trade stops buying); the rent of every
    open position's token account held (rent_l, out of the cash), one more needed by every buy (NEED_L); the accounts
    a stuck exit left open counted (rent_lost, their rent booked into the trade); since_ms its start. rent_l is not
    read back: a restart drops the open positions and gives their stake and rent back."""
    start_l: int = int(TEN_SOL * C.LAMPORTS)
    rent_l: int = 0
    rent_lost: int = 0
    since_ms: int = 0
    NEED_L = RENT_L

    def top_up(self) -> bool:
        return False

    def cash_l(self, open_l: int) -> int:
        return super().cash_l(open_l) - self.rent_l

    @classmethod
    def from_json(cls, d: dict | None) -> "TenWallet":
        w = super().from_json(d)
        for k in ("rent_lost", "since_ms"):
            if isinstance((d or {}).get(k), (int, float)):
                setattr(w, k, int(d[k]))
        return w


def wallet_of(name: str, d: dict | None) -> PaperWallet:
    """A paper wallet from state.json: P3's books' as TenWallet, every other as PaperWallet."""
    return (TenWallet if name in {x[0] for x in TEN} else PaperWallet).from_json(d)


# ---------------------------------------------------------------- the executor and the book

class RealExecutor(P.PaperExecutor):
    """Fills an order the way the live bot gets it (the module's docstring): the fit's latency, the first recorded
    trade at or after the landing, the live bounds, failures and fees. With a wallet the stake follows it."""

    kind = "realistic"
    buy_tol = POOL_BUY_TOL                        # the pool buy bound (E1's books, slippage_e1, set their own)

    def __init__(self, model: Model, wallet: PaperWallet | None = None):
        super().__init__()
        self.model, self.wallet = model, wallet
        self.wait: dict[str, list] = {}               # mint -> [[side, order, done], ...] landed, awaiting a trade

    def open_l(self) -> int:
        return sum(r.exposure() for r in self.pipe.risk.values())

    def ready(self) -> str | None:
        """The live sizing on the paper wallet, into every Risk of the book; the pause's reason when it is 0."""
        if self.wallet is None:
            return None
        open_l = self.open_l()
        lim, why = self.wallet.limits(open_l, self.model.cfg)
        if why and not open_l and self.wallet.top_up():
            lim, why = self.wallet.limits(0, self.model.cfg)
        for r in self.pipe.risk.values():
            r.limits = lim
        return why

    def buy(self, o: P.Order) -> None:
        pipe, eng, f = self.pipe, self.pipe.eng, self.model.fit
        if self.wallet is not None and \
                self.wallet.cash_l(self.open_l() - o.limit_l) < o.limit_l + int(RESERVE_SOL * C.LAMPORTS) \
                + self.wallet.NEED_L:
            return pipe.buy_failed(o.pid, o.signal_ms, "refused: wallet balance too low", 0)
        key = (P.base_name(pipe.strat_of(o.pid)), o.mint, "buy")
        lat = f.buy.quantile(u_of(key))
        pipe.lat[o.pid] = lat
        land = o.signal_ms + lat
        kind = f.draw_fail(u_of(key + ("fail",)))
        if kind is not None:
            return eng.push(land, "pipe", (self, "_failed", (o, kind)))
        if o.venue == "pool":
            send = land - min(lat, f.send.quantile(u_of(key + ("send",))))
            return eng.push(send, "pipe", (self, "_presend", (o, land)))
        eng.push(land, "pipe", (self, "_landed", ("buy", o)))

    def sell(self, o: P.Order) -> None:
        eng, r = self.pipe.eng, self.pipe.strat_of(o.pid)
        key = (P.base_name(r), o.mint, "sell") if o.leg == 0 else (P.base_name(r), o.mint, "sell", o.leg)
        eng.push(o.signal_ms + self.model.fit.sell.quantile(u_of(key)), "pipe", (self, "_landed", ("sell", o)))

    def _failed(self, at: float, data) -> None:
        o, kind = data
        self.pipe.buy_failed(o.pid, at, kind, self.model.fit.failed_l(kind))

    def _presend(self, at: float, data) -> None:
        """The live pre-send check of a pool buy on the reserves at its send: run away beyond the tolerance, a skip
        without a send or a fee; else the bound from the fresher quote, never looser than the signal's."""
        o, land = data
        pipe = self.pipe
        tok = pipe.eng.tokens.get(o.mint)
        spend = o.stake_l or int(o.limit_l / (1 + C.SLIP_TOL))
        now = C.pool_buy(spend, tok.pb, tok.pq, tok.amm_fee_bps or C.DEFAULT_FEE_BPS) \
            if tok is not None and tok.pb and tok.pq else 0
        if now > 0 and o.tokens > 0:
            run = o.tokens / now - 1
            if run > self.buy_tol:
                name = pipe.strat_of(o.pid).name
                pipe.buy_failed(o.pid, at, f"{RAN_AWAY} (+{run * 100:.0f} %)", 0)
                pipe.skip(name, o.mint, RAN_AWAY)
                return
            o = dataclasses.replace(o, least=max(int(now / (1 + self.buy_tol)), int(o.tokens / (1 + self.buy_tol))))
        pipe.eng.push(land, "pipe", (self, "_landed", ("buy", o)))

    def _landed(self, at: float, data) -> None:
        """Landed: the fill waits for the coin's next recorded trade (on_trade), at most FILL_WAIT_MS."""
        side, o = data
        item = [side, o, False]
        self.wait.setdefault(o.mint, []).append(item)
        self.pipe.eng.push(at + FILL_WAIT_MS, "pipe", (self, "_due", item))

    def on_trade(self, table: str, row: dict) -> None:
        w = self.wait.pop(row.get("mint"), None) if self.wait else None
        for item in w or ():
            if not item[2]:
                item[2] = True
                self._fill(row["t"], item[0], item[1])

    def _due(self, at: float, item: list) -> None:
        if item[2]:
            return
        item[2] = True
        w = self.wait.get(item[1].mint)
        if w is not None:
            w.remove(item)
            if not w:
                self.wait.pop(item[1].mint, None)
        self._fill(at, item[0], item[1])

    def _fill(self, at: float, side: str, o: P.Order) -> None:
        pipe = self.pipe
        eng, f = pipe.eng, self.model.fit
        c = eng.cost_of(pipe.strat_of(o.pid).name)
        tok = eng.tokens.get(o.mint)
        if side == "sell":
            v = eng.sale_value(tok, o.tokens, c)
            if v is None:                                     # curve done, pool not seen yet
                if at - o.signal_ms < STUCK_MS:
                    eng.push(at + 2_000, "pipe", (self, "_landed", ("sell", o)))
                    return None
                return pipe.sold(o.pid, at, o.tokens, 0, f.tx_l(), stuck=True)
            if v < o.limit_l:
                return pipe.sell_failed(o.pid, at, "under the floor", f.failed_l())
            return pipe.sold(o.pid, at, o.tokens, self.squeeze_sell(o, tok, v, c), f.tx_l())
        if tok is None:
            return pipe.buy_failed(o.pid, at, "token gone", f.failed_l())
        if o.venue == "pool":
            if not tok.pq or not tok.pb:
                return pipe.buy_failed(o.pid, at, "no pool state", f.failed_l())
            spend = o.stake_l or int(o.limit_l / (1 + C.SLIP_TOL))
            got = C.pool_buy(spend, tok.pb, tok.pq, max(tok.amm_fee_bps, c.fee_bps_floor))
            if got <= 0:
                return pipe.buy_failed(o.pid, at, "nothing filled", f.failed_l())
            least = o.least or max(1, int(o.tokens / (1 + self.buy_tol)))
            if got < least:
                return pipe.buy_failed(o.pid, at, RAN_AWAY_LANDING, f.failed_l("6040"))
            return pipe.bought(o.pid, at, self.squeeze_pool_buy(o, tok, spend, got, least, c), spend, f.tx_l())
        if not tok.on_curve:
            return pipe.buy_failed(o.pid, at, "curve completed before the buy landed", f.failed_l())
        want = min(o.tokens, tok.rt)
        if want <= 0:
            return pipe.buy_failed(o.pid, at, "nothing filled", f.failed_l())
        cost = P.curve_cost(want, tok.vs, tok.vt, max(tok.fee_bps, c.fee_bps_floor))
        cap = self.curve_cap(o)
        if cost > cap:
            return pipe.buy_failed(o.pid, at, "slippage", f.failed_l())
        pipe.bought(o.pid, at, want, self.squeeze_curve_buy(o, tok, want, cost, cap, c), f.tx_l())

    # E1's hooks (slippage_e1.BoundExecutor): the curve buy's cost cap and what a sandwich leaves of a fill; here
    # the live cap and no sandwich.
    def curve_cap(self, o: P.Order) -> int:
        return o.limit_l

    def squeeze_pool_buy(self, o: P.Order, tok, spend: int, got: int, least: int, c) -> int:
        return got

    def squeeze_curve_buy(self, o: P.Order, tok, want: int, cost: int, cap: int, c) -> int:
        return cost

    def squeeze_sell(self, o: P.Order, tok, v: int, c) -> int:
        return v


class Book(P.Pipeline):
    """A realistic paper book: its strategies through a RealExecutor, every realised result into its paper wallet."""

    def buy_failed(self, pid: int, at: float, why: str, fee_l: int) -> None:
        if pid in self.pos and self.exec.wallet is not None:
            self.exec.wallet.book(-int(fee_l))
        super().buy_failed(pid, at, why, fee_l)

    def bought(self, pid: int, at: float, tokens: int, cost_l: int, fee_l: int) -> None:
        p, w = self.pos.get(pid), self.exec.wallet
        if isinstance(w, TenWallet) and p is not None and p["state"] == "pending":   # P3: the buy made its account
            p["rent_l"] = RENT_L
            w.rent_l += RENT_L
        super().bought(pid, at, tokens, cost_l, fee_l)

    def _close(self, p: dict, at: float) -> None:
        rent, w = p.pop("rent_l", 0), self.exec.wallet
        if rent and isinstance(w, TenWallet):
            w.rent_l -= rent                                  # the last sale closes the account: the rent is back
            if p.get("exit_why") == "stuck":                  # given up, tokens still in it: never closed, lost
                p["fees_l"] += rent
                w.rent_lost += 1
        super()._close(p, at)
        if self.exec.wallet is not None:
            pnl = p["proceeds_l"] - p["cost_l"] - p["fees_l"]
            self.exec.wallet.book(pnl, pnl / (p["stake_l"] or 1))

    def status(self) -> dict:
        out = super().status()
        w = self.exec.wallet
        if w is not None:
            open_l = self.exec.open_l()
            out["wallet"] = {"sol": (w.cash_l(open_l) + open_l + getattr(w, "rent_l", 0)) / C.LAMPORTS,
                             "pnl_sol": w.pnl_l / C.LAMPORTS,
                             "trades": w.n, "refills": w.refills}
        return out


def realistic(s: P.Strategy) -> P.Strategy:
    """A strategy as a realistic book trades it: the stake is the paper wallet's (the Risk limits, as live)."""
    return dataclasses.replace(s, stake_sol=math.inf)


def ideal(s: P.Strategy) -> P.Strategy:
    """The old paper book's twin: the same strategy and latency draws under `<name>_ideal`, 0.1 SOL a trade."""
    return dataclasses.replace(s, name=s.name + IDEAL, p={**s.p, "base": P.base_name(s)},
                               label=f"{s.label}; the old paper model (0.4 to 3 s, 0.1 SOL) until 2026-11-06")


def books(eng, strategies: list[P.Strategy], model: Model, wallets: dict | None = None, kill=None) -> list[Book]:
    """One realistic book per strategy on the engine, each with its paper wallet (`wallets`: name -> PaperWallet,
    filled in for the new ones). P_pool0_wait_tol60 is left out: the realistic P_pool0_wait has the live bound."""
    wallets = wallets if wallets is not None else {}
    out = []
    for s in strategies:
        if s.p.get("buy_tol") is not None:
            continue
        w = wallets.setdefault(s.name, PaperWallet())
        eng.rule_costs[s.name] = RealCosts(model=model)
        out.append(eng.add_pipe(Book(eng, [realistic(s)], RealExecutor(model, w), name="realistic", kill=kill)))
    return out


def small_books(eng, model: Model, wallets: dict | None = None, kill=None, small=None) -> list[Book]:
    """R2: one realistic book per small-wallet pick (SMALL), on its own START_SOL paper wallet (`wallets`, filled in
    for new ones) with its fixed sizing; it draws its latency with its strategy's key, so it gets the fills of the
    strategy's own realistic book and differs only in its stakes and slots."""
    wallets = wallets if wallets is not None else {}
    out = []
    for name, base, share, max_open, brake in (SMALL if small is None else small):
        s = P.BY_NAME[base]
        v = dataclasses.replace(s, name=name, p={**s.p, "base": base}, stake_sol=math.inf,
                                label=f"{s.label}; R2 small wallet: {share * 100:g} % of the wallet, at most "
                                      f"{max_open} open, brake {'on' if brake else 'off'}, from {START_SOL} SOL")
        m = FixedSizing(model, small_cfg(share, max_open, brake))
        w = wallets.setdefault(name, PaperWallet())
        eng.rule_costs[name] = RealCosts(model=m)
        out.append(eng.add_pipe(Book(eng, [v], RealExecutor(m, w), name="realistic", kill=kill)))
    return out


def ten_books(eng, model: Model, wallets: dict | None = None, kill=None, ten=None,
              now_ms: int | None = None) -> list[Book]:
    """P3: one realistic book per pre-registered rule (TEN), on its own TenWallet (`wallets`, filled in for new ones,
    started at now_ms) with the live sizing fixed (small_cfg: TEN_SHARE, TEN_OPEN, the brake, floor 0); it draws its
    latency with its strategy's key, as R2's books."""
    wallets = wallets if wallets is not None else {}
    now = now_ms or int(time.time() * 1000)
    out = []
    for name, base in (TEN if ten is None else ten):
        s = P.BY_NAME[base]
        v = dataclasses.replace(s, name=name, p={**s.p, "base": base}, stake_sol=math.inf,
                                label=f"{s.label}; P3 10 EUR: {TEN_SOL} SOL, {TEN_SHARE * 100:g} % of the wallet, "
                                      f"{TEN_OPEN} open, no top-up")
        m = FixedSizing(model, small_cfg(TEN_SHARE, TEN_OPEN, TEN_BRAKE))
        w = wallets.get(name)
        if not isinstance(w, TenWallet):
            w = wallets[name] = TenWallet.from_json(w.to_json() if w is not None else None)
        w.since_ms = w.since_ms or now
        eng.rule_costs[name] = RealCosts(model=m)
        out.append(eng.add_pipe(Book(eng, [v], RealExecutor(m, w), name="realistic", kill=kill)))
    return out


def factory_books(eng, model: Model, wallets: dict | None = None, kill=None, specs=None) -> list[Book]:
    """F3: one realistic book per active factory book (factory.active_specs: (name, params)), on its own START_SOL
    paper wallet with its sizing fixed as found; the owner's block list (without its mint lines) where its filter
    names it."""
    from . import factory as F
    wallets = wallets if wallets is not None else {}
    out = []
    for name, p in (F.active_specs() if specs is None else specs):
        s = F.strategy_of(p, name, stake_sol=math.inf)
        m = FixedSizing(model, small_cfg(float(p["share"]), int(p["max_open"]), bool(p["brake"])))
        w = wallets.setdefault(name, PaperWallet())
        eng.rule_costs[name] = RealCosts(model=m)
        b = eng.add_pipe(Book(eng, [s], RealExecutor(m, w), name="realistic", kill=kill))
        if p.get("block"):
            b.blocked = F.Unminted()
        out.append(b)
    return out


def factory_status(state: dict | None, eur: float | None, taint: dict | None = None) -> list[dict]:
    """F3's active books' paper wallets (factory.status) less their tainted trades (P1, taint_by_book); none when the
    factory has not run."""
    from . import factory as F
    return [less_taint(r, taint, eur) for r in F.status(F.read_books(F.factory_dir()), state, eur)]


def sol_eur() -> float | None:
    """One SOL in euro: notify.sol_eur (the engine's rate or Kraken's public ticker), else the owner's target file's
    last value over its SOL; None if neither."""
    try:
        from ..ops import notify
        v = notify.sol_eur()
        if v:
            return float(v)
    except Exception:                                        # noqa: BLE001 - the file next
        pass
    d = read_json(reports_dir() / "target_eur.json") or {}
    try:
        return float(d["value_eur"]) / float(d["sol"]) if float(d.get("sol") or 0) > 0 else None
    except (KeyError, TypeError, ValueError):
        return None


def small_status(state: dict | None, eur: float | None, small=None, taint: dict | None = None,
                 stale_: dict | None = None, ledger: list[dict] | None = None,
                 failed: list[dict] | None = None) -> list[dict]:
    """The small-wallet books' paper wallets: with the paper `ledger`, each replayed from its kept rows (replay:
    restart, tainted and stale rows dropped before sizing, R2's top-up, results/ten_eur_replay_prereg.md), what it
    holds (start, top-ups, every replayed result) in SOL and euro, its P&L, paid trades, top-ups, the counts left out
    (`tainted`, `stale`, `unpaid`). Without a ledger (the card) the collector's wallets from state.json less the
    tainted (taint_by_book) and stale (stale_by_book) trades' P&L, as before the replay."""
    pw = (state or {}).get("paper_wallets") or {}
    out = []
    for name, base, share, max_open, brake in (SMALL if small is None else small):
        w = PaperWallet.from_json(pw.get(name)) if name in pw else None
        row = {"book": name, "strategy": base, "share": share, "max_open": max_open, "brake": brake}
        if ledger is not None:
            mine = [r for r in ledger if r.get("rule") == name and r.get("exit_why") != "restart"]
            n_t, s_t = taint_by_book(mine).get(name, (0, 0.0))
            n_s, s_s = stale_by_book(mine).get(name, (0, 0.0))
            rp = replay([r for r in mine if not tainted(r) and not stale(r)],
                        [x for x in failed or [] if x.get("rule") == name], PaperWallet(),
                        small_cfg(share, max_open, brake))
            v = rp["wallet"]
            sol = (v.start_l + v.pnl_l) / C.LAMPORTS
            out.append(row | {"sol": sol, "eur": sol * eur if eur else None, "pnl_sol": v.pnl_l / C.LAMPORTS,
                              "trades": len(rp["paid"]), "refills": v.refills, "started": w is not None,
                              "tainted": n_t, "tainted_sol": s_t, "stale": n_s, "stale_sol": s_s,
                              "unpaid": rp["unpaid"]})
            continue
        sol = (w.start_l + w.pnl_l) / C.LAMPORTS if w is not None else START_SOL
        out.append(less_stale(less_taint(row | {
            "sol": sol, "eur": sol * eur if eur else None, "pnl_sol": w.pnl_l / C.LAMPORTS if w else 0.0,
            "trades": w.n if w else 0, "refills": w.refills if w else 0, "started": w is not None}, taint, eur),
            stale_, eur))
    return out


def small_md(rows: list[dict], eur: float | None) -> list[str]:
    if not rows:
        return []
    md = [f"Small-wallet paper books (R2, results/pumpfun_smallwallet_r2.md): {START_SOL} SOL each from the deploy, "
          f"sizing fixed as picked; 1 SOL = {'n/a' if not eur else format(eur, '.2f')} EUR.", "",
          "| book | strategy | share | max open | brake | wallet SOL | wallet EUR | P&L SOL | trades | top-ups |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        eur_ = "n/a" if r["eur"] is None else f"{r['eur']:.2f}"
        md.append(f"| {r['book']} | {r['strategy']} | {r['share'] * 100:g} % | {r['max_open']} | "
                  f"{'on' if r['brake'] else 'off'} | {r['sol']:.3f} | {eur_} | {r['pnl_sol']:+.3f} | {r['trades']} | "
                  f"{r['refills']} |")
    return md + taint_note(rows) + stale_note(rows) + replay_note(rows) + [""]


def ten_trials(ten=None) -> list[dict]:
    return [{"id": f"hand:p3:ten_eur:{name}", "family": "hand", "n": 1, "sharpe": None, "source": TEN_PREREG}
            for name, _ in (TEN if ten is None else ten)]


def ten_stats(rows: list[dict], fails: list[dict]) -> dict:
    """P3's numbers of one book's closed trades (restart and tainted rows already out) and failed buys: a trade's
    return after all costs is its ret (fees and lost rent in its P&L) less the failed buys' fees over the trades'
    stakes; their mean, median and the mean's 95 % percentile bootstrap band (TEN_DRAWS, TEN_SEED; none under
    TEN_MIN_TRADES)."""
    rets, stakes = [], 0.0
    for r in rows:
        ret = _f(r.get("ret"))
        if ret is not None:
            rets.append(ret)
            stakes += _f(r.get("stake_sol")) or 0.0
    fee = -sum(_f(x.get("pnl_sol")) or 0.0 for x in fails)
    x = np.asarray(rets, dtype=float) - (fee / stakes if stakes > 0 else 0.0)
    band = None
    if len(x) >= TEN_MIN_TRADES:
        rng = np.random.default_rng(TEN_SEED)
        m = x[rng.integers(0, len(x), (TEN_DRAWS, len(x)))].mean(axis=1)
        band = [float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))]
    return {"trades": len(x), "mean": float(x.mean()) if len(x) else None,
            "median": float(np.median(x)) if len(x) else None, "band": band, "failed": len(fails),
            "failed_fee_sol": fee}


REPLAY_PREREG = "results/ten_eur_replay_prereg.md"


def replay(rows: list[dict], fails: list[dict], wallet: PaperWallet, cfg: LiveConfig) -> dict:
    """results/ten_eur_replay_prereg.md: one book's kept closed ledger rows (restart, tainted and stale rows already
    out) and failed buys replayed on a fresh `wallet` in time order (a buy at its landing, a close at exit_ms, closes
    first): each buy sized by cfg on the replayed wallet as the collector sizes it (RealExecutor.ready and buy: the
    wallet's limits, a PaperWallet's top-up with nothing open, a free slot, stake with its slippage room, reserve
    and NEED_L), at most the ledger's stake where that is not a whole 0.01 SOL (the sizing rounds down to 0.01, so
    such a stake was cut to pipeline.MAX_IMPACT of the coin's depth, a cap the replay keeps); a paid trade's P&L its
    ledger return times its replayed stake, a loss never beyond what the wallet holds; a failed buy's fee booked
    only when the buy could have been paid. {"wallet", "paid": the paid rows with their replayed stake_sol and
    pnl_sol, "failed": the failed buys booked, "unpaid": rows the wallet could not pay}."""
    ev = []
    for i, r in enumerate(rows):
        t0, t1, ret = _f(r.get("land_ms")) or _f(r.get("signal_ms")), _f(r.get("exit_ms")), _f(r.get("ret"))
        if t0 is None or ret is None:
            continue
        t1 = t0 if t1 is None or t1 < t0 else t1
        ev += [(t0, 2, i), (t1, 0 if t1 > t0 else 3, i)]
    for j, x in enumerate(fails):
        if (t := _f(x.get("land_ms")) or _f(x.get("signal_ms"))) is not None:
            ev.append((t, 1, j))
    ev.sort()
    held: dict[int, int] = {}                     # row -> its replayed stake in lamports, while open
    paid, booked, unpaid = [], [], 0
    rent = RENT_L if isinstance(wallet, TenWallet) else 0

    def stake_l(r: dict | None = None) -> int:
        open_l = sum(held.values())
        lim, why = wallet.limits(open_l, cfg)
        if why and not held and wallet.top_up():
            lim, why = wallet.limits(0, cfg)
        s = int(round(lim.stake_sol * C.LAMPORTS))
        cut = _f((r or {}).get("stake_sol"))
        if cut is not None and abs(cut * 100 - round(cut * 100)) > 1e-6:      # the depth cap, not the sizing
            s = min(s, int(round(cut * C.LAMPORTS)))
        if s <= 0 or len(held) >= cfg.max_open or wallet.cash_l(open_l) < int(s * (1 + C.SLIP_TOL)) \
                + int(RESERVE_SOL * C.LAMPORTS) + wallet.NEED_L:
            return 0
        return s

    for _, kind, i in ev:
        if kind == 2:
            if (s := stake_l(rows[i])) > 0:
                held[i] = s
                if rent:
                    wallet.rent_l += rent
            else:
                unpaid += 1
        elif kind == 1:
            if stake_l() > 0:
                fee = min(0, int(round((_f(fails[i].get("pnl_sol")) or 0.0) * C.LAMPORTS)))
                wallet.book(max(fee, -(wallet.start_l + wallet.pnl_l)))
                booked.append(fails[i])
        elif i in held:
            s, ret = held.pop(i), _f(rows[i].get("ret"))
            if rent:
                wallet.rent_l -= rent
            pnl = max(int(round(ret * s)), -(wallet.start_l + wallet.pnl_l))
            wallet.book(pnl, ret)
            paid.append({**rows[i], "stake_sol": s / C.LAMPORTS, "pnl_sol": pnl / C.LAMPORTS})
    return {"wallet": wallet, "paid": paid, "failed": booked, "unpaid": unpaid}


def ten_status(state: dict | None, ledger: list[dict], failed: list[dict], eur: float | None, gap: dict | None,
               now_ms: int, ten=None, skip_stale: bool = True) -> list[dict]:
    """P3's books, each replayed from its ledger rows without restart, tainted rows (P1) and, with skip_stale, stale
    rows (the pool state fix), dropped before sizing (replay, results/ten_eur_replay_prereg.md): the wallet (start and
    every replayed result, held rent counted as the wallet's) in SOL and euro, ten_stats on the paid trades at their
    replayed stakes, the rows it could not pay (`unpaid`), the days since the start (state.json), whether it can still
    pay a trade, and the gate for real money (TEN_DAYS days, mean and band's lower end above 0, P2's `gap` passing,
    P1 out)."""
    pw = (state or {}).get("paper_wallets") or {}
    need = int(Z.MIN_STAKE_SOL * (1 + C.SLIP_TOL) * C.LAMPORTS) + int(RESERVE_SOL * C.LAMPORTS) + RENT_L
    out = []
    for name, base in (TEN if ten is None else ten):
        w = TenWallet.from_json(pw.get(name)) if name in pw else None
        mine = [r for r in ledger if r.get("rule") == name and r.get("exit_why") != "restart"]
        n_t, s_t = taint_by_book(mine).get(name, (0, 0.0))
        n_s, s_s = stale_by_book(mine).get(name, (0, 0.0)) if skip_stale else (0, 0.0)
        rp = replay([r for r in mine if not tainted(r) and not (skip_stale and stale(r))],
                    [x for x in failed if x.get("rule") == name], TenWallet(),
                    small_cfg(TEN_SHARE, TEN_OPEN, TEN_BRAKE))
        st, v = ten_stats(rp["paid"], rp["failed"]), rp["wallet"]
        sol = (v.start_l + v.pnl_l) / C.LAMPORTS
        days = (now_ms - w.since_ms) / DAY_MS if w is not None and w.since_ms else 0.0
        gate = {"days": days >= TEN_DAYS, "mean": st["mean"] is not None and st["mean"] > 0,
                "band": st["band"] is not None and st["band"][0] > 0, "gap": (gap or {}).get("pass") is True,
                "taint": True}
        out.append({"book": name, "strategy": base, "start_sol": TEN_SOL, "sol": sol, "eur": sol * eur if eur else None,
                    "pnl_sol": v.pnl_l / C.LAMPORTS, **st, "days": days,
                    "since_ms": w.since_ms if w is not None else None, "rent_lost": w.rent_lost if w else 0,
                    "can_pay": sol * C.LAMPORTS >= need, "tainted": n_t, "tainted_sol": s_t, "stale": n_s,
                    "stale_sol": s_s, "unpaid": rp["unpaid"],
                    "gap_pts": (gap or {}).get("pts"), "gate": gate, "pass": all(gate.values()),
                    "started": w is not None})
    return out


TEN_GATE = {"days": f"{TEN_DAYS} days", "mean": "mean above 0", "band": "band above 0",
            "gap": f"P2 gap under {TEN_GAP_PTS:g} points", "taint": "P1 out"}


def ten_gate_text(r: dict) -> str:
    """"passes", or "fails: <the conditions not met>"."""
    bad = [TEN_GATE[k] for k, ok in (r.get("gate") or {}).items() if not ok]
    return "passes (the owner decides)" if r.get("pass") else "fails: " + ", ".join(bad)


def ten_md(rows: list[dict], eur: float | None) -> list[str]:
    if not rows:
        return []

    def pc(x):
        return "n/a" if x is None else f"{x * 100:+.1f} %"
    md = [f"10 EUR paper books (P3, {TEN_PREREG}): {TEN_SOL} SOL each from its start, no top-up, the live sizing "
          f"({TEN_SHARE * 100:g} % of the wallet, {TEN_OPEN} open, brake on), every fee of the fit, the token "
          f"account's rent ({RENT_L / C.LAMPORTS:.4f} SOL) held while open; per trade after all costs; 1 SOL = "
          f"{'n/a' if not eur else format(eur, '.2f')} EUR. The gate for real money (the owner decides): "
          f"{TEN_DAYS} days, mean and the band's lower end above 0, P2's gap under {TEN_GAP_PTS:g} points, P1's "
          "taint out.", "",
          "| book | wallet SOL | wallet EUR | trades | mean | median | 95 % band | days | gate |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        eur_ = "n/a" if r["eur"] is None else f"{r['eur']:.2f}"
        band = "n/a" if not r["band"] else f"{pc(r['band'][0])} to {pc(r['band'][1])}"
        md.append(f"| {r['book']} | {r['sol']:.4f}{'' if r['can_pay'] else ' (cannot pay a trade)'} | {eur_} | "
                  f"{r['trades']} | {pc(r['mean'])} | {pc(r['median'])} | {band} | {r['days']:.1f} | "
                  f"{ten_gate_text(r)} |")
    return md + taint_note(rows) + stale_note(rows) + replay_note(rows) + [""]


def taint_note(rows: list[dict]) -> list[str]:
    """The line under a wallet table: the tainted trades (P1) left out of it, if any."""
    n, s = sum(r.get("tainted") or 0 for r in rows), sum(r.get("tainted_sol") or 0.0 for r in rows)
    return ["", f"Left out: {n} trades the late-row bug made before {FIX_DAY} ({s:+.3f} SOL; P1, "
                f"results/pumpfun_ledger_taint_p1.md)."] if n else []


# ---------------------------------------------------------------- P1: rows the late-row bug made

FIX_MS = int(datetime(2026, 10, 28, 19, 40, tzinfo=timezone.utc).timestamp() * 1000)   # d84b252's deploy
FIX_DAY = "2026-10-28 19:40 UTC"


def tainted(r: dict) -> bool:
    """P1 (results/pumpfun_ledger_taint_p1_prereg.md): a paper ledger row the late-row bug made. Until d84b252
    (deployed FIX_MS) the engine took a pool trade the collector handed over late at its old slot time, so a pending
    buy could fill before it landed and a book could sell on a spike from before its entry. Tainted when it closed
    before the deploy with hold_s < 0, or its exit was decided before the landing (exit_signal_ms < land_ms), or it
    landed before its signal (land_ms < signal_ms); an empty field leaves its condition false. A row closed at or
    after the deploy is never tainted by the date condition. Fills on a late row before the landing (a fill at a
    pool state older than the landing, a negative slip far below the signal price) cannot all be told apart from
    the ledger alone, since a real dump between signal and landing gives the same row, and are left in: on
    2026-10-28 this rule took 12,592 of 113,087 rows, the stricter one (also closed before the deploy with
    slip < -0.5, reported only) 453 more (results/pumpfun_ledger_taint_p1.md). The rule was fixed before counting.
    Nothing rewrites the ledger; every reader skips these rows and counts them."""
    sig, land, xsig, ex, hold = (_f(r.get(k)) for k in ("signal_ms", "land_ms", "exit_signal_ms", "exit_ms",
                                                         "hold_s"))
    return bool((ex is not None and ex < FIX_MS and hold is not None and hold < 0)
                or (xsig is not None and land is not None and xsig < land)
                or (land is not None and sig is not None and land < sig))


def untainted(rows) -> tuple[list[dict], int]:
    """(the rows tainted() keeps, how many it skipped)."""
    rows = list(rows)
    out = [r for r in rows if not tainted(r)]
    return out, len(rows) - len(out)


def taint_by_book(rows) -> dict[str, tuple[int, float]]:
    """{book: (tainted closed trades, their P&L in SOL)} of a paper ledger."""
    out: dict[str, tuple[int, float]] = {}
    for r in rows:
        if tainted(r):
            n, s = out.get(r.get("rule") or "?", (0, 0.0))
            out[r.get("rule") or "?"] = (n + 1, s + (_f(r.get("pnl_sol")) or 0.0))
    return out


def ledger_taint() -> dict[str, tuple[int, float]]:
    """taint_by_book of the collector's paper ledger ({} when it cannot be read)."""
    from .live import paper_dir
    return taint_by_book(read_csv(paper_dir() / "ledger.csv"))


def less_taint(row: dict, taint: dict | None, eur: float | None) -> dict:
    """A paper wallet's status row less its book's tainted trades: wallet and P&L without their P&L, trades without
    them, and `tainted` (the count left out) and `tainted_sol` (their P&L)."""
    n, s = (taint or {}).get(row["book"], (0, 0.0))
    out = {**row, "tainted": n, "tainted_sol": s}
    if n:
        out.update(sol=row["sol"] - s, pnl_sol=row["pnl_sol"] - s, trades=max(0, row["trades"] - n))
        out["eur"] = out["sol"] * eur if eur else None
    return out


# ---------------------------------------------------------------- G1's stale pool state: rows the fix restates

STALE_PATH = Path(__file__).resolve().parents[2] / "results" / "pumpfun_pool_state_fix_rows.json"
STALE_NOTE = "results/pumpfun_pool_state_fix.md"
STALE_KEYS: frozenset | None = None                  # read once from STALE_PATH
# The collector's first start with the fix (2026-11-16 08:04:57 UTC, the first close after its restart rows): every
# row closed from then filled on the newest state, on the read where G1's rule holds
# (results/pumpfun_stale_after_fix.md)
FRESH_FROM_MS = 1794816297514


def stale_key(r: dict) -> str:
    """A ledger row's key in STALE_PATH: a hash of its book, coin and signal time (no address in the file)."""
    sig = _f(r.get("signal_ms"))
    raw = f"{r.get('rule') or ''}|{r.get('mint') or ''}|{int(sig) if sig is not None else ''}"
    return hashlib.blake2b(raw.encode(), digest_size=8).hexdigest()


def stale_keys() -> frozenset:
    global STALE_KEYS
    if STALE_KEYS is None:
        d = read_json(STALE_PATH)
        STALE_KEYS = frozenset((d or {}).get("keys") or []) if isinstance(d, dict) else frozenset()
    return STALE_KEYS


def stale(r: dict) -> bool:
    """results/pumpfun_pool_state_fix_prereg.md: a paper ledger row of a restated book that filled on a stale pool
    state (G1: sim.Engine.pool_state dropped a pool read of a later slot once the stream gave a pool trade;
    reconcile_g1.stale_fill), listed in STALE_PATH from the study's run. The shadow fills on the newest state since
    the fix (sim.Engine(fresh_pool=True)). Nothing rewrites the ledger; the readers of these books skip these rows
    and count them, as P1's. A row closed from FRESH_FROM_MS is never stale: the keys run to 2026-11-23 and took 755
    rows the fixed shadow had filled on the read (results/pumpfun_stale_after_fix.md)."""
    keys = stale_keys()
    if not keys or (_f(r.get("exit_ms")) or 0) >= FRESH_FROM_MS:
        return False
    return stale_key(r) in keys


def stale_by_book(rows) -> dict[str, tuple[int, float]]:
    """{book: (stale closed trades not P1-tainted, their P&L in SOL)} of a paper ledger."""
    out: dict[str, tuple[int, float]] = {}
    for r in rows:
        if not tainted(r) and stale(r):
            n, s = out.get(r.get("rule") or "?", (0, 0.0))
            out[r.get("rule") or "?"] = (n + 1, s + (_f(r.get("pnl_sol")) or 0.0))
    return out


def less_stale(row: dict, st: dict | None, eur: float | None) -> dict:
    """less_taint for the stale rows: `stale` and `stale_sol`."""
    n, s = (st or {}).get(row["book"], (0, 0.0))
    out = {**row, "stale": n, "stale_sol": s}
    if n:
        out.update(sol=row["sol"] - s, pnl_sol=row["pnl_sol"] - s, trades=max(0, row["trades"] - n))
        out["eur"] = out["sol"] * eur if eur else None
    return out


def stale_note(rows: list[dict]) -> list[str]:
    """The line under a wallet table: the stale rows left out of it, if any."""
    n, s = sum(r.get("stale") or 0 for r in rows), sum(r.get("stale_sol") or 0.0 for r in rows)
    return ["", f"Left out: {n} trades filled on a stale pool state before the fix ({s:+.3f} SOL; "
                f"{STALE_NOTE})."] if n else []


def replay_note(rows: list[dict]) -> list[str]:
    """The line under a replayed wallet table: how it was made, and the rows the replayed wallet could not pay."""
    if not any("unpaid" in r for r in rows):
        return []
    n = sum(r.get("unpaid") or 0 for r in rows)
    return ["", f"Wallets replayed from the kept ledger rows, every stake from the replayed wallet ({REPLAY_PREREG}); "
                f"{n} rows the replayed wallet could not pay."]


# ---------------------------------------------------------------- calibration

def _f(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def calibrate(live_rows: list[dict], paper_rows: list[dict], since_ms: int, until_ms: int, rule: str = TWIN) -> dict:
    """The live bot against the realistic paper twin on the same coins (each side's first closed entry of a coin from
    since_ms to until_ms, entered within MATCH_MS of each other): the paper's entry and exit price over the live's
    less 1, and the P&L difference in points (paper return less live return, x 100)."""
    skipped = 0

    def first(rows, live):
        nonlocal skipped
        out = {}
        for r in rows:
            sig, ret = _f(r.get("signal_ms")), _f(r.get("ret"))
            if r.get("rule") != rule or sig is None or ret is None or not since_ms <= sig < until_ms:
                continue
            if live and r.get("mode") not in ("test", "full"):
                continue
            if not live and r.get("exit_why") == "restart":
                continue
            if not live and tainted(r):                      # P1: made by the late-row bug, skipped and counted
                skipped += 1
                continue
            if r.get("mint") and (r["mint"] not in out or sig < _f(out[r["mint"]]["signal_ms"])):
                out[r["mint"]] = r
        return out
    lv, pp = first(live_rows, True), first(paper_rows, False)
    pairs = []
    for m, a in lv.items():
        b = pp.get(m)
        if b is None or abs(_f(a["signal_ms"]) - _f(b["signal_ms"])) > MATCH_MS:
            continue
        le, lx, pe, px = (_f(a.get("entry_price")), _f(a.get("exit_price")), _f(b.get("entry_price")),
                          _f(b.get("exit_price")))
        pairs.append({"mint": m, "symbol": a.get("symbol") or b.get("symbol"), "signal_ms": int(_f(a["signal_ms"])),
                      "live_ret": _f(a["ret"]), "paper_ret": _f(b["ret"]),
                      "d_entry": pe / le - 1 if pe and le else None, "d_exit": px / lx - 1 if px and lx else None,
                      "d_pts": (_f(b["ret"]) - _f(a["ret"])) * 100})

    def med(k):
        xs = [p[k] for p in pairs if p[k] is not None]
        return float(np.median(xs)) if xs else None
    d = [p["d_pts"] for p in pairs]
    return {"rule": rule, "from_ms": since_ms, "to_ms": until_ms, "live": len(lv), "paper": len(pp), "n": len(pairs),
            "tainted": skipped,
            "d_entry": med("d_entry"), "d_exit": med("d_exit"), "d_pts": med("d_pts"),
            "d_pts_mean": float(np.mean(d)) if d else None,
            "live_mean": float(np.mean([p["live_ret"] for p in pairs])) if pairs else None,
            "paper_mean": float(np.mean([p["paper_ret"] for p in pairs])) if pairs else None,
            "pairs": sorted(pairs, key=lambda p: p["signal_ms"])}


def verdict(cal: dict, days_covered: float) -> str:
    """calibrated, not calibrated, or not yet (under CALIB_DAYS of realistic paper or MIN_MATCHED matched trades)."""
    if days_covered < CALIB_DAYS or cal["n"] < MIN_MATCHED or cal["d_pts"] is None:
        return "not yet"
    return "calibrated" if abs(cal["d_pts"]) <= CALIB_POINTS else "not calibrated"


def read_csv(p: Path) -> list[dict]:
    try:
        with p.open(newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))
    except OSError:
        return []


def read_ledger(p: Path, keep) -> tuple[list[dict], dict[str, tuple[int, float]], dict[str, tuple[int, float]]]:
    """The paper ledger in one pass, for a reader that cannot hold it whole: (rows, taint_by_book, stale_by_book), both
    over every row; rows the whole row of each book keep(rule) names, of the other books one {rule, mint} per coin (the
    first), all P2's live_only reads of them: the coins the collector had."""
    rows: list[dict] = []
    taint: dict[str, tuple[int, float]] = {}
    st: dict[str, tuple[int, float]] = {}
    seen: set[str] = set()
    kept: dict[str, bool] = {}
    try:
        with p.open(newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                b = r.get("rule") or "?"
                if (t := tainted(r)) or stale(r):
                    by = taint if t else st
                    n, s = by.get(b, (0, 0.0))
                    by[b] = (n + 1, s + (_f(r.get("pnl_sol")) or 0.0))
                if (rule := r.get("rule") or "") not in kept:
                    kept[rule] = bool(keep(rule))
                if kept[rule]:
                    rows.append(r)
                elif (m := r.get("mint") or "") not in seen:
                    seen.add(m)
                    rows.append({"rule": sys.intern(rule), "mint": m})
    except OSError:
        pass
    return rows, taint, st


def daily_book(rule: str) -> bool:
    """The books daily() reads whole rows of: the live bot's rules (P2, P2R2, the calibration's twin), the 10 EUR books
    (P3), R2's small-wallet books (both replayed, results/ten_eur_replay_prereg.md) and E1's forward books. The
    ledger passed 580,208 rows (207 MB) on 2026-11-25: whole, as dicts, 1.4 GB, and the job (1 GB) was killed, exit
    137, two days running; taint and stale counts still cover every book."""
    from .selection_p2 import RULES
    from .slippage_e1 import parse
    return rule in RULES or rule == TWIN or rule in {n for n, _ in TEN} or rule in {x[0] for x in SMALL} \
        or parse(rule) is not None


def calib_line(cal: dict, word: str, days_covered: float) -> str:
    def pc(x):
        return "n/a" if x is None else f"{x * 100:+.1f} %"
    pts = "n/a" if cal["d_pts"] is None else f"{cal['d_pts']:+.1f} points"
    return (f"live vs realistic paper ({cal['rule']}, {days_covered:.1f} of {CALIB_DAYS} days): {cal['n']} matched "
            f"trades of {cal['live']} live and {cal['paper']} paper; entry price {pc(cal['d_entry'])}, exit price "
            f"{pc(cal['d_exit'])}, P&L median {pts} per trade (paper less live): {word}"
            + (f" ({cal['tainted']} paper trades of the late-row bug skipped)" if cal.get("tainted") else ""))


def daily(now_ms: int | None = None, write: bool = True) -> dict:
    """The daily job: the fit from the newest FIT_N live orders per field, the live settings, the calibration line of
    the last CALIB_DAYS days (realistic paper only: since state.json's realistic_since), into realistic.json/md and
    one row a day in realistic_calib.csv."""
    from . import measure
    from .live import paper_dir
    from .live_exec import data_dir
    now_ms = now_ms or int(time.time() * 1000)
    f = fit(measure.read_measured(data_dir() / "measured.jsonl"), now_ms)
    since = (read_json(paper_dir() / "state.json") or {}).get("realistic_since")
    lo = now_ms - CALIB_DAYS * DAY_MS
    start = max(lo, int(since)) if since else now_ms
    paper, taint, stale_ = read_ledger(paper_dir() / "ledger.csv", daily_book)
    failed = read_csv(paper_dir() / "failed.csv")
    cal = calibrate(read_csv(data_dir() / "ledger.csv"), paper, start, now_ms)
    covered = (now_ms - start) / DAY_MS
    word = verdict(cal, covered)
    eur = sol_eur()
    out = {"updated_ms": now_ms, "fit": f.to_json(), "config": LiveConfig.load().to_json(),
           "realistic_since": since, "calibration": cal | {"days": covered, "verdict": word,
                                                           "line": calib_line(cal, word, covered)},
           "sol_eur": eur, "small": small_status(read_json(paper_dir() / "state.json"), eur, ledger=paper,
                                                 failed=failed),
           "tainted": sum(n for n, _ in taint.values()), "stale": sum(n for n, _ in stale_.values())}
    try:                                                     # P2: paper minus live on all live signals
        from .selection_p2 import gate
        out["selection"] = gate(data_dir(), paper_dir(), paper)
    except Exception as e:                                   # noqa: BLE001 - the report goes out without it
        print(f"realistic: no selection gap ({type(e).__name__}: {e})", flush=True)
        out["selection"] = None
    try:                                                     # P2R2: the same on the realistic era only, shown only
        from .selection_p2r2 import gate as gate_r2
        out["selection_r2"] = gate_r2(data_dir(), paper_dir(), paper)
    except Exception as e:                                   # noqa: BLE001 - the report goes out without it
        print(f"realistic: no P2R2 gap ({type(e).__name__}: {e})", flush=True)
        out["selection_r2"] = None
    try:                                                     # P3: the 10 EUR books, their trials first
        from .. import metrics
        metrics.register(ten_trials())
        out["ten"] = ten_status(read_json(paper_dir() / "state.json"), paper, failed, eur, out["selection"], now_ms)
    except Exception as e:                                   # noqa: BLE001 - the report goes out without them
        print(f"realistic: no 10 EUR books ({type(e).__name__}: {e})", flush=True)
        out["ten"] = []
    try:                                                     # E1: the bound grid's forward books
        from .slippage_e1 import forward
        out["slippage"] = forward(paper, failed)
    except Exception as e:                                   # noqa: BLE001 - the report goes out without them
        print(f"realistic: no E1 books ({type(e).__name__}: {e})", flush=True)
        out["slippage"] = None
    try:                                                     # F3: the factory's books
        out["factory"] = factory_status(read_json(paper_dir() / "state.json"), eur, taint)
    except Exception as e:                                   # noqa: BLE001 - the report goes out without them
        print(f"realistic: no factory books ({type(e).__name__}: {e})", flush=True)
        out["factory"] = []
    if write:
        from .live_exec import write_json
        d = reports_dir()
        write_json(d / "realistic.json", out)
        (d / "realistic.md").write_text(markdown(out), encoding="utf-8")
        day = datetime.fromtimestamp(now_ms / 1000, timezone.utc).strftime("%Y-%m-%d")
        rows = [r for r in read_csv(d / "realistic_calib.csv") if r.get("day") != day]
        rows.append({"day": day, "n": cal["n"], "d_entry": cal["d_entry"], "d_exit": cal["d_exit"],
                     "d_pts": cal["d_pts"], "days": round(covered, 2), "verdict": word})
        cols = ["day", "n", "d_entry", "d_exit", "d_pts", "days", "verdict"]
        tmp = d / "realistic_calib.csv.tmp"
        with tmp.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
        tmp.replace(d / "realistic_calib.csv")
    return out


def field_stamp(x: dict | None, now_ms: int, source: str | None = None) -> tuple[str, str, str]:
    """A fit field's source, its count of live orders and its newest order's time and age (fit's live["fields"])."""
    x = x or {}
    t = x.get("newest_ms")
    age = "none" if t is None else (f"{datetime.fromtimestamp(t / 1000, timezone.utc):%Y-%m-%d %H:%M} UTC, "
                                    f"{max(0.0, (now_ms - t) / DAY_MS):.1f} days old")
    return source or x.get("source") or "fallback", str(int(x.get("n") or 0)), age


def markdown(d: dict) -> str:
    f = Fit.from_json(d["fit"])

    def ms(dist):
        x = describe(dist)
        return f"{x['median'] / 1000:.1f} s (10 to 90 %: {x['p10'] / 1000:.1f} to {x['p90'] / 1000:.1f} s)"
    fails = ", ".join(f"{k} {v * 100:.1f} %" for k, v in sorted(f.fail.items())) or "none"
    r6 = (f.live or {}).get("rate_6040")
    cfg = d.get("config") or {}
    fields = (f.live or {}).get("fields") or {}

    def stamp(name, source=None):
        return " | ".join(field_stamp(fields.get(name), d["updated_ms"], source))
    return "\n".join([
        "# pump.fun realistic paper", "",
        d["calibration"]["line"], "",
        *([d["selection"]["line"], ""] if (d.get("selection") or {}).get("line") else []),
        *([d["selection_r2"]["line"], ""] if (d.get("selection_r2") or {}).get("line") else []),
        *([f"The paper ledger holds {d['tainted']} trades the late-row bug made before {FIX_DAY}; every reader "
           "skips them (P1, results/pumpfun_ledger_taint_p1.md).", ""] if d.get("tainted") else []),
        *([f"It holds {d['stale']} trades of the restated books filled on a stale pool state before the fix; the P3, "
           f"R2 and E1 tables and the ladder skip them ({STALE_NOTE}).", ""] if d.get("stale") else []),
        f"The model every pipeline paper book trades by (lab/pumpfun_rt/realistic.py), fitted "
        f"{datetime.fromtimestamp(d['updated_ms'] / 1000, timezone.utc):%Y-%m-%d %H:%M} UTC from the live bot's "
        f"newest {(f.live or {}).get('n') or FIT_N} orders per field, of any age "
        f"({(f.live or {}).get('buys', 0)} buys, {(f.live or {}).get('sells', 0)} sales; a field with fewer takes the "
        "fixed fallback; results/pumpfun_realistic_fit_window.md).", "",
        "| what | model | source | orders | newest order |", "|---|---|---|---|---|",
        f"| buy, signal to landing | {ms(f.buy)} | {stamp('buy')} |",
        f"| sale, decision to landing | {ms(f.sell)} | {stamp('sell')} |",
        f"| buy, send to landing (the pre-send check) | {ms(f.send)} | {stamp('send')} |",
        f"| network fee per transaction | {f.fee_l / C.LAMPORTS:.6f} SOL, Sender tip {f.tip_l / C.LAMPORTS:.6f} SOL "
        f"| {stamp('fee')} |",
        f"| buy failures drawn per buy | {fails} | {stamp('fail')} |",
        f"| live 6040 rate per buy (modelled by the 60 % bound, not drawn) | "
        f"{'n/a' if r6 is None else f'{r6 * 100:.1f} %'} | {stamp('fail', 'live')} |", "",
        f"Paper wallet {START_SOL} SOL per book; sizing as live: limits {'wallet' if cfg.get('wallet') else 'fixed'}, "
        f"share {cfg.get('share', Z.SHARE) * 100:g} %, brake {'on' if cfg.get('brake', True) else 'off'}, floor "
        f"{cfg.get('floor_sol') if cfg.get('floor_sol') is not None else Z.PAUSE_BELOW_SOL} SOL, at most "
        f"{cfg.get('max_open', P.HARD_MAX_OPEN)} open, reserve {RESERVE_SOL} SOL.", "",
        *ten_md(d.get("ten") or [], d.get("sol_eur")),
        *small_md(d.get("small") or [], d.get("sol_eur")), *factory_md(d.get("factory") or [], d.get("sol_eur")),
        *(slippage_md(d["slippage"]) if "slippage" in d else [])])


def slippage_md(fw: dict | None) -> list[str]:
    from .slippage_e1 import forward_md
    return forward_md(fw)


def factory_md(rows: list[dict], eur: float | None) -> list[str]:
    from .factory import status_md
    return status_md(rows, eur)[:-1] + taint_note(rows) + [""] if rows else []


# ---------------------------------------------------------------- R1: the headline strategies, ideal and realistic

HEADLINE = (("P_pool0", "Y6"), ("P_pool0_wait", "Y8"), ("P_pool0_norug", "Y9"), ("P_pool0_top30", "Y9"),
            ("P_pool0_norug_top30", "Y9"), ("P_pool5_top30", "Y9"), ("P_pool0_smart2", "Y9"),
            ("P_pool0_wait_run20", "Y11"), ("P_pool0_wait_run20w", "Y11"), ("P_pool0_wait_lock", "Y12"),
            ("P_pool0_wait_lock_tight", "Y12"), ("P_pool0_wait_lock_half", "Y12"), ("P_pool0_wait_free10", "Y15"),
            ("P_pool0_wait_free30", "Y15"), ("P_pool0_wait_free_any", "Y15"), ("P_pool0_wait_free10_tight", "Y15"))
R1_STAKE_SOL = 0.1
R1_LIMITS = P.Limits(R1_STAKE_SOL, 4, P.HARD_MAX_EXPOSURE_SOL, P.HARD_MAX_DAILY_LOSS_SOL)
R1_CALIB_LIMITS = P.Limits(R1_STAKE_SOL, 1_000, math.inf, math.inf)
R1_TAIL_MS = 15 * 60_000
R1_KINDS = {"I": "ideal (old paper model, 0.1 SOL)", "R": "realistic fills, 0.1 SOL",
            "W": f"realistic, live sizing from {START_SOL} SOL"}


def run_r1(root=None, until_ms: int | None = None, log=print, model: Model | None = None) -> dict:
    """One replay of the record with three books per headline strategy (I the old model at 0.1 SOL, at most 4 open;
    R the realistic fills at 0.1 SOL, at most 4 open; W realistic with the live sizing on a START_SOL wallet) and the
    calibration books (P_pool0_wait realistic and ideal at 0.1 SOL without a slot, exposure or loss limit: every coin
    the strategy signals, so each of the live bot's coins has its paper trade). The Y9 filters on Y9's walk-forward
    models (select9: trained at the end of each day for the next), so they trade from the second recorded day; every
    book draws its latency with its strategy's own key. The fit: the newest FIT_N live orders per field up to the
    cutoff."""
    from . import early as EA
    from . import select9 as S9
    from . import selfeat as SF
    from . import selmodel as SM
    from . import sim, store
    from . import wallets as W
    from .study import WARM_DAYS, WINDOW_DAYS, span_of, warm_book
    from datetime import timedelta
    model = model or Model(fit(_measured(), until_ms or int(time.time() * 1000)))   # the live orders up to the cutoff
    all_days = [d for d in store.days(root) if until_ms is None or d <= SF.day_of(until_ms)]
    days = all_days[-WINDOW_DAYS:]
    if not days:
        return {"empty": True}
    warm = [d for d in all_days if d < days[0]][-WARM_DAYS:]
    t_lo, t_hi = span_of(days, root)
    t_hi = t_hi if until_ms is None else min(t_hi, until_ms)
    log(f"r1: {len(days)} day(s) {days[0]} to {days[-1]}, warm-up {len(warm)}")
    t0 = time.time()
    eng = sim.Engine([], book=warm_book(warm, root), decisions=False, entry_until=t_hi - R1_TAIL_MS,
                     wallets=W.warm(warm, root), snipers=EA.warm_snipers(warm, root), select=True)
    dm = S9.DayModels()
    dm.eng = eng
    eng.models = dm
    lab = eng.add_pipe(SF.LabelPipe(eng, S9.scenarios()["B"]))
    pipes = {}
    for name, _ in HEADLINE:
        s = P.BY_NAME[name]
        v = {k: dataclasses.replace(s, name=f"{name}@{k}", p={**s.p, "base": name}, stake_sol=R1_STAKE_SOL)
             for k in ("I", "R")}
        pipes[v["I"].name] = eng.add_pipe(P.Pipeline(eng, [v["I"]], P.PaperExecutor(), limits=R1_LIMITS,
                                                     name=v["I"].name))
        eng.rule_costs[v["R"].name] = RealCosts(model=model)
        pipes[v["R"].name] = eng.add_pipe(Book(eng, [v["R"]], RealExecutor(model), limits=R1_LIMITS,
                                               name=v["R"].name))
        w = realistic(dataclasses.replace(s, name=f"{name}@W", p={**s.p, "base": name}))
        eng.rule_costs[w.name] = RealCosts(model=model)
        pipes[w.name] = eng.add_pipe(Book(eng, [w], RealExecutor(model, PaperWallet()), name=w.name))
    s = P.BY_NAME[TWIN]
    cb = dataclasses.replace(s, name=f"{TWIN}@C", p={**s.p, "base": TWIN}, stake_sol=R1_STAKE_SOL)
    eng.rule_costs[cb.name] = RealCosts(model=model)
    cb_i = dataclasses.replace(cb, name=f"{TWIN}@CI")
    pipes[cb.name] = eng.add_pipe(Book(eng, [cb], RealExecutor(model), name=cb.name))
    pipes[cb_i.name] = eng.add_pipe(P.Pipeline(eng, [cb_i], P.PaperExecutor(), name=cb_i.name))
    for n in (cb.name, cb_i.name):                          # a measuring book: no slot, exposure or loss limit
        pipes[n].risk[n].limits = R1_CALIB_LIMITS
    trained = {}

    def next_day(day: str, n: int) -> None:
        nd = (datetime.strptime(day, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
        ms = SM.train(lab.table(), until_ms=SM.day_start(nd))
        dm.by_day[nd] = ms
        trained[nd] = [k for k in SM.LABELS if ms["sel_" + k].booster is not None]
        log(f"r1: {day} done ({n:,} events, {time.time() - t0:.0f} s); models for {nd}: {trained[nd]}")
    sim.replay(days, eng, root, progress=next_day, until_ms=t_hi)
    log(f"r1: replay in {time.time() - t0:.0f} s")
    ent = {}
    for n, p in pipes.items():
        e = [dict(t, failed=False) for t in p.closed]
        e += [{"mint": f["mint"], "signal_ms": f["signal_ms"], "exit_ms": f["land_ms"], "pnl_sol": f["pnl_sol"],
               "ret": f["pnl_sol"] / R1_STAKE_SOL, "failed": True, "why": f["why"]} for f in p.failed]
        ent[n] = sorted(e, key=lambda x: x["exit_ms"])
    wallets = {n: {"pnl_sol": p.exec.wallet.pnl_l / C.LAMPORTS, "trades": p.exec.wallet.n,
                   "refills": p.exec.wallet.refills}
               for n, p in pipes.items() if isinstance(p, Book) and p.exec.wallet is not None}
    return {"days": days, "span": (t_lo, t_hi), "entries": ent, "wallets": wallets, "trained": trained,
            "skipped": {f"{k[0]}: {k[1]}": v for k, v in eng.skipped.items() if "@" in k[0]},
            "gaps": list(eng.gaps), "fit": model.fit.to_json(), "config": model.cfg.to_json()}


def _measured() -> list[dict]:
    from . import measure
    from .live_exec import data_dir
    return measure.read_measured(data_dir() / "measured.jsonl")


def book_stats(e: list[dict]) -> dict:
    """Entries (closed trades and failed buys; a failed buy or a pre-send skip is an entry that lost its fee),
    their mean and median return, the P&L in SOL, the win share, the largest fall of the P&L and the failures."""
    out = {"n": len(e), "failed": sum(1 for x in e if x["failed"])}
    if not e:
        return out
    from .exitlab import max_drawdown
    trades = [x for x in e if not x["failed"]]
    r = np.array([x["ret"] for x in trades]) if trades else np.array([])
    pnl = np.array([x["pnl_sol"] for x in e])
    out.update(trades=len(trades), mean=float(r.mean()) if len(r) else None,
               median=float(np.median(r)) if len(r) else None, pnl_sol=float(pnl.sum()),
               win=float((r > 0).mean()) if len(r) else None, max_dd_sol=max_drawdown(list(pnl)),
               stake=float(np.median([x.get("stake_sol") or R1_STAKE_SOL for x in trades])) if trades else None,
               fails={k: sum(1 for x in e if x["failed"] and _why(x) == k) for k in
                      sorted({_why(x) for x in e if x["failed"]})})
    return out


def _why(x: dict) -> str:
    w = x.get("why") or ""
    return RAN_AWAY if w.startswith(RAN_AWAY + " (") else w


def r1_markdown(res: dict, cal: dict, cal_i: dict) -> str:
    def pc(x):
        return "" if x is None else f"{x * 100:+.1f} %"

    def sol(x):
        return "" if x is None else f"{x:+.3f}"
    f = Fit.from_json(res["fit"])
    lines = ["| study | strategy | ideal n | ideal mean | ideal P&L SOL | realistic n | realistic mean | "
             "realistic P&L SOL | failed or skipped at the buy | live sizing: trades | P&L SOL | top-ups to "
             f"{START_SOL} SOL |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, study in HEADLINE:
        a, b, w = (book_stats(res["entries"][f"{name}@{k}"]) for k in ("I", "R", "W"))
        ww = res["wallets"].get(f"{name}@W") or {}
        lines.append(f"| {study} | {name} | {a.get('trades', 0)} | {pc(a.get('mean'))} | {sol(a.get('pnl_sol'))} | "
                     f"{b.get('trades', 0)} | {pc(b.get('mean'))} | {sol(b.get('pnl_sol'))} | {b['failed']} | "
                     f"{w.get('trades', 0)} | {sol(ww.get('pnl_sol'))} | {ww.get('refills', 0)} |")
    return "\n".join([
        f"Record {res['days'][0]} to {res['days'][-1]} "
        f"({datetime.fromtimestamp(res['span'][0] / 1000, timezone.utc):%Y-%m-%d %H:%M} to "
        f"{datetime.fromtimestamp(res['span'][1] / 1000, timezone.utc):%Y-%m-%d %H:%M} UTC). Fit: buy "
        f"{describe(f.buy)['median'] / 1000:.1f} s, sale {describe(f.sell)['median'] / 1000:.1f} s median, fee "
        f"{f.fee_l / C.LAMPORTS:.6f} + tip {f.tip_l / C.LAMPORTS:.6f} SOL; {(f.live or {}).get('buys', 0)} live buys, "
        f"{(f.live or {}).get('sells', 0)} sales.", "", *lines, "",
        "Calibration on the record (the live bot's P_pool0_wait trades against the paper books on the same coins, "
        "0.1 SOL, no slot or loss limit):", "",
        "| paper model | matched | entry price, paper over live | exit price | P&L median, points | P&L mean, points "
        "| live mean | paper mean |", "|---|---|---|---|---|---|---|---|",
        *[f"| {lab} | {c['n']} | {pc(c['d_entry'])} | {pc(c['d_exit'])} | "
          f"{'' if c['d_pts'] is None else format(c['d_pts'], '+.1f')} | "
          f"{'' if c['d_pts_mean'] is None else format(c['d_pts_mean'], '+.1f')} | {pc(c['live_mean'])} | "
          f"{pc(c['paper_mean'])} |" for lab, c in (("realistic", cal), ("ideal (old)", cal_i))], ""])


# ---------------------------------------------------------------- the fit window

WINDOW_PREREG = "results/pumpfun_realistic_fit_window_prereg.md"
WINDOW_OUT = Path(__file__).resolve().parents[2] / "results" / "pumpfun_realistic_fit_window.md"
WINDOW_BOOKS = ("P_pool0", "P_pool0_wait")


def window_trials() -> list[dict]:
    return [{"id": f"pumpfun:fit_window:{b}", "family": "pumpfun", "n": 2, "sharpe": None, "source": WINDOW_PREREG}
            for b in WINDOW_BOOKS] + [{"id": "pumpfun:fit_window:recv_lag", "family": "pumpfun", "n": 1,
                                       "sharpe": None, "source": WINDOW_PREREG}]


def window_replay(new: bool, root=None, log=print, now_ms: int | None = None) -> dict:
    """One pool_fix replay of the ladder's window (fresh_pool on, as the shadow runs) on the fallback (new False) or
    on the fit of the newest FIT_N live orders at now_ms; the live sizing settings of the day; WINDOW_BOOKS kept."""
    from . import pool_fix as PF
    now_ms = now_ms or int(time.time() * 1000)
    model = Model(fit(_measured(), now_ms) if new else Fit(), LiveConfig.load())
    res = PF.replay(True, root, log, model)
    res["books"] = {b: res["books"].get(b) or [] for b in WINDOW_BOOKS}
    res["new"], res["fit_ms"] = new, now_ms
    return res


def window_compare(before: dict, after: dict) -> dict:
    """Per book: entries, mean and R7's band (pool_fix.stats of ladder.pf_entries' rule) under the fallback and the
    new fit, and the change in points (new less fallback)."""
    from . import pool_fix as PF
    out = {}
    for b in WINDOW_BOOKS:
        sa, sb = (PF.stats(PF.per_entry(r["books"].get(b) or [])) for r in (before, after))
        out[b] = {"fallback": sa, "new": sb, "pts": (sb["mean"] - sa["mean"]) * 100
                  if sa["mean"] is not None and sb["mean"] is not None else None}
    return out


def recv_lag(ledger: list[dict], measured: list[dict], since_ms: int) -> dict:
    """Is the recorder's receive lag in paper's signal to landing once or twice? Paper: the WINDOW_BOOKS rows from
    since_ms with their drawn latency (P1's tainted rows and restarts out): land less signal less the draw, which is
    only the wait for the next recorded trade (0 to FILL_WAIT_MS) when nothing more is added (below 0: a fill on
    a trade stamped before the landing, less time, not more); the verdict "once" when no row has more. Live: what
    lat_ms spans (recv_ms less signal_ms, the bot's own receive after its slot clock, where recorded)."""
    xs = []
    for r in ledger:
        s, ld, lat = _f(r.get("signal_ms")), _f(r.get("land_ms")), _f(r.get("lat_buy_ms"))
        if (r.get("rule") in WINDOW_BOOKS and s is not None and s >= since_ms and ld is not None and lat is not None
                and r.get("exit_why") != "restart" and not tainted(r)):
            xs.append(ld - s - lat)
    live = [(float(r["recv_ms"]) - float(r["signal_ms"]), float(r["lat_ms"])) for r in measured
            if r.get("what") == "fill" and r.get("side") == "buy" and r.get("recv_ms") is not None
            and r.get("signal_ms") is not None and r.get("lat_ms") is not None]
    inside = sum(1 for x in xs if -1 <= x <= FILL_WAIT_MS + 1)
    more = sum(1 for x in xs if x > FILL_WAIT_MS + 1)        # time added beyond the draw and the wait: the lag again

    def qs(v):
        return {k: _q(v, q) for k, q in (("p10", 0.1), ("median", 0.5), ("p90", 0.9))} | {
            "max": max(v) if v else None}
    return {"paper": len(xs), "extra": qs(xs), "inside": inside, "share": inside / len(xs) if xs else None,
            "more": more, "less": sum(1 for x in xs if x < -1),
            "live": len(live), "recv": qs([a for a, _ in live]), "lat": qs([b for _, b in live]),
            "verdict": "once" if xs and not more else "check"}


def window_markdown(res: dict) -> str:
    def pc(x):
        return "n/a" if x is None else f"{x * 100:+.1f} %"

    def band(s):
        return "n/a" if s.get("lo") is None or s["n"] < 2 else f"{pc(s['lo'])} to {pc(s['hi'])}"

    def sec(x):
        return "n/a" if x is None else f"{x / 1000:.1f} s"
    f, cmp_, lag, b = Fit.from_json(res["after"]["fit"]), res["books"], res["lag"], res["before"]
    fields = (f.live or {}).get("fields") or {}
    md = ["# pump.fun realistic model: the fit on the last live orders of any age", "",
          f"Pre-registration `{WINDOW_PREREG}`. Replay of the record's days {b['days'][0]} to {b['days'][-1]} "
          f"(`pool_fix.replay`, the engine as the shadow builds it, `fresh_pool` on as the shadow runs since the pool "
          f"state fix, the realistic executor, the live sizing settings of the run's day), signals from 2026-10-24 "
          f"01:43 UTC (the ladder's window) to {b['days'][-1]} 24:00 UTC, entries until 15 minutes before the end; "
          f"once on the fixed fallback, once on the new fit. The replay runs today's engine, so P1's late-row bug does "
          f"not arise in it. Entries: closed trades and failed buys (a failed buy its fee over the book's median "
          f"stake). Band: R7's 95 % band clustered by UTC day. Points: new less fallback. Three trials in R5's "
          f"registry, family pumpfun, counted only (`pumpfun:fit_window:*`); no Sharpe, no DSR.", "",
          "## The new fit", "",
          f"The newest {(f.live or {}).get('n') or FIT_N} live orders per field, of any age, at "
          f"{datetime.fromtimestamp(res['after']['fit_ms'] / 1000, timezone.utc):%Y-%m-%d %H:%M} UTC:", "",
          "| what | model | source | orders | newest order |", "|---|---|---|---|---|"]
    for name, what, dist in (("buy", "buy, signal to landing", f.buy), ("sell", "sale, decision to landing", f.sell),
                             ("send", "buy, send to landing", f.send)):
        x = describe(dist)
        md.append(f"| {what} | {sec(x['median'])} (10 to 90 %: {sec(x['p10'])} to {sec(x['p90'])}) | "
                  f"{' | '.join(field_stamp(fields.get(name), res['after']['fit_ms']))} |")
    fails = ", ".join(f"{k} {v * 100:.1f} %" for k, v in sorted(f.fail.items())) or "none"
    md += [f"| network fee per transaction | {f.fee_l / C.LAMPORTS:.6f} SOL | "
           f"{' | '.join(field_stamp(fields.get('fee'), res['after']['fit_ms']))} |",
           f"| buy failures drawn per buy | {fails} | "
           f"{' | '.join(field_stamp(fields.get('fail'), res['after']['fit_ms']))} |", "",
           "The fallback: buy 9.8 s, sale 3.9 s, send 0.5 s median (lognormal), fee 0.000215 SOL, not landed "
           "3.0 %.", "",
           "## Sensitivity", "",
           "| book | entries, fallback | mean, fallback | band, fallback | entries, new fit | mean, new fit | "
           "band, new fit | points |", "|---|---|---|---|---|---|---|---|"]
    for name, x in cmp_.items():
        s0, s1 = x["fallback"], x["new"]
        md.append(f"| {name} | {s0['n']} | {pc(s0['mean'])} | {band(s0)} | {s1['n']} | {pc(s1['mean'])} | "
                  f"{band(s1)} | {'n/a' if x['pts'] is None else format(x['pts'], '+.1f')} |")
    e, r, lt = lag["extra"], lag["recv"], lag["lat"]
    md += ["", "## The receive lag: once or twice", "",
           f"Paper ledger, {', '.join(WINDOW_BOOKS)} from the ladder's window (P1's tainted rows and restarts out), "
           f"{lag['paper']} rows: land less signal less the drawn latency p10 {sec(e['p10'])}, median "
           f"{sec(e['median'])}, p90 {sec(e['p90'])}, max {sec(e['max'])}; {lag['inside']} of {lag['paper']} within "
           f"0 to {FILL_WAIT_MS / 1000:.0f} s (the wait for the next recorded trade), {lag.get('less', 0)} below 0, "
           f"{lag.get('more', 0)} above. Live buys with a receive time "
           f"({lag['live']}): received a median {sec(r['median'])} after their signal time (p90 {sec(r['p90'])}), "
           f"signal to landing median {sec(lt['median'])}.", ""]
    md += res.get("lag_text") or []
    return "\n".join(md) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="lab.pumpfun_rt.realistic")
    ap.add_argument("cmd", nargs="?", default="daily", choices=("daily", "run", "window"))
    ap.add_argument("--out", default=None)
    ap.add_argument("--until", default=None, help="run: replay up to this UTC time (YYYY-MM-DDTHH:MM)")
    ap.add_argument("--fit", choices=("fallback", "new"), default=None, help="window: one replay on this fit")
    ap.add_argument("--json", default=None, help="window: the replay's output, or with --before the report's")
    ap.add_argument("--before", default=None, help="window: the fallback replay's JSON (report)")
    ap.add_argument("--after", default=None, help="window: the new fit's replay JSON (report)")
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)
    if a.cmd == "daily":
        d = daily()
        print(markdown(d))
        return 0
    if a.cmd == "window":
        from .. import metrics
        metrics.register(window_trials())                    # before any number of this study exists
        if a.fit:
            res = window_replay(a.fit == "new")
            Path(a.json).write_text(json.dumps(res, default=float), encoding="utf-8")
            return 0
        from .live import paper_dir
        from .pool_fix import WINDOW_FROM_MS
        before, after = (json.loads(Path(p).read_text(encoding="utf-8")) for p in (a.before, a.after))
        res = {"before": before, "after": after, "books": window_compare(before, after),
               "lag": recv_lag(read_csv(paper_dir() / "ledger.csv"), _measured(), WINDOW_FROM_MS)}
        if a.json:
            Path(a.json).write_text(json.dumps({k: v for k, v in res.items() if k in ("books", "lag")},
                                               default=float), encoding="utf-8")
        out = Path(a.out) if a.out else WINDOW_OUT
        out.write_text(window_markdown(res), encoding="utf-8")
        print(f"window: report -> {out}")
        return 0
    until = int(datetime.strptime(a.until, "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc).timestamp() * 1000) \
        if a.until else None
    res = run_r1(until_ms=until)
    if res.get("empty"):
        print("r1: no recorded days")
        return 1
    from .live_exec import data_dir
    live = read_csv(data_dir() / "ledger.csv")
    lo, hi = res["span"]
    cal = calibrate(live, [dict(t, rule=TWIN) for t in res["entries"][f"{TWIN}@C"] if not t["failed"]], lo, hi)
    cal_i = calibrate(live, [dict(t, rule=TWIN) for t in res["entries"][f"{TWIN}@CI"] if not t["failed"]], lo, hi)
    md = r1_markdown(res, cal, cal_i)
    print(md)
    out = Path(a.out) if a.out else reports_dir()
    out.mkdir(parents=True, exist_ok=True)
    (out / "realistic_r1.md").write_text(md, encoding="utf-8")
    keep = {k: v for k, v in res.items() if k != "entries"}
    keep["stats"] = {n: book_stats(e) for n, e in res["entries"].items()}
    keep["calibration"] = {"realistic": cal, "ideal": cal_i}
    (out / "realistic_r1.json").write_text(json.dumps(keep, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
