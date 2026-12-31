// What a script can do with lists (array), maps and tables of numbers
// (matrix). One line per function: its values, what it gives, how.

import { born, Dict, full, Grid, List, Thing } from "./heap";
import { ScriptError, type At } from "./parse";
import type { Kind, Run, Value } from "./run";

export interface Op {
  a: string[];
  out: (k: (Kind | null)[]) => Kind;
  f: (r: Run, at: At, v: Value[]) => Value;
  int?: boolean;
}

const NUM: Kind = { t: "num" };
const BOOL: Kind = { t: "bool" };
const STR: Kind = { t: "str" };
const NONE: Kind = { t: "none" };
export const listOf = (of: Kind): Kind => ({ t: "list", of });
const num = () => NUM;
const none = () => NONE;
const inner = (k: (Kind | null)[]) => k[0]!.of ?? NUM;
const given = (v: Value | undefined): v is Value => v !== undefined && v === v;

const stop = (text: string, at: At): never => {
  throw new ScriptError(text, { line: at.line, col: at.col });
};
const list = (v: Value, at: At): List => (v instanceof List ? v : stop("There is no list here yet. Make one first, for example with array.new<float>().", at));
const dict = (v: Value, at: At): Dict => (v instanceof Dict ? v : stop("There is no map here yet. Make one first, for example with map.new<string, float>().", at));
const grid = (v: Value, at: At): Grid => (v instanceof Grid ? v : stop("There is no matrix here yet. Make one first, for example with matrix.new<float>(2, 2, 0).", at));

/** A place in a list; counted from the end when below zero. */
const place = (l: List, v: Value, at: At, room = 0): number => {
  const n = l.a.length;
  let i = Math.trunc(v as number);
  if (i < 0) i += n + room;
  if (!(i >= 0 && i < n + room)) stop(`The list has ${n} values, and number ${String(v)} is not among them. Counting starts at 0.`, at);
  return i;
};
const numbers = (l: List): number[] => l.a.filter((x) => x === x && typeof x !== "string") as number[];
const total = (a: number[]) => a.reduce((t, x) => t + x, 0);
const mean = (a: number[]) => (a.length ? total(a) / a.length : NaN);
const spread = (a: number[], biased: Value | undefined) => {
  const m = mean(a);
  return a.reduce((t, x) => t + (x - m) ** 2, 0) / (a.length - (biased === false ? 1 : 0));
};
const up = (a: number, b: number) => a - b;
const share = (a: number[], p: number) => {
  const s = [...a].sort(up);
  // Between the two neighbours, counted as the original does.
  const k = Math.min(s.length - 1, Math.max(0, (p / 100) * s.length - 0.5));
  const i = Math.floor(k);
  return s.length ? s[i] + (k - i) * ((s[i + 1] ?? s[i]) - s[i]) : NaN;
};
const order = (down: boolean) => {
  const by = (x: Value, y: Value) => (x !== x ? 1 : y !== y ? -1 : x < y ? -1 : x > y ? 1 : 0);
  return (x: Value, y: Value) => (down ? by(y, x) : by(x, y));
};

/** Over the numbers of a list. */
const same = (k: (Kind | null)[]): Kind => k[0]!;
const over = (f: (a: number[], v: Value[]) => number, more: string[] = []): Op => ({
  a: ["id", ...more],
  out: num,
  f: (r, at, v) => {
    const l = list(v[0], at);
    r.spend(l.a.length, at);
    return f(numbers(l), v);
  },
});
/** Changes a list. */
const change = (a: string[], out: Op["out"], f: (l: List, v: Value[], at: At) => Value): Op => ({
  a: ["id", ...a],
  out,
  f: (r, at, v) => {
    const l = list(v[0], at);
    r.touch(l);
    r.spend(1, at);
    return f(l, v, at);
  },
});
/** A new list out of an old one. */
const fresh = (a: string[], out: Op["out"], f: (l: List, v: Value[], at: At) => Value[]): Op => ({
  a: ["id", ...a],
  out,
  f: (r, at, v) => {
    const l = list(v[0], at);
    r.spend(l.a.length + 1, at);
    return born(r, new List(f(l, v, at)));
  },
});
const find = (f: (a: Value[], x: Value) => Value, out: Kind): Op => ({
  a: ["id", "value"],
  out: () => out,
  int: true,
  f: (r, at, v) => {
    const l = list(v[0], at);
    r.spend(l.a.length >> 3, at);
    return f(l.a, v[1]);
  },
});
const search = (side: number): Op => ({
  a: ["id", "val"],
  out: num,
  int: true,
  f: (_r, at, v) => {
    const { a } = list(v[0], at);
    let lo = 0;
    let hi = a.length;
    while (lo < hi) {
      const m = (lo + hi) >> 1;
      if (a[m] < v[1]) lo = m + 1;
      else hi = m;
    }
    if (a[lo] === v[1]) {
      if (side > 0) while (a[lo + 1] === v[1]) lo++;
      return lo;
    }
    return side < 0 ? lo - 1 : side > 0 ? lo : -1;
  },
});

