// Everything a person made here in one file, and back again: drawings, lists,
// alerts, journal, practice and how the charts look. All of it lives only in
// the storage of one browser. What the engine keeps (orders, positions, limits,
// plans) and every key stay out.
//
// The file is read strictly: only the names below, only our own format. Whether
// the content makes sense is checked by the page that loads it, as always.

export interface Part {
  id: string;
  label: string;
  keys: readonly string[];
}

export const PARTS: readonly Part[] = [
  { id: "drawings", label: "Drawings on charts", keys: ["pythia.chart.drawings"] },
  { id: "alerts", label: "Price alerts", keys: ["pythia.alarms"] },
  { id: "journal", label: "Trades in the journal", keys: ["pythia.journal.own", "pythia.journal.practice"] },
  { id: "practice", label: "Practice trades", keys: ["pythia.practice.book"] },
  { id: "bots", label: "Practice bots", keys: ["pythia.bots"] },
  { id: "watch", label: "My markets", keys: ["pythia.watch"] },
  { id: "views", label: "Chart views", keys: ["pythia.views"] },
  { id: "formulas", label: "Own indicators", keys: ["pythia.formulas"] },
  { id: "scripts", label: "Scripts", keys: ["pythia.scripts"] },
  { id: "rules", label: "Scanner rules", keys: ["pythia.scanrules"] },
  { id: "checklist", label: "Checklist before a trade", keys: ["pythia.checklist"] },
  { id: "days", label: "Days of the portfolio's value", keys: ["pythia.portfolio.days"] },
  { id: "results", label: "Dates of quarterly results", keys: ["pythia.results"] },
  { id: "ideas", label: "Ideas counted afterwards", keys: ["pythia.ideas.v1"] },
  { id: "tests", label: "Strategies tested", keys: ["pythia.backtest.tests.v1"] },
  {
    id: "look",
    label: "How charts and pages look",
    keys: ["pythia.chart", "pythia.chart.split", "pythia.practice.view", "pythia.scanner", "pythia.map", "pythia.plan", "pythia.ticketCurrency", "pythia.theme", "pythia.uiMode", "pythia.language", "pythia.roles.setup"],
  },
];

/** Stays on the device, with the reason. The test holds every stored name against both lists. */
export const LEFT_OUT: Record<string, string> = {
  "pythia.account": "which money the order window starts with is chosen on each device",
  "pythia.legal.ack.v1": "has to be read on each device",
  "pythia.onboarding.v1": "belongs to the first start of a device",
  "pythia.firstSteps": "belongs to the first start of a device",
  "pythia.sec.contact": "an e-mail address",
  "pythia.alarms.log": "what this device has told already",
  "pythia.alarms.seen": "how far this device has looked",
  "pythia.alarms.notify": "a permission of this device",
  "pythia.news.lastVisit": "how far this device has read",
  "pythia.weekStart.v1": "belongs to the engine this device talks to",
};

/** Stored as a plain word, not as JSON. */
const WORDS = new Set(["pythia.map", "pythia.ticketCurrency", "pythia.theme", "pythia.uiMode", "pythia.language"]);
const KEYS = PARTS.flatMap((p) => p.keys);
const UNDO = "pythia.backup.undo";
/** The browser itself keeps 5 to 10 MB for a page. */
export const MAX_FILE = 20_000_000;

type Data = Record<string, unknown>;
export interface Backup {
  /** When it was saved, or null when the file does not say. */
  saved: number | null;
  data: Data;
}
type Box = Pick<Storage, "getItem" | "setItem" | "removeItem">;

const isObject = (x: unknown): x is Record<string, unknown> => typeof x === "object" && x !== null && !Array.isArray(x);

function valueOf(key: string, text: string | null): unknown {
  if (text === null) return undefined;
  if (WORDS.has(key)) return text;
  try {
    return JSON.parse(text) ?? undefined;
  } catch {
    return undefined;
  }
}

export function collect(box: Box): Data {
  const data: Data = {};
  for (const k of KEYS) {
    const v = valueOf(k, box.getItem(k));
    if (v !== undefined) data[k] = v;
  }
  return data;
}

export const toFile = (data: Data, now = Date.now()): string => JSON.stringify({ app: "chartaurus", kind: "backup", version: 1, saved: new Date(now).toISOString(), data });

