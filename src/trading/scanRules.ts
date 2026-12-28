// Scanner rules of a person's own: several conditions that must all hold when
// a candle closes. A rule hits on the first such candle, not on every one
// after it, and it never looks at a later candle. Kept on this device only.

import { useSyncExternalStore } from "react";
import type { BarSeries } from "./bars";
import { emaLine, rsiLine, smaLine, vwapLine } from "./indicators";
import { usualRange, usualVolume, LOOKBACK } from "./scan";

export type RuleLine = "vwap" | "ema9" | "ema21" | "sma50";
export type Condition =
  | { kind: "break"; up: boolean; n: number }
  | { kind: "line"; up: boolean; line: RuleLine }
  | { kind: "rsi"; up: boolean; level: number }
  | { kind: "volume"; times: number }
  | { kind: "move"; up: boolean; times: number }
  | { kind: "day"; up: boolean; pct: number };

export interface ScanRule {
  id: string;
  name: string;
  all: Condition[];
}

export const MAX_RULES = 6;
export const MAX_CONDITIONS = 5;
export const MAX_NAME = 40;
/** The scanner keeps about 345 candles; the first of them only warm the averages up. */
export const MAX_BREAK = 200;
const DAY_MS = 86_400_000;

/** Something to start from. Descriptions, not advice. */
export const EXAMPLES: readonly Omit<ScanRule, "id">[] = [
  { name: "Breakout with volume above VWAP", all: [{ kind: "break", up: true, n: 50 }, { kind: "volume", times: 2 }, { kind: "line", up: true, line: "vwap" }] },
  { name: "Weak day, RSI low", all: [{ kind: "day", up: false, pct: 5 }, { kind: "rsi", up: false, level: 30 }] },
];

const LINE_NAME: Record<RuleLine, string> = { vwap: "VWAP", ema9: "EMA 9", ema21: "EMA 21", sma50: "SMA 50" };
export const RULE_LINES = Object.entries(LINE_NAME).map(([id, label]) => ({ id: id as RuleLine, label }));

export function conditionText(c: Condition): string {
  switch (c.kind) {
    case "break":
      return `Closes ${c.up ? "above the high" : "below the low"} of the last ${c.n} candles`;
    case "line":
      return `Closes ${c.up ? "above" : "below"} ${LINE_NAME[c.line]}`;
    case "rsi":
      return `RSI 14 ${c.up ? "above" : "below"} ${c.level}`;
    case "volume":
      return `Volume at least ${c.times} times the usual`;
    case "move":
      return `${c.up ? "Rises" : "Falls"} by at least ${c.times} usual candles`;
    case "day":
      return `${c.up ? "Up" : "Down"} at least ${c.pct} % in 24 hours`;
  }
}

const between = (v: unknown, lo: number, hi: number): v is number => typeof v === "number" && Number.isFinite(v) && v >= lo && v <= hi;

export function cleanCondition(raw: unknown): Condition | null {
  const c = (raw && typeof raw === "object" ? raw : {}) as Record<string, unknown>;
  const { kind, up } = c;
  if (kind === "volume") return between(c.times, 1, 100) ? { kind, times: c.times } : null;
  if (typeof up !== "boolean") return null;
  if (kind === "break") return between(c.n, 2, MAX_BREAK) && Number.isInteger(c.n) ? { kind, up, n: c.n } : null;
  if (kind === "line") return typeof c.line === "string" && Object.hasOwn(LINE_NAME, c.line) ? { kind, up, line: c.line as RuleLine } : null;
  if (kind === "rsi") return between(c.level, 1, 99) ? { kind, up, level: c.level } : null;
  if (kind === "move") return between(c.times, 0.1, 100) ? { kind, up, times: c.times } : null;
  if (kind === "day") return between(c.pct, 0.1, 1000) ? { kind, up, pct: c.pct } : null;
  return null;
}

export function cleanRules(raw: unknown): ScanRule[] {
  if (!Array.isArray(raw)) return [];
  const out: ScanRule[] = [];
  for (const r of raw as (Record<string, unknown> | null)[]) {
    if (!r || typeof r.id !== "string" || !/^[a-z0-9]{1,20}$/.test(r.id) || typeof r.name !== "string" || !Array.isArray(r.all) || out.some((x) => x.id === r.id)) continue;
    const all = r.all.map(cleanCondition);
    // A rule that lost a condition would find something else than was asked for.
    if (all.length === 0 || all.length > MAX_CONDITIONS || all.includes(null)) continue;
    out.push({ id: r.id, name: r.name.trim().slice(0, MAX_NAME) || "My rule", all: all as Condition[] });
  }
  return out.slice(0, MAX_RULES);
}

