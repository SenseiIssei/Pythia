// Turns the tree of a script into plain functions that call each other, and
// checks it on the way. No text ever becomes program code (no eval), so a
// script can only do what stands in this folder.

import type { Broker, Size } from "./broker";
import { parse, ScriptError, type Arg as AstArg, type At, type Expr, type Stmt, type Tree } from "./parse";
import { Before, Run, srcOf, type Ev, type Num, type Slot, type Src, type Type, type Value } from "./run";
import { TA, type Arg } from "./ta";

const MOST_NODES = 30_000;
const MOST_PLOTS = 64;

export interface Input {
  key: string;
  label: string;
  kind: "int" | "float" | "bool" | "text" | "source" | "color";
  value: number | boolean | string;
  min?: number;
  max?: number;
  step?: number;
  options?: (number | string)[];
  hint?: string;
  group?: string;
}

export type PlotKind = "line" | "step" | "dots" | "bars" | "area" | "mark" | "back";

export interface Plot {
  kind: PlotKind;
  title: string;
  v: Float64Array;
  /** One colour, or one per candle. 0xRRGGBBAA; NaN = the chart's own. */
  color: number | Float64Array;
  width: number;
  /** For bars and areas: where they start. */
  base: number;
  shape?: string;
  /** For marks: over or under the candle, at the value, or at an edge. */
  place?: string;
  text?: string;
  /** On the candles although the rest has a strip of its own. */
  over?: boolean;
}

export interface Level {
  p: number;
  title: string;
  color: number;
}

/** Something that was left out or is worked out differently, with its line. */
export interface Note {
  line: number;
  text: string;
}

export interface Program {
  strategy: boolean;
  title: string;
  /** On the candles, or in a strip under them. */
  overlay: boolean;
  inputs: Input[];
  plots: Plot[];
  levels: Level[];
  notes: Note[];
  size: Size;
  most: number;
  start: number;
  run: Run;
  /** Works out candle i. Candles come one after the other; only the newest may come again. */
  step: (i: number, broker: Broker | null) => void;
}

interface Node {
  ev: Ev;
  t: Type;
  fixed: boolean;
  int?: boolean;
  price?: Float64Array;
  /** For tuples: what is in it. */
  items?: Type[];
}

interface Fn {
  params: { name: string; or: Expr | null }[];
  body: Stmt[];
  scope: Scope;
}

class Scope {
  readonly names = new Map<string, Slot | Fn>();
  constructor(
    readonly up: Scope | null,
    readonly fn: boolean,
  ) {}
  find(name: string): Slot | Fn | undefined {
    return this.names.get(name) ?? this.up?.find(name);
  }
}

const isFn = (x: Slot | Fn): x is Fn => "body" in x;
class Break {}
class Next {}
const BREAK = new Break();
const NEXT = new Next();

const rgb = (hex: number) => hex * 256 + 255;
const COLORS: Record<string, number> = {
  aqua: rgb(0x00bcd4), black: rgb(0x363a45), blue: rgb(0x2962ff), fuchsia: rgb(0xe040fb), gray: rgb(0x787b86), green: rgb(0x4caf50), lime: rgb(0x00e676), maroon: rgb(0x880e4f),
  navy: rgb(0x311b92), olive: rgb(0x808000), orange: rgb(0xff9800), purple: rgb(0x9c27b0), red: rgb(0xf23645), silver: rgb(0xb2b5be), teal: rgb(0x089981), white: rgb(0xffffff), yellow: rgb(0xfdd835),
};
const clear = (c: number, transp: number) => (Number.isNaN(c) ? NaN : Math.floor(c / 256) * 256 + Math.round(255 * (1 - Math.min(100, Math.max(0, transp || 0)) / 100)));

const WORDS = /^(shape|location|size|plot|hline|strategy|display|format|scale|extend|text|xloc|yloc|position|barmerge|currency|session|label|line|box|table|order|alert|font|input|timeframe|adjustment|dividends|earnings|splits|polyline)\./;
const DRAWING = /^(label|line|box|table|linefill|polyline|chart\.point)(\.|$)/;
const SKIPPED: Record<string, string> = {
  fill: "The filling between two lines is left out.",
  barcolor: "Colouring the candles is left out.",
  plotcandle: "Candles of its own are left out.",
  plotbar: "Candles of its own are left out.",
  plotarrow: "Arrows sized by a number are left out.",
  alert: "Its alerts are left out.",
  alertcondition: "Its alerts are left out.",
  max_bars_back: "",
  "log.info": "",
  "log.warning": "",
  "log.error": "",
};

const M = Math;
const MATH: Record<string, [names: string[], f: (...a: number[]) => number]> = {
  abs: [["number"], M.abs], sign: [["number"], M.sign], sqrt: [["number"], M.sqrt], exp: [["number"], M.exp], log: [["number"], M.log], log10: [["number"], M.log10],
  floor: [["number"], M.floor], ceil: [["number"], M.ceil], sin: [["angle"], M.sin], cos: [["angle"], M.cos], tan: [["angle"], M.tan], asin: [["angle"], M.asin], acos: [["angle"], M.acos], atan: [["angle"], M.atan],
  pow: [["base", "exponent"], M.pow], todegrees: [["radians"], (x) => (x * 180) / M.PI], toradians: [["degrees"], (x) => (x * M.PI) / 180],
  round: [["number", "precision?"], (x, d = 0) => M.round(x * 10 ** d) / 10 ** d],
  round_to_mintick: [["number"], (x) => x],
};

export type InputValues = Record<string, number | boolean | string>;
/** The usual distance between two prices of a market, from how its prices are written. */
export function tickOf(price: number): number {
  return 10 ** -Math.max(0, 5 - Math.floor(Math.log10(price > 0 ? price : 1)) - 1);
}

class Compiler {
  readonly inputs: Input[] = [];
  readonly plots: Plot[] = [];
  readonly levels: Level[] = [];
  readonly notes: Note[] = [];
  strategy = false;
  title = "";
  overlay = false;
  size: Size = { kind: "all", n: 0 };
  most = 1;
  start = 10_000;
  broker: Broker | null = null;
  private declared = false;
  private nodes = 0;
  private calls: string[] = [];
  private loops = 0;
  private readonly tick: number;
  /** Names that change somewhere; the others can be read before the first candle. */
  private readonly changing = new Set<string>();

  constructor(
    private readonly tree: Tree,
    private readonly r: Run,
    private readonly values: InputValues,
    private readonly symbol: string,
  ) {
    const { s } = r;
    this.tick = tickOf(s.n ? s.c[s.n - 1] : 1);
    const look = (x: unknown): void => {
      if (Array.isArray(x)) x.forEach(look);
      else if (x && typeof x === "object") {
        const o = x as { k?: string; name?: string };
        if (o.k === "set") this.changing.add(o.name!);
        Object.values(x).forEach(look);
      }
    };
    look(tree.body);
  }

