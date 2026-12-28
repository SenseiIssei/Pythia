// The alarms a person set, what went off, and whether anything has to watch.
// Kept on this device only. Small on purpose: the app loads this at the start,
// everything that watches (alarmWatch.ts) only once an alarm is on.

import { useSyncExternalStore } from "react";
import { TIMEFRAMES, parseMarketKey, type Timeframe } from "./feeds";

export type AlarmLine = "vwap" | "ema9" | "ema21" | "sma50";
export const ALARM_LINES: { id: AlarmLine; label: string }[] = [
  { id: "vwap", label: "VWAP" },
  { id: "ema9", label: "EMA 9" },
  { id: "ema21", label: "EMA 21" },
  { id: "sma50", label: "SMA 50" },
];
/** What to hear about: a kind of hit, or one of the person's own rules by its id. */
export type ScanShow = "all" | "breakout" | "opening" | "volume" | "move" | `own:${string}`;
const SHOWS: readonly unknown[] = ["all", "breakout", "opening", "volume", "move"];
const isShow = (x: unknown): x is ScanShow => SHOWS.includes(x) || (typeof x === "string" && /^own:[a-z0-9]{1,20}$/.test(x));

export type AlarmRule =
  | { kind: "price"; up: boolean; level: number }
  | { kind: "rsi"; up: boolean; level: number; tf: Timeframe }
  | { kind: "line"; up: boolean; line: AlarmLine; tf: Timeframe }
  | { kind: "scan"; group: "coins" | "perps" | "shares"; tf: "5m" | "15m" | "1h"; show: ScanShow };

export interface Alarm {
  id: string;
  /** "binance:BTCUSDT"; empty for the scanner. */
  market: string;
  rule: AlarmRule;
  /** False: it goes off once and is then switched off. */
  repeat: boolean;
  on: boolean;
  /** When it was set or switched on again; nothing before that counts. */
  since: number;
  /** The own server watches it too, with this device off (alarmAway.ts). */
  away?: boolean;
}

/** What went off, as numbers and fixed words. The engine takes the same shape (`alerts_chart.rs`). */
export type AlarmWhat =
  | { kind: "price"; up: boolean; level: number; price: number }
  | { kind: "rsi"; up: boolean; level: number; value: number; price: number; tf: string }
  | { kind: "line"; up: boolean; line: AlarmLine; level: number; price: number; tf: string }
  | { kind: "scan"; tf: string; hits: { market: string; kind: string; times?: number; price: number }[] };

/** What became of the message to the chat. */
export type Sent = "waiting" | "sent" | "quiet" | "muted" | "off" | "limit" | "none" | "failed";

export interface Fired {
  key: string;
  /** When it happened, which can be before Chartaurus was opened. */
  at: number;
  market: string;
  what: AlarmWhat;
  sent: Sent;
}

export const MAX_ALARMS = 30;
/** Each reads up to 60 markets after every candle. */
export const MAX_SCANS = 2;
const MAX_LOG = 50;

const KEY = "pythia.alarms";
const LOG = "pythia.alarms.log";
const SEEN = "pythia.alarms.seen";
const NOTIFY = "pythia.alarms.notify";

const read = (key: string): unknown => {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "null");
  } catch {
    return null;
  }
};
const write = (key: string, v: unknown): boolean => {
  try {
    localStorage.setItem(key, JSON.stringify(v));
    return true;
  } catch {
    return false;
  }
};

const isTf = (x: unknown): x is Timeframe => TIMEFRAMES.includes(x as Timeframe);

function cleanRule(r: Record<string, unknown> | undefined): AlarmRule | null {
  if (!r) return null;
  const { up, level, tf, line, group, show } = r;
  if (r.kind === "scan") {
    const ok = (group === "coins" || group === "perps" || group === "shares") && (tf === "5m" || tf === "15m" || tf === "1h") && isShow(show);
    return ok ? { kind: "scan", group, tf, show: show as ScanShow } : null;
  }
  if (typeof up !== "boolean") return null;
  if (r.kind === "price") return typeof level === "number" && level > 0 && Number.isFinite(level) ? { kind: "price", up, level } : null;
  if (!isTf(tf)) return null;
  if (r.kind === "rsi") return typeof level === "number" && level > 0 && level < 100 ? { kind: "rsi", up, level, tf } : null;
  const l = ALARM_LINES.find((x) => x.id === line);
  // A day's average has no meaning on candles of a day.
  return r.kind === "line" && l && !(l.id === "vwap" && tf === "1d") ? { kind: "line", up, line: l.id, tf } : null;
}

