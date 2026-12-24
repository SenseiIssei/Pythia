// Several charts at once: how many, and what the ones beside the first show.
// Each follows the first chart's market until somebody picks another for it,
// because one market in several candle lengths is the usual reason for them.
// Kept on this device.

import { TIMEFRAMES, parseMarketKey, type Timeframe } from "./feeds";

export const COUNTS = [1, 2, 4] as const;
export type Count = (typeof COUNTS)[number];

export interface Pane {
  /** Null: the first chart's market. */
  market: string | null;
  tf: Timeframe;
}

export interface Split {
  count: Count;
  /** Always three, so that going from four charts to two and back loses nothing. */
  panes: Pane[];
}

const KEY = "pythia.chart.split";
const FIRST: readonly Timeframe[] = ["1h", "4h", "1d"];
/** Candles one of these keeps; the first chart keeps three times as many. */
export const PANE_BARS = 2000;

export function cleanSplit(raw: unknown): Split {
  const r = (raw && typeof raw === "object" ? raw : {}) as { count?: unknown; panes?: unknown };
  const had = Array.isArray(r.panes) ? (r.panes as (Partial<Pane> | null)[]) : [];
  return {
    count: COUNTS.find((c) => c === r.count) ?? 1,
    panes: FIRST.map((tf, i) => {
      const p = had[i];
      return {
        market: typeof p?.market === "string" && parseMarketKey(p.market) ? p.market : null,
        tf: TIMEFRAMES.find((t) => t === p?.tf) ?? tf,
      };
    }),
  };
}

export function loadSplit(): Split {
  try {
    return cleanSplit(JSON.parse(localStorage.getItem(KEY) ?? "null"));
  } catch {
    return cleanSplit(null);
  }
}

export function saveSplit(s: Split): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(s));
  } catch {
    // Not remembered next time; the charts still change.
  }
}

export const changePane = (s: Split, i: number, p: Partial<Pane>): Split => ({ ...s, panes: s.panes.map((x, k) => (k === i ? { ...x, ...p } : x)) });
