// The days on which official numbers and interest rate decisions come out.
// The dates are written down here, read from the offices' own pages (sources
// and terms in docs/DAYTRADING.md); nothing is downloaded, because none of
// them offers a calendar an app may read. An office can move a date, so the
// page shows when they were last checked.

/** When the dates below were last compared with the official pages. */
export const CHECKED = Date.UTC(2026, 11, 23);

export type EventKind = "cpi" | "jobs" | "fed" | "ecb" | "gdp" | "ppi";

interface KindInfo {
  title: string;
  /** On the chart. */
  short: string;
  /** The ones that move most markets. */
  big: boolean;
  region: "US" | "EU";
  zone: "America/New_York" | "Europe/Berlin";
  time: string;
  what: string;
  dates: string;
}

export const KINDS: Record<EventKind, KindInfo> = {
  cpi: {
    title: "US inflation (CPI)",
    short: "CPI",
    big: true,
    region: "US",
    zone: "America/New_York",
    time: "08:30",
    what: "How much prices rose for consumers. It shapes what the Fed does with interest rates.",
    dates: "2026-10-14 2026-11-10 2026-12-10 2027-01-13 2027-02-11 2027-03-10 2027-04-13 2027-05-12 2027-06-10 2027-07-14 2027-08-11 2027-09-14 2027-10-14 2027-11-10 2027-12-10",
  },
  jobs: {
    title: "US jobs report",
    short: "Jobs",
    big: true,
    region: "US",
    zone: "America/New_York",
    time: "08:30",
    what: "New jobs, unemployment and wages of the month before.",
    dates: "2026-10-02 2026-11-06 2026-12-04 2027-01-08 2027-02-05 2027-03-05 2027-04-02 2027-05-07 2027-06-04 2027-07-02 2027-08-06 2027-09-03 2027-10-08 2027-11-05 2027-12-03",
  },
  fed: {
    title: "Fed interest rate decision",
    short: "Fed",
    big: true,
    region: "US",
    zone: "America/New_York",
    time: "14:00",
    what: "The US central bank says what it does with interest rates. The press conference usually starts half an hour later and can move prices again.",
    // * with new projections.
    dates: "2026-10-28 2026-12-09* 2027-01-27 2027-03-17* 2027-04-28 2027-06-09* 2027-07-28 2027-09-15* 2027-10-27 2027-11-17*",
  },
  ecb: {
    title: "ECB interest rate decision",
    short: "ECB",
    big: false,
    region: "EU",
    zone: "Europe/Berlin",
    time: "14:15",
    what: "The central bank of the euro area says what it does with interest rates. The press conference starts half an hour later.",
    dates: "2026-10-29 2026-12-17 2027-02-04 2027-03-18 2027-04-29 2027-06-10 2027-07-22 2027-09-09 2027-10-28 2027-12-16",
  },
  gdp: {
    title: "US growth and PCE inflation",
    short: "GDP, PCE",
    big: false,
    region: "US",
    zone: "America/New_York",
    time: "08:30",
    what: "How fast the economy grew, and the inflation measure the Fed itself aims at.",
    dates: "2026-10-29 2026-11-25 2026-12-23 2027-01-28 2027-02-25 2027-03-31 2027-04-29 2027-05-27 2027-06-25 2027-07-29 2027-08-25 2027-09-30 2027-10-28 2027-11-24 2027-12-22",
  },
  ppi: {
    title: "US producer prices (PPI)",
    short: "PPI",
    big: false,
    region: "US",
    zone: "America/New_York",
    time: "08:30",
    what: "What companies get for their goods, often a hint at later inflation.",
    dates: "2026-10-15 2026-11-13 2026-12-15 2027-01-14 2027-02-12 2027-03-12 2027-04-14 2027-05-13 2027-06-11 2027-07-15 2027-08-10 2027-09-10 2027-10-15 2027-11-12 2027-12-15",
  },
};

export interface MarketEvent {
  id: string;
  kind: EventKind;
  /** When it comes out, ms since 1970 (UTC). */
  t: number;
  /** Which month or estimate, or what is special; empty if nothing. */
  note: string;
}

