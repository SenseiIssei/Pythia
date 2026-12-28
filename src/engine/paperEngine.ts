import type {
  AutopilotConfig,
  AutopilotStatus,
  AutopilotUpdate,
  JournalEntry,
  JournalKind,
  LiveStatus,
  Market,
  Mode,
  Order,
  PortfolioSnapshot,
  PositionView,
  Regime,
  RiskLimits,
  StrategyConfig,
  StrategyKind,
  VenueBalance,
  Venue,
} from "../types";
import { MarketSim } from "./marketSim";
import { DEFAULT_LIMITS, evaluate, type RiskContext } from "./risk";
import { defaultStrategies, runStrategy } from "./strategies";
import * as ind from "./indicators";
import { AI_OFF, AUTOPILOT_NEEDS_ENGINE, DISARMED, NO_FORECASTS, NO_SPEND, type EngineClient } from "./client";
import { breakdown, costVenueFor, modelFor, paperFill } from "./costs";
import { applyFill } from "./position";
import { browserPassport } from "./passport";
import type { CostVenue, StrategyLedger } from "../types";

/** A fresh cost and forward-test record. */
export function emptyLedger(): StrategyLedger {
  return { fees: 0, slippage: 0, gross: 0, pnl: breakdown(0, 0), forwardTrades: 0, liveTrades: 0 };
}

interface PositionInternal {
  marketId: string;
  venue: Venue;
  symbol: string;
  qty: number;
  avgPrice: number;
  strategyId: string;
  stop: number; // 0 = none
  target: number; // 0 = none
  trailRef: number;
  /** Average entry at the quoted price before execution costs, for the gross line. */
  refAvg: number;
}

type Listener = () => void;

const STARTING_CASH = 100_000;

// Regime filter: mean-reversion blocked in trends; trend strategies blocked in chop.
export function strategyRegimeOk(kind: StrategyKind, regime?: Regime): boolean {
  if (regime === "trending" && (kind === "bollinger" || kind === "rsi-reversal")) return false;
  if (regime === "ranging" && (kind === "ema-cross" || kind === "macd-trend" || kind === "breakout" || kind === "multi-tf")) return false;
  return true;
}

let seq = 0;
const nextId = (p: string) => `${p}_${Date.now().toString(36)}_${(seq++).toString(36)}`;

// The client-side paper engine — a 1:1 mirror of the Rust engine core. Every
// number here is SIMULATED (no real money, no network). Under the Tauri shell
// the identical Rust daemon answers instead.
export class PaperEngine implements EngineClient {
  private sim = new MarketSim();
  private priceHist = new Map<string, number[]>();
  private positions = new Map<string, PositionInternal>();
  private orders: Order[] = [];
  private journal: JournalEntry[] = [];
  private strategies: StrategyConfig[] = defaultStrategies();
  private limits: RiskLimits = { ...DEFAULT_LIMITS };
  private cash = STARTING_CASH;
  private realizedPnl = 0;
  private dayStartEquity = STARTING_CASH;
  private peakEquity = STARTING_CASH;
  private day = Math.floor(Date.now() / 86_400_000);
  private equityCurve: number[] = [STARTING_CASH];
  private consecLosses = new Map<string, number>();
  private cooldownUntil = new Map<string, number>();
  private grossWin = new Map<string, number>();
  private grossLoss = new Map<string, number>();
  private listeners = new Set<Listener>();
  private timer: ReturnType<typeof setInterval> | null = null;
  private tickCount = 0;
  private version = 0;

  constructor() {
    for (const m of this.sim.list()) this.priceHist.set(m.id, [m.price]);
    this.log("system", "Chartaurus paper engine initialized · balance $100,000 (simulated)");
  }