export const ARRAY: Record<string, Op> = {
  size: { a: ["id"], out: num, int: true, f: (_r, at, v) => list(v[0], at).a.length },
  get: { a: ["id", "index"], out: inner, f: (_r, at, v) => { const l = list(v[0], at); return l.a[place(l, v[1], at)]; } },
  first: { a: ["id"], out: inner, f: (_r, at, v) => { const l = list(v[0], at); return l.a[place(l, 0, at)]; } },
  last: { a: ["id"], out: inner, f: (_r, at, v) => { const l = list(v[0], at); return l.a[place(l, l.a.length - 1, at)]; } },
  set: change(["index", "value"], none, (l, v, at) => { l.a[place(l, v[1], at)] = v[2]; return NaN; }),
  push: change(["value"], none, (l, v, at) => { full(l.a.push(v[1]), at); return NaN; }),
  unshift: change(["value"], none, (l, v, at) => { full(l.a.unshift(v[1]), at); return NaN; }),
  insert: change(["index", "value"], none, (l, v, at) => { l.a.splice(place(l, v[1], at, 1), 0, v[2]); full(l.a.length, at); return NaN; }),
  pop: change([], inner, (l, _v, at) => { place(l, 0, at); return l.a.pop()!; }),
  shift: change([], inner, (l, _v, at) => { place(l, 0, at); return l.a.shift()!; }),
  remove: change(["index"], inner, (l, v, at) => l.a.splice(place(l, v[1], at), 1)[0]),
  clear: change([], none, (l) => { l.a.length = 0; return NaN; }),
  fill: change(["value", "index_from?", "index_to?"], none, (l, v) => { l.a.fill(v[1], given(v[2]) ? (v[2] as number) : 0, given(v[3]) ? (v[3] as number) : l.a.length); return NaN; }),
  reverse: change([], none, (l) => { l.a.reverse(); return NaN; }),
  sort: change(["order?"], none, (l, v) => { l.a.sort(order(v[1] === "descending")); return NaN; }),
  concat: change(["id2"], same, (l, v, at) => { for (const x of list(v[1], at).a) l.a.push(x); full(l.a.length, at); return l; }),
  copy: fresh([], same, (l) => l.a.slice()),
  slice: fresh(["index_from", "index_to"], same, (l, v) => l.a.slice(v[1] as number, v[2] as number)),
  abs: fresh([], same, (l) => l.a.map((x) => Math.abs(x as number))),
  sort_indices: fresh(["order?"], () => listOf(NUM), (l, v) => { const by = order(v[1] === "descending"); return l.a.map((_, i) => i).sort((a, b) => by(l.a[a], l.a[b])); }),
  standardize: fresh([], same, (l) => { const a = numbers(l); const m = mean(a); const d = Math.sqrt(spread(a, true)); return l.a.map((x) => (d ? ((x as number) - m) / d : 1)); }),
  includes: find((a, x) => a.includes(x), BOOL),
  indexof: find((a, x) => a.indexOf(x), NUM),
  lastindexof: find((a, x) => a.lastIndexOf(x), NUM),
  binary_search: search(0),
  binary_search_leftmost: search(-1),
  binary_search_rightmost: search(1),
  join: { a: ["id", "separator?"], out: () => STR, f: (r, at, v) => { const { a } = list(v[0], at); r.spend(a.length, at); return a.slice(0, 4000).map(String).join(given(v[1]) ? String(v[1]) : ""); } },
  every: { a: ["id"], out: () => BOOL, f: (_r, at, v) => list(v[0], at).a.every((x) => x === x && x !== 0 && x !== false) },
  some: { a: ["id"], out: () => BOOL, f: (_r, at, v) => list(v[0], at).a.some((x) => x === x && x !== 0 && x !== false) },
  sum: over(total),
  avg: over(mean),
  min: over((a, v) => (given(v[1]) && v[1] !== 0 ? (a.sort(up)[v[1] as number] ?? NaN) : a.length ? a.reduce((m, x) => Math.min(m, x)) : NaN), ["nth?"]),
  max: over((a, v) => (given(v[1]) && v[1] !== 0 ? (a.sort(up)[a.length - 1 - (v[1] as number)] ?? NaN) : a.length ? a.reduce((m, x) => Math.max(m, x)) : NaN), ["nth?"]),
  range: over((a) => (a.length ? a.reduce((m, x) => Math.max(m, x)) - a.reduce((m, x) => Math.min(m, x)) : NaN)),
  median: over((a) => { a.sort(up); const m = a.length >> 1; return a.length ? (a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2) : NaN; }),
  mode: over((a) => { a.sort(up); let best = NaN; let most = 0; for (let i = 0, n = 0; i < a.length; i++) { n = a[i] === a[i - 1] ? n + 1 : 1; if (n > most) { most = n; best = a[i]; } } return best; }),
  variance: over((a, v) => (a.length ? spread(a, v[1]) : NaN), ["biased?"]),
  stdev: over((a, v) => (a.length ? Math.sqrt(spread(a, v[1])) : NaN), ["biased?"]),
  covariance: { a: ["id1", "id2", "biased?"], out: num, f: (r, at, v) => { const [a, b] = [list(v[0], at).a as number[], list(v[1], at).a as number[]]; r.spend(a.length, at); const n = Math.min(a.length, b.length); const [x, y] = [mean(a), mean(b)]; let t = 0; for (let i = 0; i < n; i++) t += (a[i] - x) * (b[i] - y); return t / (n - (v[2] === false ? 1 : 0)); } },
  percentile_linear_interpolation: over((a, v) => share(a, v[1] as number), ["percentage"]),
  percentile_nearest_rank: over((a, v) => { a.sort(up); return a[Math.max(0, Math.ceil(((v[1] as number) / 100) * a.length) - 1)] ?? NaN; }, ["percentage"]),
  percentrank: { a: ["id", "index"], out: num, f: (r, at, v) => { const l = list(v[0], at); const x = l.a[place(l, v[1], at)]; r.spend(l.a.length, at); return (100 * (l.a.filter((y) => y <= x).length - 1)) / (l.a.length - 1); } },
};