export function cleanAlarms(raw: unknown): Alarm[] {
  if (!Array.isArray(raw)) return [];
  const out: Alarm[] = [];
  for (const a of raw as (Record<string, unknown> | null)[]) {
    const rule = cleanRule(a?.rule as Record<string, unknown> | undefined);
    if (!a || !rule || typeof a.id !== "string" || !Number.isFinite(a.since)) continue;
    const market = rule.kind === "scan" ? "" : a.market;
    if (typeof market !== "string" || (rule.kind !== "scan" && !parseMarketKey(market))) continue;
    out.push({ id: a.id, market, rule, repeat: rule.kind === "scan" || (rule.kind !== "price" && a.repeat === true), on: a.on === true, since: a.since as number, ...(a.away === true && rule.kind !== "scan" && { away: true }) });
  }
  return out.slice(-MAX_ALARMS);
}

function cleanLog(raw: unknown): Fired[] {
  return Array.isArray(raw) ? (raw as Fired[]).filter((f) => f && typeof f.key === "string" && Number.isFinite(f.at) && typeof f.market === "string" && typeof f.what?.kind === "string").slice(0, MAX_LOG) : [];
}

export interface AlarmState {
  alarms: Alarm[];
  /** The newest first. */
  log: Fired[];
  /** Also as a notification of this device. */
  notify: boolean;
}

const load = (): AlarmState => ({ alarms: cleanAlarms(read(KEY)), log: cleanLog(read(LOG)), notify: read(NOTIFY) === true });

let state: AlarmState | null = null;
const listeners = new Set<() => void>();

const onStorage = (e: StorageEvent) => {
  if (e.key == null || (e.key.startsWith(KEY) && e.key !== SEEN)) refresh();
};

/** Another window may have changed them, so every change starts from what is stored. */
function refresh(): void {
  state = load();
  listeners.forEach((f) => f());
}

export const alarmState = (): AlarmState => (state ??= load());

export function onAlarms(f: () => void): () => void {
  if (listeners.size === 0) window.addEventListener("storage", onStorage);
  listeners.add(f);
  return () => {
    listeners.delete(f);
    if (listeners.size === 0) window.removeEventListener("storage", onStorage);
  };
}

export const useAlarms = (): AlarmState => useSyncExternalStore(onAlarms, alarmState, alarmState);

function change(f: (list: Alarm[]) => Alarm[]): boolean {
  const ok = write(KEY, f(cleanAlarms(read(KEY))));
  refresh();
  // For components/AlarmSlot.tsx, which starts the watching.
  window.dispatchEvent(new Event("pythia:alarms"));
  return ok;
}

let count = 0;
const scansFull = (list: Alarm[]) => list.filter((x) => x.on && x.rule.kind === "scan").length >= MAX_SCANS;
const SCANS_FULL = `At most ${MAX_SCANS} scanner alerts at a time: each reads many markets.`;
const NO_ROOM = "This device has no room for it or does not allow it.";

/** Null when it is on; else why it could not be set. */
export function addAlarm(a: Pick<Alarm, "market" | "rule" | "repeat">, now = Date.now()): string | null {
  const list = cleanAlarms(read(KEY));
  if (list.length >= MAX_ALARMS) return `At most ${MAX_ALARMS} alerts. Delete one you no longer need.`;
  if (a.rule.kind === "scan" && scansFull(list)) return SCANS_FULL;
  const alarm: Alarm = { ...a, id: `${now.toString(36)}${(count++).toString(36)}`, on: true, since: now };
  return change((l) => [...l, alarm]) ? null : NO_ROOM;
}

export const removeAlarm = (id: string) => void change((l) => l.filter((a) => a.id !== id));
/** Switched on again it starts afresh: what happened meanwhile does not count. */
export function switchAlarm(id: string, on: boolean, now = Date.now()): string | null {
  const list = cleanAlarms(read(KEY));
  if (on && list.find((a) => a.id === id)?.rule.kind === "scan" && scansFull(list)) return SCANS_FULL;
  return change((l) => l.map((a) => (a.id === id ? { ...a, on, since: on ? now : a.since } : a))) ? null : NO_ROOM;
}

export const markAway = (id: string, away: boolean): void => void change((l) => l.map((a) => (a.id === id ? { ...a, away } : a)));

export function setNotify(on: boolean): void {
  write(NOTIFY, on);
  refresh();
}

export function addFired(f: Fired): void {
  write(LOG, [f, ...cleanLog(read(LOG)).filter((x) => x.key !== f.key)].slice(0, MAX_LOG));
  refresh();
}

export function markSent(key: string, sent: Sent): void {
  write(LOG, cleanLog(read(LOG)).map((f) => (f.key === key ? { ...f, sent } : f)));
  refresh();
}

export function clearFired(): void {
  write(LOG, []);
  refresh();
}

/** Up to when each alarm was watched, so a start can catch up. Only the window that watches writes it. */
export function loadSeen(): Record<string, number> {
  const v = read(SEEN);
  return v && typeof v === "object" && !Array.isArray(v) ? Object.fromEntries(Object.entries(v).filter(([, t]) => Number.isFinite(t))) : {};
}
export const saveSeen = (v: Record<string, number>): void => void write(SEEN, v);
