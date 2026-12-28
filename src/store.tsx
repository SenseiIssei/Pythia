import { createContext, useContext, useMemo, useState, useSyncExternalStore, type ReactNode } from "react";
import { getEngine } from "./engine";
import type {
  AiPolicy,
  AiSpend,
  CostVenue,
  AiView,
  AutopilotConfig,
  AutopilotStatus,
  AutopilotUpdate,
  CoherenceBreak,
  DataHealth,
  ForecastStats,
  JournalEntry,
  LiveStatus,
  Market,
  MarketForecast,
  Order,
  Passport,
  PolicyRow,
  PortfolioSnapshot,
  PositionView,
  RiskLimits,
  RiskStatus,
  SlippageRow,
  StrategyConfig,
  Track,
} from "./types";
import type { HandStatus } from "./ticket";
import type { AutoStatus } from "./auto";

export interface Store {
  portfolio: PortfolioSnapshot;
  markets: Market[];
  positions: PositionView[];
  orders: Order[];
  journal: JournalEntry[];
  strategies: StrategyConfig[];
  limits: RiskLimits;
  history: Record<string, number[]>;
  /** Bar times for the candle markets in `history`; ticks have none. */
  historyTimes: Record<string, number[]>;
  live: LiveStatus;
  /** Orders placed by hand; null in the browser paper build. */
  hand: HandStatus | null;
  /** Auto plans; null in the browser paper build. */
  auto: AutoStatus | null;
  forecasts: MarketForecast[];
  tracks: Track[];
  coherence: CoherenceBreak[];
  forecastStats: ForecastStats;
  execution: PolicyRow[];
  adaptiveExecution: boolean;
  /** Realised against modelled slippage per venue (live fills only). */
  slippage: SlippageRow[];
  /** Strategy Passport per strategy id. */
  passports: Map<string, Passport>;
  /** The Rust risk manager's live numbers; null in the browser paper build. */
  riskStatus: RiskStatus | null;
  /** Feed sources, freshness and failovers; null in the browser paper build. */
  dataHealth: DataHealth | null;
  /** The exchange crypto is charged and routed on, from Settings. */
  cryptoCostVenue: CostVenue;
  /** Market ids running on real exchange candles rather than the simulator. */
  barBacked: Set<string>;
  aiViews: AiView[];
  aiPolicy: AiPolicy;
  aiSpend: AiSpend;
  /** Every autopilot: running, paused and the most recent stopped ones. */
  autopilots: AutopilotStatus[];
  // actions
  setKill: (on: boolean) => void;
  setLimits: (l: Partial<RiskLimits>) => void;
  /** Rejects with a plain-language reason when Live is refused. */
  setStrategyState: (id: string, s: StrategyConfig["state"]) => Promise<void>;
  setStrategyParam: (id: string, key: string, value: number) => void;
  addStrategy: (cfg: StrategyConfig) => void;
  manualOrder: (marketId: string, side: "buy" | "sell", notional: number) => string;
  flatten: (marketId: string) => void;
  setAdaptiveExecution: (on: boolean) => void;
  /** Give an amount to an autopilot. `confirm` is the owner's typed
   *  confirmation, which live needs. Rejects with a plain sentence. */
  startAutopilot: (config: AutopilotConfig, confirm?: boolean) => Promise<void>;
  /** `flatten` overrides the autopilot's own `flattenOnStop`. */
  stopAutopilot: (id: string, flatten?: boolean) => Promise<void>;
  pauseAutopilot: (id: string) => Promise<void>;
  resumeAutopilot: (id: string) => Promise<void>;
  /** Change a running or paused autopilot in place. `confirm` is needed for
   *  a live one and for a looser max-loss rule. Rejects with a plain sentence. */
  updateAutopilot: (id: string, update: AutopilotUpdate, confirm?: boolean) => Promise<void>;
}

const Ctx = createContext<Store | null>(null);

/** The views of one engine version, made once however many components ask. */
let made: { version: number; value: Store } | null = null;

