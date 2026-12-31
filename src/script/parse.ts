// Reads a script into a tree. The language is a part of the one TradingView's
// scripts are written in (versions 4 to 6), written here from its public
// description, so many small scripts from there run unchanged.
//
// Nothing in a script is ever run as code: what this file does not know is an
// error with its line, and the tree it makes only holds the few shapes below.

export const MAX_SCRIPT = 60_000;
const MAX_DEEP = 60;

export interface At {
  line: number;
  col: number;
}

export class ScriptError extends Error {
  constructor(
    message: string,
    readonly at: At,
  ) {
    super(message);
  }
}

export interface Arg {
  name?: string;
  v: Expr;
}

/** A type as written: `float`, `array<int>`, `map<string, float>`, `line`. */
export interface TypeName extends At {
  n: string;
  of: TypeName[];
}

export interface Param {
  name: string;
  or: Expr | null;
  type: TypeName | null;
}

export type Expr = At &
  (
    | { k: "num"; v: number; /** Written without a point. */ int: boolean }
    | { k: "str"; v: string }
    | { k: "bool"; v: boolean }
    | { k: "color"; v: number }
    | { k: "id"; name: string }
    | { k: "call"; name: string; args: Arg[]; types?: TypeName[] }
    | { k: "dot"; of: Expr; name: string }
    | { k: "on"; of: Expr; name: string; args: Arg[] }
    | { k: "each"; names: string[]; of: Expr; body: Stmt[] }
    /** Already worked out by the compiler. */
    | { k: "done"; of: Expr; by: unknown; node: unknown }
    | { k: "back"; of: Expr; by: Expr }
    | { k: "un"; op: string; a: Expr }
    | { k: "bin"; op: string; a: Expr; b: Expr }
    | { k: "pick"; c: Expr; a: Expr; b: Expr }
    | { k: "tuple"; items: Expr[] }
    | { k: "if"; c: Expr; yes: Stmt[]; no: Stmt[] | null }
    | { k: "switch"; on: Expr | null; cases: { when: Expr | null; body: Stmt[] }[] }
    | { k: "for"; name: string; from: Expr; to: Expr; by: Expr | null; body: Stmt[] }
    | { k: "while"; c: Expr; body: Stmt[] }
  );

export type Stmt = At &
  (
    | { k: "let"; names: string[]; keep: boolean; v: Expr; type: TypeName | null }
    | { k: "set"; name: string; op: string; v: Expr }
    | { k: "put"; of: Expr; name: string; op: string; v: Expr }
    | { k: "fn"; name: string; params: Param[]; body: Stmt[]; method: boolean }
    | { k: "type"; name: string; fields: Param[] }
    | { k: "enum"; name: string; fields: { name: string; title: string }[] }
    | { k: "do"; v: Expr }
    | { k: "break" }
    | { k: "continue" }
  );

export interface Tree {
  version: number;
  body: Stmt[];
}

interface Tok extends At {
  k: "num" | "str" | "color" | "name" | "op" | "nl" | "in" | "out" | "end";
  s: string;
  v: number;
}

const OPS = [":=", "+=", "-=", "*=", "/=", "%=", "=>", "==", "!=", "<=", ">=", "<", ">", "+", "-", "*", "/", "%", "?", ":", ",", "(", ")", "[", "]", "=", "."];
const GOES_ON = new Set([":=", "+=", "-=", "*=", "/=", "%=", "==", "!=", "<=", ">=", "<", ">", "+", "-", "*", "/", "%", "?", ":", ",", "=", "and", "or", "not"]);
const STARTS_ON = new Set(["==", "!=", "<=", ">=", "<", ">", "+", "*", "/", "%", "?", ":", ",", "and", "or"]);
const QUALIFIERS = new Set(["const", "input", "simple", "series"]);
/** Words that are never a type in front of a name. */
const WORDS = new Set(["if", "else", "for", "while", "switch", "and", "or", "not", "in", "var", "varip", "break", "continue", "true", "false", "import", "export"]);
const NOT_YET: Record<string, string> = {
  import: "Libraries of other people cannot be loaded.",
  library: "Libraries are not supported, only indicators and strategies.",
};

