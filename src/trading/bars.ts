// The candles behind one chart: six columns of numbers with a hard cap, so an
// open chart never grows. 6,000 candles take 288 kB; objects would take about
// ten times that and feed the garbage collector on every tick.

export interface Bar {
  /** Open time, ms since 1970 (UTC). */
  t: number;
  o: number;
  h: number;
  l: number;
  c: number;
  /** Volume in the base asset (coins or shares). */
  v: number;
  /** How much of it buyers took at once; missing where the exchange does not say. */
  b?: number;
}

/** The most candles one chart keeps. */
export const MAX_BARS = 6000;

const COLS = ["t", "o", "h", "l", "c", "v", "b"] as const;

/** A candle whose numbers cannot be one: missing, not positive, or a high below its low. */
export function validBar(b: Bar): boolean {
  return (
    Number.isFinite(b.t) &&
    b.t > 0 &&
    b.o > 0 &&
    b.c > 0 &&
    b.l > 0 &&
    Number.isFinite(b.h) &&
    b.h >= Math.max(b.o, b.c) &&
    b.l <= Math.min(b.o, b.c) &&
    b.v >= 0
  );
}

export class BarSeries {
  n = 0;
  readonly t: Float64Array;
  readonly o: Float64Array;
  readonly h: Float64Array;
  readonly l: Float64Array;
  readonly c: Float64Array;
  readonly v: Float64Array;
  /** Bought at once, NaN where unknown; empty unless asked for, so nobody else pays for it. */
  readonly b: Float64Array;
  /** Goes up on every change, so whoever computed from the bars knows when to do it again. */
  rev = 0;
  /** Goes up when closed candles changed their place or went away. Otherwise only the newest one is new, and what came after it. */
  moved = 0;

  constructor(readonly cap = MAX_BARS, bought = false) {
    this.t = new Float64Array(cap);
    this.o = new Float64Array(cap);
    this.h = new Float64Array(cap);
    this.l = new Float64Array(cap);
    this.c = new Float64Array(cap);
    this.v = new Float64Array(cap);
    this.b = new Float64Array(bought ? cap : 0);
  }

  clear(): void {
    this.n = 0;
    this.moved++;
    this.rev++;
  }

  private put(i: number, b: Bar): void {
    this.t[i] = b.t;
    this.o[i] = b.o;
    this.h[i] = b.h;
    this.l[i] = b.l;
    this.c[i] = b.c;
    this.v[i] = b.v;
    this.b[i] = b.b ?? NaN;
  }

  at(i: number): Bar {
    return { t: this.t[i], o: this.o[i], h: this.h[i], l: this.l[i], c: this.c[i], v: this.v[i] };
  }

  /**
   * One live candle: replaces the last one when it has the same time, goes
   * after it when newer. Older or impossible candles are dropped. Returns what
   * happened; `shifted` is how many old candles fell off the front to make room.
   */
  push(b: Bar): { change: "none" | "update" | "append"; shifted: number } {
    if (!validBar(b)) return { change: "none", shifted: 0 };
    const last = this.n - 1;
    if (last >= 0 && b.t < this.t[last]) return { change: "none", shifted: 0 };
    if (last >= 0 && b.t === this.t[last]) {
      this.put(last, b);
      this.rev++;
      return { change: "update", shifted: 0 };
    }
    let shifted = 0;
    if (this.n === this.cap) {
      // Free an eighth at once: a shift per candle would copy everything every time.
      shifted = Math.max(1, this.cap >> 3);
      for (const k of COLS) this[k].copyWithin(0, shifted, this.n);
      this.n -= shifted;
      this.moved++;
    }
    this.put(this.n++, b);
    this.rev++;
    return { change: "append", shifted };
  }

  /** What buyers took in the candle that opened at `t`, counted apart from it. False when that candle is not here. */
  setBought(t: number, bought: number): boolean {
    const i = this.indexAt(t);
    if (i < 0 || this.t[i] !== t || i >= this.b.length) return false;
    this.b[i] = bought;
    this.rev++;
    return true;
  }

  /** Newest candles from a read: merges them over what is there, oldest first. */
  merge(rows: readonly Bar[]): number {
    let shifted = 0;
    for (const b of rows) shifted += this.push(b).shifted;
    return shifted;
  }

  /** Older candles in front, as many as fit. Returns how many went in. */
  prepend(rows: readonly Bar[]): number {
    const first = this.n > 0 ? this.t[0] : Infinity;
    const older = rows.filter((b) => validBar(b) && b.t < first);
    const k = Math.min(older.length, this.cap - this.n);
    if (k <= 0) return 0;
    for (const c of COLS) this[c].copyWithin(k, 0, this.n);
    const from = older.length - k;
    for (let i = 0; i < k; i++) this.put(i, older[from + i]);
    this.n += k;
    this.moved++;
    this.rev++;
    return k;
  }

  /** The last candle that opened at or before `t`; -1 when all are newer. */
  indexAt(t: number): number {
    let lo = 0;
    let hi = this.n - 1;
    let found = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (this.t[mid] <= t) {
        found = mid;
        lo = mid + 1;
      } else hi = mid - 1;
    }
    return found;
  }
}
