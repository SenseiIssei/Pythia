// Finds the texts a person reads in a source file, and puts the calls in that look up their translation.
//
// The sources stay in plain English. While building, a text that a file in src/i18n/lang knows becomes a call with the
// English text as its key; every other text stays exactly as it was written. Values inside a text are numbered:
// `Target ${i + 1}` and `Target {i + 1}` both have the key "Target {0}", and a translation may move or leave out {0}.

import ts from "typescript";

export interface Site {
  key: string;
  start: number;
  end: number;
  /** Children of a JSX element, the value of an attribute, or a text in code. */
  kind: "jsx" | "attr" | "text";
  args: ts.Node[];
  /** Spaces around the text, which are not part of the key. */
  before: string;
  after: string;
  line: number;
  /** Stays English in the code, because it is stored or compared; where it shows, _t is called by hand. */
  data: boolean;
}

/** Attributes that never hold a text for people. */
const SKIP_ATTR = /^(className|\w*Cls|id|key|type|href|src|srcDoc|d|viewBox|style|fill|stroke|name|role|tone|variant|size|k|as|rel|target|method|inputMode|autoComplete|pattern|accept|htmlFor|transform|points|lang|xmlns|aria-(live|current|haspopup|controls|labelledby|describedby|hidden)|stroke.*|text-?[Aa]nchor|dominantBaseline|preserveAspectRatio)$/;
/** Properties whose single word is shown to people. */
const WORD_PROP = /^(label|title|text|hint|body|note|intro|sub|subtitle|head|heading|short|placeholder|empty|section|what|why|unit|caption|desc|description)$/;
const COMPARE = new Set([
  ts.SyntaxKind.EqualsEqualsToken,
  ts.SyntaxKind.EqualsEqualsEqualsToken,
  ts.SyntaxKind.ExclamationEqualsToken,
  ts.SyntaxKind.ExclamationEqualsEqualsToken,
  ts.SyntaxKind.InKeyword,
]);
/** Calls that work with a text instead of showing it. */
const SKIP_CALL = /^(includes|startsWith|endsWith|indexOf|split|replace|replaceAll|match|getItem|setItem|removeItem|querySelector|querySelectorAll|matchMedia|closest|getContext|addEventListener|removeEventListener|createElement|getElementById|toLocaleString|test|has|get|invoke|call|fetch|RegExp|DateTimeFormat|NumberFormat|fmtNumber|classList|toggle|log|warn|error|debug|_t|_x)$/;

