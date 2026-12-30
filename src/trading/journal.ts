// The trading journal: finished trades, what the person wrote about them, and
// what they add up to. Kept on this device only; nothing here is sent anywhere.
//
// Practice trades and the person's own trades never go into the same sum.

import type { PracticeTrade } from "./practice";
import type { Side } from "./risk";

export type Book = "practice" | "own";

export interface JournalTrade {
  id: string;
  book: Book;
  /** As the source wrote it: "binance:BTCUSDT" for practice, else the file's own name. */
  market: string;
  /** What the amounts are in: "USD" (dollar coins too), "EUR", "BTC". */
  cur: string;
  side: Side;
  qty: number;
  entryT: number;
  entry: number;
  exitT: number;
  exit: number;
  gross: number;
  costs: number;
  net: number;
  /** What the trade could have lost by plan; null when nobody said. */
  risk: number | null;
  setup: string;
  mistakes: string[];
  note: string;
}

/** Trades kept per book; the oldest go first. About 1 MB at the most, text included. */
export const MAX_TRADES = 3000;
const NOTE_MAX = 500;
const WORD_MAX = 40;

/** Offered at first; a person can write their own. */
// i18n: data
export const MISTAKES = ["No plan", "Too big", "Too early", "Too late", "Moved the stop", "Took profit too soon", "Chased the price", "Revenge trade"] as const;

const KEY: Record<Book, string> = { practice: "pythia.journal.practice", own: "pythia.journal.own" };

const NUMS = ["qty", "entryT", "entry", "exitT", "exit", "gross", "costs", "net"] as const;
const word = (x: unknown, max: number) => (typeof x === "string" ? x.trim().slice(0, max) : "");

export function cleanMistakes(list: unknown): string[] {
  return Array.isArray(list) ? [...new Set(list.map((m) => word(m, WORD_MAX)).filter(Boolean))].slice(0, 8) : [];
}

export function cleanTrades(raw: unknown, book: Book): JournalTrade[] {
  if (!Array.isArray(raw)) return [];
  const out: JournalTrade[] = [];
  for (const r of raw as (Record<string, unknown> | null)[]) {
    if (!r || typeof r.id !== "string" || typeof r.market !== "string" || (r.side !== "long" && r.side !== "short") || !NUMS.every((k) => Number.isFinite(r[k]))) continue;
    const n = r as unknown as JournalTrade;
    const risk = Number(r.risk);
    out.push({
      id: n.id,
      book,
      market: n.market,
      cur: word(r.cur, 10) || "USD",
      side: n.side,
      qty: n.qty,
      entryT: n.entryT,
      entry: n.entry,
      exitT: n.exitT,
      exit: n.exit,
      gross: n.gross,
      costs: n.costs,
      net: n.net,
      risk: r.risk != null && risk > 0 ? risk : null,
      setup: word(r.setup, WORD_MAX),
      mistakes: cleanMistakes(r.mistakes),
      note: word(r.note, NOTE_MAX),
    });
  }
  return keep(out);
}

/** In the order they ended, the oldest dropped when there are too many. */
function keep(list: JournalTrade[]): JournalTrade[] {
  return list.sort((a, b) => a.exitT - b.exitT).slice(-MAX_TRADES);
}

export function loadTrades(book: Book): JournalTrade[] {
  try {
    return cleanTrades(JSON.parse(localStorage.getItem(KEY[book]) ?? "[]"), book);
  } catch {
    return [];
  }
}

/** False when the device has no room or does not allow it: the person has to know. */
export function saveTrades(book: Book, list: readonly JournalTrade[]): boolean {
  try {
    localStorage.setItem(KEY[book], JSON.stringify(list));
    return true;
  } catch {
    return false;
  }
}

/** New trades into the old ones; those already there keep what was written about them. */
export function mergeTrades(old: readonly JournalTrade[], more: readonly JournalTrade[]): { list: JournalTrade[]; added: number; known: number; left: number } {
  const ids = new Set(old.map((t) => t.id));
  const fresh = more.filter((t) => !ids.has(t.id) && ids.add(t.id));
  const list = keep([...old, ...fresh]);
  const isNew = new Set(fresh);
  return { list, added: list.filter((t) => isNew.has(t)).length, known: more.length - fresh.length, left: old.length + fresh.length - list.length };
}

/** A finished practice trade goes in by itself. */
export function recordPractice(t: PracticeTrade, now = Date.now()): void {
  const { how: _how, tf: _tf, ...rest } = t;
  const trade: JournalTrade = { ...rest, id: `p${now}`, book: "practice", cur: "USD", risk: t.risk > 0 ? t.risk : null, setup: "", mistakes: [], note: "" };
  saveTrades("practice", mergeTrades(loadTrades("practice"), [trade]).list);
}

// ── what it adds up to ──

export interface Stats {
  n: number;
  wins: number;
  gross: number;
  costs: number;
  net: number;
  /** The average trade after costs. */
  avg: number;
  avgWin: number | null;
  avgLoss: number | null;
  /** The average in units of what was at risk, over the trades where that is known. */
  avgR: number | null;
  /** Where the true average could lie if these trades were a random sample (95 %); null below `ENOUGH`. */
  range: [number, number] | null;
  /** The deepest fall of the running sum from an earlier high. */
  drop: number;
}

