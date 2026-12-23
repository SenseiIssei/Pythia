// Practice trading on past candles: what happens to an order when the next
// candle arrives. No screen and no storage here, so every rule can be tested.
//
// The rules lean against the person, because a real market does too:
// - An order at once fills at the open of the NEXT candle, never at a price
//   already seen, and pays the full costs.
// - A waiting order fills only when the price goes THROUGH it, not on a touch.
// - A stop fills at its price, or at the open when the market jumped past it.
// - Stop and target in the same candle: nobody can know which came first, so
//   it counts as the stop.

import type { Bar } from "./bars";
import type { Side } from "./risk";

export interface Ticket {
  side: Side;
  /** A waiting order at `entry`; otherwise at once, at the next open. */
  waiting: boolean;
  qty: number;
  entry: number;
  stop: number;
  target: number | null;
  /** What the plan said a hit stop would cost. */
  risk: number;
  entryBps: number;
  /** Costs of any order that does not wait, stops included. */
  atOnceBps: number;
  targetBps: number;
}

export interface Position extends Ticket {
  /** The price and time it was really filled. */
  fill: number;
  since: number;
  entryCost: number;
}

export interface PracticeTrade {
  market: string;
  tf: string;
  side: Side;
  qty: number;
  entryT: number;
  entry: number;
  exitT: number;
  exit: number;
  how: "stop" | "target" | "closed";
  /** Before and after costs. */
  gross: number;
  costs: number;
  net: number;
  risk: number;
}

export interface PracticeState {
  order: Ticket | null;
  position: Position | null;
  /** The person asked to get out; happens at the next open. */
  closing: boolean;
}

export const IDLE: PracticeState = { order: null, position: null, closing: false };

export type Outcome = Omit<PracticeTrade, "market" | "tf">;

const bps = (x: number) => x / 10_000;
const dir = (s: Side) => (s === "long" ? 1 : -1);

function finish(p: Position, t: number, price: number, how: Outcome["how"], costBps: number): Outcome {
  const gross = p.qty * (price - p.fill) * dir(p.side);
  const costs = p.entryCost + p.qty * price * bps(costBps);
  return { side: p.side, qty: p.qty, entryT: p.since, entry: p.fill, exitT: t, exit: price, how, gross, costs, net: gross - costs, risk: p.risk };
}

/** Where the candle ends the position, if it does. `at` says how the position came into this candle. */
function exitIn(p: Position, b: Bar, at: "before" | "open" | "inside"): { price: number; how: "stop" | "target" } | null {
  const d = dir(p.side);
  const past = (price: number, level: number) => (price - level) * d; // above 0: on the winning side of the level
  const worst = d > 0 ? b.l : b.h;
  const best = d > 0 ? b.h : b.l;
  if (at !== "inside") {
    // The open comes first, before anything else in the candle.
    if (past(b.o, p.stop) <= 0) return { price: b.o, how: "stop" };
    // A target already behind the open fills there; one that was waiting fills at its own price.
    if (p.target != null && past(b.o, p.target) >= 0) return { price: at === "open" ? b.o : p.target, how: "target" };
  }
  if (past(worst, p.stop) <= 0) return { price: p.stop, how: "stop" };
  // Filled somewhere inside this candle: whether the target came after that cannot be known, so it does not count.
  if (at !== "inside" && p.target != null && past(best, p.target) > 0) return { price: p.target, how: "target" };
  return null;
}

/** One new candle. Returns the state after it and the trade it ended, if any. */
export function step(s: PracticeState, b: Bar): { state: PracticeState; done: Outcome | null } {
  let position = s.position;
  let at: "before" | "open" | "inside" = "before";
  if (position && s.closing) return { state: IDLE, done: finish(position, b.t, b.o, "closed", position.atOnceBps) };
  if (!position && s.order) {
    const o = s.order;
    const d = dir(o.side);
    // Better than the limit already at the open: that is an order at once, with its costs.
    const atOpen = !o.waiting || (o.entry - b.o) * d >= 0;
    const through = (o.entry - (d > 0 ? b.l : b.h)) * d > 0;
    if (!atOpen && !through) return { state: s, done: null };
    const fill = atOpen ? b.o : o.entry;
    position = { ...o, fill, since: b.t, entryCost: o.qty * fill * bps(atOpen ? o.atOnceBps : o.entryBps) };
    at = atOpen ? "open" : "inside";
  }
  if (!position) return { state: s, done: null };
  const x = exitIn(position, b, at);
  if (x) return { state: IDLE, done: finish(position, b.t, x.price, x.how, x.how === "stop" ? position.atOnceBps : position.targetBps) };
  return { state: { order: null, position, closing: false }, done: null };
}