  all(): Ev[] {
    const top = new Scope(null, false);
    const out = this.stmts(this.tree.body, top).map((n) => n.ev);
    if (!this.declared) throw new ScriptError("The script needs a first line that says what it is: indicator(\"My line\") or strategy(\"My strategy\").", { line: 1, col: 1 });
    return out;
  }

  private note(at: At, text: string): void {
    if (text && !this.notes.some((n) => n.text === text)) this.notes.push({ line: at.line, text });
  }
  private wrong(message: string, at: At): never {
    throw new ScriptError(message, { line: at.line, col: at.col });
  }

  // ── lines ──

  private stmts(list: Stmt[], scope: Scope): Node[] {
    return list.flatMap((s) => {
      const n = this.stmt(s, scope);
      return n ? [n] : [];
    });
  }

  /** The lines of a block as one, with the value of the last. */
  private block(list: Stmt[], up: Scope, fn = false): Node {
    const all = this.stmts(list, fn ? up : new Scope(up, false));
    const last = all[all.length - 1];
    if (!last) return { ev: () => NaN, t: "none", fixed: false };
    if (all.length === 1) return last;
    const evs = all.map((n) => n.ev);
    const n = evs.length - 1;
    return {
      ...last,
      fixed: false,
      price: undefined,
      ev: () => {
        for (let i = 0; i < n; i++) evs[i]();
        return evs[n]();
      },
    };
  }

  private slot(name: string, t: Type, keep: boolean, scope: Scope, at: At, int?: boolean): Slot {
    if (scope.names.has(name) && scope.names.get(name)) this.wrong(`${name} already exists. Use := to change it.`, at);
    const s = this.r.slot(t === "none" ? "num" : t, keep);
    s.int = int;
    scope.names.set(name, s);
    return s;
  }

  private stmt(s: Stmt, scope: Scope): Node | null {
    const r = this.r;
    switch (s.k) {
      case "fn": {
        if (scope.up) this.wrong("Functions belong at the left edge, not inside a block.", s);
        scope.names.set(s.name, { params: s.params, body: s.body, scope });
        return null;
      }
      case "let": {
        const v = this.expr(s.v, scope);
        if (s.names.length > 1 || v.t === "tuple") {
          if (v.t !== "tuple") this.wrong("Only one value stands on the right side.", s);
          if (v.items && v.items.length !== s.names.length) this.wrong(`The right side gives ${v.items.length} values, the left side has names for ${s.names.length}.`, s);
          const slots = s.names.map((n, i) => (n === "_" ? null : this.slot(n, v.items?.[i] ?? "num", false, scope, s)));
          return {
            t: "none",
            fixed: false,
            ev: () => {
              const a = v.ev() as Value[];
              for (let i = 0; i < slots.length; i++) if (slots[i]) slots[i]!.v = a[i];
              return NaN;
            },
          };
        }
        const t: Type = s.type && s.type in { string: 1, bool: 1, color: 1 } ? (s.type === "string" ? "str" : (s.type as Type)) : s.type && DRAWING.test(s.type) ? "draw" : v.t;
        const slot = this.slot(s.names[0], t, s.keep, scope, s, v.int);
        if (s.keep)
          return {
            t,
            fixed: false,
            ev: () => {
              if (slot.made > r.i) {
                slot.v = v.ev();
                slot.made = r.i;
              }
              return slot.v;
            },
          };
        // A value that never changes stays one, so lengths and colours can be read before the first candle.
        (slot as Slot & { same?: Node }).same = v.fixed && !this.changing.has(s.names[0]) ? v : undefined;
        return { t, fixed: false, int: v.int, ev: () => (slot.v = v.ev()) };
      }
      case "set": {
        const slot = scope.find(s.name);
        if (!slot) this.wrong(`${s.name} does not exist yet. A new value is made with a single equals sign.`, s);
        if (isFn(slot)) this.wrong(`${s.name} is a function.`, s);
        const v = this.expr(s.v, scope);
        if (slot.t === "num" && (v.t === "str" || v.t === "bool")) slot.t = v.t;
        if (!v.int) slot.int = false;
        if (!s.op) return { t: slot.t, fixed: false, ev: () => (slot.v = v.ev()) };
        const f = this.sum(s.op);
        return { t: slot.t, fixed: false, ev: () => (slot.v = f(slot.v as number, v.ev() as number)) };
      }
      case "do":
        return this.expr(s.v, scope);
      case "break":
      case "continue": {
        if (!this.loops) this.wrong(`${s.k} only makes sense inside a loop.`, s);
        const x = s.k === "break" ? BREAK : NEXT;
        return {
          t: "none",
          fixed: false,
          ev: () => {
            throw x;
          },
        };
      }
    }
  }

  private sum(op: string): (a: number, b: number) => number {
    switch (op) {
      case "+":
        return (a, b) => a + b;
      case "-":
        return (a, b) => a - b;
      case "*":
        return (a, b) => a * b;
      case "/":
        return (a, b) => (b === 0 ? NaN : a / b);
      default:
        return (a, b) => a % b;
    }
  }

  // ── values ──