const subscribe = (fn: () => void) => getEngine().subscribe(fn);

function storeNow(): Store {
  const engine = getEngine();
  const version = engine.getVersion();
  if (made?.version === version) return made.value;
  const value: Store = {
    portfolio: engine.snapshot(),
    markets: engine.markets(),
    positions: engine.positionViews(),
    orders: engine.orderList(),
    journal: engine.journalList(),
    strategies: engine.strategyList(),
    limits: engine.getLimits(),
    history: engine.history(),
    historyTimes: engine.historyTimes(),
    live: engine.liveStatus(),
    hand: engine.hand(),
    auto: engine.auto(),
    forecasts: engine.forecasts(),
    tracks: engine.tracks(),
    coherence: engine.coherence(),
    forecastStats: engine.forecastStats(),
    execution: engine.execution(),
    adaptiveExecution: engine.adaptiveExecution(),
    slippage: engine.slippage(),
    passports: new Map(engine.passports().map((p) => [p.strategyId, p])),
    riskStatus: engine.riskStatus(),
    dataHealth: engine.dataHealth(),
    cryptoCostVenue: engine.cryptoCostVenue(),
    barBacked: new Set(engine.barBacked()),
    aiViews: engine.aiViews(),
    aiPolicy: engine.aiPolicy(),
    aiSpend: engine.aiSpend(),
    autopilots: engine.autopilots(),
    setKill: (on) => engine.setKill(on),
    setLimits: (l) => engine.setLimits(l),
    setStrategyState: (id, s) => engine.setStrategyState(id, s),
    setStrategyParam: (id, key, v) => engine.setStrategyParam(id, key, v),
    addStrategy: (cfg) => engine.addStrategy(cfg),
    manualOrder: (m, side, n) => engine.manualOrder(m, side, n),
    flatten: (m) => engine.flatten(m),
    setAdaptiveExecution: (on) => engine.setAdaptiveExecution(on),
    startAutopilot: (config, confirm) => engine.startAutopilot(config, confirm),
    stopAutopilot: (id, flatten) => engine.stopAutopilot(id, flatten),
    pauseAutopilot: (id) => engine.pauseAutopilot(id),
    resumeAutopilot: (id) => engine.resumeAutopilot(id),
    updateAutopilot: (id, u, confirm) => engine.updateAutopilot(id, u, confirm),
  };
  made = { version, value };
  return value;
}

export function StoreProvider({ children }: { children: ReactNode }) {
  return <Ctx.Provider value={useSyncExternalStore(subscribe, storeNow)}>{children}</Ctx.Provider>;
}

/** Hands out the value from before as long as the new one says the same, so React sees no change. */
export function keepSame<T>(): (value: T) => T {
  let last: { key: string; value: T } | null = null;
  return (value) => {
    const key = JSON.stringify(value) ?? "";
    if (last?.key !== key) last = { key, value };
    return last.value;
  };
}

/**
 * A few small values out of the store, for the frame around the pages: it draws
 * again only when one of them is different, not on every price. Pages use
 * `useStore`, which also holds still while a page is hidden.
 */
export function useStorePick<T>(pick: (s: Store) => T): T {
  const [same] = useState(() => keepSame<T>());
  return useSyncExternalStore(subscribe, () => same(pick(storeNow())));
}

/**
 * Hands `children` the store as it was when `live` was last true. A hidden page
 * keeps its last view and does no work on engine pushes; shown again, it reads
 * the current store at once.
 */
export function StoreHold({ live, children }: { live: boolean; children: ReactNode }) {
  const current = useStore();
  // While held the dependency stays null, so the value from the last shown render stays.
  const held = useMemo(() => current, [live ? current : null]); // eslint-disable-line react-hooks/exhaustive-deps
  return <Ctx.Provider value={held}>{children}</Ctx.Provider>;
}

export function useStore(): Store {
  const s = useContext(Ctx);
  if (!s) throw new Error("useStore must be used within StoreProvider");
  return s;
}
