// A person's own indicator, written as a short formula: sma(close, 20) - low.
//
// The text is read by the small parser below and turned into a list of steps
// over number columns. Nothing in it is ever run as code: it knows five
// columns, six functions and the operators listed here, nothing else. Length,
// depth and the number of functions are limited, and every step costs about
// the same for each candle, so no formula can hold up the chart.
//
// A new price recomputes the newest candle only (FormulaRun).

import { BarSeries } from "./bars";
import { atrLine, emaLine, highLine, lowLine, rsiLine, rsiKeep, smaLine, type RsiKeep } from "./indicators";

export const MAX_TEXT = 200;
export const MAX_DEPTH = 12;
export const MAX_CALLS = 10;
export const MAX_CANDLES = 500;
const MAX_NUMBER = 1e12;
/** Beyond this a value is treated as missing: sums of such numbers would lose everything else. */
const HUGE = 1e100;

const SOURCES = ["open", "high", "low", "close", "volume"] as const;
const FUNCTIONS = ["sma", "ema", "rsi", "atr", "highest", "lowest"] as const;
type Fn = (typeof FUNCTIONS)[number];
type Op = "+" | "-" | "*" | "/" | "<" | ">" | "<=" | ">=" | "=" | "!=";
const COMPARE: readonly string[] = ["<", ">", "<=", ">=", "=", "!="];

type Node = { k: "num"; v: number } | { k: "src"; i: number } | { k: "neg"; a: Node } | { k: "bin"; op: Op; a: Node; b: Node } | { k: "call"; fn: Fn; a: Node | null; len: number };

/** What is wrong, and which letters of the text it is about. */
export interface FormulaError {
  message: string;
  from: number;
  to: number;
}

class Wrong extends Error {
  constructor(
    message: string,
    readonly from: number,
    readonly to: number,
  ) {
    super(message);
  }
}

// ── reading the text ──

interface Token {
  k: "num" | "name" | "op" | "end";
  s: string;
  from: number;
  to: number;
}

function tokens(text: string): Token[] {
  const out: Token[] = [];
  const re = /\s+|(\d+\.?\d*|\.\d+)|([a-z_][a-z0-9_]*)|(<=|>=|==|!=|[-+*/<>=(),])/iy;
  let i = 0;
  while (i < text.length) {
    re.lastIndex = i;
    const m = re.exec(text);
    if (!m) {
      const c = String.fromCodePoint(text.codePointAt(i)!);
      throw new Wrong(`"${c}" has no meaning here.`, i, i + c.length);
    }
    const to = i + m[0].length;
    if (m[1]) out.push({ k: "num", s: m[1], from: i, to });
    else if (m[2]) out.push({ k: "name", s: m[2].toLowerCase(), from: i, to });
    else if (m[3]) out.push({ k: "op", s: m[3] === "==" ? "=" : m[3], from: i, to });
    i = to;
  }
  out.push({ k: "end", s: "", from: text.length, to: text.length });
  return out;
}

/** How many letters apart two short words are. */
function apart(a: string, b: string): number {
  let row = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const next = [i];
    for (let j = 1; j <= b.length; j++) next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    row = next;
  }
  return row[b.length];
}

function unknown(t: Token): Wrong {
  const glued = /^([a-z]+)(\d+)$/.exec(t.s);
  if (glued && (FUNCTIONS as readonly string[]).includes(glued[1])) return new Wrong(`Write it as ${glued[1] === "atr" ? `atr(${glued[2]})` : `${glued[1]}(close, ${glued[2]})`}.`, t.from, t.to);
  const near = t.s.length > 24 ? undefined : [...SOURCES, ...FUNCTIONS].map((w) => ({ w, d: apart(t.s, w) })).sort((a, b) => a.d - b.d)[0];
  if (near && near.d <= 2 && near.d < t.s.length - 1) return new Wrong(`"${t.s}" is not known. Did you mean ${near.w}?`, t.from, t.to);
  return new Wrong(`"${t.s.slice(0, 24)}" is not known. There are ${SOURCES.join(", ")}, and ${FUNCTIONS.join(", ")}.`, t.from, t.to);
}

class Parser {
  private i = 0;
  private calls = 0;