  private expr(e: Expr, scope: Scope): Node {
    if (++this.nodes > MOST_NODES) this.wrong("This script is too large.", e);
    const r = this.r;
    switch (e.k) {
      case "num":
        return { ev: () => e.v, t: "num", fixed: true, int: e.int };
      case "str":
        return { ev: () => e.v, t: "str", fixed: true };
      case "bool":
        return { ev: () => e.v, t: "bool", fixed: true };
      case "color":
        return { ev: () => e.v, t: "color", fixed: true };
      case "id":
        return this.id(e.name, scope, e);
      case "call":
        return this.call(e.name, e.args, scope, e);
      case "tuple": {
        const items = e.items.map((x) => this.expr(x, scope));
        return { ev: () => items.map((x) => x.ev()), t: "tuple", items: items.map((x) => x.t), fixed: false };
      }
      case "un": {
        const a = this.expr(e.a, scope);
        const f = a.ev;
        return e.op === "not" ? { ev: () => !this.yes(f()), t: "bool", fixed: a.fixed } : { ev: () => -(f() as number), t: "num", fixed: a.fixed, int: a.int };
      }
      case "bin":
        return this.bin(e.op, this.expr(e.a, scope), this.expr(e.b, scope), e);
      case "pick": {
        const c = this.expr(e.c, scope);
        const a = this.expr(e.a, scope);
        const b = this.expr(e.b, scope);
        return { ev: () => (this.yes(c.ev()) ? a.ev() : b.ev()), t: a.t === "none" ? b.t : a.t, items: a.items ?? b.items, fixed: a.fixed && b.fixed && c.fixed, int: a.int && b.int };
      }
      case "back":
        return this.back(e.of, this.expr(e.by, scope), scope, e);
      case "if": {
        const c = this.expr(e.c, scope);
        const a = this.block(e.yes, scope);
        const b = e.no ? this.block(e.no, scope) : null;
        return { ev: () => (this.yes(c.ev()) ? a.ev() : b ? b.ev() : NaN), t: a.t === "none" && b ? b.t : a.t, items: a.items ?? b?.items, fixed: false };
      }
      case "switch": {
        const on = e.on ? this.expr(e.on, scope) : null;
        const cases = e.cases.map((c) => ({ when: c.when ? this.expr(c.when, scope).ev : null, body: this.block(c.body, scope) }));
        const first = cases.find((c) => c.body.t !== "none")?.body;
        return {
          t: first?.t ?? "none",
          items: first?.items,
          fixed: false,
          ev: () => {
            const x = on?.ev();
            for (const c of cases) if (!c.when || (on ? c.when() === x : this.yes(c.when()))) return c.body.ev();
            return NaN;
          },
        };
      }
      case "for": {
        const from = this.expr(e.from, scope).ev as Num;
        const to = this.expr(e.to, scope).ev as Num;
        const by = e.by ? (this.expr(e.by, scope).ev as Num) : null;
        const inner = new Scope(scope, false);
        const slot = this.slot(e.name, "num", false, inner, e, true);
        this.loops++;
        const body = this.block(e.body, inner);
        this.loops--;
        return {
          t: body.t,
          fixed: false,
          ev: () => {
            const a = from();
            const b = to();
            const step = Math.abs(by ? by() : 1) * (a <= b ? 1 : -1);
            let out: Value = NaN;
            if (!(step !== 0) || Number.isNaN(a) || Number.isNaN(b)) return out;
            for (let k = a; step > 0 ? k <= b : k >= b; k += step) {
              r.spend(5, e);
              slot.v = k;
              try {
                out = body.ev();
              } catch (x) {
                if (x === BREAK) break;
                if (x !== NEXT) throw x;
              }
            }
            return out;
          },
        };
      }
      case "while": {
        const c = this.expr(e.c, scope);
        this.loops++;
        const body = this.block(e.body, scope);
        this.loops--;
        return {
          t: body.t,
          fixed: false,
          ev: () => {
            let out: Value = NaN;
            while (this.yes(c.ev())) {
              r.spend(5, e);
              try {
                out = body.ev();
              } catch (x) {
                if (x === BREAK) break;
                if (x !== NEXT) throw x;
              }
            }
            return out;
          },
        };
      }
    }
  }

  /** Missing and zero count as no. */
  private yes(v: Value): boolean {
    return v === true || (typeof v === "number" && v === v && v !== 0);
  }

  private bin(op: string, a: Node, b: Node, at: At): Node {
    const x = a.ev as Num;
    const y = b.ev as Num;
    const fixed = a.fixed && b.fixed;
    const text = a.t === "str" || b.t === "str";
    if (text && !["+", "==", "!="].includes(op)) this.wrong(`Text cannot be used with ${op}.`, at);
    switch (op) {
      case "and": {
        if (this.tree.version >= 6) return { ev: () => this.yes(x()) && this.yes(y()), t: "bool", fixed };
        // Before version 6 both sides are always worked out.
        return {
          t: "bool",
          fixed,
          ev: () => {
            const l = this.yes(x());
            return this.yes(y()) && l;
          },
        };
      }
      case "or": {
        if (this.tree.version >= 6) return { ev: () => this.yes(x()) || this.yes(y()), t: "bool", fixed };
        return {
          t: "bool",
          fixed,
          ev: () => {
            const l = this.yes(x());
            return this.yes(y()) || l;
          },
        };
      }
      case "==":
        // eslint-disable-next-line eqeqeq
        return { ev: () => x() == y(), t: "bool", fixed };
      case "!=":
        // eslint-disable-next-line eqeqeq
        return { ev: () => x() != y(), t: "bool", fixed };
      case "<":
        return { ev: () => x() < y(), t: "bool", fixed };
      case ">":
        return { ev: () => x() > y(), t: "bool", fixed };
      case "<=":
        return { ev: () => x() <= y(), t: "bool", fixed };
      case ">=":
        return { ev: () => x() >= y(), t: "bool", fixed };
    }
    if (text) return { ev: () => `${this.write(x())}${this.write(y())}`, t: "str", fixed };
    const int = a.int && b.int;
    const f = this.sum(op);
    // Two whole fixed numbers divide to a whole one before version 6.
    if (op === "/" && int && fixed && this.tree.version < 6) return { ev: () => Math.trunc(f(x(), y())), t: "num", fixed, int };
    return { ev: () => f(x(), y()), t: "num", fixed, int: int && op !== "/" };
  }

