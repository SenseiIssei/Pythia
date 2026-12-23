// Headlines for the market on the chart, from the lists of articles the GDELT
// Project publishes for everyone (docs/DAYTRADING.md has the terms). A list is
// a packed text file with every article GDELT saw; new ones come each quarter
// of an hour. This window reads them itself, line by line, and keeps only
// headlines that can belong to one of our markets: title, outlet, time, link.
// Nothing about the person or the market goes out, everyone loads the same files.

import { BUSINESS, WIDE, type Subject, type Wide } from "./newsWords";

const FILES = "https://storage.googleapis.com/data.gdeltproject.org/gdeltv3/gal/";
export const QUARTER = 15 * 60_000;
/** A quarter's files are complete about four minutes into it. */
export const READY = 5 * 60_000;
/** The minutes of a quarter in which files appear. A third, tiny one comes now and then and is left out. */
const MINUTES = [1, 2];
export const MAX_HOURS = 6;
/** What one hour takes to load, measured on 2026-12-23. */
export const MB_PER_HOUR = 6;
const MAX_KEPT = 3000;
const MAX_LINE = 200_000;
const DAY = 86_400_000;

export interface Headline {
  title: string;
  /** "cnbc.com" */
  site: string;
  url: string;
  /** When it came out as the page says, or when GDELT saw it. */
  t: number;
}

/** Buying tips and price forecasts, adverts of shops and law firms, and pages that are no article. */
const JUNK = new RegExp(
  [
    "\\b(?:price predictions?|predictions?:|to buy (?:now|today|before|in|for)|should (?:you|i|investors) (?:buy|sell)|(?:i'd|i would) buy|buy (?:now|the dip)|(?:is|a) (?:it |the stock )?a buy|could (?:hit|reach|soar|be worth)|(?:will|could|to) (?:skyrocket|soar)|reach \\$\\d+|millionaires?)\\b",
    "\\b(?:casinos?|betting|promo codes?|coupons?|giveaways?|for sale|horoscope|sponsored|black friday|cyber monday|last-minute|year-end sale|holiday (?:deals?|sales?)|streaming sale|best deals|deals (?:on|at)|gta)\\b|\\d% off\\b",
    "\\b(?:lead[- ]plaintiff|deadline alert|(?:share|stock)holder alert|investor alert|law (?:offices?|firm)|class action (?:deadline|lawsuit)|securities (?:class action|fraud)|investors with losses|shareholders have opportunity|reminds .{0,60}(?:investors|shareholders))\\b",
    "\\b(?:archives|(?:share|stock) price(?: live|,)|news, quotes|per tola|per 10 grams)|\\u00bb [\\w ]+$",
  ].join("|"),
  "i",
);
/** Seen on 2026-12-23: years-old stories under today's date, satire, cricket. */
const SKIP = new Set(["digbycourier.ca", "theonion.com", "babylonbee.com", "ecb.co.uk"]);

const letters = (s: string) =>
  s
    .toLowerCase()
    .replace(/^the /, "")
    .replace(/[^\p{L}\p{N}]/gu, "");

/** The headline without the outlet's name behind it. */
export function cleanTitle(title: string, outlet: string, site: string): string {
  let t = title.replace(/[\p{Cc}\p{Cf}]/gu, " ").replace(/\s+/g, " ").trim();
  const names = [letters(outlet), letters(site), letters(site.split(".").slice(-2)[0] ?? "")].filter((x) => x.length > 1);
  for (let i = 0; i < 2; i++) {
    const cut = /^(.{12,}?)\s*(?:[|·»«-]|\u2013|\u2014)\s+([^|·»«\u2013\u2014]{2,60})$/u.exec(t);
    if (!cut || !names.some((n) => letters(cut[2]) === n || (n.length > 3 && letters(cut[2]).startsWith(n)))) break;
    t = cut[1];
  }
  return t.length > 220 ? `${t.slice(0, 217)}...` : t;
}

/** One line of a list; null for what is not an English headline we want to show. */
export function readLine(line: string, listed: number): Headline | null {
  // Most lines are in other languages; this spares reading them.
  if (line.length > MAX_LINE || !/"lang": ?"en"/.test(line)) return null;
  let r: { title?: unknown; url?: unknown; domain?: unknown; outletName?: unknown; date?: unknown };
  try {
    r = JSON.parse(line);
  } catch {
    return null;
  }
  if (typeof r.title !== "string" || typeof r.url !== "string" || typeof r.domain !== "string" || !/^https?:\/\/[^\s]+$/.test(r.url) || r.url.length > 1000) return null;
  const site = r.domain.slice(0, 80);
  if (SKIP.has(site)) return null;
  const title = cleanTitle(r.title, typeof r.outletName === "string" ? r.outletName : "", site);
  if (title.split(" ").length < 4 || JUNK.test(title) || JUNK.test(r.title)) return null;
  const said = Date.parse(String(r.date));
  const t = Number.isFinite(said) ? Math.min(said, listed) : listed;
  // Old pages turn up again when they are changed.
  return t < listed - DAY ? null : { title, site, url: r.url, t };
}

const stamp = (t: number) => new Date(t).toISOString().replace(/\D/g, "").slice(0, 14);
export const fileUrls = (quarter: number): string[] => MINUTES.map((m) => `${FILES}${stamp(quarter + m * 60_000)}.gal.json.gz`);

