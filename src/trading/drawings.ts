// Lines a person draws on the chart. Kept by time and price, not by pixel, so
// they stay on their candles when the chart moves or the timeframe changes.
// Stored on this device only, a bounded number per market.

export type DrawingKind = "hline" | "trend" | "ray" | "rect" | "fib";
export type Tool = "cursor" | DrawingKind | "measure";

export interface Point {
  t: number;
  p: number;
}

export interface Drawing {
  id: number;
  kind: DrawingKind;
  a: Point;
  /** The second point; the same as the first for a horizontal line. */
  b: Point;
}

/** The retracement levels of a swing: the usual set. */
export const FIB = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1] as const;

const KEY = "pythia.chart.drawings";
export const MAX_PER_MARKET = 60;
const MAX_MARKETS = 40;
const KINDS: readonly string[] = ["hline", "trend", "ray", "rect", "fib"];

const okPoint = (p: unknown): p is Point => {
  const q = p as Point | null;
  return !!q && Number.isFinite(q.t) && Number.isFinite(q.p) && q.p > 0;
};

export function cleanDrawings(raw: unknown): Drawing[] {
  if (!Array.isArray(raw)) return [];
  const out: Drawing[] = [];
  for (const d of raw as Partial<Drawing>[]) {
    if (d && KINDS.includes(String(d.kind)) && okPoint(d.a) && okPoint(d.b)) out.push({ id: out.length + 1, kind: d.kind as DrawingKind, a: { t: d.a.t, p: d.a.p }, b: { t: d.b.t, p: d.b.p } });
  }
  return out.slice(-MAX_PER_MARKET);
}

type Store = Record<string, unknown>;

function readStore(): Store {
  try {
    const v: unknown = JSON.parse(localStorage.getItem(KEY) ?? "{}");
    return v && typeof v === "object" && !Array.isArray(v) ? (v as Store) : {};
  } catch {
    return {};
  }
}

export function loadDrawings(market: string): Drawing[] {
  return cleanDrawings(readStore()[market]);
}

const watchers = new Set<{ market: string; who: object; run: () => void }>();

/** `run` after somebody other than `who` changed the drawings of `market`. Returns the function that ends it. */
export function onDrawings(market: string, who: object, run: () => void): () => void {
  const w = { market, who, run };
  watchers.add(w);
  return () => void watchers.delete(w);
}

export function saveDrawings(market: string, list: readonly Drawing[], who?: object): void {
  const s = readStore();
  // Put back at the end: the front holds the markets drawn on longest ago.
  delete s[market];
  if (list.length > 0) s[market] = list.slice(-MAX_PER_MARKET).map(({ kind, a, b }) => ({ kind, a, b }));
  const keys = Object.keys(s);
  for (const k of keys.slice(0, Math.max(0, keys.length - MAX_MARKETS))) delete s[k];
  try {
    localStorage.setItem(KEY, JSON.stringify(s));
  } catch {
    // Full or blocked storage: the drawings stay for this visit.
    return;
  }
  for (const w of watchers) if (w.market === market && w.who !== who) w.run();
}
