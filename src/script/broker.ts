// Fills the orders of a script on past candles. The same leanings as in
// trading/realtest.ts, always against the script where a candle leaves
// something open:
//
// - An order given at a candle's close is filled in the NEXT candle at the
//   earliest, a market order at its open.
// - A stop fills when touched, at the open when the price jumped over it. A
//   waiting purchase or target fills only when the price goes through it.
// - Stop and target in one candle: it counts as the stop.
// - Every fill pays the fee and half the spread. Nothing is ever borrowed.

import type { BarSeries } from "../trading/bars";
import type { TestTrade } from "../trading/realtest";

export interface Size {
  kind: "all" | "percent" | "cash" | "fixed";
  n: number;
}

export interface BrokerOpts {
  /** Trades only happen in candles [from, to), and everything is closed in the last one. */
  from: number;
  to: number;
  start: number;
  /** Fee, half spread and slippage of one side, as a fraction. */
  cost: number;
  shorts: boolean;
  size: Size;
  /** How many entries in one direction may be open at once. */
  most: number;
  /** The smallest price step, for distances given in ticks. */
  tick: number;
  kept?: number;
}

export interface Order {
  id: string;
  d: 1 | -1;
  /** NaN = the usual size. */
  qty: number;
  limit: number;
  stop: number;
  /** Turns an open position around, as entries do; otherwise it only adds or takes away. */
  turn: boolean;
}

export interface Exit {
  id: string;
  /** Only for entries of this name; empty = all. */
  from: string;
  limit: number;
  stop: number;
  /** Distances from the entry in ticks. */
  profit: number;
  loss: number;
  /** The following stop: from which price or distance on, and how far behind. */
  trailAt: number;
  trailPoints: number;
  trailBy: number;
  /** Share of the position, 0 to 1. */
  part: number;
}

interface Lot {
  id: string;
  d: 1 | -1;
  q: number;
  p: number;
  i: number;
  best: number;
  done: string[];
}

export interface Mark {
  i: number;
  p: number;
  d: 1 | -1;
  /** An entry, or the way out. */
  in: boolean;
  id: string;
}

/** One trade as a script can ask for it. */
export interface TradeLook {
  id: string;
  out: string;
  /** Below zero for a bet on falling prices. */
  size: number;
  inAt: number;
  outAt: number;
  from: number;
  to: number;
  fromTime: number;
  toTime: number;
  profit: number;
  percent: number;
}

const MARKS = 1000;

export class Broker {
  cash: number;
  lots: Lot[] = [];
  trades = 0;
  wins = 0;
  losses = 0;
  won = 0;
  lost = 0;
  paid = 0;
  asked = 0;
  peak: number;
  maxFall = 0;
  grossSum = 0;
  costSum = 0;
  losingRun = 0;
  readonly list: TestTrade[] = [];
  readonly marks: Mark[] = [];
  private readonly past: TradeLook[] = [];
  /** Per stretch with something open: how many candles, and which share of the account on which side. */
  readonly spans: number[] = [];
  readonly shares: number[] = [];
  readonly curve: Float64Array;

  private queue: ({ o: Order } | { close: string | null; part: number })[] = [];
  private waiting = new Map<string, Order>();
  private exits = new Map<string, Exit>();
  private losing = 0;
  private since = -1;
  private share = 0;

  constructor(
    private readonly s: BarSeries,
    readonly o: BrokerOpts,
  ) {
    this.cash = this.peak = o.start;
    this.curve = new Float64Array(Number.isFinite(o.to) ? Math.max(0, o.to - o.from) : 0);
  }

  // ── what a script asks ──

  get size(): number {
    let q = 0;
    for (const l of this.lots) q += l.q * l.d;
    return q;
  }
  get price(): number {
    let q = 0;
    let v = 0;
    for (const l of this.lots) {
      q += l.q;
      v += l.q * l.p;
    }
    return q ? v / q : NaN;
  }
  open(p: number): number {
    let v = 0;
    for (const l of this.lots) v += l.q * l.d * (p - l.p);
    return v;
  }

  /** Finished trade number k, counted from the first. Only the newest thousand are kept. */
  closed(k: number): TradeLook | null {
    return this.past[Math.trunc(k) - (this.trades - this.past.length)] ?? null;
  }
  running(k: number, i: number): TradeLook | null {
    const l = this.lots[Math.trunc(k)];
    if (!l) return null;
    const p = this.s.c[i];
    const g = l.d * (p / l.p - 1);
    return { id: l.id, out: "", size: l.q * l.d, inAt: l.p, outAt: NaN, from: l.i, to: NaN, fromTime: this.s.t[l.i], toTime: NaN, profit: l.q * l.p * g, percent: g * 100 };
  }
  /** What an entry without an amount would buy at this price. */
  usual(p: number): number {
    const { size, cost } = this.o;
    const worth = this.cash + this.open(p);
    return size.kind === "fixed" ? size.n : size.kind === "cash" ? size.n / p : ((size.kind === "percent" ? size.n / 100 : 1) * worth) / (p * (1 + cost));
  }