/** The newest quarter whose files should be there. */
export const newestQuarter = (now: number): number => Math.floor((now - READY) / QUARTER) * QUARTER;

/** Reads one packed list piece by piece; false if there is none. */
export async function readFile(url: string, each: (line: string) => void, signal: AbortSignal): Promise<boolean> {
  const r = await fetch(url, { signal, credentials: "omit", referrerPolicy: "no-referrer" });
  if (r.status === 404) return false;
  if (!r.ok || !r.body) throw new Error(`HTTP ${r.status}`);
  const reader = r.body.pipeThrough(new DecompressionStream("gzip")).getReader();
  const text = new TextDecoder();
  let rest = "";
  for (;;) {
    const { done, value } = await reader.read();
    rest += done ? text.decode() : text.decode(value, { stream: true });
    let from = 0;
    for (let at = rest.indexOf("\n"); at >= 0; at = rest.indexOf("\n", from)) {
      each(rest.slice(from, at));
      from = at + 1;
    }
    rest = rest.slice(from);
    if (done) break;
    if (rest.length > MAX_LINE * 5) throw new Error("not a list");
  }
  if (rest) each(rest);
  return true;
}

export interface NewsState {
  /** Newest first. */
  list: readonly Headline[];
  /** Quarters read, and those whose files were missing or could not be read. */
  read: ReadonlySet<number>;
  missing: ReadonlySet<number>;
  hours: number;
  busy: boolean;
  /** The last look failed: no connection, or an answer that is no list. */
  failed: boolean;
}

export const canRead = (): boolean => typeof DecompressionStream === "function";

let state: NewsState = { list: [], read: new Set(), missing: new Set(), hours: 1, busy: false, failed: false };
const heard = new Set<() => void>();
export const newsState = (): NewsState => state;
export function onNews(f: () => void): () => void {
  heard.add(f);
  return () => void heard.delete(f);
}
function set(p: Partial<NewsState>) {
  state = { ...state, ...p };
  heard.forEach((f) => f());
}

/** Fetches what is missing of the last hours, the newest first. `keep` says which headlines can matter to any market. */
export function readNews(keep: (title: string) => boolean, signal: AbortSignal, now = Date.now()): Promise<void> {
  // One at a time: a look that was called off ends before the next begins.
  running = running.then(() => (signal.aborted ? undefined : readOn(keep, signal, now)));
  return running;
}
let running: Promise<void> = Promise.resolve();

async function readOn(keep: (title: string) => boolean, signal: AbortSignal, now: number): Promise<void> {
  set({ busy: true, failed: false });
  try {
    const newest = newestQuarter(now);
    const oldest = newest - state.hours * 3_600_000;
    // What fell out of the longest look back is let go of.
    const end = newest - MAX_HOURS * 3_600_000;
    const read = new Set([...state.read].filter((q) => q > end));
    const missing = new Set([...state.missing].filter((q) => q > end));
    for (let q = newest; q > oldest; q -= QUARTER) {
      // A hole is looked at once more while it is fresh, later ones stay holes.
      if (read.has(q) || (missing.has(q) && q < newest - QUARTER)) continue;
      const found: Headline[] = [];
      const urls = fileUrls(q);
      const got = await Promise.all(
        urls.map((u, i) =>
          readFile(
            u,
            (line) => {
              const h = readLine(line, q + MINUTES[i] * 60_000);
              if (h && keep(h.title)) found.push(h);
            },
            signal,
          ),
        ),
      );
      if (got.some(Boolean)) {
        read.add(q);
        missing.delete(q);
      } else missing.add(q);
      const links = new Set(state.list.map((h) => h.url));
      const list = [...state.list, ...found.filter((h) => !links.has(h.url) && links.add(h.url))].filter((h) => h.t > now - DAY - MAX_HOURS * 3_600_000).sort((a, b) => b.t - a.t);
      set({ list: list.slice(0, MAX_KEPT), read: new Set(read), missing: new Set(missing) });
    }
  } catch {
    if (!signal.aborted) set({ failed: true });
  } finally {
    set({ busy: false });
  }
}

export const lookFurther = (): void => set({ hours: Math.min(MAX_HOURS, state.hours + 1) });

/** One story: the first headline of it and how many other sites carried the same. */
export interface Story extends Headline {
  others: number;
}

function stories(list: readonly Headline[], fits: (title: string) => boolean): Story[] {
  const by = new Map<string, { first: Headline; sites: Set<string> }>();
  for (const h of list) {
    if (!fits(h.title)) continue;
    const key = letters(h.title).slice(0, 60);
    const had = by.get(key);
    if (!had) by.set(key, { first: h, sites: new Set([h.site]) });
    else {
      had.sites.add(h.site);
      if (h.t < had.first.t) had.first = h;
    }
  }
  return [...by.values()].map(({ first, sites }) => ({ ...first, others: sites.size - 1 })).sort((a, b) => b.t - a.t);
}

export const storiesAbout = (list: readonly Headline[], s: Subject): Story[] => stories(list, (t) => s.about.test(t) && (!s.business || BUSINESS.test(t)));
/** The general ones, without those already shown for the market itself. */
export const storiesWide = (list: readonly Headline[], w: Wide, s: Subject | null): Story[] => stories(list, (t) => WIDE[w].about.test(t) && !s?.about.test(t));
