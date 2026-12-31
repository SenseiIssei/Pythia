// Turns the tree of a script into plain functions that call each other, and
// checks it on the way. No text ever becomes program code (no eval), so a
// script can only do what stands in this folder.

import type { Broker, Size, TradeLook } from "./broker";
import { parse, ScriptError, type Arg as AstArg, type At, type Expr, type Param, type Stmt, type Tree, type TypeName } from "./parse";
import { add, CELL, cellKey, cellsOf, drawn, DRAWN, POINT, POINTS, put, putPoint, remove, type Made } from "./draw";
import { born, Dict, full, Grid, List, Obj, type Def } from "./heap";
import { ARRAY, listOf, MAP, MATRIX, TEXT, type Op } from "./objects";
import { Before, Run, srcOf, type Ev, type Kind, type Num, type Slot, type Src, type Type, type Value } from "./run";
import { copyOf, follow, lengthOf, marketOf, tickerOf, wantKey, type Others, type Want } from "./other";
import { TA, type Arg } from "./ta";
import { baseOf, marketLabel, type MarketRef } from "../trading/feeds";
import { BarSeries } from "../trading/bars";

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
  between: Between[];
  candles: Candles[];
  tint: Float64Array | null;
  /** Draws lines, labels or boxes of its own (run.drawn). */
  draws: boolean;
  notes: Note[];
  size: Size;
  most: number;
  start: number;
  run: Run;
  /** Candles of other lengths or markets it reads. */
  wants: Want[];
  /** Some of them are not here yet; until then their values are missing. */
  waits: boolean;
  /** Works out candle i. Candles come one after the other; only the newest may come again. */
  step: (i: number, broker: Broker | null) => void;
}

/** Lines between which is filled, and the colour. */
export interface Between {
  a: Float64Array | number;
  b: Float64Array | number;
  color: number | Float64Array;
}

/** Candles the script draws itself. */
export interface Candles {
  o: Float64Array;
  h: Float64Array;
  l: Float64Array;
  c: Float64Array;
  color: number | Float64Array;
  wick: number | Float64Array;
  /** Bars with two short strokes instead of bodies. */
  thin: boolean;
}

interface Node extends Kind {
  ev: Ev;
  fixed: boolean;
  int?: boolean;
  price?: Float64Array;
  /** For tuples: what is in it. */
  items?: Kind[];
  /** What a plot or level drew, for filling between two. */
  line?: Float64Array | number;
}

const kind = ({ t, of, key, def }: Kind): Kind => ({ t, of, key, def });
/** Of two ways out the one that says more. */
const either = (a: Kind, b: Kind | null | undefined): Kind => kind(a.t === "none" && b ? b : a);
/** Has only its value and no numbers inside. */
const simple = (k: Kind) => k.t === "num" || k.t === "str" || k.t === "bool" || k.t === "color" || k.t === "none";

