// Every idea that was shown is written down here, together with the same bet
// on a coin drawn by lot at the same moment. Both are followed on the real
// prices, after costs, and counted when their time is over. Kept on this
// device, with a fixed size: old ones live on in the sums only.

import { useSyncExternalStore } from "react";
import type { BarSeries } from "../trading/bars";
import { HOLD, HOUR, RULES, settle, type Bet, type Outcome, type RuleId } from "./rules";

/** The same bet on another coin. */
export interface Twin extends Bet {
  m: string;
  r: Outcome | null;
}

export interface Idea extends Bet {
  id: string;
  /** The market's key: "binance:SOLUSDT". */
  m: string;
  rule: RuleId;
  /** Other rules that fit the same candle. */
  also: RuleId[];
  /** Written down at, and the open time of the candle that was running then, ms. */
  at: number;
  bar: number;
  /** The pattern's name and the lab's numbers for it, when a pattern named the idea. */
  name?: string;
  stats?: string;
  /** What the market looked like: the longer trend, volume in usual ones, the last 24 candles. */
  up: boolean | null;
  vol: number;
  day: number;
  r: Outcome | null;
  twin: Twin;
}

/** Finished pairs of one rule. Results as fractions; `d` is idea minus twin. */
export interface Sum {
  n: number;
  hit: number;
  net: number;
  twinHit: number;
  twinNet: number;
  d2: number;
}

export interface Log {
  open: Idea[];
  /** The last finished ones, newest first. */
  done: Idea[];
  sums: Partial<Record<RuleId, Sum>>;
  /** Could not be followed to the end: the market or its candles are gone. */
  lost: number;
}

const KEY = "pythia.ideas.v1";
/** Followed at once. When it is full no new one is shown, because it could not be counted. */
export const MOST_OPEN = 250;
const MOST_DONE = 30;
/** After this long without candles an idea is given up. */
const PATIENCE = 14 * 24 * HOUR;

export const EMPTY: Log = { open: [], done: [], sums: {}, lost: 0 };
const NONE: Sum = { n: 0, hit: 0, net: 0, twinHit: 0, twinNet: 0, d2: 0 };

/** When an idea's time is over, whatever became of it. */
export const overAt = (x: Pick<Idea, "bar">) => x.bar + HOLD * HOUR;

/**
 * The log with everything the candles say now. A pair is counted when its time
 * is over, not when it ended: whatever ends early would else count first.
 */
export function follow(log: Log, seriesOf: (market: string, bar: number) => BarSeries | null, now: number): Log {
  let changed = false;
  const one = (b: Bet & { m: string; r: Outcome | null }, bar: number): Outcome | null => {
    if (b.r) return b.r;
    const s = seriesOf(b.m, bar);
    const r = s ? settle(b, bar, s, now) : "missing";
    if (typeof r === "string") return null;
    changed = true;
    return r;
  };
  const sums = { ...log.sums };
  const open: Idea[] = [];
  const ended: Idea[] = [];
  let { lost } = log;
  for (const x of log.open) {
    const r = one(x, x.bar);
    const t = one(x.twin, x.bar);
    const y: Idea = r === x.r && t === x.twin.r ? x : { ...x, r, twin: { ...x.twin, r: t } };
    if (now >= overAt(x) && r && t) {
      const was = sums[y.rule] ?? NONE;
      const d = r.net - t.net;
      sums[y.rule] = {
        n: was.n + 1,
        hit: was.hit + Number(r.how === "target"),
        net: was.net + r.net,
        twinHit: was.twinHit + Number(t.how === "target"),
        twinNet: was.twinNet + t.net,
        d2: was.d2 + d * d,
      };
      ended.push(y);
      changed = true;
    } else if (now >= overAt(x) + PATIENCE) {
      lost++;
      changed = true;
    } else open.push(y);
  }
  if (!changed) return log;
  return { open, done: [...ended.reverse(), ...log.done].slice(0, MOST_DONE), sums, lost };
}

/** Which candles are still missing: markets with a bet that is not settled, and from when. */
export function wanted(log: Log): { m: string; bar: number }[] {
  return log.open.flatMap((x) => [...(x.r ? [] : [{ m: x.m, bar: x.bar }]), ...(!x.twin.r ? [{ m: x.twin.m, bar: x.bar }] : [])]);
}

export interface Score {
  n: number;
  /** Shares that reached their target first, and the mean result after costs. */
  hit: number;
  twinHit: number;
  net: number;
  twinNet: number;
  /** The range the true mean lead may lie in, 95 %; null with fewer than 30. */
  lead: [number, number] | null;
}

/** From here on a mean says something. */
export const ENOUGH = 30;