  // ── what a script orders, at the close of candle i ──

  private late(i: number): boolean {
    return i < this.o.from - 1 || i >= this.o.to - 1;
  }

  order(i: number, o: Order): void {
    if (this.late(i)) return;
    if (Number.isNaN(o.limit) && Number.isNaN(o.stop)) {
      this.waiting.delete(o.id);
      this.queue.push({ o });
    } else this.waiting.set(o.id, o);
  }
  exit(i: number, x: Exit): void {
    if (this.late(i)) return;
    if (this.lots.length || this.waiting.size || this.queue.length) this.exits.set(`${x.id}\n${x.from}`, x);
  }
  close(i: number, id: string | null, part: number): void {
    if (!this.late(i) && this.lots.length) this.queue.push({ close: id, part });
  }
  cancel(id: string | null): void {
    if (id === null) {
      this.waiting.clear();
      this.queue = this.queue.filter((q) => !("o" in q));
    } else {
      this.waiting.delete(id);
      this.queue = this.queue.filter((q) => !("o" in q) || q.o.id !== id);
    }
  }

  // ── filling ──

  private out(l: Lot, q: number, i: number, p: number, how: TestTrade["how"], id = ""): void {
    const c = this.o.cost;
    const g = l.d * (p / l.p - 1);
    const cost = c + (c * p) / l.p;
    const gain = q * l.p * g - q * p * c;
    this.cash += gain;
    this.paid += q * p * c;
    const net = q * l.p * (g - cost);
    this.trades++;
    this.grossSum += g;
    this.costSum += cost;
    if (net > 0) {
      this.wins++;
      this.won += net;
      this.losing = 0;
    } else {
      this.losses++;
      this.lost -= net;
      this.losingRun = Math.max(this.losingRun, ++this.losing);
    }
    this.list.push({ side: l.d > 0 ? "long" : "short", entryT: this.s.t[l.i], entry: l.p, exitT: this.s.t[i], exit: p, how, net: g - cost });
    if (this.list.length > (this.o.kept ?? 50)) this.list.shift();
    this.past.push({ id: l.id, out: id, size: q * l.d, inAt: l.p, outAt: p, from: l.i, to: i, fromTime: this.s.t[l.i], toTime: this.s.t[i], profit: net, percent: (g - cost) * 100 });
    if (this.past.length > MARKS) this.past.shift();
    this.mark({ i, p, d: l.d, in: false, id });
    l.q -= q;
    if (l.q <= 1e-12 * Math.max(1, q)) this.lots.splice(this.lots.indexOf(l), 1);
    if (this.lots.length === 0) {
      this.spans.push(Math.max(1, i - this.since));
      this.shares.push(this.share);
      this.share = 0;
      if (this.waiting.size === 0 && !this.queue.some((x) => "o" in x)) this.exits.clear();
    }
  }

  private mark(m: Mark): void {
    this.marks.push(m);
    if (this.marks.length > MARKS) this.marks.shift();
  }

  private fill(o: Order, i: number, p: number): Lot | null {
    const { cost, size, shorts, most } = this.o;
    let q = o.qty;
    if (o.turn) {
      for (const l of [...this.lots]) if (l.d !== o.d) this.out(l, l.q, i, p, "signal", o.id);
    } else {
      // Only takes away what is open the other way round.
      let left = q > 0 ? q : Infinity;
      for (const l of [...this.lots]) {
        if (l.d === o.d || left <= 0) continue;
        const k = Math.min(left, l.q);
        left -= k;
        this.out(l, k, i, p, "signal", o.id);
        if (left === Infinity) left = 0;
      }
      if (q > 0) q = left;
      else if (left === 0) return null;
      if (q <= 0) return null;
    }
    if (o.d < 0 && !shorts) return null;
    if (this.lots.length >= (o.turn ? most : 1000)) return null;
    const worth = this.cash + this.open(p);
    let used = 0;
    for (const l of this.lots) used += l.q * p;
    const room = (worth - used) / (p * (1 + cost));
    if (!(q > 0)) q = size.kind === "percent" ? ((size.n / 100) * worth) / (p * (1 + cost)) : size.kind === "cash" ? size.n / p : size.kind === "fixed" ? size.n : room;
    q = Math.min(q, room);
    if (!(q * p > worth * 1e-6)) return null;
    this.cash -= q * p * cost;
    this.paid += q * p * cost;
    if (this.lots.length === 0) this.since = i;
    const l: Lot = { id: o.id, d: o.d, q, p, i, best: p, done: [] };
    this.lots.push(l);
    this.share = o.d * Math.max(Math.abs(this.share), Math.min(1, (used + q * p) / worth));
    this.mark({ i, p, d: o.d, in: true, id: o.id });
    return l;
  }