interface Fn {
  name: string;
  params: Param[];
  body: Stmt[];
  scope: Scope;
  method: boolean;
  /** Another one of the same name for other types or values. */
  more?: Fn;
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

/** Where in the script something stands: in which list of lines, and inside which call. */
interface Frame {
  list: Stmt[];
  k: number;
  fn?: Fn;
  given?: (Expr | undefined)[];
  up?: Frame;
}

/** What a script may reach beyond its own candles. */
export interface Around {
  market?: MarketRef;
  others?: Others;
}

/** What the parts of a script that run on other candles share with the rest. */
interface Shared {
  wants: Want[];
  waits: boolean;
  /** Settings by where they stand, so an inner part sees the same ones. */
  inputs: Map<string, { source: string } | { node: Node }>;
  inner: number;
}
const MOST_INNER = 40;

/** Every name that is read or called in a piece of the script. */
function namesIn(x: unknown, out: Set<string>): void {
  if (Array.isArray(x)) for (const y of x) namesIn(y, out);
  else if (x && typeof x === "object") {
    const o = x as { k?: string; name?: string };
    if ((o.k === "id" || o.k === "call" || o.k === "set" || o.k === "on") && o.name) for (const n of [o.name, ...o.name.split(".")]) out.add(n);
    for (const y of Object.values(x)) namesIn(y, out);
  }
}

/** The names a line gives a value, seen from outside of it. */
function setBy(s: Stmt, calls: boolean): Set<string> {
  const out = new Set<string>();
  const look = (x: unknown, hidden: Set<string>, top: boolean): void => {
    if (Array.isArray(x)) {
      const mine = new Set(hidden);
      for (const y of x) {
        const n = y as { k?: string; names?: string[] };
        if (!top && n?.k === "let") for (const x of n.names!) mine.add(x);
        look(y, mine, false);
      }
    } else if (x && typeof x === "object") {
      const o = x as { k?: string; name?: string; args?: AstArg[]; of?: Expr };
      const head = o.name?.split(".")[0] ?? "";
      if (o.k === "put") {
        let of = o.of!;
        while ("of" in of) of = of.of;
        if (of.k === "id" && !hidden.has(of.name.split(".")[0])) out.add(of.name.split(".")[0]);
      }
      if (o.k === "set" && !hidden.has(head)) out.add(head);
      if (calls && o.k === "on") namesIn(o.of, out);
      if (calls && o.k === "call") {
        if (o.name!.includes(".") && !hidden.has(head)) out.add(head);
        for (const a of o.args!) if (a.v.k === "id" && !hidden.has(a.v.name)) out.add(a.v.name);
      }
      for (const y of Object.values(x)) look(y, hidden, false);
    }
  };
  if (s.k === "let") for (const n of s.names) out.add(n);
  if (s.k === "fn") out.add(s.name);
  else look(s, new Set(), false);
  return out;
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
const SKIPPED: Record<string, string> = {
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
  private calls: Fn[] = [];
  private readonly types = new Map<string, Def>();
  private readonly enums = new Map<string, { name: string; title: string }[]>();
  readonly between: Between[] = [];
  readonly candles: Candles[] = [];
  /** Colours for the candles of the chart. */
  tint: Float64Array | null = null;
  /** Draws lines, labels or boxes one by one. */
  draws = false;
  private readonly most1: Record<string, number> = { line: 50, label: 50, box: 50, polyline: 50, table: 9, linefill: 250 };
  private loops = 0;
  private readonly tick: number;
  private frame: Frame;
  /** Names that change somewhere; the others can be read before the first candle. */
  private readonly changing = new Set<string>();
  /** Every name the script gives to something. */
  private readonly given = new Set<string>();

  constructor(
    private readonly tree: Tree,
    private readonly r: Run,
    private readonly values: InputValues,
    private readonly symbol: string,
    private readonly around: Around = {},
    private readonly shared: Shared = { wants: [], waits: false, inputs: new Map(), inner: 0 },
    /** On other candles than the chart's: only some lines, and nothing is drawn. */
    private readonly within = false,
  ) {
    this.frame = { list: tree.body, k: 0 };
    const { s } = r;
    this.tick = tickOf(s.n ? s.c[s.n - 1] : 1);
    const look = (x: unknown): void => {
      if (Array.isArray(x)) x.forEach(look);
      else if (x && typeof x === "object") {
        const o = x as { k?: string; name?: string; names?: string[]; params?: { name: string }[] };
        if (o.k === "set") this.changing.add(o.name!);
        if (o.k === "fn") this.given.add(o.name!);
        for (const n of o.names ?? []) this.given.add(n);
        for (const q of o.params ?? []) this.given.add(q.name);
        Object.values(x).forEach(look);
      }
    };
    look(tree.body);
    for (const s of tree.body) {
      if (s.k === "enum") this.enums.set(s.name, s.fields);
      if (s.k === "type") this.types.set(s.name, { name: s.name, fields: [], index: new Map(), source: s.fields });
    }
    for (const d of this.types.values()) {
      d.fields = d.source!.map((x) => ({ name: x.name, kind: this.typed(x.type!) }));
      d.fields.forEach((x, i) => d.index.set(x.name, i));
    }
  }

  /** What a written type stands for. */
  private typed(x: TypeName): Kind {
    const one = () => (x.of[0] ? this.typed(x.of[0]) : { t: "num" as const });
    switch (x.n) {
      case "int":
      case "float":
        return { t: "num" };
      case "string":
        return { t: "str" };
      case "bool":
      case "color":
        return { t: x.n };
      case "array":
        return { t: "list", of: one() };
      case "matrix":
        return { t: "grid", of: one() };
      case "map":
        return { t: "map", key: one(), of: x.of[1] ? this.typed(x.of[1]) : { t: "num" } };
      case "chart.point":
        return { t: "obj", def: POINT };
    }
    if (Object.hasOwn(DRAWN, x.n)) return { t: "obj", def: DRAWN[x.n].def };
    if (this.enums.has(x.n)) return { t: "str" };
    const def = this.types.get(x.n);
    return def ? { t: "obj", def } : this.wrong(`${x.n} is not a type that is known here.`, x);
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
    return list.flatMap((s, i) => {
      if (list === this.frame.list) this.frame.k = i;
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

  private slot(name: string, k: Kind, keep: boolean, scope: Scope, at: At, int?: boolean): Slot {
    if (scope.names.has(name) && scope.names.get(name)) this.wrong(`${name} already exists. Use := to change it.`, at);
    const s = this.r.slot(k.t === "none" ? "num" : k.t, keep);
    if (k.t !== "none") Object.assign(s, kind(k));
    else s.loose = true;
    s.int = int;
    scope.names.set(name, s);
    return s;
  }

  private stmt(s: Stmt, scope: Scope): Node | null {
    const r = this.r;
    switch (s.k) {
      case "fn": {
        if (scope.up) this.wrong("Functions belong at the left edge, not inside a block.", s);
        const was = scope.names.get(s.name);
        scope.names.set(s.name, { name: s.name, params: s.params, body: s.body, scope, method: s.method, more: was && isFn(was) ? was : undefined });
        return null;
      }
      case "type":
      case "enum":
        return null;
      case "put":
        return this.put(s, scope);
      case "let": {
        const v = this.expr(s.v, scope);
        if (s.names.length > 1 || v.t === "tuple") {
          if (v.t !== "tuple") this.wrong("Only one value stands on the right side.", s);
          if (v.items && v.items.length !== s.names.length) this.wrong(`The right side gives ${v.items.length} values, the left side has names for ${s.names.length}.`, s);
          const slots = s.names.map((n, i) => (n === "_" ? null : this.slot(n, v.items?.[i] ?? { t: "num" }, false, scope, s)));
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
        const want = s.type ? this.typed(s.type) : null;
        const k = want && (v.t === "none" || want.t !== "num" || v.t === "bool") ? want : kind(v);
        const slot = this.slot(s.names[0], k, s.keep, scope, s, v.int && s.type?.n !== "float");
        if (slot.t === "tuple") this.wrong("Several values need several names: [a, b] = ...", s);
        if (s.keep)
          return {
            ...k,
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
        (slot as Slot & { same?: Node }).same = (v.fixed || v.line !== undefined) && !this.changing.has(s.names[0]) ? v : undefined;
        return { ...k, fixed: false, int: v.int, ev: () => (slot.v = v.ev()) };
      }
      case "set": {
        const slot = scope.find(s.name);
        if (!slot) this.wrong(`${s.name} does not exist yet. A new value is made with a single equals sign.`, s);
        if (isFn(slot)) this.wrong(`${s.name} is a function.`, s);
        const v = this.expr(s.v, scope);
        if (slot.loose ? v.t !== "none" : slot.t === "num" && (v.t === "str" || v.t === "bool")) {
          Object.assign(slot, kind(v));
          slot.loose = false;
        }
        if (v.t !== "none" && simple(v) !== simple(slot)) this.wrong(`${s.name} holds something else and cannot take this.`, s);
        if (!v.int) slot.int = false;
        if (!s.op) return { ...kind(slot), fixed: false, ev: () => (slot.v = v.ev()) };
        const f = this.sum(s.op);
        if (slot.t === "str") return { t: "str", fixed: false, ev: () => (slot.v = `${this.write(slot.v)}${this.write(v.ev())}`) };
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
        return { ev: () => items.map((x) => x.ev()), t: "tuple", items: items.map(kind), fixed: false };
      }
      case "done":
        return e.by === this ? (e.node as Node) : this.expr(e.of, scope);
      case "dot":
        return this.field(this.expr(e.of, scope), e.name, e);
      case "on":
        return this.method(e.of, e.name, e.args, scope, e);
      case "each":
        return this.each(e, scope);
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
        return { ev: () => (this.yes(c.ev()) ? a.ev() : b.ev()), ...either(a, b), items: a.items ?? b.items, fixed: a.fixed && b.fixed && c.fixed, int: a.int && b.int };
      }
      case "back":
        return this.back(e.of, this.expr(e.by, scope), scope, e);
      case "if": {
        const c = this.expr(e.c, scope);
        const a = this.block(e.yes, scope);
        const b = e.no ? this.block(e.no, scope) : null;
        return { ev: () => (this.yes(c.ev()) ? a.ev() : b ? b.ev() : NaN), ...either(a, b), items: a.items ?? b?.items, fixed: false };
      }
      case "switch": {
        const on = e.on ? this.expr(e.on, scope) : null;
        const cases = e.cases.map((c) => ({ when: c.when ? this.expr(c.when, scope).ev : null, body: this.block(c.body, scope) }));
        const first = cases.find((c) => c.body.t !== "none")?.body;
        return {
          ...kind(first ?? { t: "none" }),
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
        const slot = this.slot(e.name, { t: "num" }, false, inner, e, true);
        this.loops++;
        const body = this.block(e.body, inner);
        this.loops--;
        return {
          ...kind(body),
          items: body.items,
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
          ...kind(body),
          items: body.items,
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
    if (inner.t === "list" || inner.t === "map" || inner.t === "grid") this.wrong("A list changes in place, so its earlier state is not kept. Look back on a single value, or keep a copy.", at);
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
        ...kind(slot),
        fixed: false,
        ev: () => {
          const i = ago();
          return i === r.i ? slot.v : i >= 0 ? (slot.col[i] ?? NaN) : NaN;
        },
      };
    }
    const col: Float64Array | Value[] = inner.t === "str" || inner.t === "obj" ? [] : r.col(at);
    return {
      ...kind(inner),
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
      if (same) return same.fixed ? { ...same, ...kind(own) } : same;
      return { ev: () => own.v, ...kind(own), fixed: false, int: own.int };
    }
    const dot = name.lastIndexOf(".");
    if (dot > 0) {
      const head = scope.find(name.slice(0, name.indexOf(".")));
      if (head && !isFn(head)) return this.field(this.id(name.slice(0, dot), scope, at), name.slice(dot + 1), at);
      const e = this.enums.get(name.slice(0, dot));
      if (e) {
        const f = e.find((x) => x.name === name.slice(dot + 1)) ?? this.wrong(`${name} is not known. Is it spelled right?`, at);
        return { ev: () => f.title, t: "str", fixed: true };
      }
      if (name.endsWith(".all") && Object.hasOwn(DRAWN, name.slice(0, dot))) {
        const sort = name.slice(0, dot);
        return { ev: () => born(r, new List(drawn(r, sort).a.slice())), ...listOf({ t: "obj", def: DRAWN[sort].def }), fixed: false };
      }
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
      case "ta.iii":
      case "ta.nvi":
      case "ta.pvi":
      case "ta.pvt":
      case "ta.wad":
      case "ta.wvad":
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
      case "second":
        return date((d) => d.getUTCSeconds());
      case "weekofyear":
        return date((d) => {
          const day = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() + 4 - (d.getUTCDay() || 7)));
          return Math.ceil(((day.getTime() - Date.UTC(day.getUTCFullYear(), 0, 1)) / 86_400_000 + 1) / 7);
        });
      case "time_tradingday":
        return num(() => Math.floor(s.t[r.i] / 86_400_000) * 86_400_000);
      case "last_bar_time":
        return num(() => s.t[s.n - 1]);
      case "session.ismarket":
      case "session.isfirstbar":
      case "session.islastbar":
      case "chart.is_standard":
        return is(!name.endsWith("bar"), "bool");
      case "session.ispremarket":
      case "session.ispostmarket":
      case "chart.is_heikinashi":
      case "chart.is_renko":
        return is(false, "bool");
      case "chart.fg_color":
        return is(COLORS.black, "color");
      case "chart.bg_color":
        return is(COLORS.white, "color");
      case "chart.left_visible_bar_time":
        return num(() => s.t[0]);
      case "chart.right_visible_bar_time":
        return num(() => s.t[s.n - 1]);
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
      case "syminfo.prefix":
        return is(this.around.market ? this.around.market.source.toUpperCase() : "", "str");
      case "syminfo.basecurrency":
        return is(this.around.market ? baseOf(this.around.market) : this.symbol, "str");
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
        return is(minutes >= 43_200 ? "M" : minutes >= 10_080 ? "W" : minutes >= 1440 ? "D" : String(minutes), "str");
      case "timeframe.multiplier":
        return is(minutes >= 1440 ? minutes / 1440 : minutes, "num");
      case "timeframe.isintraday":
        return is(minutes < 1440, "bool");
      case "timeframe.isminutes":
        return is(minutes < 1440, "bool");
      case "timeframe.main_period":
        return is(minutes >= 1440 ? "D" : String(minutes), "str");
      case "timeframe.isticks":
        return is(false, "bool");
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
      case "strategy.max_drawdown":
        return num(() => (this.broker?.maxFall ?? 0) * this.start);
      case "strategy.max_drawdown_percent":
        return num(() => (this.broker?.maxFall ?? 0) * 100);
      case "strategy.netprofit_percent":
        return num(() => (this.broker ? (this.broker.cash / this.start - 1) * 100 : 0));
      case "strategy.avg_trade":
        return num(() => (this.broker?.trades ? (this.broker.cash - this.start) / this.broker.trades : NaN));
      case "strategy.eventrades":
        return is(0, "num");
      case "strategy.position_entry_name":
        return { ev: () => this.broker?.lots[0]?.id ?? "", t: "str", fixed: false };
      case "strategy.account_currency":
        return is("USD", "str");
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
    this.wrong(`${name} is not known. Is it spelled right?`, at);
  }

  // ── lists, objects, drawings ──

  /** A field of an object. */
  private field(n: Node, name: string, at: At): Node {
    const k = n.def?.index.get(name);
    if (n.t !== "obj" || k === undefined) this.wrong(n.def ? `${n.def.name} has no field ${name}.` : `There is nothing called ${name} in this value.`, at);
    const f = n.ev;
    return {
      ...kind(n.def!.fields[k].kind),
      fixed: false,
      ev: () => {
        const o = f();
        return o instanceof Obj ? o.f[k] : NaN;
      },
    };
  }

  private put(s: Extract<Stmt, { k: "put" }>, scope: Scope): Node {
    const { r } = this;
    const of = this.expr(s.of, scope);
    const was = this.field(of, s.name, s);
    const k = of.def!.index.get(s.name)!;
    const v = this.expr(s.v, scope);
    const f = s.op ? this.sum(s.op) : null;
    const words = was.t === "str";
    return {
      ...kind(was),
      fixed: false,
      ev: () => {
        const o = of.ev();
        if (!(o instanceof Obj)) return this.wrong("There is no object here yet, so nothing can be written into it.", s);
        const x = v.ev();
        r.touch(o);
        return (o.f[k] = !f ? x : words ? `${this.write(o.f[k])}${this.write(x)}` : f(o.f[k] as number, x as number));
      },
    };
  }

  private make(def: Def, args: AstArg[], scope: Scope, at: At): Node {
    const { r } = this;
    const given = this.place(args, def.fields.map((f) => `${f.name}?`), `${def.name}.new`, at);
    const evs = def.fields.map((_, k) => {
      const or = def.source?.[k].or as Expr | null;
      return given[k] ? this.expr(given[k]!, scope).ev : or ? this.expr(or, new Scope(null, false)).ev : null;
    });
    return {
      t: "obj",
      def,
      fixed: false,
      ev: () => {
        r.spend(1, at);
        return born(r, new Obj(def, evs.map((f) => (f ? f() : NaN))));
      },
    };
  }

  /** Of several functions with one name the one made for these values. */
  private fitting(fn: Fn, given: AstArg[], scope: Scope): [Fn, AstArg[]] {
    if (!fn.more) return [fn, given];
    const nodes = given.map((a) => this.expr(a.v, scope));
    const args = given.map((a, k): AstArg => ({ name: a.name, v: { k: "done", of: a.v.k === "done" ? a.v.of : a.v, by: this, node: nodes[k], line: a.v.line, col: a.v.col } }));
    const all: Fn[] = [];
    for (let f: Fn | undefined = fn; f; f = f.more) all.push(f);
    const fits = (f: Fn) =>
      args.length <= f.params.length &&
      f.params.every((p, k) => {
        const i = args.findIndex((a, j) => (a.name ? a.name === p.name : j === k));
        if (i < 0) return !!p.or;
        if (!p.type || nodes[i].t === "none") return true;
        const want = this.typed(p.type);
        return want.t === nodes[i].t && (!want.def || want.def === nodes[i].def) && (!want.of || !nodes[i].of || want.of.t === nodes[i].of!.t);
      });
    return [all.reverse().find(fits) ?? fn, args];
  }

  /** `value.name(...)`: something the value can do, or a method of the script. */
  private method(of: Expr, name: string, args: AstArg[], scope: Scope, at: At): Node {
    const n = this.expr(of, scope);
    const first: AstArg = { v: { k: "done", of, by: this, node: n, line: at.line, col: at.col } };
    const own = scope.find(name);
    if (own && isFn(own)) {
      const [fn, list] = this.fitting(own, [first, ...args], scope);
      const type = fn.params[0]?.type;
      if (fn.method && (!type || (this.typed(type).t === n.t && this.typed(type).def === n.def))) return this.own(name, fn, list, scope, at);
    }
    if (n.t === "obj" && this.types.get(n.def!.name) === n.def) {
      if (name !== "copy") this.wrong(`${n.def!.name} has no method ${name}.`, at);
      const { r } = this;
      return {
        ...kind(n),
        fixed: false,
        ev: () => {
          const o = n.ev();
          return o instanceof Obj ? born(r, new Obj(o.def, o.f.slice())) : NaN;
        },
      };
    }
    const space = n.t === "list" ? "array" : n.t === "map" ? "map" : n.t === "grid" ? "matrix" : n.t === "obj" ? n.def!.name : "";
    if (!space) this.wrong(`${name} cannot be called on this value.`, at);
    return this.thing(space, name, [first, ...args], scope, at);
  }

  /** The values of a call, worked out one after the other into one place. */
  private filled(nodes: (Node | null)[]): () => Value[] {
    const v = nodes.map(() => undefined as unknown as Value);
    const evs = nodes.map((n) => n?.ev);
    return () => {
      for (let k = 0; k < evs.length; k++) if (evs[k]) v[k] = evs[k]!();
      return v;
    };
  }

  /** array., map., matrix., line., label. and so on. */
  private thing(space: string, verb: string, args: AstArg[], scope: Scope, at: At, types?: TypeName[]): Node {
    const { r } = this;
    const name = `${space}.${verb}`;
    const nodes = (names: string[]) => this.place(args, names, name, at).map((e) => (e ? this.expr(e, scope) : null));
    const table = space === "array" ? ARRAY : space === "map" ? MAP : space === "matrix" ? MATRIX : null;
    if (table) {
      if (verb === "from" && space === "array") {
        const list = args.map((a) => this.expr(a.v, scope));
        const of = list.find((n) => n.t !== "none") ?? { t: "num" as const };
        return { ...listOf(kind(of)), fixed: false, ev: () => born(r, new List(list.map((n) => n.ev()))) };
      }
      const made = /^new(?:_(\w+))?$/.exec(verb);
      if (made) {
        const of = types?.map((x) => this.typed(x)) ?? [];
        const old = made[1] ? this.typed({ n: made[1], of: [], line: at.line, col: at.col }) : null;
        if (space === "map") return { t: "map", key: of[0] ?? { t: "str" }, of: of[1] ?? { t: "num" }, fixed: false, ev: () => born(r, new Dict()) };
        if (space === "matrix") {
          const [a, b, x] = nodes(["rows?", "columns?", "initial_value?"]);
          return {
            t: "grid",
            of: of[0] ?? (x ? kind(x) : { t: "num" }),
            fixed: false,
            ev: () => {
              const [rows, cols] = [Number(a?.ev() ?? 0), Number(b?.ev() ?? 0)];
              full(rows * cols, at);
              r.spend(rows * cols, at);
              return born(r, new Grid(rows, cols, Array<Value>(rows * cols).fill(x ? x.ev() : NaN)));
            },
          };
        }
        const [n, x] = nodes(["size?", "initial_value?"]);
        return {
          ...listOf(old ?? of[0] ?? (x ? kind(x) : { t: "num" })),
          fixed: false,
          ev: () => {
            const size = n ? Math.max(0, Math.trunc(n.ev() as number)) || 0 : 0;
            full(size, at);
            r.spend(size + 1, at);
            return born(r, new List(Array<Value>(size).fill(x ? x.ev() : NaN)));
          },
        };
      }
      const op: Op | undefined = Object.hasOwn(table, verb) ? table[verb] : undefined;
      if (!op) this.wrong(`The function ${name} is not known here.`, at);
      const list = nodes(op.a);
      const want = space === "array" ? "list" : space === "map" ? "map" : "grid";
      if (list[0]!.t !== want) this.wrong(`${name} needs ${space === "array" ? "a list" : space === "map" ? "a map" : "a matrix"} as its first value.`, at);
      const get = this.filled(list);
      return { ...op.out(list), int: op.int, fixed: false, ev: () => op.f(r, at, get()) };
    }
    if (space === "chart.point") {
      const names = { new: ["time", "index", "price"], from_index: ["index", "price"], from_time: ["time", "price"], now: ["price?"], copy: ["id"] }[verb];
      if (!names) this.wrong(`The function ${name} is not known here.`, at);
      const get = this.filled(nodes(names));
      const f = (v: Value[]): Value[] => (verb === "new" ? [v[0], v[1], v[2]] : verb === "from_index" ? [NaN, v[0], v[1]] : verb === "from_time" ? [v[0], NaN, v[1]] : verb === "copy" ? (v[0] instanceof Obj ? v[0].f.slice() : [NaN, NaN, NaN]) : [r.s.t[r.i], r.i, v[0] ?? r.s.c[r.i]]);
      return { t: "obj", def: POINT, fixed: false, ev: () => born(r, new Obj(POINT, f(get()))) };
    }
    return this.drawing(space, verb, args, nodes, at, scope);
  }

  private drawing(space: string, verb: string, args: AstArg[], nodes: (names: string[]) => (Node | null)[], at: At, scope: Scope): Node {
    const { r } = this;
    const made: Made = DRAWN[space];
    const { def } = made;
    const obj: Kind = { t: "obj", def };
    const none = { t: "none" as const, fixed: false };
    const bare = (n: string) => n.replace("?", "");
    this.draws = true;
    if (verb === "new") {
      let names = made.make[0];
      if (made.make[1]) {
        const point = args.some((a) => a.name && names.every((n) => bare(n) !== a.name) && made.make[1].some((n) => n === `@${a.name}`));
        if (point || (args[0] && !args[0].name && this.expr(args[0].v, scope).def === POINT)) names = made.make[1];
      }
      const list = nodes(names.map((n) => n.replace("@", "")));
      const get = this.filled(list);
      const to = names.map((n) => def.index.get(bare(n)) ?? -1);
      const most = this.most1[space];
      return {
        ...obj,
        fixed: false,
        ev: () => {
          r.spend(20, at);
          const v = get();
          const x = new Obj(def, made.start.slice());
          for (let k = 0; k < to.length; k++) if (list[k] && to[k] >= 0) x.f[to[k]] = v[k];
          born(r, x);
          names.forEach((n, k) => n.startsWith("@") && putPoint(r, x, n, v[k]));
          return add(r, x, most);
        },
      };
    }
    if (verb === "delete") {
      const x = nodes(["id"])[0]!;
      return { ...none, ev: () => (remove(r, x.ev()), NaN) };
    }
    if (verb === "copy") {
      const x = nodes(["id"])[0]!;
      return {
        ...obj,
        fixed: false,
        ev: () => {
          const o = x.ev();
          return o instanceof Obj ? add(r, new Obj(def, o.f.slice()), this.most1[space]) : NaN;
        },
      };
    }
    if (space === "table" && /^(cell|clear|merge_cells)/.test(verb)) return this.cells(verb, nodes, at);
    if (verb === "get_price") {
      const get = this.filled(nodes(["id", "x"]));
      return {
        t: "num",
        fixed: false,
        ev: () => {
          const [o, x] = get();
          if (!(o instanceof Obj)) return NaN;
          const [x1, y1, x2, y2] = o.f as number[];
          return x1 === x2 ? y1 : y1 + ((y2 - y1) * ((x as number) - x1)) / (x2 - x1);
        },
      };
    }
    const what = verb.slice(4);
    if (verb.startsWith("get_") && def.index.has(what)) return this.field(nodes(["id"])[0]!, what, at);
    if (verb.startsWith("set_")) {
      const fields = Object.hasOwn(made.set, what) ? made.set[what] : def.index.has(what) ? [what] : null;
      if (fields) {
        const get = this.filled(nodes(["id", ...fields.map((n) => bare(n).replace("@", ""))]));
        return {
          ...none,
          ev: () => {
            const v = get();
            fields.forEach((n, k) => (Object.hasOwn(POINTS, n) ? putPoint(r, v[0], n, v[k + 1]) : put(r, v[0], n, v[k + 1])));
            return NaN;
          },
        };
      }
      if (/font|wrap|format/.test(what)) return { ...none, ev: () => NaN };
    }
    this.wrong(`The function ${space}.${verb} is not known here.`, at);
  }

  private cells(verb: string, nodes: (names: string[]) => (Node | null)[], at: At): Node {
    const { r } = this;
    const none = { t: "none" as const, fixed: false };
    if (verb === "merge_cells") {
      nodes(["table_id", "start_column", "start_row", "end_column", "end_row"]);
      this.note(at, "Cells of a table are not joined; the text stands in the first one.");
      return { ...none, ev: () => NaN };
    }
    const names = ["text", "width", "height", "text_color", "text_halign", "text_valign", "text_size", "bgcolor"];
    const one = /^cell_set_(\w+)$/.exec(verb)?.[1];
    if (one && !names.includes(one)) return { ...none, ev: () => NaN };
    const list = nodes(verb === "clear" ? ["table_id", "start_column?", "start_row?", "end_column?", "end_row?"] : ["table_id", "column", "row", ...(one ? [one] : [...names.map((n) => `${n}?`), "tooltip?", "text_font_family?", "text_formatting?"])]);
    const get = this.filled(list);
    return {
      ...none,
      ev: () => {
        r.spend(5, at);
        const v = get();
        const t = v[0];
        if (!(t instanceof Obj)) return NaN;
        r.touch(t);
        const d = cellsOf(r, t);
        r.touch(d);
        if (verb === "clear") {
          const [x, y] = [(v[1] as number) || 0, (v[2] as number) || 0];
          const [x1, y1] = [list[3] ? (v[3] as number) : Infinity, list[4] ? (v[4] as number) : Infinity];
          for (const k of [...d.m.keys()] as number[]) if (k % 1000 >= x && k % 1000 <= x1 && Math.floor(k / 1000) >= y && Math.floor(k / 1000) <= y1) d.m.delete(k);
          return NaN;
        }
        const key = cellKey(v[1], v[2]);
        full(d.m.size, at);
        const was = one ? d.m.get(key) : undefined;
        const f: Value[] = was instanceof Obj ? was.f.slice() : ["", 0, 0, NaN, "align_center", "align_center", "normal", NaN];
        if (one) f[names.indexOf(one)] = v[3];
        else names.forEach((_, k) => list[k + 3] && (f[k] = v[k + 3]));
        d.m.set(key, born(r, new Obj(CELL, f)));
        return NaN;
      },
    };
  }

  /** `for x in list`, `for [i, x] in list`, `for [key, value] in map`. */
  private each(e: Extract<Expr, { k: "each" }>, scope: Scope): Node {
    const { r } = this;
    const of = this.expr(e.of, scope);
    if (of.t !== "list" && of.t !== "map" && of.t !== "grid") this.wrong("After in belongs a list, a map or a matrix.", e);
    const inner = new Scope(scope, false);
    const item: Kind = of.t === "grid" ? listOf(of.of ?? { t: "num" }) : (of.of ?? { t: "num" });
    const pair = e.names.length === 2;
    const a = pair && e.names[0] !== "_" ? this.slot(e.names[0], of.t === "map" ? (of.key ?? { t: "str" }) : { t: "num" }, false, inner, e, of.t !== "map") : null;
    const last = e.names[e.names.length - 1];
    const b = last === "_" ? null : this.slot(last, of.t === "map" && !pair ? (of.key ?? { t: "str" }) : item, false, inner, e);
    this.loops++;
    const body = this.block(e.body, inner);
    this.loops--;
    return {
      ...kind(body),
      items: body.items,
      fixed: false,
      ev: () => {
        const x = of.ev();
        let out: Value = NaN;
        const pairs = x instanceof Dict ? [...x.m] : null;
        const size = () => (x instanceof List ? x.a.length : x instanceof Grid ? x.rows : (pairs?.length ?? 0));
        for (let k = 0; k < size(); k++) {
          r.spend(5, e);
          if (a) a.v = pairs ? pairs[k][0] : k;
          if (b) b.v = pairs ? pairs[k][pair ? 1 : 0] : x instanceof Grid ? born(r, new List(x.a.slice(k * x.cols, (k + 1) * x.cols))) : (x as List).a[k];
          try {
            out = body.ev();
          } catch (y) {
            if (y === BREAK) break;
            if (y !== NEXT) throw y;
          }
        }
        return out;
      },
    };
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
      if (n.t === "str" || !(simple(n))) this.wrong(`${name} needs a number here.`, e);
      const bool = spec.a[k][1] === "bool";
      const num: Num = bool ? () => (this.yes(n.ev()) ? 1 : 0) : (n.ev as Num);
      return { src: (): Src => srcOf(r, num, n.price), num, fixed: n.fixed, given: true };
    });
    const ev = spec.make(r, at, list);
    return { ev, t: spec.many ? "tuple" : spec.bool ? "bool" : "num", items: spec.many ? Array<Kind>(spec.many).fill({ t: "num" }) : undefined, fixed: false };
  }

  private own(name: string, fn: Fn, args: AstArg[], scope: Scope, at: At): Node {
    if (this.calls.includes(fn)) this.wrong(`${name} calls itself, which is not possible here.`, at);
    if (this.calls.length > 20) this.wrong("Too many functions inside each other.", at);
    const given = this.place(args, fn.params.map((p) => (p.or ? `${p.name}?` : p.name)), name, at);
    const inner = new Scope(fn.scope, true);
    const sets = fn.params.map((p, k) => {
      let n = given[k] ? this.expr(given[k]!, scope) : this.expr(p.or!, fn.scope);
      if (p.type && n.t === "none") n = { ...n, ...this.typed(p.type) };
      return this.param(p.name, n, inner, at);
    });
    // Every place that calls a function gets its own copy, with a memory of its own.
    this.calls.push(fn);
    const { loops, frame } = this;
    this.loops = 0;
    this.frame = { list: fn.body, k: 0, fn, given, up: { ...frame } };
    const body = this.block(fn.body, inner, true);
    this.loops = loops;
    this.frame = frame;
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
    if (own && isFn(own)) return this.own(name, ...this.fitting(own, args, scope), scope, at);
    const nothing: Node = { ev: () => NaN, t: "none", fixed: false };
    const dot = name.lastIndexOf(".");
    const [space, verb] = dot > 0 ? [name.slice(0, dot), name.slice(dot + 1)] : ["", name];
    if (space) {
      if (space.endsWith(".all")) return this.method({ k: "id", name: space, line: at.line, col: at.col }, verb, args, scope, at);
      const head = scope.find(name.slice(0, name.indexOf(".")));
      if (head && !isFn(head)) return this.method({ k: "id", name: space, line: at.line, col: at.col }, verb, args, scope, at);
      const def = this.types.get(space);
      if (def && verb === "new") return this.make(def, args, scope, at);
      if (def && verb === "copy") return this.method(args[0]?.v ?? this.wrong("copy needs an object.", at), "copy", [], scope, at);
      if (/^(array|map|matrix|chart\.point)$/.test(space) || Object.hasOwn(DRAWN, space)) return this.thing(space, verb, args, scope, at, (at as { types?: TypeName[] }).types);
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
    if (name.startsWith("str.") && Object.hasOwn(TEXT, name.slice(4))) {
      const op = TEXT[name.slice(4)];
      const list = get(op.a).nodes;
      const all = this.filled(list);
      return { ...op.out(list), int: op.int, fixed: false, ev: () => op.f(r, at, all()) };
    }
    const f = name.startsWith("ta.") ? name.slice(3) : this.tree.version < 5 && name !== "max" && name !== "min" ? name : "";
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
          ...either(nodes[0]!, nodes[1]),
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
          ...either(a, b),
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
      case "color.r":
      case "color.g":
      case "color.b":
      case "color.t": {
        const c = get(["color"]).nodes[0]!.ev as Num;
        const by = { r: 16777216, g: 65536, b: 256, t: 1 }[name[6]]!;
        return { ev: () => { const x = Math.floor(c() / by) % 256; return by === 1 ? 100 - Math.round((x / 255) * 100) : x; }, t: "num", fixed: false, int: true };
      }
      case "math.random": {
        // The same row every time, so a chart does not change by itself.
        const { nodes } = get(["min?", "max?", "seed?"]);
        const [a, b, c] = nodes.map((n) => n?.ev as Num | undefined);
        const own = at.line * 1000 + at.col;
        return { ev: () => { const x = Math.sin((r.i + 1) * 12.9898 + (c?.() ?? own) * 78.233) * 43758.5453; const lo = a?.() ?? 0; return lo + (x - Math.floor(x)) * ((b?.() ?? 1) - lo); }, t: "num", fixed: false };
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
      case "tonumber":
      case "str.tonumber": {
        const x = get(["string"]).nodes[0]!.ev;
        return { ev: () => (/^\s*[-+]?[\d.]+(e[-+]?\d+)?\s*$/i.test(String(x())) ? Number(x()) : NaN), t: "num", fixed: false };
      }
      case "str.format_time": {
        const { nodes } = get(["time", "format?", "timezone?"]);
        const [t, f] = nodes.map((n) => n?.ev);
        if (nodes[2]) this.note(at, "Hours and days are counted in UTC; the time zone in the script is left out.");
        return { ev: () => clock(t!() as number, f ? String(f()) : "yyyy-MM-dd'T'HH:mm:ssZ"), t: "str", fixed: false };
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
      case "fill":
      case "barcolor":
      case "plotcandle":
      case "plotbar":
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
    if (name === "request.security" || name === "security") return this.security(args, scope, at);
    if (name === "request.security_lower_tf") this.wrong("Candles inside a candle (request.security_lower_tf) are not available here.", at);
    if (name.startsWith("request.")) this.wrong(`Data beyond prices (${name}) is not available here.`, at);
    if (name === "ticker.new" || name === "tickerid") {
      const { nodes } = get(["prefix", "ticker", "session?", "adjustment?", "backadjustment?", "settlement_as_close?"]);
      const [a, b] = nodes.map((n) => n?.ev);
      return { ev: () => (a!() ? `${String(a!())}:${String(b!())}` : String(b!())), t: "str", fixed: nodes.every((n) => !n || n.fixed) };
    }
    if (name === "ticker.heikinashi" || name === "heikinashi") {
      const n = get(["symbol"]).nodes[0]!;
      return { ev: () => SMOOTH + String(n.ev()), t: "str", fixed: n.fixed };
    }
    if (name === "ticker.modify" || name === "ticker.standard" || name === "ticker.inherit") {
      const n = get([name === "ticker.inherit" ? "from_tickerid" : "tickerid", "a?", "b?", "c?"]).nodes;
      const x = (name === "ticker.inherit" ? n[1] : n[0])!;
      return { ev: () => String(x.ev()).replace(SMOOTH, ""), t: "str", fixed: x.fixed };
    }
    if (name === "timeframe.in_seconds") {
      const n = get(["timeframe?"]).nodes[0];
      return { ev: () => (n && n.ev() !== "" ? (lengthOf(String(n.ev()))?.ms ?? NaN) : r.tfMs) / 1000, t: "num", fixed: !n || n.fixed, int: true };
    }
    if (name === "timeframe.from_seconds") {
      const n = get(["seconds"]).nodes[0]!;
      const text = (s: number) => (s >= 86_400 ? `${Math.round(s / 86_400)}D` : String(Math.max(1, Math.round(s / 60)))).replace(/^1D$/, "D");
      return { ev: () => text(n.ev() as number), t: "str", fixed: n.fixed };
    }
    this.wrong(`The function ${name} is not known here.`, at);
  }

  /** request.security: the same lines once more, on candles of another length or market. */
  private security(args: AstArg[], scope: Scope, at: At): Node {
    const r = this.r;
    const list = this.place(args, ["symbol", "timeframe", "expression", "gaps?", "lookahead?", "ignore_invalid_symbol?", "currency?", "calc_bars_count?"], "request.security", at);
    const [symbol, tf, , gaps, ahead, lax] = list.map((e, k) => (e && k !== 2 ? this.expr(e, scope) : null));
    const e = list[2]!;
    const now = (n: Node | null | undefined, k: number, or: Value): Value => {
      if (!n || n.t === "none") return or;
      if (!n.fixed) this.wrong("Market and candle length of request.security must not change from candle to candle.", list[k]!);
      return n.ev();
    };
    // Version 4 had other names for the two.
    const name = String(now(symbol, 0, this.symbol));
    const smooth = name.startsWith(SMOOTH);
    const bare = smooth ? name.slice(SMOOTH.length) : name;
    const mine = !bare || bare === this.symbol || bare === this.ticker();
    const found = mine ? null : marketOf(bare);
    if (!mine && !found) {
      if (now(lax, 5, false) === true) {
        const n = this.expr(e, scope);
        return { ev: () => (n.items ? n.items.map(() => NaN) : NaN), ...kind(n), items: n.items, fixed: false };
      }
      this.wrong(`${bare} is not among the markets a script can read here.`, list[0]!);
    }
    const market = found?.market ?? this.around.market;
    if (found?.like) this.note(at, `${bare} is read as ${marketLabel(found.market)}.`);
    const text = String(now(tf, 1, ""));
    const len = lengthOf(text || (r.tfMs >= 86_400_000 ? `${r.tfMs / 86_400_000}D` : String(r.tfMs / 60_000)));
    if (!len) this.wrong(`${text} is not a candle length. Minutes are written as "15" or "240", days, weeks and months as "D", "W" and "M".`, list[1]!);
    if (len.ms < r.tfMs) this.wrong("The script asks for shorter candles than the chart shows. Choose shorter candles over the chart.", list[1]!);
    const own = !market || (!!this.around.market && market.source === this.around.market.source && market.symbol === this.around.market.symbol);
    if (own && len.ms === r.tfMs && !smooth) return { ...this.expr(e, scope), fixed: false };
    if (++this.shared.inner > MOST_INNER) this.wrong(`A script can read up to ${MOST_INNER} other candle series.`, at);

    let o = null;
    if (market) {
      const want: Want = { key: wantKey(market, len, smooth), market, len, smooth, at: { line: at.line, col: at.col } };
      if (!this.shared.wants.some((w) => w.key === want.key)) this.shared.wants.push(want);
      o = this.around.others?.(want) ?? null;
    }
    if (!o) this.shared.waits = true;
    const before3 = this.tree.version < 3;
    const forward = now(ahead, 4, before3 ? "lookahead_on" : "") === "lookahead_on" || now(ahead, 4, "") === true;
    if (forward) this.note(at, "Looking ahead shows only what was known at that moment, so it can differ from the original.");
    const from = o ?? { s: new BarSeries(1), end: new Float64Array(1), done: 0 };
    const run = new Run(forward ? copyOf(from.s) : from.s, len.ms);
    run.again = forward;
    const sub = new Compiler(this.tree, run, this.values, own ? this.symbol : marketLabel(market!), { ...this.around, market }, this.shared, true);
    const got = sub.lines(e, this.frame, at);
    run.settle();
    const gap = now(gaps, 3, "");
    const empty: Value = got.items ? got.items.map(() => NaN) : NaN;
    const ev = follow(r, from, { run, step: got.step }, forward, gap === "gaps_on" || gap === true, own && !smooth);
    return {
      ...got.k,
      items: got.items,
      fixed: false,
      ev: () => {
        const v = ev();
        return got.items && !Array.isArray(v) ? empty : v;
      },
    };
  }

  /** `e` with only the lines it needs, for candles of its own. */
  private lines(e: Expr, frame: Frame, at: At): { step: (k: number) => Value; k: Kind; items?: Kind[] } {
    const need = new Set<string>();
    namesIn(e, need);
    // From the innermost call outwards: what it needs, and what that needs in turn.
    const frames: { f: Frame; pick: number[] }[] = [];
    for (let f: Frame | undefined = frame; f; f = f.up) {
      const picked = new Set<number>();
      for (let size = -1; size !== picked.size; ) {
        size = picked.size;
        for (let i = f.k - 1; i >= 0; i--) {
          const s = f.list[i];
          if (picked.has(i) || ![...setBy(s, true)].some((n) => need.has(n) && this.given.has(n))) continue;
          picked.add(i);
          namesIn(s, need);
        }
      }
      for (let i = f.k; i < f.list.length; i++) {
        const s = f.list[i];
        if (s.k !== "fn" && s.k !== "let" && [...setBy(s, false)].some((n) => need.has(n) && this.given.has(n))) this.wrong("A value inside request.security is changed again further down. Put its calculation into a function.", at);
      }
      f.fn?.params.forEach((p, k) => {
        if (need.has(p.name)) namesIn(f.given?.[k] ?? p.or, need);
      });
      frames.push({ f, pick: [...picked].sort((a, b) => a - b) });
    }
    frames.reverse();
    const evs: Ev[] = [];
    const top = new Scope(null, false);
    let scope = top;
    for (const { f, pick } of frames) {
      if (f.fn) {
        const inner = new Scope(top, true);
        f.fn.params.forEach((p, k) => {
          if (!need.has(p.name)) return;
          const g = f.given?.[k];
          let n = g ? this.expr(g, scope) : this.expr(p.or!, top);
          if (p.type && n.t === "none") n = { ...n, ...this.typed(p.type) };
          evs.push(this.param(p.name, n, inner, at));
        });
        scope = inner;
      }
      this.frame = { ...f };
      for (const i of pick) {
        this.frame.k = i;
        const n = this.stmt(f.list[i], scope);
        if (n) evs.push(n.ev);
      }
      this.frame.k = f.k;
    }
    const last = this.expr(e, scope);
    const { r } = this;
    return {
      k: kind(last),
      items: last.items,
      step: (k) => {
        r.begin(k);
        for (const f of evs) f();
        const v = last.ev();
        r.end();
        return v;
      },
    };
  }

  private param(name: string, n: Node, scope: Scope, at: At): Ev {
    const slot = this.slot(name, n, false, scope, at, n.int);
    if ((n.fixed || n.price || n.line !== undefined) && !this.changing.has(name)) (slot as Slot & { same?: Node }).same = n;
    return () => (slot.v = n.ev());
  }

  /** How scripts write the market of the chart. */
  private ticker(): string {
    return this.around.market ? tickerOf(this.around.market) : this.symbol;
  }

  private head(strategy: boolean, get: Getter, nothing: Node, at: At): Node {
    if (this.declared) this.wrong("A script says only once what it is.", at);
    this.declared = true;
    this.strategy = strategy;
    const { now } = get(["title", "shorttitle?", "overlay?", "format?", "precision?", "pyramiding?", "default_qty_type?", "default_qty_value?", "initial_capital?", "max_lines_count?", "max_labels_count?", "max_boxes_count?", "max_polylines_count?"]);
    ["line", "label", "box", "polyline"].forEach((k, i) => (this.most1[k] = Math.min(500, Math.max(1, now<number>(9 + i, 50) || 50))));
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
    const place = `${at.line}:${at.col}`;
    const seen = this.within ? this.shared.inputs.get(place) : undefined;
    if (seen) return "node" in seen ? seen.node : this.id(seen.source, new Scope(null, false), at);
    const n = this.setting(kind, args, scope, at);
    if (n.fixed) this.shared.inputs.set(place, { node: n });
    return n;
  }
  private setting(kind: string, args: AstArg[], scope: Scope, at: At): Node {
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
      if (first.k === "id") this.shared.inputs.set(`${at.line}:${at.col}`, { source: pick });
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
    if (this.within) return nothing;
    if (this.calls.length || this.loops) this.wrong(`${name} belongs at the left edge, not into a function or loop.`, at);
    /** One number per candle, or one for all. */
    const each: Ev[] = [];
    const column = (n: Node | null | undefined, move = 0): number | Float64Array => {
      if (!n || n.t === "none") return NaN;
      if (n.fixed) return n.ev() as number;
      const v = r.col(at);
      each.push(() => (r.i + move >= 0 && r.i + move < v.length ? (v[r.i + move] = n.ev() as number) : NaN));
      return v;
    };
    const all: Node = {
      ...nothing,
      ev: () => {
        for (const f of each) f();
        return NaN;
      },
    };
    if (name === "fill") {
      // With two values and two colours the original paints from one to the other.
      const fade = args5(get);
      const { nodes } = get(fade ? ["plot1", "plot2", "top_value", "bottom_value", "top_color", "bottom_color", "title?", "display?", "fillgaps?"] : ["plot1", "plot2", "color?", "title?", "editable?", "show_last?", "fillgaps?", "display?"]);
      const [a, b] = nodes;
      if (a?.line === undefined || b?.line === undefined) this.wrong("fill needs two lines that come from plot or hline, each with a name of its own.", at);
      if (fade) this.note(at, "A filling that fades from one colour to another is drawn in one colour.");
      if (this.between.length < MOST_PLOTS) this.between.push({ a: a.line, b: b.line, color: column(nodes[fade ? 4 : 2]) });
      return all;
    }
    if (name === "barcolor") {
      const { nodes } = get(["color", "offset?", "editable?", "show_last?", "title?", "display?"]);
      const v = this.tint ?? (this.tint = r.col(at));
      const c = nodes[0]!.ev as Num;
      const move = nodes[1]?.fixed ? Math.trunc(nodes[1].ev() as number) : 0;
      return {
        ...nothing,
        ev: () => {
          const x = c();
          const k = r.i + move;
          if (k >= 0 && k < v.length) v[k] = x;
          return NaN;
        },
      };
    }
    if (name === "plotcandle" || name === "plotbar") {
      const { nodes } = get(["open", "high", "low", "close", "title?", "color?", ...(name === "plotcandle" ? ["wickcolor?"] : []), "editable?", "show_last?", "bordercolor?", "display?"]);
      const [o, h, l, c] = nodes.slice(0, 4).map((n) => {
        const v = column(n);
        return typeof v === "number" ? r.col(at).fill(v) : v;
      });
      if (this.candles.length < 8) this.candles.push({ o, h, l, c, color: column(nodes[5]), wick: name === "plotcandle" ? column(nodes[6]) : NaN, thin: name === "plotbar" });
      return all;
    }
    if (name === "hline") {
      const { now } = get(["price", "title?", "color?"]);
      const p = now<number>(0, NaN);
      if (!Number.isNaN(p) && this.levels.length < 20) this.levels.push({ p, title: String(now(1, "")), color: now<number>(2, NaN) });
      return { ...nothing, line: p };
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
    const unseen = nodes[shown]?.fixed && nodes[shown]!.ev() === "none";
    if (unseen && name !== "plot") return nothing;
    if (this.plots.length >= MOST_PLOTS) this.wrong(`A script can draw up to ${MOST_PLOTS} lines.`, at);
    if (x.t === "str" || !simple(x)) this.wrong(`${name} needs a number.`, at);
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
    // Not shown, but something may be filled up to it.
    if (!unseen) this.plots.push(p);
    const move = Math.trunc(nodes[name === "plot" ? 7 : name === "bgcolor" ? 1 : 5]?.fixed ? Number(nodes[name === "plot" ? 7 : name === "bgcolor" ? 1 : 5]!.ev()) || 0 : 0);
    const f = x.ev;
    const at0 = shape && p.place !== "absolute";
    const cols = color instanceof Float64Array ? color : null;
    const c = paint?.ev as Num;
    return {
      t: "none",
      fixed: false,
      line: name === "plot" ? v : undefined,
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
    // strategy.closedtrades.profit(0) and the like: one finished or open trade.
    const one = /^(closed|open)trades\.(\w+)$/.exec(name);
    if (one) {
      const k = get(["trade_num"]).nodes[0]!.ev as Num;
      const f = LOOK[one[2]];
      if (!f) this.wrong(`strategy.${name} is not known here.`, at);
      const text = one[2].endsWith("_id");
      return {
        t: text ? "str" : "num",
        fixed: false,
        ev: () => {
          const b = this.broker;
          const x = b && (one[1] === "closed" ? b.closed(k()) : b.running(k(), r.i));
          return x ? f(x) : text ? "" : NaN;
        },
      };
    }
    if (name === "convert_to_account" || name === "convert_to_symbol") return { ...get(["value"]).nodes[0]!, fixed: false };
    if (name === "default_entry_qty") {
      const p = get(["fill_price"]).nodes[0]!.ev as Num;
      return { t: "num", fixed: false, ev: () => this.broker?.usual(p()) ?? NaN };
    }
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

/** What a script can ask about a single trade. */
const LOOK: Record<string, (x: TradeLook) => Value> = {
  profit: (x) => x.profit,
  profit_percent: (x) => x.percent,
  entry_price: (x) => x.inAt,
  exit_price: (x) => x.outAt,
  entry_bar_index: (x) => x.from,
  exit_bar_index: (x) => x.to,
  entry_time: (x) => x.fromTime,
  exit_time: (x) => x.toTime,
  entry_id: (x) => x.id,
  exit_id: (x) => x.out,
  size: (x) => x.size,
};

type Getter = (names: string[]) => { list: (Expr | undefined)[]; nodes: (Node | null)[]; now: <T extends Value>(k: number, or: T) => T };
const two = (n: number) => String(n).padStart(2, "0");
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]; // i18n: data
const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]; // i18n: data
/** A time as text, in the pattern of the script. */
function clock(t: number, form: string): string {
  const d = new Date(t);
  if (Number.isNaN(t)) return "NaN";
  const h = d.getUTCHours();
  const [mo, da] = [MONTHS[d.getUTCMonth()], DAYS[d.getUTCDay()]];
  const part = (p: string): string => {
    const n = { y: d.getUTCFullYear(), M: d.getUTCMonth() + 1, d: d.getUTCDate(), H: h, h: h % 12 || 12, m: d.getUTCMinutes(), s: d.getUTCSeconds() }[p[0]];
    if (p[0] === "y") return p.length === 2 ? String(n).slice(2) : String(n);
    if (p[0] === "M" && p.length > 2) return p.length > 3 ? mo : mo.slice(0, 3);
    if (p[0] === "E") return p.length > 3 ? da : da.slice(0, 3);
    if (p[0] === "a") return h < 12 ? "AM" : "PM";
    if (p[0] === "Z") return "+0000";
    return p.length > 1 ? two(n!) : String(n);
  };
  return form.slice(0, 80).replace(/'([^']*)'|y+|M+|d+|H+|h+|m+|s+|E+|a|Z/g, (p, q?: string) => (q !== undefined ? q : part(p)));
}

/** In front of the name of a market whose candles are smoothed (Heikin Ashi). */
const SMOOTH = "smooth ";
/** fill with six values has the first colour in fifth place or by name. */
const args5 = (get: Getter): boolean => {
  try {
    return get(["plot1", "plot2", "top_value", "bottom_value", "top_color", "bottom_color", "title?", "display?", "fillgaps?"]).nodes[4]?.t === "color";
  } catch (e) {
    if (e instanceof ScriptError) return false;
    throw e;
  }
};
const text = (v: Value | undefined) => (typeof v === "string" && v ? v : undefined);

/** Checks a script and prepares it for these candles. Throws a ScriptError with the line when something is wrong. */
export function compile(source: string | Tree, run: Run, values: InputValues = {}, symbol = "", around: Around = {}): Program {
  const tree = typeof source === "string" ? parse(source) : source;
  const shared: Shared = { wants: [], waits: false, inputs: new Map(), inner: 0 };
  const c = new Compiler(tree, run, values, symbol, around, shared);
  const evs = c.all();
  run.settle();
  if (!c.strategy && !c.plots.length && !c.levels.length && !c.candles.length && !c.tint && !c.draws) c.notes.push({ line: 1, text: "This script draws nothing yet. Add a line like plot(close)." });
  const n = evs.length;
  return {
    strategy: c.strategy,
    title: c.title,
    overlay: c.overlay,
    inputs: c.inputs,
    plots: c.plots,
    levels: c.levels,
    between: c.between,
    candles: c.candles,
    tint: c.tint,
    draws: c.draws,
    notes: c.notes,
    size: c.size,
    most: c.most,
    start: c.start,
    run,
    wants: shared.wants,
    waits: shared.waits,
    step: (i, broker) => {
      c.broker = broker;
      run.begin(i);
      for (let k = 0; k < n; k++) evs[k]();
      run.end();
    },
  };
}