/** The columns a set of rules needs, computed once for a market. */
class Columns {
  private readonly had = new Map<string, Float64Array>();
  constructor(
    readonly s: BarSeries,
    readonly tfMs: number,
  ) {}
  get(id: RuleLine | "rsi"): Float64Array {
    let c = this.had.get(id);
    if (c) return c;
    const { s } = this;
    c = new Float64Array(s.n);
    if (id === "rsi") rsiLine(s.c, s.n, 14, c);
    else if (id === "vwap") vwapLine(s.t, s.h, s.l, s.c, s.v, s.n, c);
    else if (id === "sma50") smaLine(s.c, s.n, 50, c);
    else emaLine(s.c, s.n, id === "ema9" ? 9 : 21, c);
    this.had.set(id, c);
    return c;
  }
}

function holds(c: Condition, cols: Columns, i: number): boolean {
  const { s, tfMs } = cols;
  switch (c.kind) {
    case "break": {
      if (i < c.n) return false;
      let e = c.up ? -Infinity : Infinity;
      for (let k = i - c.n; k < i; k++) e = c.up ? Math.max(e, s.h[k]) : Math.min(e, s.l[k]);
      return c.up ? s.c[i] > e : s.c[i] < e;
    }
    // Compared with NaN, while there are too few candles, nothing holds.
    case "line": {
      const v = cols.get(c.line)[i];
      return c.up ? s.c[i] > v : s.c[i] < v;
    }
    case "rsi": {
      const v = cols.get("rsi")[i];
      return c.up ? v > c.level : v < c.level;
    }
    case "volume": {
      const usual = i >= LOOKBACK ? usualVolume(s, i) : 0;
      return usual > 0 && s.v[i] >= c.times * usual;
    }
    case "move": {
      const usual = i > 14 ? usualRange(s, i) : 0;
      return usual > 0 && (c.up ? 1 : -1) * (s.c[i] - s.c[i - 1]) >= c.times * usual;
    }
    case "day": {
      // The close 24 hours before this one. A gap in the candles gives the last one before it.
      const k = s.indexAt(s.t[i] - DAY_MS);
      if (k < 0 || s.t[i] - DAY_MS - s.t[k] >= tfMs * 3) return false;
      const change = (s.c[i] / s.c[k] - 1) * 100;
      return c.up ? change >= c.pct : change <= -c.pct;
    }
  }
}

/** The rules that hold at a closed candle and did not at the one before, for each of `from` to `to` (exclusive). */
export function ruleHits(rules: readonly ScanRule[], s: BarSeries, from: number, to: number, tfMs: number): Map<number, ScanRule[]> {
  const out = new Map<number, ScanRule[]>();
  if (rules.length === 0 || to - from <= 0) return out;
  const cols = new Columns(s, tfMs);
  for (const r of rules) {
    const all = (i: number) => i >= 0 && r.all.every((c) => holds(c, cols, i));
    let before = all(from - 1);
    for (let i = from; i < to; i++) {
      const now = all(i);
      if (now && !before) out.set(i, [...(out.get(i) ?? []), r]);
      before = now;
    }
  }
  return out;
}

// ── kept on this device ──

const KEY = "pythia.scanrules";
const NONE: readonly ScanRule[] = [];
const subs = new Set<() => void>();
let rules: readonly ScanRule[] | undefined;

export function scanRules(): readonly ScanRule[] {
  if (rules === undefined) {
    try {
      rules = cleanRules(JSON.parse(localStorage.getItem(KEY) ?? "[]"));
    } catch {
      rules = NONE;
    }
  }
  return rules;
}

/** False when this device could not keep them; they then last as long as the page. */
export function saveScanRules(list: readonly ScanRule[]): boolean {
  rules = cleanRules(list);
  let kept = true;
  try {
    localStorage.setItem(KEY, JSON.stringify(rules));
  } catch {
    kept = false;
  }
  subs.forEach((f) => f());
  return kept;
}

export function onScanRules(f: () => void): () => void {
  subs.add(f);
  return () => void subs.delete(f);
}
export const useScanRules = () => useSyncExternalStore(onScanRules, scanRules, scanRules);

/** An id no rule has or had: an alert on a deleted rule must not wake up for a new one. */
export const newRuleId = () => Date.now().toString(36) + Math.floor(Math.random() * 1296).toString(36);