  private write(v: Value, form?: string): string {
    if (typeof v !== "number") return String(v);
    if (Number.isNaN(v)) return "NaN";
    const d = form === "percent" || form === "volume" ? 2 : form && /[#0]/.test(form) ? (form.split(".")[1]?.replace(/[^#0]/g, "").length ?? 0) : form === "mintick" ? Math.max(0, Math.round(-Math.log10(this.tick))) : 8;
    return `${Number(v.toFixed(d))}${form === "percent" ? "%" : ""}`;
  }

  /** `x[k]`: the value k candles ago. */
  private back(of: Expr, by: Node, scope: Scope, at: At): Node {
    const r = this.r;
    const k = by.ev as Num;
    const inner = this.expr(of, scope);
    if (inner.t === "tuple") this.wrong("Look back on the single values, not on a list of them.", at);
    const ago = () => {
      const n = k();
      if (n < 0) this.wrong("Nobody can look ahead: the number in the square brackets must not be below zero.", at);
      return r.i - Math.floor(n);
    };
    if (inner.price) {
      const p = inner.price;
      return {
        t: "num",
        fixed: false,
        ev: () => {
          const i = ago();
          return i >= 0 ? p[i] : NaN;
        },
      };
    }
    const slot = of.k === "id" ? scope.find(of.name) : undefined;
    if (slot && !isFn(slot)) {
      slot.past = true;
      return {
        t: slot.t,
        fixed: false,
        ev: () => {
          const i = ago();
          return i === r.i ? slot.v : i >= 0 ? slot.col[i] : NaN;
        },
      };
    }
    const col: Float64Array | Value[] = inner.t === "str" ? [] : r.col(at);
    return {
      t: inner.t,
      fixed: false,
      ev: () => {
        col[r.i] = inner.ev() as number;
        const i = ago();
        return i >= 0 ? (col[i] ?? NaN) : NaN;
      },
    };
  }

  private id(name: string, scope: Scope, at: At): Node {
    const r = this.r;
    const { s } = r;
    const own = scope.find(name);
    if (own) {
      if (isFn(own)) this.wrong(`${name} is a function and needs brackets.`, at);
      const same = (own as Slot & { same?: Node }).same;
      if (same) return same.fixed ? { ...same, t: own.t } : same;
      return { ev: () => own.v, t: own.t, fixed: false, int: own.int };
    }
    const price = (p: Float64Array): Node => ({ ev: () => p[r.i], t: "num", fixed: false, price: p });
    const num = (f: Num, int = false): Node => ({ ev: f, t: "num", fixed: false, int });
    const is = (v: Value, t: Type): Node => ({ ev: () => v, t, fixed: true, int: t === "num" });
    const bool = (f: () => boolean): Node => ({ ev: f, t: "bool", fixed: false });
    const date = (f: (d: Date) => number) => num(() => f(new Date(s.t[r.i])), true);
    const minutes = r.tfMs / 60_000;
    switch (name) {
      case "open":
        return price(s.o);
      case "high":
        return price(s.h);
      case "low":
        return price(s.l);
      case "close":
        return price(s.c);
      case "volume":
        return price(s.v);
      case "time":
        return price(s.t);
      case "time_close":
        return num(() => s.t[r.i] + r.tfMs);
      case "timenow":
        return num(() => Date.now());
      case "hl2":
        return num(() => (s.h[r.i] + s.l[r.i]) / 2);
      case "hlc3":
        return num(() => (s.h[r.i] + s.l[r.i] + s.c[r.i]) / 3);
      case "ohlc4":
        return num(() => (s.o[r.i] + s.h[r.i] + s.l[r.i] + s.c[r.i]) / 4);
      case "hlcc4":
        return num(() => (s.h[r.i] + s.l[r.i] + 2 * s.c[r.i]) / 4);
      case "na":
        return { ev: () => NaN, t: "none", fixed: true };
      case "bar_index":
      case "n":
        return num(() => r.i, true);
      case "last_bar_index":
        return num(() => s.n - 1, true);
      case "tr":
      case "ta.tr":
        return this.ta("tr", [], scope, at);
      case "vwap":
      case "ta.vwap":
      case "obv":
      case "ta.obv":
      case "accdist":
      case "ta.accdist":
        return this.ta(name.replace("ta.", ""), [], scope, at);
      case "year":
        return date((d) => d.getUTCFullYear());
      case "month":
        return date((d) => d.getUTCMonth() + 1);
      case "dayofmonth":
        return date((d) => d.getUTCDate());
      case "dayofweek":
        return date((d) => d.getUTCDay() + 1);
      case "hour":
        return date((d) => d.getUTCHours());
      case "minute":
        return date((d) => d.getUTCMinutes());
      case "math.pi":
        return is(Math.PI, "num");
      case "math.e":
        return is(Math.E, "num");
      case "math.phi":
        return is((1 + Math.sqrt(5)) / 2, "num");
      case "barstate.isfirst":
        return bool(() => r.i === 0);
      case "barstate.islast":
      case "barstate.islastconfirmedhistory":
        return bool(() => r.i === s.n - 1);
      case "barstate.isconfirmed":
      case "barstate.ishistory":
        return bool(() => s.t[r.i] + r.tfMs <= Date.now());
      case "barstate.isrealtime":
        return bool(() => s.t[r.i] + r.tfMs > Date.now());
      case "barstate.isnew":
        return is(true, "bool");
      case "syminfo.mintick":
        return is(this.tick, "num");
      case "syminfo.pointvalue":
        return is(1, "num");
      case "syminfo.ticker":
      case "syminfo.tickerid":
      case "syminfo.root":
      case "syminfo.description":
      case "tickerid":
      case "ticker":
        return is(this.symbol, "str");
      case "syminfo.type":
        return is("crypto", "str");
      case "syminfo.timezone":
        return is("UTC", "str");
      case "syminfo.currency":
        return is("USD", "str");
      case "timeframe.period":
      case "period":
        return is(minutes >= 1440 ? "D" : String(minutes), "str");
      case "timeframe.multiplier":
        return is(minutes >= 1440 ? minutes / 1440 : minutes, "num");
      case "timeframe.isintraday":
        return is(minutes < 1440, "bool");
      case "timeframe.isminutes":
        return is(minutes < 1440, "bool");
      case "timeframe.isdaily":
        return is(minutes === 1440, "bool");
      case "timeframe.isdwm":
        return is(minutes >= 1440, "bool");
      case "timeframe.isweekly":
      case "timeframe.ismonthly":
      case "timeframe.isseconds":
        return is(false, "bool");
      case "strategy.position_size":
        return num(() => this.broker?.size ?? 0);
      case "strategy.position_avg_price":
        return num(() => this.broker?.price ?? NaN);
      case "strategy.opentrades":
        return num(() => this.broker?.lots.length ?? 0, true);
      case "strategy.closedtrades":
        return num(() => this.broker?.trades ?? 0, true);
      case "strategy.wintrades":
        return num(() => this.broker?.wins ?? 0, true);
      case "strategy.losstrades":
        return num(() => this.broker?.losses ?? 0, true);
      case "strategy.initial_capital":
        return num(() => this.start);
      case "strategy.equity":
        return num(() => (this.broker ? this.broker.cash + this.broker.open(s.c[r.i]) : this.start));
      case "strategy.netprofit":
        return num(() => (this.broker ? this.broker.cash - this.start : 0));
      case "strategy.openprofit":
        return num(() => this.broker?.open(s.c[r.i]) ?? 0);
      case "strategy.grossprofit":
        return num(() => this.broker?.won ?? 0);
      case "strategy.grossloss":
        return num(() => this.broker?.lost ?? 0);
    }
    const color = name.startsWith("color.") ? name.slice(6) : name;
    if (Object.hasOwn(COLORS, color)) return is(COLORS[color], "color");
    const day = /^dayofweek\.(\w+)$/.exec(name);
    if (day) {
      const k = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"].indexOf(day[1]);
      if (k >= 0) return is(k + 1, "num");
    }
    if (WORDS.test(name)) return is(name.slice(name.indexOf(".") + 1), "str");
    // Version 4 wrote these without what stands in front today.
    if (this.tree.version < 5 && /^(input|integer|float|bool|string|source|resolution|session|symbol|line|linebr|histogram|columns|circles|cross|area|areabr|stepline|dashed|dotted|solid)$/.test(name)) return is(name, "str");
    if (name.startsWith("request.")) this.wrong("Reading other markets or other candle lengths (request) is not supported yet.", at);
    this.wrong(`${name} is not known. Is it spelled right?`, at);
  }

  // ── calls ──

  /** Puts values with and without a name in the order of `names`. */
  private place(args: AstArg[], names: string[], fn: string, at: At): (Expr | undefined)[] {
    const out: (Expr | undefined)[] = names.map(() => undefined);
    args.forEach((a, i) => {
      const k = a.name ? names.findIndex((n) => n.replace("?", "") === a.name) : i;
      if (k < 0) return; // Something newer or only for the original's own window: harmless to leave out.
      if (k >= names.length) this.wrong(`Too many values for ${fn}: at most ${names.length}, not ${args.length}.`, a.v);
      out[k] = a.v;
    });
    names.forEach((n, k) => {
      if (!out[k] && !n.endsWith("?")) this.wrong(`${fn} is missing its value ${n}.`, at);
    });
    return out;
  }

  private ta(name: string, args: AstArg[], scope: Scope, at: At): Node {
    const spec = TA[name];
    const r = this.r;
    const given = this.place(args, spec.a.map((a) => a[0]), name, at);
    const list = given.map((e, k): Arg => {
      if (!e) return { src: () => srcOf(r, () => NaN), num: () => NaN, fixed: true, given: false };
      const n = this.expr(e, scope);
      if (n.t === "str" || n.t === "tuple") this.wrong(`${name} needs a number here.`, e);
      const bool = spec.a[k][1] === "bool";
      const num: Num = bool ? () => (this.yes(n.ev()) ? 1 : 0) : (n.ev as Num);
      return { src: (): Src => srcOf(r, num, n.price), num, fixed: n.fixed, given: true };
    });
    const ev = spec.make(r, at, list);
    return { ev, t: spec.many ? "tuple" : spec.bool ? "bool" : "num", items: spec.many ? Array<Type>(spec.many).fill("num") : undefined, fixed: false };
  }

  private own(name: string, fn: Fn, args: AstArg[], scope: Scope, at: At): Node {
    if (this.calls.includes(name)) this.wrong(`${name} calls itself, which is not possible here.`, at);
    if (this.calls.length > 20) this.wrong("Too many functions inside each other.", at);
    const given = this.place(args, fn.params.map((p) => (p.or ? `${p.name}?` : p.name)), name, at);
    const inner = new Scope(fn.scope, true);
    const sets = fn.params.map((p, k) => {
      const n = given[k] ? this.expr(given[k]!, scope) : this.expr(p.or!, fn.scope);
      const slot = this.slot(p.name, n.t, false, inner, at, n.int);
      if ((n.fixed || n.price) && !this.changing.has(p.name)) (slot as Slot & { same?: Node }).same = n;
      return () => (slot.v = n.ev());
    });
    // Every place that calls a function gets its own copy, with a memory of its own.
    this.calls.push(name);
    const loops = this.loops;
    this.loops = 0;
    const body = this.block(fn.body, inner, true);
    this.loops = loops;
    this.calls.pop();
    return {
      ...body,
      price: undefined,
      fixed: false,
      ev: () => {
        for (const f of sets) f();
        return body.ev();
      },
    };
  }

  private call(name: string, args: AstArg[], scope: Scope, at: At): Node {
    const r = this.r;
    const own = scope.find(name);
    if (own && isFn(own)) return this.own(name, own, args, scope, at);
    const nothing: Node = { ev: () => NaN, t: "none", fixed: false };
    const head = name.split(".")[0];
    const drawn = name.includes(".") ? scope.find(head) : undefined;
    if (DRAWING.test(name) || (drawn && !isFn(drawn) && drawn.t === "draw")) {
      this.note(at, "Labels, lines, boxes and tables drawn by the script are left out.");
      return { ...nothing, t: "draw" };
    }
    if (Object.hasOwn(SKIPPED, name)) {
      this.note(at, SKIPPED[name]);
      return nothing;
    }
    const get = (names: string[]) => {
      const list = this.place(args, names, name, at);
      const nodes = list.map((e) => (e ? this.expr(e, scope) : null));
      /** A value that has to be known before the first candle. */
      const now = <T extends Value>(k: number, or: T): T => {
        const n = nodes[k];
        if (!n || n.t === "none") return or;
        if (!n.fixed) this.wrong(`The value ${names[k].replace("?", "")} of ${name} must not change from candle to candle.`, list[k]!);
        return n.ev() as T;
      };
      return { list, nodes, now };
    };
    const f = name.startsWith("ta.") ? name.slice(3) : this.tree.version < 5 ? name : "";
    if (f && Object.hasOwn(TA, f)) return this.ta(f, args, scope, at);
    const m = name.startsWith("math.") ? name.slice(5) : this.tree.version < 5 ? name : "";
    if (m && Object.hasOwn(MATH, m)) {
      const [names, fn] = MATH[m];
      const { nodes } = get(names);
      const fixed = nodes.every((n) => !n || n.fixed);
      const int = /^(floor|ceil)$/.test(m) || (m === "round" && !nodes[1]) || (m === "abs" && !!nodes[0]?.int);
      const x = nodes[0]!.ev as Num;
      const y = nodes[1]?.ev as Num | undefined;
      return { ev: y ? () => fn(x(), y()) : () => fn(x()), t: "num", fixed, int };
    }
    if (m === "max" || m === "min" || m === "avg") {
      const nodes = args.map((a) => this.expr(a.v, scope));
      if (!nodes.length) this.wrong(`${name} needs at least one value.`, at);
      const evs = nodes.map((n) => n.ev as Num);
      const [x, y] = evs;
      const two = evs.length === 2;
      const ev: Num = m === "avg" ? () => evs.reduce((t, g) => t + g(), 0) / evs.length : m === "max" ? (two ? () => Math.max(x(), y()) : () => Math.max(...evs.map((g) => g()))) : two ? () => Math.min(x(), y()) : () => Math.min(...evs.map((g) => g()));
      return { ev, t: "num", fixed: nodes.every((n) => n.fixed), int: m !== "avg" && nodes.every((n) => n.int) };
    }
    if (m === "sum") return this.ta("sum", args, scope, at);

    switch (name) {
      case "indicator":
      case "study":
        args = args.filter((a, i) => a.name || i < 3);
        return this.head(false, get, nothing, at);
      case "strategy":
        args = args.filter((a, i) => a.name || i < 3);
        return this.head(true, get, nothing, at);
      case "na": {
        const { nodes } = get(["x"]);
        const x = nodes[0]!.ev;
        return {
          t: "bool",
          fixed: false,
          ev: () => {
            const v = x();
            return v !== v;
          },
        };
      }
      case "nz": {
        const { nodes } = get(["source", "replacement?"]);
        const x = nodes[0]!.ev;
        const or = nodes[1]?.ev;
        return {
          t: nodes[0]!.t,
          fixed: false,
          ev: () => {
            const v = x();
            return v === v ? v : or ? or() : 0;
          },
        };
      }
      case "fixnan": {
        const { nodes } = get(["source"]);
        const x = nodes[0]!.ev as Num;
        const col = r.col(at);
        const b = new Before();
        return {
          t: "num",
          fixed: false,
          ev: () => {
            const v = x();
            const p = b.of(r.i);
            return (col[r.i] = v === v ? v : p < 0 ? NaN : col[p]);
          },
        };
      }
      case "iff": {
        const { nodes } = get(["condition", "then", "otherwise"]);
        const [c, a, b] = nodes as Node[];
        return {
          t: a.t,
          fixed: false,
          ev: () => {
            const x = a.ev();
            const y = b.ev();
            return this.yes(c.ev()) ? x : y;
          },
        };
      }
      case "int":
      case "float":
      case "bool":
      case "string":
      case "color": {
        const n = get(["x"]).nodes[0]!;
        const x = n.ev;
        if (name === "int") return { ...n, t: "num", int: true, price: undefined, ev: () => Math.trunc(x() as number) };
        return name === "bool" ? { ...n, t: "bool", ev: () => this.yes(x()) } : { ...n, t: name === "string" ? "str" : name === "color" ? "color" : "num" };
      }
      case "color.new": {
        const { nodes } = get(["color", "transp"]);
        const c = nodes[0]!.ev as Num;
        const t = nodes[1]!.ev as Num;
        return { ev: () => clear(c(), t()), t: "color", fixed: nodes.every((n) => n!.fixed) };
      }
      case "color.rgb": {
        const { nodes } = get(["red", "green", "blue", "transp?"]);
        const [a, b, c, t] = nodes.map((n) => n?.ev as Num | undefined);
        const part = (g: Num) => Math.min(255, Math.max(0, Math.round(g())));
        return { ev: () => clear((part(a!) * 65536 + part(b!) * 256 + part(c!)) * 256 + 255, t?.() ?? 0), t: "color", fixed: nodes.every((n) => !n || n.fixed) };
      }
      case "color.from_gradient": {
        const { nodes } = get(["value", "bottom_value", "top_value", "bottom_color", "top_color"]);
        const [v, a, b, x, y] = nodes.map((n) => n!.ev as Num);
        return {
          t: "color",
          fixed: false,
          ev: () => {
            const k = Math.min(1, Math.max(0, (v() - a()) / (b() - a())));
            const [p, q] = [x(), y()];
            if (Number.isNaN(k + p + q)) return NaN;
            return [16777216, 65536, 256, 1].reduce((t, u) => {
              const g = Math.floor(p / u) % 256;
              return t + Math.round(g + k * ((Math.floor(q / u) % 256) - g)) * u;
            }, 0);
          },
        };
      }
      case "tostring":
      case "str.tostring": {
        const { nodes } = get(["value", "format?"]);
        const x = nodes[0]!.ev;
        const g = nodes[1]?.ev;
        return { ev: () => this.write(x(), g?.() as string | undefined), t: "str", fixed: nodes.every((n) => !n || n.fixed) };
      }
      case "str.format": {
        const nodes = args.map((a) => this.expr(a.v, scope).ev);
        return { ev: () => String(nodes[0]()).replace(/\{(\d+)(?:,[^}]*)?\}/g, (_, k: string) => this.write(nodes[Number(k) + 1]?.() ?? NaN, "#.##")), t: "str", fixed: false };
      }
      case "str.length":
      case "str.contains":
      case "str.startswith":
      case "str.upper":
      case "str.lower": {
        const nodes = args.map((a) => this.expr(a.v, scope).ev);
        if (nodes.length < (/contains|starts/.test(name) ? 2 : 1)) this.wrong(`${name} is missing a value.`, at);
        const x = () => String(nodes[0]());
        const kind = name.slice(4);
        const ev: Ev = kind === "length" ? () => x().length : kind === "upper" ? () => x().toUpperCase() : kind === "lower" ? () => x().toLowerCase() : kind === "contains" ? () => x().includes(String(nodes[1]())) : () => x().startsWith(String(nodes[1]()));
        return { ev, t: kind === "length" ? "num" : /upper|lower/.test(kind) ? "str" : "bool", fixed: false };
      }
      case "timestamp": {
        const nodes = args.map((a) => this.expr(a.v, scope));
        const evs = nodes.map((n) => n.ev);
        const fixed = nodes.every((n) => n.fixed);
        if (nodes.length === 1) return { ev: () => Date.parse(`${String(evs[0]())} UTC`) || Date.parse(String(evs[0]())), t: "num", fixed };
        const nums = nodes.filter((n) => n.t !== "str").map((n) => n.ev as Num);
        return { ev: () => Date.UTC(nums[0](), (nums[1]?.() ?? 1) - 1, nums[2]?.() ?? 1, nums[3]?.() ?? 0, nums[4]?.() ?? 0, nums[5]?.() ?? 0), t: "num", fixed };
      }
      case "year":
      case "month":
      case "dayofmonth":
      case "dayofweek":
      case "hour":
      case "minute": {
        const x = get(["time", "timezone?"]).nodes[0]!.ev as Num;
        const g = { year: "getUTCFullYear", month: "getUTCMonth", dayofmonth: "getUTCDate", dayofweek: "getUTCDay", hour: "getUTCHours", minute: "getUTCMinutes" } as const;
        const more = name === "month" || name === "dayofweek" ? 1 : 0;
        return { ev: () => new Date(x())[g[name]]() + more, t: "num", fixed: false, int: true };
      }
      case "time":
      case "time_close":
        return this.session(get, at);
      case "timeframe.change": {
        const start = this.starts(String(get(["timeframe"]).now(0, "")), at);
        return { ev: () => r.i > 0 && start(r.s.t[r.i]) !== start(r.s.t[r.i - 1]), t: "bool", fixed: false };
      }
      case "plot":
      case "plotshape":
      case "plotchar":
      case "bgcolor":
      case "hline":
        return this.plot(name, get, nothing, at);
      case "runtime.error": {
        // Mostly a guard ("no volume here"), so it counts only once it is reached.
        const text = get(["message"]).nodes[0]!.ev;
        const ev = () => {
          const stop = "The script stops itself here.";
          return this.wrong(`${stop} ${String(text())}`, at);
        };
        return { ...nothing, ev };
      }
    }
    if (name === "input" || name.startsWith("input.")) return this.input(name.slice(6), args, scope, at);
    if (name.startsWith("strategy.")) return this.trade(name.slice(9), get, nothing, at);
    if (name.startsWith("request.") || name === "security") this.wrong("Reading other markets or other candle lengths (request.security) is not supported yet.", at);
    if (/^(array|matrix|map)\./.test(name)) this.wrong("Lists of values (arrays) are not supported yet.", at);
    this.wrong(`The function ${name} is not known here.`, at);
  }