export const MAP: Record<string, Op> = {
  size: { a: ["id"], out: num, int: true, f: (_r, at, v) => dict(v[0], at).m.size },
  get: { a: ["id", "key"], out: inner, f: (_r, at, v) => dict(v[0], at).m.get(v[1]) ?? NaN },
  contains: { a: ["id", "key"], out: () => BOOL, f: (_r, at, v) => dict(v[0], at).m.has(v[1]) },
  put: { a: ["id", "key", "value"], out: inner, f: (r, at, v) => { const d = dict(v[0], at); r.touch(d); const was = d.m.get(v[1]) ?? NaN; d.m.set(v[1], v[2]); full(d.m.size, at); return was; } },
  remove: { a: ["id", "key"], out: inner, f: (r, at, v) => { const d = dict(v[0], at); r.touch(d); const was = d.m.get(v[1]) ?? NaN; d.m.delete(v[1]); return was; } },
  clear: { a: ["id"], out: none, f: (r, at, v) => { const d = dict(v[0], at); r.touch(d); d.m.clear(); return NaN; } },
  put_all: { a: ["id", "id2"], out: none, f: (r, at, v) => { const d = dict(v[0], at); r.touch(d); const from = dict(v[1], at).m; r.spend(from.size, at); for (const [k, x] of from) d.m.set(k, x); full(d.m.size, at); return NaN; } },
  copy: { a: ["id"], out: same, f: (r, at, v) => { const { m } = dict(v[0], at); r.spend(m.size, at); return born(r, new Dict(new Map(m))); } },
  keys: { a: ["id"], out: (k) => listOf(k[0]!.key ?? STR), f: (r, at, v) => { const { m } = dict(v[0], at); r.spend(m.size, at); return born(r, new List([...m.keys()])); } },
  values: { a: ["id"], out: (k) => listOf(inner(k)), f: (r, at, v) => { const { m } = dict(v[0], at); r.spend(m.size, at); return born(r, new List([...m.values()])); } },
};

