import { invoke } from "@tauri-apps/api/core";
import { listen, type UnlistenFn } from "@tauri-apps/api/event";
import type {
  AutopilotConfig,
  AutopilotStatus,
  AutopilotUpdate,
  CostVenue,
  JournalEntry,
  Market,
  Order,
  PortfolioSnapshot,
  PositionView,
  RiskLimits,
  Side,
  StrategyConfig,
  StrategyState,
} from "../types";
import { AI_OFF, DISARMED, NO_FORECASTS, NO_SPEND, type EngineClient, type EngineState } from "./client";
import { applyPush, type StatePush } from "./push";
import { DEFAULT_LIMITS } from "./risk";

const EMPTY: EngineState = {
  portfolio: {
    mode: "paper",
    cash: 0,
    equity: 0,
    dayStartEquity: 0,
    realizedPnl: 0,
    unrealizedPnl: 0,
    grossExposure: 0,
    equityCurve: [],
    balances: [],
  },
  markets: [],
  positions: [],
  orders: [],
  journal: [],
  strategies: [],
  limits: DEFAULT_LIMITS,
  history: {},
  live: DISARMED,
  forecasts: [],
  tracks: [],
  coherence: [],
  forecastStats: NO_FORECASTS,
  execution: [],
  adaptiveExecution: false,
};

// Thin proxy to the Rust engine daemon. It caches the last EngineState pushed
// over the "engine://state" Tauri event and forwards every mutation to a Rust
// command. The Rust side owns the tick loop, portfolio, risk checks and journal.
export class TauriEngineClient implements EngineClient {
  private state: EngineState = EMPTY;
  private listeners = new Set<() => void>();
  private version = 0;
  private unlisten: UnlistenFn | null = null;
  private started = false;

  async init() {
    if (this.started) return;
    this.started = true;
    // subscribe to pushed state first, then seed so we never miss an update
    this.unlisten = await listen<StatePush>("engine://state", (ev) => {
      this.state = applyPush(this.state, ev.payload);
      this.bump();
    });
    try {
      this.state = await invoke<EngineState>("get_state");
      this.bump();
    } catch {
      /* daemon not ready yet; the event will deliver state shortly */
    }
  }

  start() {
    void this.init();
  }
  stop() {
    this.unlisten?.();
    this.unlisten = null;
  }
  subscribe(fn: () => void): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }
  private bump() {
    this.version++;
    for (const l of this.listeners) l();
  }
  getVersion(): number {
    return this.version;
  }

  snapshot(): PortfolioSnapshot {
    return this.state.portfolio;
  }
  markets(): Market[] {
    return this.state.markets;
  }
  positionViews(): PositionView[] {
    return this.state.positions;
  }
  orderList(): Order[] {
    return this.state.orders;
  }
  journalList(): JournalEntry[] {
    return this.state.journal;
  }
  strategyList(): StrategyConfig[] {
    return this.state.strategies;
  }
  getLimits(): RiskLimits {
    return this.state.limits;
  }
  history(): Record<string, number[]> {
    return this.state.history ?? {};
  }
  historyTimes(): Record<string, number[]> {
    return this.state.historyTs ?? {};
  }
  liveStatus() {
    return this.state.live ?? DISARMED;
  }
  hand() {
    return this.state.hand ?? null;
  }
  auto() {
    return this.state.auto ?? null;
  }
  forecasts() {
    return this.state.forecasts ?? [];
  }
  tracks() {
    return this.state.tracks ?? [];
  }
  coherence() {
    return this.state.coherence ?? [];
  }
  forecastStats() {
    return this.state.forecastStats ?? NO_FORECASTS;
  }
  execution() {
    return this.state.execution ?? [];
  }
  adaptiveExecution() {
    return this.state.adaptiveExecution ?? false;
  }
  slippage() {
    return this.state.slippage ?? [];
  }
  passports() {
    return this.state.passports ?? [];
  }
  riskStatus() {
    return this.state.risk ?? null;
  }
  dataHealth() {
    return this.state.dataHealth ?? null;
  }
  cryptoCostVenue(): CostVenue {
    return this.state.cryptoCostVenue ?? "kraken";
  }
  setAdaptiveExecution(on: boolean) {
    void invoke("set_adaptive_execution", { on });
  }
  barBacked() {
    return this.state.barBacked ?? [];
  }
  aiViews() {
    return this.state.aiViews ?? [];
  }
  aiPolicy() {
    return this.state.aiPolicy ?? AI_OFF;
  }
  aiSpend() {
    return this.state.aiSpend ?? NO_SPEND;
  }

  setKill(on: boolean) {
    void invoke("set_kill", { on });
  }
  setLimits(l: Partial<RiskLimits>) {
    void invoke("set_limits", { patch: { ...this.state.limits, ...l } });
  }
  async setStrategyState(id: string, s: StrategyState) {
    // Rejects with the engine's reason when the passport refuses Live.
    await invoke("set_strategy_state", { id, state: s });
  }
  setStrategyParam(id: string, key: string, value: number) {
    void invoke("set_strategy_param", { id, key, value });
  }
  addStrategy(cfg: StrategyConfig) {
    void invoke("add_strategy", { cfg });
  }
  manualOrder(marketId: string, side: Side, notional: number): string {
    void invoke("manual_order", { marketId, side, notional });
    return "ok"; // rejections surface in the journal pushed back from Rust
  }
  flatten(marketId: string) {
    void invoke("flatten", { marketId });
  }

  autopilots(): AutopilotStatus[] {
    return this.state.autopilots ?? [];
  }
  // Each rejects with the engine's sentence when refused.
  async startAutopilot(config: AutopilotConfig, confirm = false) {
    await refusal(invoke<string>("autopilot_start", { config, confirm }));
  }
  async stopAutopilot(id: string, flatten?: boolean) {
    await refusal(invoke("autopilot_stop", { id, flatten: flatten ?? null }));
  }
  async pauseAutopilot(id: string) {
    await refusal(invoke("autopilot_pause", { id }));
  }
  async resumeAutopilot(id: string) {
    await refusal(invoke("autopilot_resume", { id }));
  }
  async updateAutopilot(id: string, update: AutopilotUpdate, confirm = false) {
    await refusal(invoke<string>("autopilot_update", { id, update, confirm }));
  }
}

/** Tauri rejects with the command's error string; turn it into an Error with that sentence. */
async function refusal<T>(p: Promise<T>): Promise<T> {
  try {
    return await p;
  } catch (e) {
    throw e instanceof Error ? e : new Error(String(e));
  }
}