  private head(strategy: boolean, get: Getter, nothing: Node, at: At): Node {
    if (this.declared) this.wrong("A script says only once what it is.", at);
    this.declared = true;
    this.strategy = strategy;
    const { now } = get(["title", "shorttitle?", "overlay?", "format?", "precision?", "pyramiding?", "default_qty_type?", "default_qty_value?", "initial_capital?"]);
    this.title = String(now(0, "")).slice(0, 80) || "My script";
    this.overlay = now(2, strategy) === true;
    if (strategy) {
      const kind = now<Value>(6, "");
      const n = now<number>(7, NaN);
      const value = Number.isNaN(n) ? 1 : n;
      if (kind || !Number.isNaN(n)) this.size = { kind: kind === "percent_of_equity" ? "percent" : kind === "cash" ? "cash" : "fixed", n: value };
      this.most = Math.max(1, Math.floor(now<number>(5, 0) || 0) || 1);
      const start = now<number>(8, 10_000);
      if (start >= 1) this.start = start;
    }
    return nothing;
  }

  private input(kind: string, args: AstArg[], scope: Scope, at: At): Node {
    const by = (n: string) => args.find((a) => a.name === n)?.v;
    const fixed = (e: Expr | undefined): Value | undefined => {
      if (!e) return undefined;
      const n = this.expr(e, scope);
      return n.fixed ? n.ev() : undefined;
    };
    const first = args.find((a) => a.name === "defval")?.v ?? args.find((a) => !a.name)?.v;
    if (!first) this.wrong("An input needs a value to start with.", at);
    const title = fixed(by("title")) ?? (args[1] && !args[1].name ? fixed(args[1].v) : undefined);
    const d = this.expr(first, scope);
    const type = kind || String(fixed(by("type")) ?? "");
    const key = String(title || `Input ${this.inputs.length + 1}`);
    const one = this.inputs.some((i) => i.key === key) ? `${key} (${this.inputs.length + 1})` : key;
    const source = type === "source" || (!!d.price || (!d.fixed && first.k === "id"));
    const base = { key: one, label: key, hint: text(fixed(by("tooltip"))), group: text(fixed(by("group"))) };
    if (source) {
      const names = ["close", "open", "high", "low", "hl2", "hlc3", "ohlc4", "volume"];
      const start = first.k === "id" ? first.name : "close";
      const want = this.values[one];
      const pick = typeof want === "string" && names.includes(want) ? want : start;
      this.inputs.push({ ...base, kind: "source", value: pick, options: names.includes(start) ? names : [start, ...names] });
      return pick === start ? d : this.id(pick, new Scope(null, false), at);
    }
    if (!d.fixed) this.wrong("The first value of an input must be a fixed one.", first);
    const start = d.ev();
    const kindOf: Input["kind"] = d.t === "bool" ? "bool" : d.t === "color" ? "color" : d.t === "str" ? "text" : type === "float" || (type !== "int" && type !== "integer" && !d.int) ? "float" : "int";
    const list = by("options") ?? (args.length > 2 && !args[2].name && args[2].v.k === "tuple" ? args[2].v : undefined);
    const options = list?.k === "tuple" ? list.items.map((x) => fixed(x) as number | string) : undefined;
    const nth = (n: string, k: number) => {
      const v = fixed(by(n)) ?? (!options && args[k] && !args[k].name && !args[k - 1]?.name ? fixed(args[k].v) : undefined);
      return typeof v === "number" && !Number.isNaN(v) ? v : undefined;
    };
    const num = kindOf === "int" || kindOf === "float";
    const min = num ? nth("minval", 2) : undefined;
    const max = num ? nth("maxval", 3) : undefined;
    const want = this.values[one];
    let value = start as number | boolean | string;
    if (want !== undefined && typeof want === typeof start && (!options || options.includes(want as never))) {
      value = want;
      if (typeof value === "number") value = Math.min(max ?? Infinity, Math.max(min ?? -Infinity, kindOf === "int" ? Math.round(value) : value));
    }
    this.inputs.push({ ...base, kind: kindOf, value, min, max, step: num ? nth("step", 4) : undefined, options });
    return { ev: () => value, t: d.t, fixed: true, int: kindOf === "int" };
  }