const cell = (g: Grid, y: Value, x: Value, at: At): number => {
  const [r, c] = [Math.trunc(y as number), Math.trunc(x as number)];
  if (!(r >= 0 && r < g.rows && c >= 0 && c < g.cols)) stop(`The matrix has ${g.rows} rows and ${g.cols} columns; row ${String(y)}, column ${String(x)} is not in it.`, at);
  return r * g.cols + c;
};
const row = (g: Grid, y: number) => g.a.slice(y * g.cols, (y + 1) * g.cols);
const make = (r: Run, at: At, rows: number, cols: number, f: (y: number, x: number) => Value): Grid => {
  full(rows * cols, at);
  r.spend(rows * cols, at);
  return born(r, new Grid(rows, cols, Array.from({ length: rows * cols }, (_, i) => f(Math.floor(i / cols), i % cols))));
};
const all = (f: (a: number[]) => number): Op => ({ a: ["id"], out: num, f: (r, at, v) => { const g = grid(v[0], at); r.spend(g.a.length, at); return f(g.a.filter((x) => x === x) as number[]); } });
const alter = (a: string[], f: (g: Grid, v: Value[], at: At) => void): Op => ({ a: ["id", ...a], out: none, f: (r, at, v) => { const g = grid(v[0], at); r.touch(g); r.spend(g.a.length, at); f(g, v, at); full(g.a.length, at); return NaN; } });
/** Solves with Gauss and Jordan: the determinant, and the inverse when asked for. */
const solve = (r: Run, at: At, g: Grid): { det: number; inv: number[] } => {
  if (g.rows !== g.cols) stop("This works only for a matrix with as many rows as columns.", at);
  const n = g.rows;
  r.spend(n ** 3, at);
  const a = (g.a as number[]).slice();
  const inv = Array.from({ length: n * n }, (_, i) => (Math.floor(i / n) === i % n ? 1 : 0));
  let det = 1;
  for (let c = 0; c < n; c++) {
    let p = c;
    for (let y = c + 1; y < n; y++) if (Math.abs(a[y * n + c]) > Math.abs(a[p * n + c])) p = y;
    const top = a[p * n + c];
    if (!(Math.abs(top) > 1e-14)) return { det: 0, inv: inv.map(() => NaN) };
    det *= p === c ? top : -top;
    for (const m of [a, inv])
      for (let x = 0; x < n; x++) {
        const t = m[p * n + x];
        m[p * n + x] = m[c * n + x];
        m[c * n + x] = t / top;
      }
    for (let y = 0; y < n; y++) {
      const k = a[y * n + c];
      if (y !== c && k) for (const m of [a, inv]) for (let x = 0; x < n; x++) m[y * n + x] -= k * m[c * n + x];
    }
  }
  return { det, inv };
};
const pair = (f: (a: number, b: number) => number): Op => ({
  a: ["id1", "id2"],
  out: same,
  f: (r, at, v) => {
    const g = grid(v[0], at);
    const o = v[1];
    if (o instanceof Grid && (o.rows !== g.rows || o.cols !== g.cols)) stop("Both must have the same number of rows and columns.", at);
    return make(r, at, g.rows, g.cols, (y, x) => f(g.a[y * g.cols + x] as number, (o instanceof Grid ? o.a[y * g.cols + x] : o) as number));
  },
});

