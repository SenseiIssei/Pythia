// Chart patterns found by Chartaurus's engine (patternScan.ts asks it) and shown
// here. The chart only draws what it is handed. The format is version 1 of docs/CHART-PATTERNS.md
// (engine: chart_patterns::scan). Anything malformed is dropped, so a bad file
// cannot break the chart, and a hit rate without its random twin is not shown.

export interface PatternPoint {
  /** ms since 1970 (UTC). */
  t: number;
  p: number;
  /** "LS", "H", "X", or a number as text. */
  label: string | null;
}

export interface PatternLine {
  role: string | null;
  a: { t: number; p: number };
  b: { t: number; p: number };
}

export const STATES = ["forming", "triggered", "target", "stopped", "failed", "expired"] as const;
export type PatternState = (typeof STATES)[number];

/** What the lab measured on data the pattern had not seen. */
export interface PatternStats {
  market: string;
  tf: string;
  n: number;
  /** How often the target came before the invalidation, 0 to 1 ... */
  hit: number;
  /** ... and how often it did for random entries on the same candles. */
  random: number;
  /** The mean result a trade after costs, bps. */
  netBps: number | null;
}

export interface PatternMark {
  id: string;
  /** What a person reads: "Double bottom". */
  name: string;
  direction: "up" | "down" | "none";
  state: PatternState;
  points: PatternPoint[];
  /** The points make a shape; else they are touches of a level or a trend line. */
  joined: boolean;
  lines: PatternLine[];
  zone: [number, number] | null;
  /** Open time of the candle at whose close the shape could first be known. A replay shows nothing earlier. */
  knownAt: number;
  /** Open time and close of the candle that broke the trigger, null before that. */
  broke: { t: number; p: number } | null;
  endedAt: number | null;
  stats: PatternStats | null;
}

/** Patterns read from one answer. */
export const MAX_PATTERNS = 100;
/** Ended ones listed after those still alive, and living ones drawn at once: more is a tangle. */
const ENDED_SHOWN = 5;
const DRAWN = 3;

export const alive = (p: PatternMark) => p.state === "forming" || p.state === "triggered";

const num = (x: unknown): number | null => (typeof x === "number" && Number.isFinite(x) ? x : null);
const text = (x: unknown, max: number): string | null => (typeof x === "string" && x.trim() ? x.trim().slice(0, max) : null);
const share = (x: unknown): number | null => {
  const n = num(x);
  return n != null && n >= 0 && n <= 1 ? n : null;
};

function at(t: unknown, p: unknown): { t: number; p: number } | null {
  const a = num(t);
  const b = num(p);
  return a != null && b != null && b > 0 ? { t: a, p: b } : null;
}

