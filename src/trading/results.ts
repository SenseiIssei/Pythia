// When a company will probably report its next quarterly numbers. No free
// source gives announced dates to every user, so this is an estimate from the
// company's own past: the same quarter a year ago, 52 weeks on. How often that
// is right was counted (docs/DAYTRADING.md), and the page says it beside the
// date. A day the person types in, from the company's own page, goes first.

import type { Filing } from "./filings";

const DAY = 86_400_000;
/** The same weekday a year later. */
const YEAR = 364;
/** Counted on 2026-12-23 with this very function, US companies, 2019 to 2026. */
export const HIT = { day: 49, week: 94, cases: 18_174 };
/** An estimate this many days past without numbers is shown no more. */
const OVERDUE = 14;

let nyParts: Intl.DateTimeFormat | null = null;
/** Day since 1970 and hour of the day in New York. */
export function inNewYork(t: number): { day: number; hour: number } {
  nyParts ??= new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", year: "numeric", month: "numeric", day: "numeric", hour: "numeric", minute: "numeric", hourCycle: "h23" });
  const p: Record<string, number> = {};
  for (const x of nyParts.formatToParts(t)) p[x.type] = Number(x.value);
  return { day: Date.UTC(p.year, p.month - 1, p.day) / DAY, hour: p.hour + p.minute / 60 };
}

const isNumbers = (f: Filing) => f.form === "8-K" && /(^|,)\s*2\.02/.test(f.items);
const isReport = (f: Filing) => f.form === "10-Q" || f.form === "10-K";

/** The moments the numbers of each quarter came out, oldest first: the last results notice before each quarterly or annual report, or the report itself. */
function releases(list: readonly Filing[]): { out: number[]; later: number[] } {
  const all = [...list].sort((a, b) => a.t - b.t);
  const notes = all.filter(isNumbers).map((f) => f.t);
  const out: number[] = [];
  let before = -Infinity;
  for (const r of all.filter(isReport)) {
    const own = notes.filter((t) => t > before && t <= r.t + DAY && r.t - t <= 60 * DAY);
    out.push(own.length ? own[own.length - 1] : r.t);
    before = r.t;
  }
  return { out, later: notes.filter((t) => t > before + DAY) };
}

export interface NextResults {
  /** Day since 1970, New York's calendar. */
  day: number;
  /** The same quarter's numbers a year before, ms. */
  was: number;
  /** Outside trading hours a year before; null when the filing came during them, often hours after the numbers. */
  part: "before" | "after" | null;
}

/** null: too little is known, as with companies from abroad, whose filings do not say which one has the numbers. */
export function nextResults(list: readonly Filing[], now: number): NextResults | null {
  const { out, later } = releases(list);
  if (out.length < 4) return null;
  const guess = (last: number): NextResults | null => {
    const from = inNewYork(last).day;
    for (const was of out) {
      const w = inNewYork(was);
      const day = w.day + YEAR;
      if (day <= from + 30) continue;
      return day - from > 150 ? null : { day, was, part: w.hour < 9.5 ? "before" : w.hour >= 16 ? "after" : null };
    }
    return null;
  };
  let next = guess(out[out.length - 1]);
  // Numbers are out, the full report is still to come. Anything far from the expected day is an early hint, not the numbers.
  const came = next && later.filter((t) => Math.abs(inNewYork(t).day - next!.day) <= OVERDUE);
  if (came?.length) next = guess(came[came.length - 1]);
  return next && next.day >= inNewYork(now).day - OVERDUE ? next : null;
}

// ── what is known about each company, kept on this device ──

export interface Known {
  cik: number;
  name: string;
  /** The estimate, if there is one. */
  guess: NextResults | null;
  /** The day the person typed in. */
  own: number | null;
}
export interface Expected {
  cik: number;
  name: string;
  day: number;
  part: NextResults["part"];
  own: boolean;
}
const KEY = "pythia.results";
/** Companies remembered; the one not touched for the longest time goes first. */
const MOST = 60;

const wholeDay = (x: unknown): x is number => Number.isInteger(x) && (x as number) > 0 && (x as number) < 100_000;
export function cleanKnown(raw: unknown): Known[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .flatMap((k: Partial<Known> | null): Known[] => {
      if (!k || !Number.isInteger(k.cik) || typeof k.name !== "string") return [];
      const g = k.guess;
      const guess = g && wholeDay(g.day) && Number.isFinite(g.was) ? { day: g.day, was: g.was, part: g.part === "before" || g.part === "after" ? g.part : null } : null;
      return [{ cik: k.cik!, name: k.name.slice(0, 60), guess, own: wholeDay(k.own) ? k.own : null }];
    })
    .slice(-MOST);
}

let list: Known[] | null = null;
const heard = new Set<() => void>();
export function known(): readonly Known[] {
  if (!list) {
    try {
      list = cleanKnown(JSON.parse(localStorage.getItem(KEY) ?? "[]"));
    } catch {
      list = [];
    }
  }
  return list;
}
export function onKnown(f: () => void): () => void {
  heard.add(f);
  return () => void heard.delete(f);
}
function put(c: { cik: number; name: string }, change: Partial<Known>): void {
  const old = known().find((k) => k.cik === c.cik) ?? { cik: c.cik, name: c.name, guess: null, own: null };
  const next = { ...old, name: c.name, ...change };
  if (JSON.stringify(old) === JSON.stringify(next) && known().includes(old)) return;
  const rest = known().filter((k) => k.cik !== c.cik);
  // Nothing known about it: no need to remember it.
  list = (next.guess || next.own ? [...rest, next] : rest).slice(-MOST);
  try {
    localStorage.setItem(KEY, JSON.stringify(list));
  } catch {
    // Known until the window closes.
  }
  for (const f of heard) f();
}
export const noteGuess = (c: { cik: number; name: string }, guess: NextResults | null) => put(c, { guess });
export const setOwnDay = (c: { cik: number; name: string }, own: number | null) => put(c, { own });

/** The day that counts for a company now: the typed one until it has passed, then the estimate. */
export function expected(k: Known, today: number): Expected | null {
  const own = k.own != null && k.own >= today;
  const day = own ? k.own! : k.guess && k.guess.day >= today - OVERDUE ? k.guess.day : null;
  // Shortly after a typed day the estimate means the same numbers, which are out.
  if (day == null || (!own && k.own != null && Math.abs(day - k.own) <= 30)) return null;
  return { cik: k.cik, name: k.name, day, part: own ? null : k.guess!.part, own };
}

/** Everything ahead, soonest first. */
export const allExpected = (ks: readonly Known[], today: number): Expected[] => ks.flatMap((k) => expected(k, today) ?? []).sort((a, b) => a.day - b.day || a.name.localeCompare(b.name));

/** "in 12 days", "tomorrow", "expected 3 days ago". */
export function untilWords(day: number, today: number): string {
  const n = day - today;
  return n === 0 ? "today" : n === 1 ? "tomorrow" : n > 1 ? `in ${n} days` : n === -1 ? "expected yesterday" : `expected ${-n} days ago`;
}