/** What the open position would bring if it were closed at once, all costs paid. */
export function openResult(p: Position, price: number): number {
  return p.qty * (price - p.fill) * dir(p.side) - p.entryCost - p.qty * price * bps(p.atOnceBps);
}

/** Moves stop or target of an open position; refused when the price is already past it. */
export function moveExit(p: Position, field: "stop" | "target", to: number, price: number): Position {
  const ahead = (to - price) * dir(p.side);
  return to > 0 && (field === "stop" ? ahead < 0 : ahead > 0) ? { ...p, [field]: to } : p;
}

export interface Summary {
  n: number;
  wins: number;
  gross: number;
  costs: number;
  net: number;
  /** The average result, in units of what was at risk. */
  avgR: number | null;
  /** The deepest fall of the account from an earlier high, closed trades only. */
  drop: number;
}

export function summarize(trades: readonly Pick<PracticeTrade, "gross" | "costs" | "net" | "risk">[]): Summary {
  let wins = 0;
  let gross = 0;
  let costs = 0;
  let net = 0;
  let r = 0;
  let high = 0;
  let drop = 0;
  for (const t of trades) {
    if (t.net > 0) wins++;
    gross += t.gross;
    costs += t.costs;
    net += t.net;
    r += t.risk > 0 ? t.net / t.risk : 0;
    high = Math.max(high, net);
    drop = Math.max(drop, high - net);
  }
  return { n: trades.length, wins, gross, costs, net, avgR: trades.length ? r / trades.length : null, drop };
}

// ── the practice account, on this device only ──

export interface PracticeBook {
  start: number;
  trades: PracticeTrade[];
}

const KEY = "pythia.practice.book";
/** Older trades fold into the starting balance, so the file never grows. */
export const MAX_TRADES = 500;
export const START_BALANCE = 10_000;

export const balanceOf = (b: PracticeBook) => b.trades.reduce((x, t) => x + t.net, b.start);

export function addTrade(b: PracticeBook, t: PracticeTrade): PracticeBook {
  const all = [...b.trades, t];
  const cut = Math.max(0, all.length - MAX_TRADES);
  return { start: all.slice(0, cut).reduce((x, o) => x + o.net, b.start), trades: all.slice(cut) };
}

const NUMS = ["qty", "entryT", "entry", "exitT", "exit", "gross", "costs", "net", "risk"] as const;

export function cleanBook(raw: unknown): PracticeBook {
  const v = raw as { start?: unknown; trades?: unknown } | null;
  const ok = (t: unknown): t is PracticeTrade => {
    const x = t as Record<string, unknown> | null;
    return !!x && NUMS.every((k) => Number.isFinite(x[k])) && (x.side === "long" || x.side === "short") && ["stop", "target", "closed"].includes(String(x.how)) && typeof x.market === "string" && typeof x.tf === "string";
  };
  return {
    start: typeof v?.start === "number" && Number.isFinite(v.start) ? v.start : START_BALANCE,
    trades: Array.isArray(v?.trades) ? v.trades.filter(ok).slice(-MAX_TRADES) : [],
  };
}

export function loadBook(): PracticeBook {
  try {
    return cleanBook(JSON.parse(localStorage.getItem(KEY) ?? "null"));
  } catch {
    return cleanBook(null);
  }
}

export function saveBook(b: PracticeBook): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(b));
  } catch {
    // Full or blocked storage: the account lasts for this visit.
  }
}