/** The backup, or in words why it is none. */
export function readFile(text: string): Backup | string {
  let v: unknown;
  try {
    v = JSON.parse(text);
  } catch {
    return "This file cannot be read. It may be cut off, or it is not a Chartaurus backup.";
  }
  if (!isObject(v) || v.app !== "chartaurus" || v.kind !== "backup" || !isObject(v.data)) return "This is not a Chartaurus backup.";
  if (v.version !== 1) return "This backup comes from a newer version. Update Chartaurus first.";
  const from = v.data;
  const data: Data = {};
  for (const k of KEYS) {
    const x = Object.hasOwn(from, k) ? from[k] : undefined;
    if (WORDS.has(k) ? typeof x === "string" && x.length <= 20 : typeof x === "object" && x !== null) data[k] = x;
  }
  if (Object.keys(data).length === 0) return "There is nothing of yours in this file.";
  const saved = typeof v.saved === "string" ? Date.parse(v.saved) : NaN;
  return { saved: Number.isFinite(saved) ? saved : null, data };
}

function count(v: unknown): number {
  if (Array.isArray(v)) return v.length;
  if (!isObject(v)) return 0;
  if (Array.isArray(v.trades)) return v.trades.length;
  return Object.values(v).reduce<number>((n, x) => n + (Array.isArray(x) ? x.length : 0), 0);
}

export interface Line {
  id: string;
  label: string;
  /** How many there are; null for settings, which are there or not. */
  file: number | null;
  here: number | null;
}

/** What the file would replace. Parts it does not know stay as they are and are not listed. */
export function compare(file: Data, here: Data): Line[] {
  return PARTS.filter((p) => p.keys.some((k) => k in file)).map((p) => {
    // Of two journals only those in the file are replaced, so only those are compared.
    const sum = (d: Data) => p.keys.reduce((n, k) => n + (k in file ? count(d[k]) : 0), 0);
    return p.id === "look" ? { id: p.id, label: p.label, file: null, here: null } : { id: p.id, label: p.label, file: sum(file), here: sum(here) };
  });
}

/** An alert counts from now on: what the price did since the file was saved is no news. */
const fresh = (key: string, v: unknown, now: number) => (key === "pythia.alarms" && Array.isArray(v) ? v.map((a: unknown) => (isObject(a) ? { ...a, since: now } : a)) : v);

/** All or nothing: when there is no room, everything is as before. */
function put(box: Box, next: Record<string, string | null>): boolean {
  const before = Object.keys(next).map((k) => [k, box.getItem(k)] as const);
  const set = (k: string, v: string | null) => (v === null ? box.removeItem(k) : box.setItem(k, v));
  try {
    for (const k in next) set(k, next[k]);
    return true;
  } catch {
    // First make room, then put back what was there.
    for (const [k] of before) box.removeItem(k);
    for (const [k, v] of before) set(k, v);
    return false;
  }
}

/**
 * Replaces what the file contains; everything else stays. The page has to be
 * loaded again afterwards. Keeps what was there for one step back, if there is room.
 */
export function restore(b: Backup, box: Box, undo: Box, now = Date.now()): boolean {
  const next: Record<string, string> = {};
  for (const k in b.data) next[k] = WORDS.has(k) ? String(b.data[k]) : JSON.stringify(fresh(k, b.data[k], now));
  const before = Object.fromEntries(Object.keys(next).map((k) => [k, box.getItem(k)]));
  if (!put(box, next)) return false;
  try {
    undo.setItem(UNDO, JSON.stringify(before));
  } catch {
    // No room for the step back. Losing it is better than keeping an older one that does not fit.
    undo.removeItem(UNDO);
  }
  return true;
}

export const canUndo = (undo: Box): boolean => undo.getItem(UNDO) !== null;
export const forgetUndo = (undo: Box): void => undo.removeItem(UNDO);

export function undoRestore(box: Box, undo: Box): boolean {
  const v = valueOf(UNDO, undo.getItem(UNDO));
  if (!isObject(v)) return false;
  const next: Record<string, string | null> = {};
  for (const k of KEYS) if (Object.hasOwn(v, k)) next[k] = typeof v[k] === "string" ? v[k] : null;
  if (!put(box, next)) return false;
  forgetUndo(undo);
  return true;
}