/** "double_bottom" as a person writes it. */
export function readableName(name: string): string {
  if (name === "abcd") return "ABCD";
  const s = name.replace("head_shoulders", "head and shoulders").replace("cup_handle", "cup and handle").replace(/_/g, " ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function stats(raw: unknown): PatternStats | null {
  const r = raw as Record<string, unknown> | null | undefined;
  const n = num(r?.n);
  const hit = share(r?.hit);
  const random = share(r?.random);
  if (!r || n == null || hit == null || random == null) return null;
  return { market: text(r.market, 20) ?? "", tf: text(r.tf, 10) ?? "", n, hit, random, netBps: num(r.net_bps) };
}

export function parsePatterns(raw: unknown): PatternMark[] {
  const r0 = raw as { v?: unknown; patterns?: unknown } | null;
  if (r0?.v !== 1 || !Array.isArray(r0.patterns)) return [];
  const out: PatternMark[] = [];
  for (const r of r0.patterns as (Record<string, unknown> | null)[]) {
    if (out.length >= MAX_PATTERNS) break;
    const name = text(r?.name, 60);
    const state = STATES.find((s) => s === r?.state);
    if (!r || !name || !state) continue;
    const points = (Array.isArray(r.points) ? (r.points as Record<string, unknown>[]).slice(0, 20) : []).flatMap((q) => {
      const p = at(q?.ts, q?.price);
      return p ? [{ ...p, label: text(q.label, 4) }] : [];
    });
    if (points.length === 0) continue;
    const lines = (Array.isArray(r.lines) ? (r.lines as Record<string, unknown>[]).slice(0, 6) : []).flatMap((l) => {
      const a = at(l?.ts0, l?.p0);
      const b = at(l?.ts1, l?.p1);
      return a && b ? [{ role: text(l.role, 30), a, b }] : [];
    });
    const z = Array.isArray(r.zone) ? [num(r.zone[0]), num(r.zone[1])] : [];
    out.push({
      id: text(r.id, 80) ?? `${name}:${points[0].t}`,
      name: readableName(name),
      direction: r.dir === 1 ? "up" : r.dir === -1 ? "down" : "none",
      state,
      points,
      joined: !/^(level|trend)_/.test(name),
      lines,
      zone: z[0] != null && z[1] != null && z[0] > 0 && z[1] >= z[0] ? [z[0], z[1]] : null,
      knownAt: num(r.known_ts) ?? points[points.length - 1].t,
      broke: at((r.trigger as { ts?: unknown } | null)?.ts, (r.trigger as { close?: unknown } | null)?.close),
      endedAt: num(r.end_ts),
      stats: stats(r.stats),
    });
  }
  return out;
}

/** What is worth listing, the newest first: everything alive, then the last few that ended and the one a person picked. */
export function shownPatterns(list: readonly PatternMark[], picked: string | null = null): PatternMark[] {
  const newest = (a: PatternMark, b: PatternMark) => (b.endedAt ?? b.knownAt) - (a.endedAt ?? a.knownAt);
  const over = list.filter((p) => !alive(p)).sort(newest);
  return [...list.filter(alive).sort(newest), ...over.filter((p, i) => i < ENDED_SHOWN || p.id === picked)];
}

/** What the chart draws of that list: the one a person picked, or the newest living ones. */
export function drawnPatterns(shown: readonly PatternMark[], picked: string | null): PatternMark[] {
  const one = picked != null && shown.find((p) => p.id === picked);
  return one ? [one] : shown.filter(alive).slice(0, DRAWN);
}

/** Every time the drawing touches. */
export const patternTimes = (p: PatternMark): number[] => [...p.points.map((q) => q.t), ...p.lines.flatMap((l) => [l.a.t, l.b.t])];

const WORD: Record<PatternState, string> = { forming: "forming", triggered: "confirmed", target: "reached its target", stopped: "turned back", failed: "failed", expired: "ran out" };
export const stateWord = (p: PatternMark) => WORD[p.state];

/** With the way the textbook expects it to go: "Trend break down". */
export const patternTitle = (p: PatternMark) => (p.direction === "none" ? p.name : `${p.name} ${p.direction}`);

/** Stands wherever patterns are switched on. */
export const PATTERN_NOTE =
  "In our own tests no chart pattern made money after costs in a way that held up, also where a single average looks good. They are drawing aids, not signals.";

const TESTED_ON: Record<string, string> = { crypto: "coins", etf: "ETFs", stocks: "US shares" };

/** Both rates in one sentence, never the first alone. */
export function statsText(s: PatternStats | null): string {
  if (!s) return "Not measured for this market and candle length.";
  const pc = (x: number) => `${(x * 100).toFixed(1)} %`;
  const net = s.netBps == null ? "" : ` ${s.netBps < 0 ? `Lost ${(-s.netBps / 100).toFixed(2)} % a trade after costs on average.` : `Made ${(s.netBps / 100).toFixed(2)} % a trade after costs on average.`}`;
  const on = TESTED_ON[s.market] ?? s.market;
  return `In our tests${on && ` on ${on}`}: target reached in ${pc(s.hit)} of ${s.n} cases, random entries ${pc(s.random)}.${net}`;
}