/** Below this many trades an average says next to nothing. */
export const ENOUGH = 30;

export function statsOf(list: readonly JournalTrade[]): Stats {
  let wins = 0, gross = 0, costs = 0, net = 0, won = 0, lost = 0, sq = 0, r = 0, rn = 0, high = 0, drop = 0;
  for (const t of list) {
    gross += t.gross;
    costs += t.costs;
    net += t.net;
    sq += t.net * t.net;
    if (t.net > 0) {
      wins++;
      won += t.net;
    } else lost += t.net;
    if (t.risk) {
      r += t.net / t.risk;
      rn++;
    }
    high = Math.max(high, net);
    drop = Math.max(drop, high - net);
  }
  const n = list.length;
  const avg = n ? net / n : 0;
  const err = n > 1 ? Math.sqrt(Math.max(0, sq / n - avg * avg) / (n - 1)) : 0;
  return { n, wins, gross, costs, net, avg, avgWin: wins ? won / wins : null, avgLoss: n > wins ? lost / (n - wins) : null, avgR: rn ? r / rn : null, range: n >= ENOUGH ? [avg - 1.96 * err, avg + 1.96 * err] : null, drop };
}

export type GroupBy = "hour" | "weekday" | "setup" | "mistake" | "market" | "side" | "held";

export interface GroupRow {
  key: string;
  n: number;
  wins: number;
  net: number;
  avg: number;
}

const HELD: [number, string][] = [
  [5, "Up to 5 minutes"],
  [30, "5 to 30 minutes"],
  [120, "30 minutes to 2 hours"],
  [1440, "2 hours to a day"],
  [Infinity, "Longer than a day"],
];
/** Any Monday, for the weekday names. */
// i18n: words
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const two = (n: number) => String(n).padStart(2, "0");

/** Clock groups keep their order; the others show the largest first. */
const ORDER: Partial<Record<GroupBy, readonly string[]>> = {
  hour: Array.from({ length: 24 }, (_, h) => `${two(h)}:00 to ${two(h)}:59`),
  weekday: DAYS,
  held: HELD.map((h) => h[1]),
};

/** Entry times count in the device's own time zone. */
function keysOf(t: JournalTrade, by: GroupBy): string[] {
  switch (by) {
    case "hour":
      return [ORDER.hour![new Date(t.entryT).getHours()]];
    case "weekday":
      return [DAYS[(new Date(t.entryT).getDay() + 6) % 7]];
    case "held":
      return [HELD.find(([m]) => (t.exitT - t.entryT) / 60_000 <= m)![1]];
    case "setup":
      return [t.setup || "No setup noted"];
    case "mistake":
      return t.mistakes.length ? t.mistakes : ["No mistake noted"];
    case "market":
      return [t.market];
    case "side":
      return [t.side === "long" ? "Bought first" : "Sold first (short)"];
  }
}

/** The sums per group. A trade with two mistakes counts in both. */
export function groupTrades(list: readonly JournalTrade[], by: GroupBy): GroupRow[] {
  const m = new Map<string, GroupRow>();
  for (const t of list) {
    for (const key of keysOf(t, by)) {
      let g = m.get(key);
      if (!g) m.set(key, (g = { key, n: 0, wins: 0, net: 0, avg: 0 }));
      g.n++;
      g.net += t.net;
      if (t.net > 0) g.wins++;
    }
  }
  const rows = [...m.values()];
  for (const g of rows) g.avg = g.net / g.n;
  const order = ORDER[by];
  return order ? rows.sort((a, b) => order.indexOf(a.key) - order.indexOf(b.key)) : rows.sort((a, b) => b.n - a.n || (a.key < b.key ? -1 : 1));
}

// ── the journal as a file ──

// i18n: keep
const HEAD = ["journal", "trade id", "market", "currency", "side", "quantity", "entry time", "entry price", "exit time", "exit price", "result before costs", "costs", "risk", "setup", "mistakes", "note"] as const;

/** Text for a CSV cell. A leading = + - @ would run as a formula in a spreadsheet, so words get a quote mark in front. */
function cell(x: string | number | null): string {
  if (x == null) return "";
  if (typeof x === "number") return String(Number(x.toPrecision(12)));
  const s = /^[=+\-@\t\r]/.test(x) ? `'${x}` : x;
  return /[",\n\r;]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export function toCsv(list: readonly JournalTrade[]): string {
  const iso = (t: number) => new Date(t).toISOString();
  const rows = list.map((t) => [t.book, t.id, t.market, t.cur, t.side, t.qty, iso(t.entryT), t.entry, iso(t.exitT), t.exit, t.gross, t.costs, t.risk, t.setup, t.mistakes.join("; "), t.note].map(cell).join(","));
  return `${HEAD.join(",")}\r\n${rows.join("\r\n")}\r\n`;
}