  constructor(private readonly list: Token[]) {}

  private get t(): Token {
    return this.list[this.i];
  }
  private is(...ops: string[]): boolean {
    return this.t.k === "op" && ops.includes(this.t.s);
  }

  all(): Node {
    const n = this.compare(0);
    if (this.t.k === "end") return n;
    if (this.is(")")) throw this.at('This ")" closes nothing.');
    if (this.is(",")) throw this.at("A comma belongs inside a function. Numbers take a point: 1.5");
    throw this.at("Something is missing before this, like + or *.");
  }

  private at(message: string, t = this.t): Wrong {
    return new Wrong(message, t.from, t.to);
  }

  private compare(depth: number): Node {
    const a = this.sum(depth);
    if (!this.is(...COMPARE)) return a;
    const op = this.t.s as Op;
    this.i++;
    const n: Node = { k: "bin", op, a, b: this.sum(depth) };
    if (this.is(...COMPARE)) throw this.at("One comparison at a time. For two at once: (close > open) * (close > 100)");
    return n;
  }

  private sum(depth: number): Node {
    let a = this.product(depth);
    while (this.is("+", "-")) {
      const op = this.t.s as Op;
      this.i++;
      a = { k: "bin", op, a, b: this.product(depth) };
    }
    return a;
  }

  private product(depth: number): Node {
    let a = this.unary(depth);
    while (this.is("*", "/")) {
      const op = this.t.s as Op;
      this.i++;
      a = { k: "bin", op, a, b: this.unary(depth) };
    }
    return a;
  }

  private unary(depth: number): Node {
    if (!this.is("-")) return this.value(depth);
    this.deep(depth + 1);
    this.i++;
    return { k: "neg", a: this.unary(depth + 1) };
  }

  private deep(depth: number): void {
    if (depth > MAX_DEPTH) throw this.at(`Too many brackets inside each other. ${MAX_DEPTH} is the most.`);
  }

  private value(depth: number): Node {
    const t = this.t;
    if (t.k === "num") {
      this.i++;
      const v = Number(t.s);
      if (v > MAX_NUMBER) throw this.at("This number is too large.", t);
      return { k: "num", v };
    }
    if (t.k === "name") {
      const src = (SOURCES as readonly string[]).indexOf(t.s);
      const next = this.list[this.i + 1];
      const opens = next.k === "op" && next.s === "(";
      if (src >= 0) {
        if (opens) throw this.at(`${t.s} is a number of each candle and takes no brackets.`, t);
        this.i++;
        return { k: "src", i: src };
      }
      if (!(FUNCTIONS as readonly string[]).includes(t.s)) throw unknown(t);
      if (!opens) throw this.at(`${t.s} needs brackets: ${example(t.s as Fn)}`, t);
      return this.call(t, depth + 1);
    }
    if (this.is("(")) {
      this.deep(depth + 1);
      this.i++;
      const n = this.compare(depth + 1);
      this.close(t);
      return n;
    }
    if (t.k === "end") throw this.at(this.i === 0 ? "Write a formula, like sma(close, 20)" : "Something is missing at the end.");
    throw this.at(`Something is missing before "${t.s}".`);
  }

  /** The bracket that belongs to `open`. */
  private close(open: Token): void {
    if (this.is(")")) this.i++;
    else if (this.t.k === "end") throw this.at("This bracket is never closed.", open);
    else if (this.is(",")) throw this.at("A comma has no place here. Numbers take a point: 1.5");
    else throw this.at("Something is missing before this, like + or *.");
  }

  private call(name: Token, depth: number): Node {
    const fn = name.s as Fn;
    this.deep(depth);
    if (++this.calls > MAX_CALLS) throw this.at(`Too many functions. ${MAX_CALLS} is the most.`, name);
    this.i++;
    const open = this.t;
    this.i++;
    let a: Node | null = null;
    if (fn !== "atr") {
      a = this.compare(depth);
      if (!this.is(",")) {
        if (this.is(")")) throw new Wrong(`Over how many candles? Like this: ${example(fn)}`, name.from, this.t.to);
        this.close(open);
      }
      this.i++;
    }
    const t = this.t;
    const after = this.list[this.i + 1];
    const alone = t.k === "num" && (after.k === "end" || (after.k === "op" && (after.s === ")" || after.s === ",")));
    const len = alone ? Number(t.s) : NaN;
    if (!Number.isInteger(len) || len < 1 || len > MAX_CANDLES) {
      if (t.k === "end") throw this.at("This bracket is never closed.", open);
      throw this.at(`Here goes a number of candles, a whole one from 1 to ${MAX_CANDLES}. Like this: ${example(fn)}`);
    }
    this.i++;
    if (this.is(",")) throw this.at(`That is one too many. Like this: ${example(fn)}`);
    this.close(open);
    return { k: "call", fn, a, len };
  }
}