  /** The start of the hour, day or week a time falls into. */
  private starts(tf: string, at: At): (t: number) => number {
    const day = 86_400_000;
    const m = /^(\d*)([SDWM]?)$/.exec(tf);
    if (!tf || !m) return (t) => t;
    const n = Number(m[1] || 1);
    if (m[2] === "D") return (t) => Math.floor(t / (n * day));
    // Weeks start on Monday; 1970 began on a Thursday.
    if (m[2] === "W") return (t) => Math.floor((t / day + 3) / (7 * n));
    if (m[2] === "M")
      return (t) => {
        const d = new Date(t);
        return Math.floor((d.getUTCFullYear() * 12 + d.getUTCMonth()) / n);
      };
    if (m[2] === "S") this.wrong("Candles of seconds are not available.", at);
    return (t) => Math.floor(t / (n * 60_000));
  }

  /** time("", "0930-1600"): the time of the candle inside the session, missing outside. */
  private session(get: Getter, at: At): Node {
    const r = this.r;
    const { now, nodes } = get(["timeframe?", "session?", "timezone?"]);
    const tf = String(now(0, ""));
    const hours = String(now(1, ""));
    if (nodes[2]) this.note(at, "Hours and days are counted in UTC; the time zone in the script is left out.");
    const own = r.tfMs >= 86_400_000 ? "D" : String(r.tfMs / 60_000);
    if (!hours) {
      if (!tf || tf === own) return { ev: () => r.s.t[r.i], t: "num", fixed: false };
      const start = this.starts(tf, at);
      const col = r.col(at);
      return { ev: () => (col[r.i] = r.i && start(r.s.t[r.i]) === start(r.s.t[r.i - 1]) ? col[r.i - 1] : r.s.t[r.i]), t: "num", fixed: false };
    }
    const m = /^(\d\d)(\d\d)-(\d\d)(\d\d)(?::([1-7]+))?$/.exec(hours);
    if (!m) this.wrong("A session is written like 0930-1600.", at);
    const a = Number(m[1]) * 60 + Number(m[2]);
    const b = Number(m[3]) * 60 + Number(m[4]);
    return {
      t: "num",
      fixed: false,
      ev: () => {
        const t = r.s.t[r.i];
        const d = new Date(t);
        const k = d.getUTCHours() * 60 + d.getUTCMinutes();
        const inside = a < b ? k >= a && k < b : k >= a || k < b;
        return inside && (!m[5] || m[5].includes(String(d.getUTCDay() + 1))) ? t : NaN;
      },
    };
  }