function tokens(text: string): { list: Tok[]; version: number } {
  const list: Tok[] = [];
  let version = 0;
  let open = 0;
  let level = 0;
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  for (let n = 0; n < lines.length; n++) {
    const raw = lines[n];
    const mark = /^\s*\/\/\s*@version\s*=\s*(\d+)/.exec(raw);
    if (mark && !version) version = Number(mark[1]);
    let i = 0;
    let indent = 0;
    for (; i < raw.length && /\s/.test(raw[i]); i++) indent += raw[i] === "\t" ? 4 - (indent % 4) : 1;
    if (i >= raw.length || raw.startsWith("//", i)) continue;
    const before = list[list.length - 1];
    const first = /^(?:and\b|or\b|[<>!=]=|[<>+*/%?:,])/.exec(raw.slice(i))?.[0];
    const goesOn = open > 0 || (before && (GOES_ON.has(before.s) && before.k !== "str")) || (before && indent % 4 !== 0) || (before && first && STARTS_ON.has(first));
    if (!goesOn) {
      const at = { line: n + 1, col: i + 1 };
      if (before) list.push({ k: "nl", s: "", v: 0, ...at });
      const want = Math.floor(indent / 4);
      if (want > level + 1) throw new ScriptError("This line is indented too far. Each level is four spaces or one tab.", at);
      for (; level < want; level++) list.push({ k: "in", s: "", v: 0, ...at });
      for (; level > want; level--) list.push({ k: "out", s: "", v: 0, ...at });
    }
    while (i < raw.length) {
      const c = raw[i];
      const at = { line: n + 1, col: i + 1 };
      if (/\s/.test(c)) {
        i++;
        continue;
      }
      if (raw.startsWith("//", i)) break;
      let m: RegExpExecArray | null;
      const rest = raw.slice(i);
      if (c === '"' || c === "'") {
        let s = "";
        let j = i + 1;
        for (; j < raw.length && raw[j] !== c; j++) {
          if (raw[j] === "\\" && j + 1 < raw.length) {
            j++;
            s += raw[j] === "n" ? "\n" : raw[j] === "t" ? "\t" : raw[j];
          } else s += raw[j];
        }
        if (j >= raw.length) throw new ScriptError("This text has no closing quotation mark.", at);
        list.push({ k: "str", s, v: 0, ...at });
        i = j + 1;
      } else if ((m = /^#([0-9a-fA-F]{8}|[0-9a-fA-F]{6})\b/.exec(rest))) {
        list.push({ k: "color", s: m[0], v: parseInt(m[1].padEnd(8, "f"), 16), ...at });
        i += m[0].length;
      } else if ((m = /^(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?/.exec(rest))) {
        list.push({ k: "num", s: m[0], v: Number(m[0]), ...at });
        i += m[0].length;
      } else if ((m = /^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*/.exec(rest))) {
        list.push({ k: "name", s: m[0], v: 0, ...at });
        i += m[0].length;
      } else {
        const op = OPS.find((o) => raw.startsWith(o, i));
        if (!op) throw new ScriptError(`The character ${c} has no meaning here.`, at);
        if (op === "(" || op === "[") open++;
        if (op === ")" || op === "]") open = Math.max(0, open - 1);
        list.push({ k: "op", s: op, v: 0, ...at });
        i += op.length;
      }
    }
  }
  const end = { line: lines.length, col: 1 };
  list.push({ k: "nl", s: "", v: 0, ...end });
  for (; level > 0; level--) list.push({ k: "out", s: "", v: 0, ...end });
  list.push({ k: "end", s: "", v: 0, ...end });
  return { list, version };
}

const CHANGES = new Set([":=", "+=", "-=", "*=", "/=", "%="]);
const LEVELS: string[][] = [["or"], ["and"], ["==", "!="], ["<", ">", "<=", ">="], ["+", "-"], ["*", "/", "%"]];

class Reader {
  private i = 0;
  private deep = 0;
  constructor(private readonly t: Tok[]) {}

  private now(): Tok {
    return this.t[this.i];
  }
  private at(): At {
    return { line: this.now().line, col: this.now().col };
  }
  private is(s: string): boolean {
    const n = this.now();
    return (n.k === "op" || n.k === "name") && n.s === s;
  }
  private take(s: string): boolean {
    if (!this.is(s)) return false;
    this.i++;
    return true;
  }
  private need(s: string, why: string): void {
    if (!this.take(s)) this.wrong(why);
  }
  private wrong(message: string, at: At = this.at()): never {
    throw new ScriptError(message, { line: at.line, col: at.col });
  }
  private name(): string {
    const n = this.now();
    if (n.k !== "name") this.wrong("A name belongs here.");
    this.i++;
    return n.s;
  }

  all(): Stmt[] {
    const out: Stmt[] = [];
    while (this.now().k !== "end") {
      if (this.now().k === "in") this.wrong("This line is indented, but the one above opens no block.");
      this.line(out);
    }
    return out;
  }

  /** One line: a statement, or several with commas between them. */
  private line(out: Stmt[]): void {
    if (this.now().k === "nl") {
      this.i++;
      return;
    }
    do out.push(this.stmt());
    while (this.take(","));
    // A block ends with its own line break.
    const before = this.t[this.i - 1].k;
    if (this.now().k === "nl") this.i++;
    else if (before !== "out" && this.now().k !== "end" && this.now().k !== "out") this.wrong(`The line should end before ${this.now().s || "this"}.`);
  }

  private block(): Stmt[] {
    const at = this.at();
    if (this.now().k !== "nl") {
      // On the same line, as in a one line function.
      const out: Stmt[] = [];
      do out.push(this.stmt());
      while (this.take(","));
      return out;
    }
    this.i++;
    if (this.now().k !== "in") this.wrong("The lines that belong to this must be indented by four spaces or a tab.", at);
    this.i++;
    const out: Stmt[] = [];
    while (this.now().k !== "out" && this.now().k !== "end") {
      if (this.now().k === "in") this.wrong("This line is indented, but the one above opens no block.");
      this.line(out);
    }
    if (this.now().k === "out") this.i++;
    return out;
  }

  private isFunction(from = this.i): boolean {
    if (this.t[from].k !== "name" || this.t[from + 1].s !== "(" || this.t[from + 1].k !== "op") return false;
    let open = 0;
    for (let j = from + 1; j < this.t.length; j++) {
      const { k, s } = this.t[j];
      if (k === "nl" || k === "end") return false;
      if (k !== "op") continue;
      if (s === "(") open++;
      if (s === ")" && --open === 0) return this.t[j + 1].k === "op" && this.t[j + 1].s === "=>";
    }
    return false;
  }

  /** A type alone, as between the angle brackets of a list. Null when none stands here. */
  private typeName(): TypeName | null {
    const at = this.at();
    while (this.now().k === "name" && QUALIFIERS.has(this.now().s) && this.t[this.i + 1].k === "name") this.i++;
    if (this.now().k !== "name" || WORDS.has(this.now().s)) return null;
    const n = this.name();
    let type: TypeName = { n, of: [], ...at };
    if (this.is("<")) {
      this.i++;
      do {
        const x = this.typeName();
        if (!x) return null;
        type.of.push(x);
      } while (this.take(","));
      if (!this.take(">")) return null;
    }
    while (this.is("[") && this.t[this.i + 1].s === "]" && this.t[this.i + 1].k === "op") {
      this.i += 2;
      type = { n: "array", of: [type], ...at };
    }
    return type;
  }

  /** A type in front of a name, like `float x` or `array<int> x`; otherwise nothing is read. */
  private type(): TypeName | null {
    const from = this.i;
    const t = this.typeName();
    if (t && this.now().k === "name" && !WORDS.has(this.now().s)) return t;
    this.i = from;
    return null;
  }

  private stmt(): Stmt {
    const at = this.at();
    const n = this.now();
    if (n.k === "name") {
      const next = this.t[this.i + 1];
      if (Object.hasOwn(NOT_YET, n.s) && next.k === "name") this.wrong(NOT_YET[n.s]);
      if (n.s === "break" || n.s === "continue") {
        this.i++;
        return { k: n.s, ...at };
      }
      if (n.s === "export" && next.k === "name") this.i++;
      const word = this.now().s;
      if (this.t[this.i + 1].k === "name" && (word === "type" || word === "enum") && this.t[this.i + 2].k === "nl") {
        this.i++;
        return word === "type" ? this.record(at) : this.enum(at);
      }
      if (word === "method" && this.isFunction(this.i + 1)) {
        this.i++;
        return this.fn(at, true);
      }
      if (this.isFunction()) return this.fn(at, false);
      const keep = (n.s === "var" || n.s === "varip") && next.k === "name";
      if (keep) this.i++;
      const type = this.type();
      if (this.now().k === "name" && this.t[this.i + 1].k === "op") {
        const op = this.t[this.i + 1].s;
        if (op === "=") {
          const name = this.name();
          if (name.includes(".")) this.wrong("Only plain names can hold a value.", at);
          this.i++;
          return { k: "let", names: [name], keep, type, v: this.expr(), ...at };
        }
        if (!keep && !type && CHANGES.has(op)) {
          const name = this.name();
          this.i++;
          const dot = name.lastIndexOf(".");
          const how = { op: op === ":=" ? "" : op[0], v: this.expr(), ...at };
          return dot < 0 ? { k: "set", name, ...how } : { k: "put", of: { k: "id", name: name.slice(0, dot), ...at }, name: name.slice(dot + 1), ...how };
        }
      }
      if (keep || type) this.wrong("After this belongs a name, an equals sign and a value.");
    }
    if (n.k === "op" && n.s === "[") {
      const names = this.names();
      if (names) return { k: "let", names, keep: false, type: null, v: this.expr(), ...at };
    }
    const v = this.expr();
    if (v.k === "dot" && this.now().k === "op" && CHANGES.has(this.now().s)) {
      const op = this.now().s;
      this.i++;
      return { k: "put", of: v.of, name: v.name, op: op === ":=" ? "" : op[0], v: this.expr(), ...at };
    }
    return { k: "do", v, ...at };
  }

  /** The indented lines under `type` and `enum`. */
  private rows(what: string, row: () => void): void {
    this.i++;
    if (this.now().k !== "in") this.wrong(what);
    this.i++;
    while (this.now().k !== "out" && this.now().k !== "end") {
      if (this.now().k === "nl") this.i++;
      else row();
    }
    if (this.now().k === "out") this.i++;
  }

  private record(at: At): Stmt {
    const name = this.name();
    const fields: Param[] = [];
    this.rows("The fields of a type belong below it, indented.", () => {
      if (this.is("varip")) this.i++;
      const type = this.type();
      if (!type) this.wrong("A field reads: float price = 0");
      fields.push({ name: this.name(), type, or: this.take("=") ? this.expr() : null });
    });
    return { k: "type", name, fields, ...at };
  }

  private enum(at: At): Stmt {
    const name = this.name();
    const fields: { name: string; title: string }[] = [];
    this.rows("The names of an enum belong below it, indented.", () => {
      const f = this.name();
      const e = this.take("=") ? this.expr() : null;
      fields.push({ name: f, title: e?.k === "str" ? e.v : f });
    });
    return { k: "enum", name, fields, ...at };
  }

  /** `[a, b] =`, or null when it is a list of results. */
  private names(): string[] | null {
    const start = this.i;
    const out: string[] = [];
    this.i++;
    do {
      if (this.now().k !== "name") break;
      out.push(this.name());
    } while (this.take(","));
    if (this.take("]") && this.take("=")) return out;
    this.i = start;
    return null;
  }

  private fn(at: At, method: boolean): Stmt {
    const name = this.name();
    if (name.includes(".")) this.wrong("A function needs a plain name.", at);
    this.i++;
    const params: Param[] = [];
    while (!this.is(")")) {
      const type = this.type();
      const p = this.name();
      params.push({ name: p, type, or: this.take("=") ? this.expr() : null });
      if (!this.take(",")) break;
    }
    this.need(")", "A closing bracket is missing.");
    this.need("=>", "An arrow => belongs here.");
    return { k: "fn", name, params, method, body: this.block(), ...at };
  }

  expr(): Expr {
    if (++this.deep > MAX_DEEP) this.wrong("This is nested too deeply.");
    const at = this.at();
    let e: Expr;
    if (this.is("if")) e = this.iff();
    else if (this.is("switch")) e = this.switch();
    else if (this.is("for")) e = this.for();
    else if (this.take("while")) e = { k: "while", c: this.expr(), body: this.block(), ...at };
    else {
      e = this.level(0);
      if (this.take("?")) {
        const a = this.expr();
        this.need(":", "After the question mark belong two values with a colon between them.");
        e = { k: "pick", c: e, a, b: this.expr(), ...at };
      }
    }
    this.deep--;
    return e;
  }

  private iff(): Expr {
    const at = this.at();
    this.i++;
    const c = this.expr();
    const yes = this.block();
    // The line break before `else` belongs to the block above it.
    if (this.now().k === "nl" && this.t[this.i + 1].s === "else" && this.t[this.i + 1].k === "name") this.i++;
    if (!this.take("else")) return { k: "if", c, yes, no: null, ...at };
    const from = this.at();
    const no: Stmt[] = this.is("if") ? [{ k: "do", v: this.iff(), ...from }] : this.block();
    return { k: "if", c, yes, no, ...at };
  }

  private switch(): Expr {
    const at = this.at();
    this.i++;
    const on = this.now().k === "nl" ? null : this.expr();
    if (this.now().k === "nl") this.i++;
    if (this.now().k !== "in") this.wrong("The cases of a switch belong below it, indented.");
    this.i++;
    const cases: { when: Expr | null; body: Stmt[] }[] = [];
    while (this.now().k !== "out" && this.now().k !== "end") {
      if (this.now().k === "nl") {
        this.i++;
        continue;
      }
      const when = this.is("=>") ? null : this.expr();
      this.need("=>", "An arrow => belongs after the case.");
      cases.push({ when, body: this.block() });
    }
    if (this.now().k === "out") this.i++;
    return { k: "switch", on, cases, ...at };
  }

  private for(): Expr {
    const at = this.at();
    this.i++;
    if (this.is("[") || this.t[this.i + 1].s === "in") {
      const names: string[] = [];
      if (this.take("[")) {
        do names.push(this.name());
        while (this.take(","));
        this.need("]", "A closing square bracket is missing.");
      } else names.push(this.name());
      if (names.length > 2) this.wrong("A loop over a list reads: for [i, x] in list", at);
      this.need("in", "A loop over a list reads: for x in list");
      return { k: "each", names, of: this.expr(), body: this.block(), ...at };
    }
    const name = this.name();
    this.need("=", "A loop reads: for i = 0 to 10");
    const from = this.expr();
    this.need("to", "A loop reads: for i = 0 to 10");
    const to = this.expr();
    const by = this.take("by") ? this.expr() : null;
    return { k: "for", name, from, to, by, body: this.block(), ...at };
  }

  private level(n: number): Expr {
    if (n === LEVELS.length) return this.unary();
    let a = this.level(n + 1);
    while ((this.now().k === "op" || this.now().k === "name") && LEVELS[n].includes(this.now().s)) {
      const at = this.at();
      const op = this.now().s;
      this.i++;
      a = { k: "bin", op, a, b: this.level(n + 1), ...at };
    }
    return a;
  }

  private unary(): Expr {
    const at = this.at();
    for (const op of ["-", "+", "not"])
      if (this.take(op)) {
        if (++this.deep > MAX_DEEP) this.wrong("This is nested too deeply.");
        const a = this.unary();
        this.deep--;
        return a.k === "num" && op === "-" ? { ...a, v: -a.v } : op === "+" ? a : { k: "un", op, a, ...at };
      }
    let e = this.atom();
    for (;;) {
      const from = this.at();
      if (this.take("[")) {
        const by = this.expr();
        this.need("]", "A closing square bracket is missing.");
        e = { k: "back", of: e, by, ...from };
      } else if (this.is(".") && this.t[this.i + 1].k === "name") {
        this.i++;
        const path = this.name().split(".");
        const last = path.pop()!;
        for (const name of path) e = { k: "dot", of: e, name, ...from };
        e = this.is("(") ? { k: "on", of: e, name: last, args: this.args(), ...from } : { k: "dot", of: e, name: last, ...from };
      } else return e;
    }
  }

  /** What stands between the brackets of a call. */
  private args(): Arg[] {
    this.i++;
    const args: Arg[] = [];
    while (!this.is(")")) {
      const named = this.now().k === "name" && this.t[this.i + 1].k === "op" && this.t[this.i + 1].s === "=";
      const name = named ? this.name() : undefined;
      if (named) this.i++;
      else if (args.some((a) => a.name)) this.wrong("After a named value only named ones can follow.");
      args.push({ name, v: this.expr() });
      if (!this.take(",")) break;
    }
    this.need(")", "A comma or a closing bracket is missing.");
    return args;
  }

  private atom(): Expr {
    const at = this.at();
    const n = this.now();
    if (n.k === "num") {
      this.i++;
      return { k: "num", v: n.v, int: /^\d+$/.test(n.s), ...at };
    }
    if (n.k === "color") {
      this.i++;
      return { k: "color", v: n.v, ...at };
    }
    if (n.k === "str") {
      this.i++;
      return { k: "str", v: n.s, ...at };
    }
    if (this.take("(")) {
      const e = this.expr();
      this.need(")", "A closing bracket is missing.");
      return e;
    }
    if (this.take("[")) {
      const items: Expr[] = [];
      do items.push(this.expr());
      while (this.take(","));
      this.need("]", "A closing square bracket is missing.");
      return { k: "tuple", items, ...at };
    }
    if (n.k === "name") {
      this.i++;
      if (n.s === "true" || n.s === "false") return { k: "bool", v: n.s === "true", ...at };
      if (["and", "or", "else", "in", "var"].includes(n.s)) this.wrong(`A value is missing before ${n.s}`, at);
      let types: TypeName[] | undefined;
      if (this.is("<") && /^(array|matrix|map)\.new$/.test(n.s)) {
        this.i--;
        types = this.typeName()?.of;
        if (!types) this.wrong("Between < and > belongs what the list holds, like array.new<float>().", at);
      }
      if (!this.is("(")) return { k: "id", name: n.s, ...at };
      const args = this.args();
      if (types) return { k: "call", name: n.s, args, types, ...at };
      return { k: "call", name: n.s, args, ...at };
    }
    this.wrong(n.k === "op" ? `A value is missing before ${n.s}` : "A value is missing at the end of this line.");
  }
}

export function parse(text: string): Tree {
  if (text.length > MAX_SCRIPT) throw new ScriptError(`A script can have up to ${MAX_SCRIPT} letters.`, { line: 1, col: 1 });
  const { list, version } = tokens(text);
  if (list.length <= 2) throw new ScriptError("The script is empty.", { line: 1, col: 1 });
  return { version: version || 1, body: new Reader(list).all() };
}