  // ── lifecycle ───────────────────────────────────────────────────────────
  start(intervalMs = 1500) {
    if (this.timer) return;
    this.timer = setInterval(() => this.tick(), intervalMs);
  }
  stop() {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
  }
  subscribe(fn: Listener): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }
  private emit() {
    this.version++;
    for (const l of this.listeners) l();
  }
  getVersion(): number {
    return this.version;
  }

  // ── main loop ─────────────────────────────────────────────────────────────
  private tick() {
    this.tickCount++;
    const now = Date.now();
    const markets = this.sim.tick();
    const byId = new Map(markets.map((m) => [m.id, m]));

    // append each new close to the rolling history
    for (const m of markets) {
      let h = this.priceHist.get(m.id);
      if (!h) {
        h = [];
        this.priceHist.set(m.id, h);
      }
      h.push(m.price);
      if (h.length > 260) h.splice(0, h.length - 260);
    }

    // probability model for prediction markets: an EWMA "fair value" heuristic
    // (NOT a real forecast) so Prob-Edge has a live signal on real Polymarket odds
    for (const m of markets) {
      if (m.kind !== "prediction") continue;
      const h = this.priceHist.get(m.id);
      if (!h) continue;
      const fair = ind.ema(h, 20);
      if (fair !== null) m.modelProb = Math.min(0.98, Math.max(0.02, fair));
    }

    // regime detection for tradable markets (Kaufman efficiency ratio)
    for (const m of markets) {
      if (m.kind === "prediction") continue;
      const h = this.priceHist.get(m.id);
      if (!h) continue;
      const er = ind.efficiencyRatio(h, 20);
      if (er !== null) {
        m.trendStrength = er;
        m.regime = er >= 0.4 ? "trending" : "ranging";
      }
    }

    // daily reset of loss/streak counters
    const today = Math.floor(now / 86_400_000);
    if (today !== this.day) {
      this.day = today;
      this.dayStartEquity = this.equity();
      this.peakEquity = this.dayStartEquity;
      this.consecLosses.clear();
      this.cooldownUntil.clear();
      this.log("system", "New UTC day — daily loss & streak counters reset");
    }

    // stop-loss / take-profit / trailing exits
    this.checkPositionExits();

    // max-drawdown circuit breaker
    const eq = this.equity();
    if (eq > this.peakEquity) this.peakEquity = eq;
    if (this.limits.maxDrawdownPct > 0 && !this.limits.killSwitch && this.peakEquity > 0) {
      const dd = ((this.peakEquity - eq) / this.peakEquity) * 100;
      if (dd >= this.limits.maxDrawdownPct) {
        this.limits.killSwitch = true;
        this.log("risk", `Max drawdown ${dd.toFixed(1)}% ≥ ${this.limits.maxDrawdownPct.toFixed(1)}% — KILL SWITCH tripped`);
      }
    }

    // run strategies every 5th tick (skip any in cooldown)
    if (this.tickCount % 5 === 0) {
      for (const strat of this.strategies) {
        const until = this.cooldownUntil.get(strat.id);
        if (until && now < until) continue;
        for (const intent of runStrategy(strat, byId, this.priceHist)) {
          const m = byId.get(intent.marketId);
          if (!m) continue;
          // only OPEN when flat in this market — exits are handled by ATR
          // stop/target/trailing, not by flipping on every signal (kills churn).
          if (this.positions.has(intent.marketId)) continue;
          // don't fight a clear primary trend (60-bar ROC)
          const lt = ind.roc(this.priceHist.get(intent.marketId) ?? [], 60);
          if (lt !== null && ((lt > 0.01 && intent.side === "sell") || (lt < -0.01 && intent.side === "buy"))) continue;
          if (this.limits.regimeFilter && !strategyRegimeOk(strat.kind, m.regime)) continue;
          this.log("signal", `${strat.name}: ${intent.side.toUpperCase()} ${m.symbol} — ${intent.reason}`, strat.id, intent.marketId);
          this.placeFromIntent(strat, m, intent);
        }
      }
    }

    // adaptive capital allocation: re-weight budgets ~every 60s
    if (this.limits.adaptiveAllocation && this.tickCount % 40 === 0) {
      this.rebalanceAllocations();
    }

    this.equityCurve.push(this.equity());
    if (this.equityCurve.length > 300) this.equityCurve.shift();
    this.emit();
  }

  // Re-weight active strategies' budgets toward recent equity-curve performance.
  private rebalanceAllocations() {
    const POOL = 80;
    const active = this.strategies.filter((s) => s.state !== "paused" && s.id !== "manual");
    if (active.length < 2) return;
    const recent = active.map((s) => {
      const ec = s.equityCurve;
      return ec[ec.length - 1] - ec[Math.max(0, ec.length - 31)];
    });
    const min = Math.min(...recent);
    const shifted = recent.map((r) => r - min + 1); // +1 floor
    const sum = shifted.reduce((a, b) => a + b, 0);
    if (sum <= 0) return;
    active.forEach((s, i) => {
      s.budgetPct = Math.max(3, Math.min(35, (shifted[i] / sum) * POOL));
    });
    this.log("system", "Adaptive allocation rebalanced by recent performance");
  }

  private placeFromIntent(
    strat: StrategyConfig,
    m: Market,
    intent: { side: "buy" | "sell"; size: number; confidence: number }
  ) {
    const price = m.price;
    const budget = (strat.budgetPct / 100) * this.equity();
    // Spread the budget across the universe → many small diversified positions.
    const universeN = Math.max(1, strat.universe.length);
    const strength = Math.min(1, Math.max(0.3, Math.max(intent.size, intent.confidence)));
    const deploy = (budget / universeN) * strength * 1.5 * Math.min(3, Math.max(0.25, this.limits.kellyFraction / 0.25));
    let qtyWanted = Math.max(0, deploy / price);
    if (this.limits.volTargetPct > 0) {
      const h = this.priceHist.get(m.id);
      const vol = h ? ind.retVol(h, 20) : null;
      if (vol && vol > 0) {
        qtyWanted *= Math.max(0.25, Math.min(3, this.limits.volTargetPct / 100 / vol));
      }
    }
    if (qtyWanted <= 0) return;

    const mode: Mode = strat.state === "live" ? "live" : "paper";
    const order: Order = {
      id: nextId("ord"),
      ts: Date.now(),
      strategyId: strat.id,
      marketId: m.id,
      venue: m.venue,
      side: intent.side,
      type: "market",
      qty: qtyWanted,
      status: "pending",
      filledQty: 0,
      mode,
    };

    const decision = evaluate(order, price, this.limits, this.riskCtx());
    if (!decision.approved) {
      order.status = "rejected";
      order.rejectReason = decision.reason;
      this.orders.unshift(order);
      this.log("reject", `Rejected ${m.symbol}: ${decision.reason}`, strat.id, m.id);
      return;
    }

    order.qty = decision.qty;
    this.fill(order, price, strat);
  }

  private computeStops(m: Market, side: "buy" | "sell", entry: number): { stop: number; target: number } {
    if (m.kind === "prediction") return { stop: 0, target: 0 };
    const atr = ind.atrProxy(this.priceHist.get(m.id) ?? [], 14);
    if (atr === null || atr <= 0) return { stop: 0, target: 0 };
    const { stopAtrMult: sl, takeProfitAtrMult: tp } = this.limits;
    const long = side === "buy";
    const stop = sl > 0 ? (long ? entry - sl * atr : entry + sl * atr) : 0;
    const target = tp > 0 ? (long ? entry + tp * atr : entry - tp * atr) : 0;
    return { stop, target };
  }

  private fill(order: Order, price: number, strat: StrategyConfig) {
    // Costs come from config/costs.json, the same file the Rust engine embeds:
    // the venue's taker fee, half-spread and impact for this size.
    const symbol = this.sim.get(order.marketId)?.symbol ?? order.marketId;
    const model = modelFor(costVenueFor(order.venue), symbol);
    const filled = paperFill(model, order.side, order.qty, price, order.venue === "polymarket");
    const fillPrice = filled.price;
    const fee = filled.fee;
    const ledger = (strat.ledger ??= emptyLedger());
    ledger.fees += fee;
    ledger.slippage += filled.slippage;

    order.status = "filled";
    order.filledQty = order.qty;
    order.avgFillPrice = fillPrice;
    this.orders.unshift(order);

    const signed = order.side === "buy" ? order.qty : -order.qty;
    const key = order.marketId;
    const existing = this.positions.get(key);
    let realized = 0;

    if (!existing) {
      const m = this.sim.get(key);
      const { stop, target } = m ? this.computeStops(m, order.side, fillPrice) : { stop: 0, target: 0 };
      this.positions.set(key, {
        marketId: order.marketId,
        venue: order.venue,
        symbol: m?.symbol ?? order.marketId,
        qty: signed,
        avgPrice: fillPrice,
        strategyId: strat.id,
        stop,
        target,
        trailRef: fillPrice,
        refAvg: price,
      });
    } else {
      // The same position at the quoted price, for the gross line.
      const g = applyFill(existing.qty, existing.refAvg, signed, price);
      ledger.gross += g.realized;
      existing.refAvg = g.avgPrice;
      const r = applyFill(existing.qty, existing.avgPrice, signed, fillPrice);
      realized = r.realized;
      this.realizedPnl += realized;
      existing.avgPrice = r.avgPrice;
      if (Math.abs(r.qty) < 1e-9) this.positions.delete(key);
      else existing.qty = r.qty;
    }

    this.cash -= signed * fillPrice + fee;

    // strategy stats + streak/cooldown tracking
    if (realized !== 0) {
      strat.pnl += realized;
      strat.trades++;
      strat.winRate = (strat.winRate * (strat.trades - 1) + (realized >= 0 ? 1 : 0)) / strat.trades;

      if (realized >= 0) this.grossWin.set(strat.id, (this.grossWin.get(strat.id) ?? 0) + realized);
      else this.grossLoss.set(strat.id, (this.grossLoss.get(strat.id) ?? 0) - realized);
      const gw = this.grossWin.get(strat.id) ?? 0;
      const gl = this.grossLoss.get(strat.id) ?? 0;
      strat.profitFactor = gl > 0 ? gw / gl : gw > 0 ? 99 : 0;

      let streak = this.consecLosses.get(strat.id) ?? 0;
      streak = realized < 0 ? streak + 1 : 0;
      this.consecLosses.set(strat.id, streak);
      if (this.limits.maxConsecutiveLosses > 0 && streak >= this.limits.maxConsecutiveLosses) {
        this.cooldownUntil.set(strat.id, Date.now() + this.limits.cooldownSec * 1000);
        this.consecLosses.set(strat.id, 0);
        this.log("risk", `${strat.id}: ${this.limits.maxConsecutiveLosses} consecutive losses — cooling down ${this.limits.cooldownSec}s`, strat.id);
      }

      strat.equityCurve.push(strat.pnl);
      if (strat.equityCurve.length > 200) strat.equityCurve.shift();
      let peak = -Infinity;
      let dd = 0;
      for (const v of strat.equityCurve) {
        if (v > peak) peak = v;
        dd = Math.max(dd, peak - v);
      }
      strat.maxDrawdown = dd;
    } else {
      strat.equityCurve.push(strat.pnl);
      if (strat.equityCurve.length > 200) strat.equityCurve.shift();
    }
    // gross = closed trades at quoted prices, net = realised P&L minus fees,
    // costs = the difference (closed-trade slippage plus fees). Mirrors Rust.
    const net = strat.pnl - ledger.fees;
    ledger.pnl = breakdown(ledger.gross, ledger.gross - net);

    this.log(
      "fill",
      `${order.mode.toUpperCase()} FILL ${order.side} ${order.qty.toFixed(4)} ${order.marketId} @ ${fillPrice}`,
      strat.id,
      order.marketId
    );
  }

  // ── position exits ──────────────────────────────────────────────────────────
  private checkPositionExits() {
    const trail = this.limits.trailingAtrMult;
    const toClose: Array<[string, string]> = [];
    for (const p of this.positions.values()) {
      const m = this.sim.get(p.marketId);
      if (!m || p.qty === 0 || (p.stop <= 0 && p.target <= 0)) continue;
      const price = m.price;
      const long = p.qty > 0;

      if (trail > 0 && p.stop > 0) {
        if (long && price > p.trailRef) {
          const d = p.trailRef - p.stop;
          p.trailRef = price;
          p.stop = price - d;
        } else if (!long && price < p.trailRef) {
          const d = p.stop - p.trailRef;
          p.trailRef = price;
          p.stop = price + d;
        }
      }

      if (p.stop > 0 && ((long && price <= p.stop) || (!long && price >= p.stop))) {
        toClose.push([p.marketId, "stop-loss"]);
      } else if (p.target > 0 && ((long && price >= p.target) || (!long && price <= p.target))) {
        toClose.push([p.marketId, "take-profit"]);
      }
    }
    for (const [id, reason] of toClose) this.closePosition(id, reason);
  }

  private closePosition(marketId: string, reason: string) {
    const p = this.positions.get(marketId);
    const m = this.sim.get(marketId);
    if (!p || !m || p.qty === 0) return;
    const strat = this.strategies.find((s) => s.id === p.strategyId) ?? this.manualStrat(m.venue);
    const order: Order = {
      id: nextId("ord"),
      ts: Date.now(),
      strategyId: strat.id,
      marketId,
      venue: p.venue,
      side: p.qty > 0 ? "sell" : "buy",
      type: "market",
      qty: Math.abs(p.qty),
      status: "pending",
      filledQty: 0,
      mode: strat.state === "live" ? "live" : "paper",
    };
    this.fill(order, m.price, strat);
    this.log("system", `Exit ${marketId}: ${reason}`, strat.id, marketId);
  }

  /**
   * The one slot every manual order is booked to, kept like the Rust engine's
   * so manual P&L and costs accumulate instead of landing on a throwaway object.
   */
  private manualStrat(venue: Venue): StrategyConfig {
    const existing = this.strategies.find((s) => s.id === "manual");
    if (existing) return existing;
    const s: StrategyConfig = {
      id: "manual", name: "Manual", kind: "manual", venueClass: venue, state: "paper",
      universe: [], params: [], budgetPct: 100, pnl: 0, trades: 0, winRate: 0,
      maxDrawdown: 0, profitFactor: 0, equityCurve: [0], ledger: emptyLedger(),
    };
    this.strategies.push(s);
    return s;
  }

  // ── manual actions (from the UI) ────────────────────────────────────────────
  manualOrder(marketId: string, side: "buy" | "sell", notional: number): string {
    const m = this.sim.get(marketId);
    if (!m) return "unknown market";
    const qty = notional / m.price;
    const order: Order = {
      id: nextId("ord"),
      ts: Date.now(),
      strategyId: "manual",
      marketId,
      venue: m.venue,
      side,
      type: "market",
      qty,
      status: "pending",
      filledQty: 0,
      mode: "paper",
    };
    const decision = evaluate(order, m.price, this.limits, this.riskCtx());
    if (!decision.approved) {
      order.status = "rejected";
      order.rejectReason = decision.reason;
      this.orders.unshift(order);
      this.log("reject", `Manual order rejected: ${decision.reason}`, "manual", marketId);
      this.emit();
      return decision.reason ?? "rejected";
    }
    order.qty = decision.qty;
    this.fill(order, m.price, this.manualStrat(m.venue));
    this.emit();
    return "ok";
  }

  flatten(marketId: string) {
    const p = this.positions.get(marketId);
    const m = this.sim.get(marketId);
    if (!p || !m) return;
    const order: Order = {
      id: nextId("ord"),
      ts: Date.now(),
      strategyId: "manual",
      marketId,
      venue: p.venue,
      side: p.qty > 0 ? "sell" : "buy",
      type: "market",
      qty: Math.abs(p.qty),
      status: "pending",
      filledQty: 0,
      mode: "paper",
    };
    this.fill(order, m.price, this.manualStrat(p.venue));
    this.log("system", `Flattened ${marketId}`, "manual", marketId);
    this.emit();
  }

  // ── risk context ──────────────────────────────────────────────────────────
  private riskCtx(): RiskContext {
    return {
      equity: this.equity(),
      dayStartEquity: this.dayStartEquity,
      realizedPnl: this.realizedPnl,
      unrealizedPnl: this.unrealized(),
      grossExposure: this.grossExposure(),
      positionNotional: (id) => {
        const p = this.positions.get(id);
        const m = this.sim.get(id);
        return p && m ? p.qty * m.price : 0;
      },
      ordersLastMin: (sid) => {
        const cutoff = Date.now() - 60_000;
        return this.orders.filter((o) => o.strategyId === sid && o.ts > cutoff && o.status !== "rejected").length;
      },
      strategyExposure: (sid) => {
        let sum = 0;
        for (const p of this.positions.values()) {
          if (p.strategyId !== sid) continue;
          const m = this.sim.get(p.marketId);
          if (m) sum += Math.abs(p.qty * m.price);
        }
        return sum;
      },
      dataAgeSec: (id) => {
        const m = this.sim.get(id);
        return m ? (Date.now() - m.updatedAt) / 1000 : 999;
      },
    };
  }

  // ── derived values ────────────────────────────────────────────────────────
  private unrealized(): number {
    let u = 0;
    for (const p of this.positions.values()) {
      const m = this.sim.get(p.marketId);
      if (m) u += (m.price - p.avgPrice) * p.qty;
    }
    return u;
  }
  private grossExposure(): number {
    let g = 0;
    for (const p of this.positions.values()) {
      const m = this.sim.get(p.marketId);
      if (m) g += Math.abs(p.qty * m.price);
    }
    return g;
  }
  private equity(): number {
    return this.cash + this.positionsValue();
  }
  private positionsValue(): number {
    let v = 0;
    for (const p of this.positions.values()) {
      const m = this.sim.get(p.marketId);
      if (m) v += p.qty * m.price;
    }
    return v;
  }

  // ── public read API ─────────────────────────────────────────────────────────
  snapshot(): PortfolioSnapshot {
    const balances: VenueBalance[] = (["polymarket", "crypto", "alpaca"] as Venue[]).map((venue) => ({
      venue,
      connected: false,
      cash: this.cash / 3,
      equity: this.equity() / 3,
      mode: "paper" as Mode,
    }));
    return {
      mode: this.anyLive() ? "live" : "paper",
      cash: this.cash,
      equity: this.equity(),
      dayStartEquity: this.dayStartEquity,
      realizedPnl: this.realizedPnl,
      unrealizedPnl: this.unrealized(),
      grossExposure: this.grossExposure(),
      equityCurve: [...this.equityCurve],
      balances,
    };
  }

  anyLive(): boolean {
    return this.strategies.some((s) => s.state === "live");
  }
  markets(): Market[] {
    return this.sim.list();
  }
  positionViews(): PositionView[] {
    const out: PositionView[] = [];
    for (const p of this.positions.values()) {
      const m = this.sim.get(p.marketId);
      if (!m) continue;
      out.push({
        marketId: p.marketId,
        venue: p.venue,
        symbol: m.symbol,
        qty: p.qty,
        avgPrice: p.avgPrice,
        lastPrice: m.price,
        unrealized: (m.price - p.avgPrice) * p.qty,
        mode: "paper",
        live: false, // the browser engine cannot reach a venue
      });
    }
    return out;
  }
  orderList(): Order[] {
    return this.orders.slice(0, 200);
  }
  journalList(): JournalEntry[] {
    return this.journal.slice(0, 400);
  }
  strategyList(): StrategyConfig[] {
    return this.strategies.map((s) => ({ ...s }));
  }
  getLimits(): RiskLimits {
    return { ...this.limits };
  }
  history(): Record<string, number[]> {
    const out: Record<string, number[]> = {};
    for (const [id, h] of this.priceHist) {
      const m = this.sim.get(id);
      if (!m || m.kind === "prediction") continue;
      out[id] = h.slice(-60);
    }
    return out;
  }

  // The browser paper engine never trades live — it can't reach a venue, and it
  // has no forecasting layer (that lives in the Rust core).
  liveStatus(): LiveStatus {
    return DISARMED;
  }
  hand() {
    return null;
  }
  auto() {
    return null;
  }
  forecasts() {
    return [];
  }
  tracks() {
    return [];
  }
  coherence() {
    return [];
  }
  forecastStats() {
    return NO_FORECASTS;
  }
  execution() {
    return [];
  }
  adaptiveExecution() {
    return false;
  }
  /** No live fills in the browser build, so nothing to compare against the model. */
  slippage() {
    return [];
  }
  passports() {
    return this.strategies.filter((s) => s.id !== "manual").map(browserPassport);
  }
  // The portfolio risk layer (correlation cap, measured-edge Kelly, drawdown
  // de-risking) lives in the Rust engine; this browser build does not run it.
  riskStatus() {
    return null;
  }
  /** No exchange feeds here: every price is the in-browser simulator's. */
  dataHealth() {
    return null;
  }
  /** The browser engine charges crypto as Kraken unless told otherwise. */
  cryptoCostVenue(): CostVenue {
    return "kraken";
  }
  setAdaptiveExecution(_on: boolean) {
    // The browser engine has no venue to route to, so there is nothing to tune.
  }
  /**
   * Nothing here is bar-backed: this build runs entirely on the in-browser
   * simulator, with no exchange candles behind it. Reporting an empty list is
   * what makes the UI label every market as simulated, which is the truth.
   */
  barBacked(): string[] {
    return [];
  }
  /** Every market here is simulated on ticks: no bar times. */
  historyTimes(): Record<string, number[]> {
    return {};
  }
  // Model APIs need a key, and a browser build has nowhere safe to keep one.
  aiViews() {
    return [];
  }
  aiPolicy() {
    return AI_OFF;
  }
  aiSpend() {
    return NO_SPEND;
  }

  // ── mutations from the UI ──────────────────────────────────────────────────
  setLimits(next: Partial<RiskLimits>) {
    this.limits = { ...this.limits, ...next, killSwitch: this.limits.killSwitch };
    this.log("risk", "Risk limits updated");
    this.emit();
  }
  setKill(on: boolean) {
    if (this.limits.killSwitch === on) return;
    this.limits.killSwitch = on;
    this.log("risk", `KILL SWITCH ${this.limits.killSwitch ? "ENGAGED — live buys halted" : "released"}`);
    this.emit();
  }
  async setStrategyState(id: string, state: StrategyConfig["state"]) {
    const s = this.strategies.find((x) => x.id === id);
    if (!s) return;
    if (state === "live") {
      // Same rule as the Rust engine: no green passport, no live. In this
      // build nothing can earn one, so the answer is always no, with the reason.
      const why = browserPassport(s).blockedReason ?? "the validation gates are not green";
      this.log("reject", `${s.name} stays off live. ${why}`, id);
      this.emit();
      throw new Error(why);
    }
    if (state === "demo") {
      // Demo orders go to a venue's demo API, which only the Rust engine (desktop
      // app or backend) can reach.
      const why = "demo trading needs the desktop app or a connected backend with demo keys";
      this.log("reject", `${s.name} cannot demo-trade: ${why}`, id);
      this.emit();
      throw new Error(why);
    }
    s.state = state;
    this.log("system", `Strategy ${s.name} → ${state.toUpperCase()}`, id);
    this.emit();
  }
  setStrategyParam(id: string, key: string, value: number) {
    const s = this.strategies.find((x) => x.id === id);
    const p = s?.params.find((x) => x.key === key);
    if (p) {
      p.value = value;
      this.emit();
    }
  }
  // The autopilot lives in the Rust engine (desktop app or server). This
  // browser build has nothing to run it on, and says so instead of pretending.
  autopilots(): AutopilotStatus[] {
    return [];
  }
  async startAutopilot(_config: AutopilotConfig, _confirm?: boolean): Promise<void> {
    throw new Error(AUTOPILOT_NEEDS_ENGINE);
  }
  async stopAutopilot(_id: string, _flatten?: boolean): Promise<void> {
    throw new Error(AUTOPILOT_NEEDS_ENGINE);
  }
  async pauseAutopilot(_id: string): Promise<void> {
    throw new Error(AUTOPILOT_NEEDS_ENGINE);
  }
  async resumeAutopilot(_id: string): Promise<void> {
    throw new Error(AUTOPILOT_NEEDS_ENGINE);
  }
  async updateAutopilot(_id: string, _update: AutopilotUpdate, _confirm?: boolean): Promise<void> {
    throw new Error(AUTOPILOT_NEEDS_ENGINE);
  }
  addStrategy(cfg: StrategyConfig) {
    if (this.strategies.some((s) => s.id === cfg.id)) return;
    // A new strategy has no passport and no record: it starts in paper, clean.
    this.strategies.push({ ...cfg, state: cfg.state === "live" ? "paper" : cfg.state, ledger: emptyLedger() });
    this.log("system", `Deployed strategy: ${cfg.name}`, cfg.id);
    this.emit();
  }

  private log(kind: JournalKind, message: string, strategyId?: string, marketId?: string) {
    this.journal.unshift({
      id: nextId("j"),
      ts: Date.now(),
      kind,
      strategyId,
      marketId,
      message,
      mode: this.anyLive() ? "live" : "paper",
    });
    if (this.journal.length > 1000) this.journal.pop();
  }
}