export const MATRIX: Record<string, Op> = {
  rows: { a: ["id"], out: num, int: true, f: (_r, at, v) => grid(v[0], at).rows },
  columns: { a: ["id"], out: num, int: true, f: (_r, at, v) => grid(v[0], at).cols },
  elements_count: { a: ["id"], out: num, int: true, f: (_r, at, v) => grid(v[0], at).a.length },
  get: { a: ["id", "row", "column"], out: inner, f: (_r, at, v) => { const g = grid(v[0], at); return g.a[cell(g, v[1], v[2], at)]; } },
  set: { a: ["id", "row", "column", "value"], out: none, f: (r, at, v) => { const g = grid(v[0], at); r.touch(g); g.a[cell(g, v[1], v[2], at)] = v[3]; return NaN; } },
  fill: alter(["value", "from_row?", "to_row?", "from_column?", "to_column?"], (g, v) => { for (let y = given(v[2]) ? (v[2] as number) : 0; y < (given(v[3]) ? (v[3] as number) : g.rows); y++) for (let x = given(v[4]) ? (v[4] as number) : 0; x < (given(v[5]) ? (v[5] as number) : g.cols); x++) g.a[y * g.cols + x] = v[1]; }),
  row: { a: ["id", "row"], out: (k) => listOf(inner(k)), f: (r, at, v) => { const g = grid(v[0], at); cell(g, v[1], 0, at); return born(r, new List(row(g, v[1] as number))); } },
  col: { a: ["id", "column"], out: (k) => listOf(inner(k)), f: (r, at, v) => { const g = grid(v[0], at); cell(g, 0, v[1], at); return born(r, new List(Array.from({ length: g.rows }, (_, y) => g.a[y * g.cols + (v[1] as number)]))); } },
  add_row: alter(["row?", "array_id?"], (g, v, at) => { const l = v[2] instanceof List ? v[2].a : null; if (!g.rows && l) g.cols = l.length; const y = given(v[1]) ? Math.min(g.rows, Math.max(0, v[1] as number)) : g.rows; if (l && l.length !== g.cols) stop("The list must have as many values as the matrix has columns.", at); g.a.splice(y * g.cols, 0, ...(l ?? Array<Value>(g.cols).fill(NaN))); g.rows++; }),
  add_col: alter(["column?", "array_id?"], (g, v, at) => { const l = v[2] instanceof List ? v[2].a : null; if (!g.cols && l) g.rows = l.length; const x = given(v[1]) ? Math.min(g.cols, Math.max(0, v[1] as number)) : g.cols; if (l && l.length !== g.rows) stop("The list must have as many values as the matrix has rows.", at); for (let y = g.rows - 1; y >= 0; y--) g.a.splice(y * g.cols + x, 0, l ? l[y] : NaN); g.cols++; }),
  remove_row: alter(["row?"], (g, v, at) => { const y = given(v[1]) ? (v[1] as number) : g.rows - 1; cell(g, y, 0, at); g.a.splice(y * g.cols, g.cols); g.rows--; }),
  remove_col: alter(["column?"], (g, v, at) => { const x = given(v[1]) ? (v[1] as number) : g.cols - 1; cell(g, 0, x, at); g.a = g.a.filter((_, i) => i % g.cols !== x); g.cols--; }),
  swap_rows: alter(["row1", "row2"], (g, v, at) => { cell(g, v[1], 0, at); cell(g, v[2], 0, at); const [a, b] = [row(g, v[1] as number), row(g, v[2] as number)]; g.a.splice((v[1] as number) * g.cols, g.cols, ...b); g.a.splice((v[2] as number) * g.cols, g.cols, ...a); }),
  reshape: alter(["rows", "columns"], (g, v, at) => { if ((v[1] as number) * (v[2] as number) !== g.a.length) stop("Rows times columns must stay the same.", at); g.rows = v[1] as number; g.cols = v[2] as number; }),
  copy: { a: ["id"], out: same, f: (r, at, v) => { const g = grid(v[0], at); return make(r, at, g.rows, g.cols, (y, x) => g.a[y * g.cols + x]); } },
  submatrix: { a: ["id", "from_row?", "to_row?", "from_column?", "to_column?"], out: same, f: (r, at, v) => { const g = grid(v[0], at); const [a, b, c, d] = [0, g.rows, 0, g.cols].map((or, k) => (given(v[k + 1]) ? (v[k + 1] as number) : or)); return make(r, at, Math.max(0, b - a), Math.max(0, d - c), (y, x) => g.a[(y + a) * g.cols + x + c]); } },
  transpose: { a: ["id"], out: same, f: (r, at, v) => { const g = grid(v[0], at); return make(r, at, g.cols, g.rows, (y, x) => g.a[x * g.cols + y]); } },
  sum: { a: ["id1", "id2?"], out: (k) => (k[1] ? same(k) : NUM), f: (r, at, v) => (given(v[1]) ? pair((a, b) => a + b).f(r, at, v) : total(numbers(new List(grid(v[0], at).a)))) },
  diff: pair((a, b) => a - b),
  avg: all(mean),
  min: all((a) => a.reduce((m, x) => Math.min(m, x), Infinity)),
  max: all((a) => a.reduce((m, x) => Math.max(m, x), -Infinity)),
  mult: {
    a: ["id1", "id2"],
    out: (k) => (k[1]!.t === "list" ? listOf(NUM) : same(k)),
    f: (r, at, v) => {
      const g = grid(v[0], at);
      const o = v[1];
      if (!(o instanceof Thing)) return make(r, at, g.rows, g.cols, (y, x) => (g.a[y * g.cols + x] as number) * (o as number));
      const [b, n, w] = o instanceof List ? [o.a, o.a.length, 1] : [(o as Grid).a, (o as Grid).rows, (o as Grid).cols];
      if (n !== g.cols) stop("The second one needs as many rows as the first one has columns.", at);
      r.spend(g.rows * n * w, at);
      const m = make(r, at, g.rows, w, (y, x) => { let t = 0; for (let k = 0; k < n; k++) t += (g.a[y * g.cols + k] as number) * (b[k * w + x] as number); return t; });
      return o instanceof List ? born(r, new List(m.a)) : m;
    },
  },
  det: { a: ["id"], out: num, f: (r, at, v) => solve(r, at, grid(v[0], at)).det },
  inv: { a: ["id"], out: same, f: (r, at, v) => { const g = grid(v[0], at); const { inv } = solve(r, at, g); return born(r, new Grid(g.rows, g.cols, inv)); } },
  trace: { a: ["id"], out: num, f: (_r, at, v) => { const g = grid(v[0], at); let t = 0; for (let i = 0; i < Math.min(g.rows, g.cols); i++) t += g.a[i * g.cols + i] as number; return t; } },
  is_square: { a: ["id"], out: () => BOOL, f: (_r, at, v) => { const g = grid(v[0], at); return g.rows === g.cols; } },
};