  private plot(name: string, get: Getter, nothing: Node, at: At): Node {
    const r = this.r;
    if (this.calls.length || this.loops) this.wrong(`${name} belongs at the left edge, not into a function or loop.`, at);
    if (name === "hline") {
      const { now } = get(["price", "title?", "color?"]);
      const p = now<number>(0, NaN);
      if (!Number.isNaN(p) && this.levels.length < 20) this.levels.push({ p, title: String(now(1, "")), color: now<number>(2, NaN) });
      return nothing;
    }
    const shape = name === "plotshape" || name === "plotchar";
    const g = get(
      name === "plot"
        ? ["series", "title?", "color?", "linewidth?", "style?", "trackprice?", "histbase?", "offset?", "join?", "editable?", "show_last?", "display?", "format?", "precision?", "force_overlay?", "linestyle?"]
        : name === "bgcolor"
          ? ["series", "offset?", "editable?", "show_last?", "title?", "display?", "force_overlay?"]
          : name === "plotshape"
            ? ["series", "title?", "style?", "location?", "color?", "offset?", "text?", "textcolor?", "editable?", "size?", "show_last?", "display?", "format?", "precision?", "force_overlay?"]
            : ["series", "title?", "char?", "location?", "color?", "offset?", "text?", "textcolor?", "editable?", "size?", "show_last?", "display?", "format?", "precision?", "force_overlay?"],
    );
    const { nodes, now } = g;
    const x = nodes[0]!;
    const shown = name === "plot" ? 11 : name === "bgcolor" ? 5 : 11;
    if (nodes[shown]?.fixed && nodes[shown]!.ev() === "none") return nothing;
    if (this.plots.length >= MOST_PLOTS) this.wrong(`A script can draw up to ${MOST_PLOTS} lines.`, at);
    if (x.t === "str" || x.t === "tuple") this.wrong(`${name} needs a number.`, at);
    const v = r.col(at);
    const style = name === "plot" ? String(now(4, "line")) : "";
    const kind: PlotKind = name === "bgcolor" ? "back" : shape ? "mark" : /histogram|columns/.test(style) ? "bars" : /area/.test(style) ? "area" : /circles|cross/.test(style) ? "dots" : /step/.test(style) ? "step" : "line";
    const paint = name === "bgcolor" ? null : nodes[shape ? 4 : 2];
    const color = !paint || paint.t === "none" ? NaN : paint.fixed ? (paint.ev() as number) : r.col(at);
    const p: Plot = { kind, title: name === "bgcolor" ? "" : String(now(1, "")), v, color, width: name === "plot" ? Math.min(4, Math.max(1, now<number>(3, 1))) : 1, base: name === "plot" ? now<number>(6, 0) : 0 };
    const over = nodes[name === "bgcolor" ? 6 : 14];
    if (over?.fixed && over.ev() === true) p.over = true;
    if (shape) {
      p.shape = name === "plotshape" ? String(now(2, "xcross")) : "char";
      p.place = String(now(3, "abovebar"));
      p.text = String(name === "plotchar" ? now(2, "•") : "") || String(nodes[6]?.fixed ? nodes[6]!.ev() : "").slice(0, 24);
    }
    this.plots.push(p);
    const move = Math.trunc(nodes[name === "plot" ? 7 : name === "bgcolor" ? 1 : 5]?.fixed ? Number(nodes[name === "plot" ? 7 : name === "bgcolor" ? 1 : 5]!.ev()) || 0 : 0);
    const f = x.ev;
    const at0 = shape && p.place !== "absolute";
    const cols = color instanceof Float64Array ? color : null;
    const c = paint?.ev as Num;
    return {
      t: "none",
      fixed: false,
      ev: () => {
        const k = r.i + move;
        const y = f();
        if (k >= 0 && k < v.length) {
          v[k] = at0 ? (this.yes(y) ? 1 : NaN) : typeof y === "number" ? y : y === true ? 1 : NaN;
          if (cols) cols[k] = c();
        }
        return NaN;
      },
    };
  }

