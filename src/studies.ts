// The lab's studies as a list, worked out from its README and the write-ups.
// Pure functions only. They run when the app is built (scripts/studies-plugin.ts),
// so the app carries the finished list and loads a write-up when somebody opens
// it, and again in the app for write-ups the engine has newer.

import { parseBlocks, plainText } from "./markdown";

export interface ReadmeRow {
  /** The experiment's code name, from the first `code` span: "xs_daily". */
  key: string;
  /** The first cell as plain text: "xs_daily (M4)". */
  label: string;
  question: string;
  answer: string;
  /** The answer's own date, else the table's. */
  date: string | null;
  /** The write-up the row points to (`results/<name>.md`), when there is one. */
  file: string | null;
}

const DATE = /(\d{4}-\d{2}-\d{2})/;

/**
 * The "Results so far" table of the lab README: one row per experiment with
 * the question it asked and the answer it got.
 */
export function parseResultsTable(readme: string, files: readonly string[] = []): ReadmeRow[] {
  const start = readme.search(/^##\s+Results so far/m);
  if (start < 0) return [];
  const rest = readme.slice(start);
  const next = rest.slice(2).search(/^##\s/m);
  const section = next < 0 ? rest : rest.slice(0, next + 2);
  const table = parseBlocks(section).find((b) => b.t === "table");
  if (!table || table.t !== "table") return [];
  const tableDate = DATE.exec(table.head.join(" "))?.[1] ?? null;
  const known = new Set(files);
  return table.rows
    .filter((r) => r.length >= 3 && r[0].trim())
    .map((r) => {
      const key = /`([^`]+)`/.exec(r[0])?.[1] ?? plainText(r[0]);
      const answer = r[2];
      const linked = /results\/([\w-]+)\.md/.exec(answer)?.[1] ?? null;
      const dates = [...answer.matchAll(/\((\d{4}-\d{2}-\d{2})\)/g)];
      return {
        key,
        label: plainText(r[0]),
        question: plainText(r[1]),
        answer: plainText(answer),
        date: dates.length ? dates[dates.length - 1][1] : tableDate,
        file: linked ?? (known.has(key) ? key : null),
      };
    });
}

/**
 * The first sentences of a text, enough to say something (at least `min`
 * characters, so a bare "No." keeps its reason), cut at `max` on a word.
 */
export function oneLine(text: string, min = 40, max = 240): string {
  const t = plainText(text).replace(/\s*See `?results\/[\w-]+\.md`?\.?/g, "").trim();
  const sentences = t.split(/(?<=[.!?])\s+(?=[A-Z0-9"(])/);
  let out = "";
  for (const s of sentences) {
    out = out ? `${out} ${s}` : s;
    if (out.length >= min) break;
  }
  if (out.length <= max) return out;
  const cut = out.slice(0, max);
  return `${cut.slice(0, Math.max(cut.lastIndexOf(" "), max * 0.6)).replace(/[,;:]$/, "")}...`;
}

/** The paragraph that starts with "**Verdict", as plain text, or null. */
export function studyVerdict(md: string): string | null {
  const at = md.search(/\*\*Verdict\b/);
  if (at < 0) return null;
  const para = md.slice(at).split(/\n\s*\n/)[0];
  const text = plainText(para).replace(/^Verdict\s*:?\s*/i, "").trim();
  return text || null;
}

/** A write-up's title from its first heading, without the bookkeeping. */
export function studyTitle(md: string, name: string): string {
  const h = /^#\s+(.+)$/m.exec(md)?.[1];
  const t = h ? plainText(h).replace(/\s*\((pre-registration|generated [^)]*)\)\s*$/i, "").trim() : "";
  return t && t !== name ? t : humanName(name);
}

/** "alpaca_universe" -> "Alpaca universe". */
export function humanName(name: string): string {
  const s = name.replace(/[_-]+/g, " ").trim();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/** The newest date a write-up mentions near its top (generated or written on). */
export function studyDate(md: string): string | null {
  const m = /(?:generated|written|^)\s*(\d{4}-\d{2}-\d{2})/im.exec(md) ?? DATE.exec(md);
  return m ? m[1] : null;
}

/** The question as a short title: up to its first stop, at most `max` characters. */
export function shortQuestion(q: string, max = 90): string {
  const t = plainText(q).replace(/\s*\([^)]*\)/g, "");
  const stop = t.search(/[?]|[.:;](\s|$)/);
  let s = stop > 0 ? t.slice(0, stop + (t[stop] === "?" ? 1 : 0)) : t;
  if (s.length > max) s = `${s.slice(0, s.lastIndexOf(" ", max)).replace(/[,;:]$/, "")}...`;
  return s;
}

export type VerdictKind = "works" | "open" | "ruled_out" | "info";

/** What a verdict amounts to, from how it starts. */
export function verdictKind(verdict: string): VerdictKind {
  const v = verdict.trim().toLowerCase();
  if (/^(yes\b|passes\b|works\b)/.test(v)) return "works";
  if (/^(candidate|partly|forward evidence|a real family|signal yes|forecast partly|promising)/.test(v)) return "open";
  // "No new book, but a useful answer": a finding, not a dead end.
  if (/^no\b[^.]*\bbut\b/.test(v)) return "info";
  if (/^(no\b|negative|nothing passes|fails?\b|dead\b)/.test(v)) return "ruled_out";
  return "info";
}

export function verdictBadge(kind: VerdictKind): { label: string; tone: "green" | "amber" | "neutral" } {
  switch (kind) {
    case "works":
      return { label: "works", tone: "green" };
    case "open":
      return { label: "promising, unproven", tone: "amber" };
    case "ruled_out":
      return { label: "ruled out", tone: "neutral" };
    default:
      return { label: "measured", tone: "neutral" };
  }
}

export interface StudyView {
  id: string;
  title: string;
  /** The code name and tag, for people who know the lab: "xs_daily (M4)". */
  code: string;
  verdict: string;
  kind: VerdictKind;
  date: string | null;
  /** The write-up's name under results/, when there is one. */
  file: string | null;
  /** "sweep" for the strategy-family sweep's write-ups, which read as one group. */
  group: "study" | "sweep";
}

const isSweep = (name: string) => name === "families_summary" || name.startsWith("family_");

export interface SweepTable {
  date: string | null;
  /** The bold line under the table: "Nothing passes." */
  summary: string | null;
  /** One row per sub-family: its number, its name and the README's verdict. */
  rows: { family: number; label: string; verdict: string }[];
}

/** The README's "Strategy-family sweep" section: its table and its one-line conclusion. */
export function parseSweepTable(readme: string): SweepTable {
  const start = readme.search(/^##\s+Strategy-family sweep/m);
  if (start < 0) return { date: null, summary: null, rows: [] };
  const rest = readme.slice(start);
  const next = rest.slice(2).search(/^##\s/m);
  const section = next < 0 ? rest : rest.slice(0, next + 2);
  const blocks = parseBlocks(section);
  const date = blocks[0]?.t === "h" ? (DATE.exec(blocks[0].text)?.[1] ?? null) : null;
  const ti = blocks.findIndex((b) => b.t === "table");
  const table = blocks[ti];
  if (!table || table.t !== "table") return { date, summary: null, rows: [] };
  const col = table.head.findIndex((h) => /verdict/i.test(h));
  const rows = table.rows
    .map((r) => {
      const m = /^(\d+)\s+(.*)$/.exec(plainText(r[0] ?? ""));
      return m && col >= 0 ? { family: Number(m[1]), label: m[2], verdict: plainText(r[col] ?? "") } : null;
    })
    .filter((r): r is { family: number; label: string; verdict: string } => r !== null);
  const after = blocks.slice(ti + 1).find((b) => b.t === "p");
  const bold = after && after.t === "p" ? /^\*\*([^*]+)\*\*/.exec(after.text)?.[1] ?? null : null;
  return { date, summary: bold, rows };
}

/** A sweep write-up's verdict from the README's table: "Breakout, top 10: Fails deflation only." */
function sweepVerdict(name: string, family: number | null, sweep: SweepTable): string | null {
  if (name === "families_summary") return sweep.summary;
  const rows = sweep.rows.filter((r) => r.family === family);
  if (!rows.length) return null;
  if (rows.length === 1) return rows[0].verdict;
  return rows.map((r) => `${r.label.charAt(0).toUpperCase()}${r.label.slice(1)}: ${oneLine(r.verdict, 1)}`).join(" ");
}

/** What the list needs from the lab README. */
export interface StudyTable {
  rows: { key: string; label: string; short: string; verdict: string; date: string | null; file: string | null }[];
  sweep: SweepTable;
}

/** What the list needs from one write-up. */
export interface StudyFacts {
  title: string;
  /** Its own verdict, else its first paragraph, in a line. */
  verdict: string | null;
  date: string | null;
  /** A write-up of the strategy-family sweep: the family's number and its sentence. */
  family?: number;
  familyTitle?: string;
}

/** Made when the app is built: the list, and which file holds which text. */
export interface StudyIndex {
  table: StudyTable;
  facts: Record<string, StudyFacts>;
  files: string[];
  inPack: Record<string, number>;
}

export function studyTable(readme: string, names: readonly string[]): StudyTable {
  return {
    rows: parseResultsTable(readme, names).map((r) => ({ key: r.key, label: r.label, short: shortQuestion(r.question), verdict: oneLine(r.answer), date: r.date, file: r.file })),
    sweep: parseSweepTable(readme),
  };
}

export function studyFacts(md: string, name: string): StudyFacts {
  const said = studyVerdict(md) ?? firstParagraph(md);
  const f: StudyFacts = { title: studyTitle(md, name), verdict: said ? oneLine(said) : null, date: studyDate(md) };
  if (!isSweep(name)) return f;
  const n = /Family (\d+):/.exec(md)?.[1];
  const words = /Family \d+:\s*([\s\S]*?)(?:\n\s*\n|```|$)/.exec(md)?.[1]?.replace(/\s+/g, " ").trim().replace(/\.$/, "");
  if (n) f.family = Number(n);
  if (words) f.familyTitle = shortQuestion(`${words.charAt(0).toUpperCase()}${words.slice(1)}`);
  return f;
}

/**
 * One list of studies from the README's tables and the write-ups. A README row
 * gives the verdict and the question; a write-up no row points to gets its
 * verdict from its own "**Verdict" paragraph. Newest first.
 */
export function buildStudies({ rows, sweep }: StudyTable, docs: Record<string, StudyFacts>): StudyView[] {
  const claimed = new Set<string>();
  const ids = new Set<string>();
  const out: StudyView[] = [];
  for (const r of rows) {
    if (r.file) claimed.add(r.file);
    let id = r.file ?? r.key;
    for (let n = 2; ids.has(id); n++) id = `${r.file ?? r.key}#${n}`;
    ids.add(id);
    // A write-up's own heading names it better than a long question does.
    const heading = r.file ? docs[r.file]?.title : undefined;
    out.push({
      id,
      title: heading && heading !== humanName(r.file!) && !claimedTwice(rows, r.file) ? heading : r.short,
      code: r.label,
      verdict: r.verdict,
      kind: verdictKind(r.verdict),
      date: r.date,
      file: r.file,
      group: "study",
    });
  }
  for (const name of Object.keys(docs).sort()) {
    if (claimed.has(name) || ids.has(name)) continue;
    const f = docs[name];
    const inSweep = isSweep(name);
    const fromSweep = inSweep ? sweepVerdict(name, f.family ?? null, sweep) : null;
    // A family's verdict joins its sub-families' lines; keep them all.
    const verdict = (fromSweep ? oneLine(fromSweep, 240) : f.verdict) || "No verdict written yet.";
    const subs = inSweep ? sweep.rows.filter((r) => r.family === f.family) : [];
    ids.add(name);
    out.push({
      id: name,
      title: f.familyTitle ?? f.title,
      code: name,
      verdict,
      kind: subs.length > 1 && subs.every((r) => verdictKind(r.verdict) === "ruled_out") ? "ruled_out" : verdictKind(verdict),
      date: inSweep && sweep.date ? sweep.date : f.date,
      file: name,
      group: inSweep ? "sweep" : "study",
    });
  }
  return out.sort((a, b) => (b.date ?? "").localeCompare(a.date ?? "") || a.title.localeCompare(b.title));
}

/** Two README rows sharing a write-up keep their questions apart as titles. */
function claimedTwice(rows: StudyTable["rows"], file: string | null): boolean {
  return !!file && rows.filter((r) => r.file === file).length > 1;
}

function firstParagraph(md: string): string | null {
  const p = parseBlocks(md).find((b) => b.t === "p");
  return p && p.t === "p" ? p.text : null;
}