/** The moment a clock in `zone` shows this date and time. */
export function zonedTime(date: string, time: string, zone: string): number {
  const want = Date.parse(`${date}T${time}:00Z`);
  const p: Record<string, number> = {};
  const f = new Intl.DateTimeFormat("en-US", { timeZone: zone, hourCycle: "h23", year: "numeric", month: "numeric", day: "numeric", hour: "numeric", minute: "numeric" });
  for (const x of f.formatToParts(want)) p[x.type] = Number(x.value);
  // How far that zone's clock runs from UTC. It changes at night only, hours away from any release.
  return want - (Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute) - want);
}

// i18n: words
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
// i18n: words
const ESTIMATE = ["first", "second", "third"];

function noteFor(kind: EventKind, date: string, star: boolean): string {
  if (kind === "fed") return star ? "With new projections" : "";
  if (kind === "ecb") return "";
  const m = Number(date.slice(5, 7)) - 1;
  const before = MONTHS[(m + 11) % 12];
  // January, April, July and October bring the first look at the quarter just ended.
  return kind === "gdp" ? `Inflation of ${before}, ${ESTIMATE[m % 3]} estimate of growth` : `For ${before}`;
}

let list: MarketEvent[] | null = null;

/** Every known release, the oldest first. */
export function allEvents(): readonly MarketEvent[] {
  return (list ??= (Object.keys(KINDS) as EventKind[])
    .flatMap((kind) => {
      const k = KINDS[kind];
      return k.dates.split(" ").map((d) => {
        const date = d.slice(0, 10);
        return { id: `${kind}:${date}`, kind, t: zonedTime(date, k.time, k.zone), note: noteFor(kind, date, d.endsWith("*")) };
      });
    })
    .sort((a, b) => a.t - b.t));
}

export const HOUR = 3_600_000;
/** From here on the chart page mentions what comes next, then warns, and says so for a while after. */
export const MENTION = 24 * HOUR;
export const WARN = HOUR;
export const AFTER = HOUR / 2;

export interface EventState {
  phase: "ahead" | "soon" | "out";
  /** Everything that comes out at that moment. */
  events: MarketEvent[];
}

/** What the chart page should say now, and when to look again. */
export function eventState(now: number, events: readonly MarketEvent[] = allEvents()): { state: EventState | null; next: number } {
  const e = events.find((x) => x.t + AFTER > now);
  if (!e) return { state: null, next: Infinity };
  const same = events.filter((x) => x.t === e.t);
  if (now >= e.t) return { state: { phase: "out", events: same }, next: e.t + AFTER };
  if (now >= e.t - WARN) return { state: { phase: "soon", events: same }, next: e.t };
  if (now >= e.t - MENTION) return { state: { phase: "ahead", events: same }, next: e.t - WARN };
  return { state: null, next: e.t - MENTION };
}

/** Names of what comes out together: "US inflation (CPI) and US jobs report". */
export const eventNames = (list: readonly MarketEvent[]) => list.map((e) => KINDS[e.kind].title).join(" and ");

/** "today", "tomorrow", "in 12 days", by the calendar of this device. */
export function daysAway(t: number, now: number): string {
  const day = (x: number) => {
    const d = new Date(x);
    return Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 86_400_000;
  };
  const n = day(t) - day(now);
  return n === 0 ? "today" : n === 1 ? "tomorrow" : n === -1 ? "yesterday" : n > 0 ? `in ${n} days` : `${-n} days ago`;
}

/** For the chart: one mark per moment, "CPI" or "CPI, Jobs". */
export interface EventMark {
  t: number;
  label: string;
}

let marks: EventMark[] | null = null;

export function eventMarks(): readonly EventMark[] {
  if (marks) return marks;
  marks = [];
  for (const e of allEvents()) {
    const last = marks[marks.length - 1];
    if (last?.t === e.t) last.label += `, ${KINDS[e.kind].short}`;
    else marks.push({ t: e.t, label: KINDS[e.kind].short });
  }
  return marks;
}