export function scoreOf(sums: readonly (Sum | undefined)[]): Score | null {
  const t = sums.reduce<Sum>((a, s) => (s ? { n: a.n + s.n, hit: a.hit + s.hit, net: a.net + s.net, twinHit: a.twinHit + s.twinHit, twinNet: a.twinNet + s.twinNet, d2: a.d2 + s.d2 } : a), NONE);
  if (t.n === 0) return null;
  const mean = (t.net - t.twinNet) / t.n;
  const half = t.n >= ENOUGH ? 1.96 * Math.sqrt(Math.max(0, (t.d2 - t.n * mean * mean) / (t.n - 1)) / t.n) : 0;
  return { n: t.n, hit: t.hit / t.n, twinHit: t.twinHit / t.n, net: t.net / t.n, twinNet: t.twinNet / t.n, lead: t.n >= ENOUGH ? [mean - half, mean + half] : null };
}

export const total = (log: Log) => scoreOf(RULES.map((r) => log.sums[r]));

// ── on this device ──

const num = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);
const word = (x: unknown, max: number): x is string => typeof x === "string" && x.length > 0 && x.length <= max;
const rule = (x: unknown): x is RuleId => RULES.includes(x as RuleId);

function cleanOutcome(x: unknown): Outcome | null {
  const o = x as Partial<Outcome> | null;
  return o && (o.how === "target" || o.how === "stop" || o.how === "time") && num(o.net) ? { how: o.how, net: o.net } : null;
}
const isBet = (x: Partial<Bet>) => num(x.p) && x.p > 0 && num(x.u) && x.u > 0 && num(x.c) && x.c >= 0;

function cleanIdea(raw: unknown): Idea[] {
  const x = raw as Partial<Idea> | null;
  if (!x || !word(x.id, 80) || !word(x.m, 60) || !rule(x.rule) || !num(x.at) || !num(x.bar) || !isBet(x)) return [];
  const t = x.twin;
  if (!t || !word(t.m, 60) || !isBet(t)) return [];
  return [
    {
      id: x.id,
      m: x.m,
      rule: x.rule,
      also: Array.isArray(x.also) ? x.also.filter(rule) : [],
      at: x.at,
      bar: x.bar,
      p: x.p!,
      u: x.u!,
      c: x.c!,
      ...(word(x.name, 80) && { name: x.name }),
      ...(word(x.stats, 300) && { stats: x.stats }),
      up: typeof x.up === "boolean" ? x.up : null,
      vol: num(x.vol) ? x.vol : 0,
      day: num(x.day) ? x.day : 0,
      r: cleanOutcome(x.r),
      twin: { m: t.m, p: t.p, u: t.u, c: t.c, r: cleanOutcome(t.r) },
    },
  ];
}

export function cleanLog(raw: unknown): Log {
  const x = raw as Partial<Log> | null;
  if (!x || typeof x !== "object") return EMPTY;
  const list = (v: unknown, most: number) => (Array.isArray(v) ? v.slice(0, most).flatMap(cleanIdea) : []);
  const sums: Log["sums"] = {};
  for (const r of RULES) {
    const s = x.sums?.[r];
    if (s && [s.n, s.hit, s.net, s.twinHit, s.twinNet, s.d2].every(num) && s.n > 0) sums[r] = { n: s.n, hit: s.hit, net: s.net, twinHit: s.twinHit, twinNet: s.twinNet, d2: s.d2 };
  }
  return { open: list(x.open, MOST_OPEN), done: list(x.done, MOST_DONE), sums, lost: num(x.lost) ? x.lost : 0 };
}

let text: string | null = null;
let held: Log = EMPTY;
const heard = new Set<() => void>();

/** What is written down now. Another window may have written since, so the text is compared, not trusted. */
export function readLog(): Log {
  let now: string | null = null;
  try {
    now = localStorage.getItem(KEY);
  } catch {
    return held;
  }
  if (now !== text) {
    text = now;
    try {
      held = cleanLog(JSON.parse(now ?? "null"));
    } catch {
      held = EMPTY;
    }
  }
  return held;
}

/** Reads, changes and writes in one go. */
export function changeLog(change: (log: Log) => Log): void {
  const was = readLog();
  const next = change(was);
  if (next === was) return;
  held = next;
  try {
    const t = JSON.stringify(next);
    localStorage.setItem(KEY, t);
    text = t;
  } catch {
    // Full or blocked: kept until the window closes.
  }
  heard.forEach((f) => f());
}

function subscribe(f: () => void): () => void {
  heard.add(f);
  window.addEventListener("storage", f);
  return () => {
    heard.delete(f);
    window.removeEventListener("storage", f);
  };
}
export const useIdeaLog = () => useSyncExternalStore(subscribe, readLog, () => EMPTY);