const example = (fn: Fn): string => (fn === "atr" ? "atr(14)" : fn === "highest" ? "highest(high, 20)" : fn === "lowest" ? "lowest(low, 20)" : `${fn}(close, ${fn === "rsi" ? 14 : 20})`);

// ── the steps ──

// Columns are counted: first the five of the candles, then one for each step.
type Step = { fn: Fn; arg: number; len: number } | { fn: null; ops: Uint8Array; val: Float64Array };

/** A formula that was understood. */
export interface Formula {
  steps: readonly Step[];
}

// What a step's little machine can do; from BIN on it takes two numbers and leaves one.
const NUM = 0;
const COL = 1;
const NEG = 2;
const BIN = 3;
const BINARY: readonly Op[] = ["+", "-", "*", "/", "<", ">", "<=", ">=", "=", "!="];

function plan(root: Node): Formula {
  const steps: Step[] = [];
  // The same part written twice is computed once.
  const seen = new Map<string, number>();
  const add = (key: string, make: () => Step): number => {
    const had = seen.get(key);
    if (had !== undefined) return had;
    const step = make();
    steps.push(step);
    const col = SOURCES.length + steps.length - 1;
    seen.set(key, col);
    return col;
  };
  const column = (n: Node): number => {
    if (n.k === "src") return n.i;
    if (n.k !== "call") return expression(n);
    const arg = n.a ? column(n.a) : -1;
    return add(`${n.fn} ${arg} ${n.len}`, () => ({ fn: n.fn, arg, len: n.len }));
  };
  const expression = (n: Node): number => {
    const ops: number[] = [];
    const val: number[] = [];
    const put = (op: number, v = 0) => {
      ops.push(op);
      val.push(v);
    };
    const walk = (m: Node): void => {
      if (m.k === "num") put(NUM, m.v);
      else if (m.k === "neg") {
        walk(m.a);
        put(NEG);
      } else if (m.k === "bin") {
        walk(m.a);
        walk(m.b);
        put(BIN + BINARY.indexOf(m.op));
      } else put(COL, column(m));
    };
    walk(n);
    return add(`${ops} ${val}`, () => ({ fn: null, ops: Uint8Array.from(ops), val: Float64Array.from(val) }));
  };
  // The last step is the line that is drawn.
  const last = root.k === "src" ? expression(root) : column(root);
  if (last !== SOURCES.length + steps.length - 1) throw new Error("the result is not the last step");
  return { steps };
}

/** Reads a formula, or says what is wrong with it and where. */
export function readFormula(text: string): { formula: Formula; error?: undefined } | { formula?: undefined; error: FormulaError } {
  try {
    if (text.length > MAX_TEXT) throw new Wrong(`Too long. ${MAX_TEXT} letters is the most.`, MAX_TEXT, text.length);
    return { formula: plan(new Parser(tokens(text)).all()) };
  } catch (e) {
    if (e instanceof Wrong) return { error: { message: e.message, from: e.from, to: e.to } };
    throw e;
  }
}

// ── computing ──

// Shared by all formulas, since one is computed after the other. Each level of
// brackets can hold one number per rank of operators, so this is always enough.
const stack = new Float64Array(MAX_TEXT);