const word = (a: string[], out: Kind, f: (x: string, v: Value[], r: Run, at: At) => Value, int?: boolean): Op => ({ a: ["source", ...a], out: () => out, int, f: (r, at, v) => f(String(v[0]), v, r, at) });
const short = (s: string, at: At) => (s.length > 40_000 ? stop("This text gets too long.", at) : s);

export const TEXT: Record<string, Op> = {
  length: word([], NUM, (x) => x.length, true),
  upper: word([], STR, (x) => x.toUpperCase()),
  lower: word([], STR, (x) => x.toLowerCase()),
  trim: word([], STR, (x) => x.trim()),
  contains: word(["str"], BOOL, (x, v) => x.includes(String(v[1]))),
  startswith: word(["str"], BOOL, (x, v) => x.startsWith(String(v[1]))),
  endswith: word(["str"], BOOL, (x, v) => x.endsWith(String(v[1]))),
  pos: word(["str"], NUM, (x, v) => (x.includes(String(v[1])) ? x.indexOf(String(v[1])) : NaN), true),
  substring: word(["begin_pos", "end_pos?"], STR, (x, v) => x.slice(v[1] as number, given(v[2]) ? (v[2] as number) : undefined)),
  repeat: word(["repeat", "separator?"], STR, (x, v, _r, at) => { const n = Math.min(4000, Math.max(0, v[1] as number)); return short(Array<string>(n).fill(x).join(given(v[2]) ? String(v[2]) : ""), at); }),
  replace: word(["target", "replacement", "occurrence?"], STR, (x, v) => { let at = -1; for (let k = 0; k <= (given(v[3]) ? (v[3] as number) : 0); k++) if ((at = x.indexOf(String(v[1]), at + 1)) < 0) return x; return x.slice(0, at) + String(v[2]) + x.slice(at + String(v[1]).length); }),
  replace_all: word(["target", "replacement"], STR, (x, v, _r, at) => (String(v[1]) ? short(x.split(String(v[1])).join(String(v[2])), at) : x)),
  split: word(["separator"], listOf(STR), (x, v, r, at) => { r.spend(x.length, at); return born(r, new List(x.split(String(v[1])))); }),
};