/** Files whose texts are data: columns of other programs' files, names the engine sends. */
const DATA_FILE = /\/src\/(trading\/(taxFiles|taxCheck|journalImport)|engine\/.*|autopilotMock|qr)\.tsx?$/;
/** The name a file has in the keys that count for it alone. */
export const placeOf = (file: string) => file.replace(/\\/g, "/").replace(/^.*\/src\/|^src\//, "");

export const isDataFile = (file: string) => DATA_FILE.test(`/${file}`);

const letters = (s: string) => /\p{L}/u.test(s.replace(/\{\d+\}/g, ""));
const words = (s: string) => /\p{L}\S*\s(.*\s)?\S*[\p{L}\d]/u.test(s.replace(/\{\d+\}/g, "0"));
const css = (s: string) => /^\d+px |gradient\(|^\((min|max|pointer|display|prefers)|\\b|\(\?:|\w\|\w/.test(s) || /(^|\s)(flex|grid|text-|bg-|px-|py-|w-|h-|rounded|border|items-|gap-|mt-|mb-|min-w|tabular|var\(|rgba?\(|inset-|sr-only|absolute|relative|hidden|block)/.test(s) && !/[.?!,]/.test(s.replace(/[\d.]+(px|rem|fr)|\[[^\]]*\]|\d\.\d/g, ""));

/** The text of a piece of JSX as React shows it: lines joined, their indent gone. */
export function jsxText(raw: string): string {
  const lines = raw.split(/\r\n|\n|\r/);
  let last = -1;
  lines.forEach((l, i) => /[^ \t]/.test(l) && (last = i));
  let out = "";
  lines.forEach((l, i) => {
    let t = l.replace(/\t/g, " ");
    if (i > 0) t = t.replace(/^ +/, "");
    if (i < lines.length - 1) t = t.replace(/ +$/, "");
    if (t) out += i === last || last < 0 ? t : `${t} `;
  });
  return out.replace(/&(#x[\da-fA-F]+|#\d+|\w+);/g, (all, e: string) =>
    e[0] === "#" ? String.fromCodePoint(e[1] === "x" ? parseInt(e.slice(2), 16) : Number(e.slice(1))) : (({ amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: "\u00a0", mdash: "\u2014", ndash: "\u2013", middot: "\u00b7", rarr: "\u2192", times: "\u00d7", hellip: "\u2026" }) as Record<string, string>)[e] ?? all
  );
}

type Piece = string | ts.Node;

function build(pieces: Piece[]): Pick<Site, "key" | "args" | "before" | "after"> {
  let key = "";
  const args: ts.Node[] = [];
  for (const p of pieces) key += typeof p === "string" ? p : `{${args.push(p) - 1}}`;
  const before = /^\s*/.exec(key)![0];
  const after = key.length > before.length ? /\s*$/.exec(key)![0] : "";
  return { key: key.slice(before.length, key.length - after.length), args, before, after };
}

const isText = (n: ts.Node): n is ts.StringLiteral | ts.NoSubstitutionTemplateLiteral => ts.isStringLiteral(n) || ts.isNoSubstitutionTemplateLiteral(n);

function templatePieces(n: ts.TemplateExpression): Piece[] {
  return [n.head.text, ...n.templateSpans.flatMap((s) => [s.expression as Piece, s.literal.text])];
}

/** The parts of "a " + b + " c", or null when it is no joined text. */
function joined(n: ts.Node): Piece[] | null {
  if (!ts.isBinaryExpression(n) || n.operatorToken.kind !== ts.SyntaxKind.PlusToken) return null;
  const flat: ts.Expression[] = [];
  const walk = (e: ts.Expression) => {
    if (ts.isBinaryExpression(e) && e.operatorToken.kind === ts.SyntaxKind.PlusToken) {
      walk(e.left);
      flat.push(e.right);
    } else flat.push(e);
  };
  walk(n);
  // Before the first text a plus may still add numbers.
  const at = flat.findIndex((e) => isText(e) || ts.isTemplateExpression(e));
  if (at < 0 || at > 1) return null;
  return flat.flatMap((e): Piece[] => (isText(e) ? [e.text] : ts.isTemplateExpression(e) ? templatePieces(e) : [e]));
}

/** The answers of the whole choice a value stands in: a ? this : b ? this : this. */
function answers(n: ts.Node): ts.Node[] {
  const branch = (x: ts.Node) => ts.isConditionalExpression(x.parent) && x.parent.condition !== x;
  let top = n;
  while (branch(top)) top = top.parent;
  const leaves = (x: ts.Node): ts.Node[] => (ts.isConditionalExpression(x) ? [...leaves(x.whenTrue), ...leaves(x.whenFalse)] : [x]);
  return top === n ? [] : leaves(top);
}

function shown(n: ts.Node, key: string): boolean {
  // Words in capitals only are what a person types to confirm real money. The engine compares them.
  if (!letters(key) || css(key) || /^[^a-z{]*$/.test(key)) return false;
  let p = n.parent;
  let from: ts.Node = n;
  while (ts.isParenthesizedExpression(p) || ts.isAsExpression(p) || ts.isSatisfiesExpression(p)) (from = p), (p = p.parent);
  if (ts.isImportDeclaration(p) || ts.isExportDeclaration(p) || ts.isLiteralTypeNode(p) || ts.isExternalModuleReference(p) || ts.isCaseClause(p)) return false;
  if (ts.isElementAccessExpression(p) || ts.isTaggedTemplateExpression(p) || ts.isEnumMember(p)) return false;
  if ((ts.isPropertyAssignment(p) || ts.isPropertySignature(p)) && p.name === from) return false;
  if (ts.isBinaryExpression(p) && COMPARE.has(p.operatorToken.kind)) return false;
  if ((ts.isCallExpression(p) || ts.isNewExpression(p)) && p.arguments?.includes(from as ts.Expression)) {
    const c = p.expression;
    if (SKIP_CALL.test(ts.isPropertyAccessExpression(c) ? c.name.text : ts.isIdentifier(c) ? c.text : c.kind === ts.SyntaxKind.ImportKeyword ? "fetch" : "")) return false;
  }
  // Inside an attribute that holds no text, at any depth of a choice.
  let up: ts.Node = from;
  let inJsx = false;
  let inText = false;
  if (ts.isCallExpression(p) && ts.isPropertyAccessExpression(p.expression) && p.expression.name.text === "join") return letters(key);
  while (up.parent && (ts.isConditionalExpression(up.parent) || ts.isBinaryExpression(up.parent) || ts.isParenthesizedExpression(up.parent) || ts.isTemplateSpan(up.parent) || ts.isTemplateExpression(up.parent))) {
    if (ts.isConditionalExpression(up.parent) && up.parent.condition === up) return false;
    inText ||= ts.isTemplateExpression(up.parent);
    up = up.parent;
  }
  if (up.parent && ts.isJsxExpression(up.parent)) {
    inJsx = true;
    const a = up.parent.parent;
    if (ts.isJsxAttribute(a) && SKIP_ATTR.test(a.name.getText())) return false;
    // One small word in an attribute that is no text is a value the code reads: level={full ? "near" : "ok"}.
    if (ts.isJsxAttribute(a) && /^\p{Ll}+$/u.test(key) && !inText && !WORD_PROP.test(a.name.getText()) && !/^(help|alt|aria-\w+|\w+Sub|\w+Label|\w+Text)$/.test(a.name.getText())) return false;
    // The value of a field is an id or a number, that of a row a text.
    if (ts.isJsxAttribute(a) && a.name.getText() === "value" && !words(key) && !/^\p{Lu}/u.test(key)) return false;
  }
  if (ts.isJsxAttribute(p)) return !SKIP_ATTR.test(p.name.getText()) && (words(key) || /^\p{Lu}/u.test(key));
  if (words(key)) return true;
  if (/^\p{L}{2,}\.$/u.test(key)) return true;
  // One of several answers, of which another is a text: n === 0 ? "today" : `in ${n} days`.
  if (/^\p{L}{2,}$/u.test(key) && answers(from).some((a) => a !== from && ((isText(a) && words(a.text)) || (ts.isTemplateExpression(a) && words(build(templatePieces(a)).key) && !css(build(templatePieces(a)).key))))) return true;
  // A single word chosen inside a text, such as `closed ${up ? "above" : "below"} ${price}`.
  for (let t: ts.Node = from, chosen = false; t.parent && t !== up; t = t.parent) {
    chosen ||= ts.isConditionalExpression(t.parent);
    if (chosen && ts.isTemplateExpression(t.parent) && /^\p{Lu}\p{Ll}{2,}$/u.test(key)) return true;
    if (chosen && ts.isTemplateExpression(t.parent) && /^\p{L}{2,}$/u.test(key)) return shown(t.parent, build(templatePieces(t.parent)).key);
  }
  if (!/^\p{Lu}|\{\d+\}/u.test(key) || !/\p{L}{2}/u.test(key)) return inJsx && (/^\p{L}{3,}$/u.test(key) || (/^\p{L}{2}$/u.test(key) && !ts.isJsxAttribute(up.parent!.parent)));
  return inJsx || (up.parent !== undefined && ts.isPropertyAssignment(up.parent) && WORD_PROP.test(up.parent.name.getText().replace(/"/g, "")));
}

/** The runs of text among the children of a JSX element. Icons at either end stay outside. */
function childRun(children: readonly ts.JsxChild[]): { pieces: Piece[]; first: ts.JsxChild; last: ts.JsxChild } | null {
  const list = children.filter((c) => !(ts.isJsxExpression(c) && !c.expression) && !(ts.isJsxText(c) && jsxText(c.text) === ""));
  const text = (c: ts.JsxChild) => (ts.isJsxText(c) ? jsxText(c.text) : ts.isJsxExpression(c) && c.expression && isText(c.expression) && !letters(c.expression.text) ? c.expression.text : null);
  const blank = (c: ts.JsxChild) => text(c)?.trim() === "";
  const outside = (c: ts.JsxChild) => ts.isJsxSelfClosingElement(c) || blank(c);
  let a = 0;
  let b = list.length;
  while (a < b && outside(list[a])) a++;
  while (b > a && outside(list[b - 1])) b--;
  const run = list.slice(a, b);
  if (!run.some((c) => ts.isJsxText(c) && letters(jsxText(c.text)))) return null;
  return { pieces: run.map((c) => text(c) ?? (ts.isJsxExpression(c) ? c.expression! : c)), first: run[0], last: run[run.length - 1] };
}

export function parse(code: string, file: string): ts.SourceFile {
  return ts.createSourceFile(file, code, ts.ScriptTarget.ES2022, true, file.endsWith("x") ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
}

/** Every text for people in the file, also those inside the values of another one. */
export function sites(sf: ts.SourceFile): Map<ts.Node, Site> {
  const out = new Map<ts.Node, Site>();
  let data = false;
  let every = false;
  const add = (at: ts.Node, kind: Site["kind"], start: number, end: number, pieces: Piece[]) =>
    out.set(at, { ...build(pieces), kind, start, end, line: sf.getLineAndCharacterOfPosition(start).line + 1, data });
  const visit = (n: ts.Node, inJoined: boolean) => {
    if (ts.isTypeNode(n) || ts.isImportDeclaration(n)) return;
    // Above a constant: `// i18n: data` when it is stored, `// i18n: keep` when it is never shown, `// i18n: words` when every word in it is shown.
    if (ts.isFunctionDeclaration(n) && /\/\/ i18n: keep\b/.test(sf.text.slice(n.getFullStart(), n.getStart(sf)))) return;
    if (ts.isVariableStatement(n)) {
      const mark = /\/\/ i18n: (data|keep|words)\b/.exec(sf.text.slice(n.getFullStart(), n.getStart(sf)))?.[1];
      if (mark === "keep") return;
      data = mark === "data";
      every = mark === "words";
      ts.forEachChild(n, (c) => visit(c, false));
      data = every = false;
      return;
    }
    // _t("Free") by hand, for a single word the rules leave out.
    if (ts.isCallExpression(n) && ts.isIdentifier(n.expression) && n.expression.text === "_t" && isText(n.arguments[0])) {
      data = true;
      add(n.arguments[0], "text", n.arguments[0].getStart(sf), n.arguments[0].end, [n.arguments[0].text]);
      data = false;
      return;
    }
    // plural(n, "coin") looks its word up itself, one and many.
    if (ts.isCallExpression(n) && ts.isIdentifier(n.expression) && n.expression.text === "plural") {
      const [, one, many] = n.arguments;
      data = true;
      if (one && isText(one)) add(one, "text", one.getStart(sf), one.end, [one.text]);
      if (many ? isText(many) : one && isText(one)) add(many ?? n, "text", n.getStart(sf), n.end, [many ? (many as ts.StringLiteral).text : `${(one as ts.StringLiteral).text}s`]);
      data = false;
      visit(n.arguments[0], false);
      return;
    }
    if (ts.isJsxElement(n) || ts.isJsxFragment(n)) {
      const run = childRun(n.children);
      if (run) add(n, "jsx", run.first.pos, run.last.end, run.pieces);
    }
    const plus = inJoined ? null : joined(n);
    const within = plus !== null || (inJoined && ts.isBinaryExpression(n));
    const pieces = plus ?? (inJoined ? null : isText(n) ? [n.text] : ts.isTemplateExpression(n) ? templatePieces(n) : null);
    if (pieces) {
      const key = build(pieces).key;
      if (every ? letters(key) && !(ts.isPropertyAssignment(n.parent) && n.parent.name === n) : shown(n, key)) add(n, ts.isJsxAttribute(n.parent) ? "attr" : "text", n.getStart(sf), n.end, pieces);
    }
    // The pieces of a joined text are part of it, not texts of their own; its values are looked at as usual.
    ts.forEachChild(n, (c) => visit(c, within && (isText(c) || ts.isTemplateExpression(c) || (ts.isBinaryExpression(c) && c.operatorToken.kind === ts.SyntaxKind.PlusToken))));
  };
  visit(sf, false);
  return out;
}

const HELPERS = `import { _t as _tr, _x } from "/src/i18n/t.ts";`;

/** The code with a lookup for each text in `known`, or null when there is none. Line numbers stay as they are. */
export function translateCalls(code: string, file: string, known: { has(key: string): boolean }): string | null {
  const place = placeOf(file);
  const sf = parse(code, file);
  const all = sites(sf);
  let hits = 0;
  const lines = (s: string) => s.split("\n").length - 1;
  const inner = (n: ts.Node, from: number, to: number): string => {
    let out = "";
    let at = from;
    const go = (c: ts.Node) => {
      const start = c.getFullStart();
      if (c.end <= from || start >= to) return;
      out += code.slice(at, start) + emit(c);
      at = c.end;
    };
    ts.forEachChild(n, go);
    return out + code.slice(at, to);
  };
  const emit = (n: ts.Node): string => {
    const s = all.get(n);
    if (!s || s.data || !known.has(s.key)) return inner(n, n.getFullStart(), n.end);
    hits++;
    const args = s.args.map((a) => {
      const text = emit(a).trim();
      return ts.isExpression(a) && !ts.isJsxElement(a) && !ts.isJsxFragment(a) && !ts.isJsxSelfClosingElement(a) ? `(${text})` : text;
    });
    // "Stop" is a button here and a price there: "Stop|App.tsx" in a language file counts for that file alone.
    const own = known.has(`${s.key}|${place}`) ? `${s.key}|${place}` : s.key;
    const call = `${s.kind === "jsx" && args.length ? "_x" : "_tr"}(${[JSON.stringify(own), ...args].join(", ")})`;
    const quoted = (t: string) => (t ? `{${JSON.stringify(t)}}` : "");
    const plain = (t: string) => (t ? JSON.stringify(t) : "");
    const now =
      s.kind === "jsx"
        ? `${quoted(s.before)}{${call}}${quoted(s.after)}`
        : s.kind === "attr"
          ? `{${[plain(s.before), call, plain(s.after)].filter(Boolean).join(" + ")}}`
          : s.before || s.after
            ? `(${[plain(s.before), call, plain(s.after)].filter(Boolean).join(" + ")})`
            : call;
    const was = code.slice(s.start, s.end);
    const missing = lines(was) - lines(now);
    // Inside the brackets of the call: a line break after `return` would end the statement.
    const padded = missing > 0 ? now.replace(/_(tr|x)\(/, (c) => `${c}/*${"\n".repeat(missing)}*/`) : now;
    if (s.kind !== "jsx") return code.slice(n.getFullStart(), s.start) + padded;
    // Only the children between the first and the last text change; the tags around them are looked at as usual.
    return inner(n, n.getFullStart(), s.start) + padded + inner(n, s.end, n.end);
  };
  const body = emit(sf);
  return hits ? `${HELPERS}${body}` : null;
}