function evaluate(ops: Uint8Array, val: Float64Array, cols: readonly Float64Array[], i: number): number {
  let top = -1;
  for (let k = 0; k < ops.length; k++) {
    const op = ops[k];
    if (op === NUM) stack[++top] = val[k];
    else if (op === COL) stack[++top] = cols[val[k]][i];
    else if (op === NEG) stack[top] = -stack[top];
    else {
      const b = stack[top--];
      const a = stack[top];
      let r: number;
      if (op === BIN) r = a + b;
      else if (op === BIN + 1) r = a - b;
      else if (op === BIN + 2) r = a * b;
      else if (op === BIN + 3) r = a / b;
      // Compared with something missing is neither true nor false.
      else if (Number.isNaN(a) || Number.isNaN(b)) r = NaN;
      else if (op === BIN + 4) r = a < b ? 1 : 0;
      else if (op === BIN + 5) r = a > b ? 1 : 0;
      else if (op === BIN + 6) r = a <= b ? 1 : 0;
      else if (op === BIN + 7) r = a >= b ? 1 : 0;
      else if (op === BIN + 8) r = a === b ? 1 : 0;
      else r = a !== b ? 1 : 0;
      stack[top] = r;
    }
  }
  return stack[0];
}

/** One formula over the candles of one chart. Keeps a column for each step, 48 kB at 6,000 candles. */
export class FormulaRun {
  private readonly own: Float64Array[];
  /** The first candle for which a step has a number. */
  private readonly first: number[];
  private readonly keep: RsiKeep[];
  private n = 0;
  private rev = -1;
  private moved = -1;
  /** From which candle on the last run computed. */
  from = 0;

  constructor(
    private readonly f: Formula,
    private readonly s: BarSeries,
  ) {
    this.own = f.steps.map(() => new Float64Array(s.cap));
    this.first = f.steps.map(() => 0);
    this.keep = f.steps.map(rsiKeep);
  }

  /** The line, up to date with the candles; NaN where there is no number. */
  line(): Float64Array {
    const { s } = this;
    if (s.rev !== this.rev) {
      // Closed candles stay as they are, so only the newest one of last time and what came after it are new.
      const again = s.moved === this.moved && s.n >= this.n && this.n > 1 && this.first.every((x) => x < this.n - 1);
      this.compute(again ? this.n - 1 : 0);
      this.rev = s.rev;
      this.moved = s.moved;
      this.n = s.n;
    }
    return this.own[this.own.length - 1];
  }

  private compute(from: number): void {
    const { s, own, first } = this;
    const n = s.n;
    this.from = from;
    const cols = [s.o, s.h, s.l, s.c, s.v, ...own];
    this.f.steps.forEach((step, k) => {
      const out = own[k];
      if (step.fn === null) {
        const last = k === own.length - 1;
        for (let i = from; i < n; i++) {
          const v = evaluate(step.ops, step.val, cols, i);
          // A hole in the line stays one. Inside a function the number before it counts on, or every later one would be missing too.
          out[i] = v > -HUGE && v < HUGE ? v : last || i === 0 ? NaN : out[i - 1];
        }
      } else {
        const x = cols[step.arg];
        const start = step.arg < SOURCES.length ? 0 : first[step.arg - SOURCES.length];
        if (from === 0) this.keep[k].at = -1;
        if (step.fn === "sma") smaLine(x, n, step.len, out, start, from);
        else if (step.fn === "ema") emaLine(x, n, step.len, out, start, from);
        else if (step.fn === "rsi") rsiLine(x, n, step.len, out, start, this.keep[k]);
        else if (step.fn === "atr") atrLine(s.h, s.l, s.c, n, step.len, out, from);
        else (step.fn === "highest" ? highLine : lowLine)(x, n, step.len, out, start, from);
      }
      if (from > 0) return;
      let i = 0;
      while (i < n && Number.isNaN(out[i])) i++;
      first[k] = i;
    });
  }
}

/** Whether the line runs where the price is, and so belongs on the candles; tried out on a made-up market. */
export function fitsPrice(f: Formula): boolean {
  const s = new BarSeries(1500);
  for (let i = 0; i < s.cap; i++) {
    const c = 12_345 * (1 + 0.01 * Math.sin(i / 9));
    s.push({ t: (i + 1) * 60_000, o: c * 0.999, h: c * 1.002, l: c * 0.998, c, v: 1e6 + i });
  }
  const v = new FormulaRun(f, s).line().subarray(s.n - 100);
  return v.every((x) => x > 12_345 * 0.7 && x < 12_345 * 1.4);
}