  private trade(name: string, get: Getter, nothing: Node, at: At): Node {
    const r = this.r;
    if (!this.strategy) this.wrong("Orders need a strategy: start the script with strategy(\"My strategy\") instead of indicator.", at);
    const num = (n: Node | null): Num => (n ? (n.ev as Num) : () => NaN);
    const str = (n: Node | null): (() => string) => (n && n.t !== "none" ? () => String(n.ev()) : () => "");
    const when = (n: Node | null) => (n ? () => this.yes(n.ev()) : () => true);
    const act = (ok: () => boolean, f: (b: Broker) => void): Node => ({
      ...nothing,
      ev: () => {
        if (this.broker && ok()) f(this.broker);
        return NaN;
      },
    });
    switch (name) {
      case "entry":
      case "order": {
        const { nodes: n } = get(["id", "direction", "qty?", "limit?", "stop?", "oca_name?", "oca_type?", "comment?", "when?"]);
        const [id, dir, qty, limit, stop] = [str(n[0]), n[1]!.ev, num(n[2]), num(n[3]), num(n[4])];
        if (n[3] && n[4]) this.note(at, "An order with both a limit and a stop is treated as a plain stop order.");
        return act(when(n[8]), (b) => {
          const d = dir();
          b.order(r.i, { id: id(), d: d === "long" || d === true ? 1 : -1, qty: qty(), limit: limit(), stop: stop(), turn: name === "entry" });
        });
      }
      case "exit": {
        const { nodes: n } = get(["id", "from_entry?", "qty?", "qty_percent?", "profit?", "limit?", "loss?", "stop?", "trail_price?", "trail_points?", "trail_offset?", "oca_name?", "comment?", "when?"]);
        if (n[2]) this.note(at, "An exit with a fixed amount closes the whole position; use qty_percent for a part.");
        if (![4, 5, 6, 7, 8, 9].some((k) => n[k])) this.wrong("This exit has neither a stop nor a target. To close at once use strategy.close.", at);
        const [id, from] = [str(n[0]), str(n[1])];
        const [part, profit, limit, loss, stop, tp, tn, to] = [3, 4, 5, 6, 7, 8, 9, 10].map((k) => num(n[k]));
        return act(when(n[13]), (b) => {
          const q = part();
          b.exit(r.i, { id: id(), from: from(), profit: profit(), limit: limit(), loss: loss(), stop: stop(), trailAt: tp(), trailPoints: tn(), trailBy: to(), part: q > 0 ? q / 100 : 1 });
        });
      }
      case "close": {
        const { nodes: n } = get(["id", "comment?", "qty?", "qty_percent?", "alert_message?", "immediately?", "when?"]);
        const id = str(n[0]);
        const part = num(n[3]);
        // Version 4 had `when` in second place.
        return act(when(n[6] ?? (this.tree.version < 5 && n[1]?.t === "bool" ? n[1] : null)), (b) => b.close(r.i, id(), part() > 0 ? part() / 100 : 1));
      }
      case "close_all": {
        const { nodes: n } = get(["comment?", "alert_message?", "immediately?", "when?"]);
        return act(when(n[3]), (b) => b.close(r.i, null, 1));
      }
      case "cancel":
      case "cancel_all": {
        const { nodes: n } = get([name === "cancel" ? "id" : "id?", "when?"]);
        const id = str(n[0]);
        return act(when(n[1]), (b) => b.cancel(name === "cancel" ? id() : null));
      }
    }
    if (name.startsWith("risk.")) {
      this.note(at, "The risk rules of the script (strategy.risk) are left out.");
      return nothing;
    }
    this.wrong(`strategy.${name} is not known here.`, at);
  }
}

type Getter = (names: string[]) => { list: (Expr | undefined)[]; nodes: (Node | null)[]; now: <T extends Value>(k: number, or: T) => T };
const text = (v: Value | undefined) => (typeof v === "string" && v ? v : undefined);

/** Checks a script and prepares it for these candles. Throws a ScriptError with the line when something is wrong. */
export function compile(source: string | Tree, run: Run, values: InputValues = {}, symbol = ""): Program {
  const tree = typeof source === "string" ? parse(source) : source;
  const c = new Compiler(tree, run, values, symbol);
  const evs = c.all();
  run.settle();
  if (!c.strategy && !c.plots.length && !c.levels.length) c.notes.push({ line: 1, text: "This script draws nothing yet. Add a line like plot(close)." });
  const n = evs.length;
  return {
    strategy: c.strategy,
    title: c.title,
    overlay: c.overlay,
    inputs: c.inputs,
    plots: c.plots,
    levels: c.levels,
    notes: c.notes,
    size: c.size,
    most: c.most,
    start: c.start,
    run,
    step: (i, broker) => {
      c.broker = broker;
      run.begin(i);
      for (let k = 0; k < n; k++) evs[k]();
      run.end();
    },
  };
}