  /** Stop and target of one entry in candle i. `fresh`: entered in this candle, so its open says nothing. */
  private leave(l: Lot, i: number, fresh: boolean, onlyStop: boolean): void {
    if (this.exits.size === 0) return;
    const { s } = this;
    const { tick } = this.o;
    const d = l.d;
    const whole = l.q;
    const o = s.o[i];
    const worst = d > 0 ? s.l[i] : s.h[i];
    const far = d > 0 ? s.h[i] : s.l[i];
    const best = l.best;
    for (const [key, x] of [...this.exits]) {
      if (l.q <= 0 || !this.lots.includes(l)) return;
      if ((x.from && x.from !== l.id) || l.done.includes(key)) continue;
      const nearer = (a: number, b: number, up: number) => (Number.isNaN(a) ? b : Number.isNaN(b) ? a : up > 0 ? Math.max(a, b) : Math.min(a, b));
      let stop = nearer(x.stop, l.p - d * x.loss * tick, d);
      const on = nearer(x.trailAt, l.p + d * x.trailPoints * tick, -d);
      if (!Number.isNaN(on) && x.trailBy >= 0 && (best - on) * d >= 0) stop = nearer(stop, best - d * x.trailBy * tick, d);
      const target = nearer(x.limit, l.p + d * x.profit * tick, -d);
      const q = x.part >= 1 ? l.q : Math.min(l.q, whole * x.part);
      let p = NaN;
      let how: TestTrade["how"] = "stop";
      if (!fresh && (o - stop) * d <= 0) p = o;
      else if ((worst - stop) * d <= 0) p = fresh && (o - stop) * d <= 0 && !onlyStop ? o : stop;
      else if (!onlyStop && (far - target) * d > 0) {
        how = "target";
        p = !fresh && (o - target) * d > 0 ? o : target;
      }
      if (Number.isNaN(p)) continue;
      l.done.push(key);
      this.out(l, q, i, p, how, x.id);
    }
    if ((far - l.best) * d > 0) l.best = far;
  }

  /** Works candle i through before the script sees it. */
  begin(i: number): void {
    const { s } = this;
    const { from, to } = this.o;
    if (i < from || i >= to) return;
    const o = s.o[i];
    const now = this.queue;
    const old = this.lots.length ? [...this.lots] : [];
    this.queue = [];
    for (const x of now) {
      if ("o" in x) this.fill(x.o, i, o);
      else for (const l of [...this.lots]) if (x.close === null || l.id === x.close) this.out(l, l.q * Math.min(1, x.part), i, o, "signal", "");
    }
    if (this.lots.length) for (const l of [...this.lots]) this.leave(l, i, !old.includes(l), false);
    for (const [id, x] of [...this.waiting]) {
      const at = Number.isNaN(x.stop) ? x.limit : x.stop;
      const stop = !Number.isNaN(x.stop);
      // A stop order waits beyond the price, a limit order on the better side of it.
      const past = stop ? (o - at) * x.d >= 0 : (at - o) * x.d > 0;
      const hit = stop ? ((x.d > 0 ? s.h[i] : s.l[i]) - at) * x.d >= 0 : (at - (x.d > 0 ? s.l[i] : s.h[i])) * x.d > 0;
      if (!past && !hit) continue;
      this.waiting.delete(id);
      const l = this.fill(x, i, past ? o : at);
      if (l) this.leave(l, i, true, true);
    }
    if (i === to - 1) {
      for (const l of [...this.lots]) this.out(l, l.q, i, s.c[i], "end");
      this.queue = [];
      this.waiting.clear();
    }
    let costs = 0;
    for (const l of this.lots) costs += l.q * s.c[i] * this.o.cost;
    const worth = Math.max(0, this.cash + this.open(s.c[i]) - costs);
    // Whoever lost everything trades no more.
    if (worth <= this.o.start * 1e-4 && this.lots.length) for (const l of [...this.lots]) this.out(l, l.q, i, s.c[i], "stop");
    if (worth > this.peak) this.peak = worth;
    this.maxFall = Math.max(this.maxFall, 1 - worth / this.peak);
    this.curve[i - from] = worth / this.o.start;
  }
}
