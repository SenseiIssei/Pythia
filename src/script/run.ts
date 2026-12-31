// What a script works with while it goes through the candles, one after the
// other. Everything it remembers lies in columns with one place per candle and
// is only ever read from EARLIER candles. So the newest candle can be worked
// out again on every new price, and nothing has to be undone first.

import type { BarSeries } from "../trading/bars";
import { ScriptError, type At } from "./parse";

/** Steps one candle may take before a script counts as stuck. */
const MOST_WORK = 2_000_000;
/** 6,000 candles in 300 columns are 14 MB, already more than a sane script needs. */
const MOST_COLS = 300;

export type Value = number | boolean | string | Value[];
export type Ev = () => Value;
export type Num = () => number;
export type Type = "num" | "bool" | "str" | "color" | "tuple" | "none" | "draw";

/** A place for a value with a name. */
export interface Slot {
  v: Value;
  t: Type;
  /** Kept from candle to candle (`var`). */
  keep: boolean;
  /** Its earlier values are asked for. */
  past: boolean;
  col: Float64Array | Value[];
  /** The candle on which a kept value was first set. */
  made: number;
  int?: boolean;
}

const NONE = new Float64Array(0);

export class Run {
  i = 0;
  work = 0;
  private readonly slots: Slot[] = [];
  private cols = 0;

  constructor(
    readonly s: BarSeries,
    readonly tfMs: number,
  ) {}

  col(at?: At): Float64Array {
    if (++this.cols > MOST_COLS) throw new ScriptError("This script needs more memory than one script gets.", at ?? { line: 1, col: 1 });
    return new Float64Array(this.s.cap).fill(NaN);
  }

  slot(t: Type, keep: boolean): Slot {
    const s: Slot = { v: NaN, t, keep, past: keep, col: NONE, made: Infinity };
    this.slots.push(s);
    return s;
  }

  /** After reading the script, when it is known whose past is asked for. */
  settle(): void {
    for (let i = this.slots.length - 1; i >= 0; i--) if (!this.slots[i].past) this.slots.splice(i, 1);
    for (const s of this.slots) s.col = s.t === "str" ? [] : this.col();
  }

  begin(i: number): void {
    this.i = i;
    this.work = 0;
    for (const s of this.slots) {
      if (!s.keep) s.v = NaN;
      else if (s.made >= i) s.made = Infinity;
      else s.v = s.col[i - 1];
    }
  }

  end(): void {
    for (const s of this.slots) s.col[this.i] = s.v as number;
  }

  spend(n: number, at: At): void {
    this.work += n;
    if (this.work > MOST_WORK) throw new ScriptError("This takes too long for one candle. Is there a loop that never ends?", at);
  }
}

/** The candle on which something was last worked out before this one. */
export class Before {
  private at = -1;
  private last = -1;
  of(i: number): number {
    if (i < this.at) this.at = this.last = -1;
    if (i > this.at) {
      this.last = this.at;
      this.at = i;
    }
    return this.last;
  }
}

/** Numbers for a function that looks back. Missing ones are left out, as the originals do. */
export interface Src {
  v: Float64Array;
  /** Takes in the value of this candle and says how many there are now. */
  n: () => number;
  /** The value of this candle, NaN when missing. */
  x: Num;
}

export function srcOf(r: Run, x: Num, price?: Float64Array): Src {
  if (price) return { v: price, n: () => r.i + 1, x: () => price[r.i] };
  const v = r.col();
  const count = new Int32Array(r.s.cap);
  const b = new Before();
  let now = NaN;
  return {
    v,
    n: () => {
      now = x();
      const p = b.of(r.i);
      const n = (p < 0 ? 0 : count[p]) + (now === now ? 1 : 0);
      count[r.i] = n;
      if (now === now) v[n - 1] = now;
      return n;
    },
    x: () => now,
  };
}
