// One check over all files together: what does not add up? Every finding names
// what the files do not explain; whether that matters is for the person to say.

import { isFiat, type Clock, type TaxFile, type TaxRow } from "./taxFiles";

const HOUR = 3_600_000;
const DAY = 24 * HOUR;
/** A stretch without any row that is worth a question. */
export const QUIET = 90 * DAY;
/** A transfer arrives within this time. */
const ARRIVES = 3 * DAY;
/** The network keeps a part; a larger difference is another transfer. */
const KEPT = 0.05;

export interface CoinGap {
  coin: string;
  amount: number;
  count: number;
  first: number;
  places: string[];
}

export interface TaxCheck {
  /** All rows in time order, each once. */
  rows: TaxRow[];
  /** Rows that stood in two files and count once. */
  twice: number;
  /** The same exchange in two kinds of files over the same time: everything counts double. */
  doubled: { place: string; formats: string[] }[];
  /** More left than was ever there: a purchase is missing. */
  short: CoinGap[];
  /** Came in from outside, and no file shows from where. */
  arrived: CoinGap[];
  /** Left, and no file shows where it went. */
  left: CoinGap[];
  /** Transfers found on both ends. */
  matched: number;
  /** Both ends of them, with what arrived. */
  pairs: ReadonlyMap<TaxRow, number>;
  /** Balances in the file that no row explains. */
  jumps: { place: string; coin: string; t: number; /** At the very first row: the account is older than the file. */ start: boolean }[];
  quiet: { place: string; from: number; to: number }[];
  /** Rows the files do not explain well enough; not in the export. */
  unclear: TaxRow[];
  /** Places with their first and last row. */
  places: { place: string; from: number; to: number; rows: number }[];
}

/** Germany's summer time runs from the last Sunday in March to the last Sunday in October, at 01:00 UTC. */
function berlinSummer(t: number): boolean {
  const y = new Date(t).getUTCFullYear();
  const turn = (month: number) => {
    const end = new Date(Date.UTC(y, month + 1, 0, 1));
    return end.getTime() - end.getUTCDay() * DAY;
  };
  return t >= turn(2) && t < turn(9);
}

/** A clock time that was read as if it were UTC, moved to the instant it means. */
export function fromClock(t: number, clock: Clock): number {
  if (clock === "utc") return t;
  if (clock === "berlin") return berlinSummer(t - 2 * HOUR) ? t - 2 * HOUR : t - HOUR;
  const d = new Date(t);
  return new Date(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate(), d.getUTCHours(), d.getUTCMinutes(), d.getUTCSeconds(), d.getUTCMilliseconds()).getTime();
}

function collect(map: Map<string, CoinGap>, coin: string, amount: number, t: number, place: string) {
  const g = map.get(coin);
  if (!g) map.set(coin, { coin, amount, count: 1, first: t, places: [place] });
  else {
    g.amount += amount;
    g.count++;
    g.first = Math.min(g.first, t);
    if (!g.places.includes(place)) g.places.push(place);
  }
}
const listOf = (map: Map<string, CoinGap>) => [...map.values()].sort((a, b) => b.count - a.count || a.coin.localeCompare(b.coin));

/** All files as one list, without the rows that stand in two of them. */
function merge(files: readonly TaxFile[]): { rows: TaxRow[]; twice: number } {
  const rows: TaxRow[] = [];
  let twice = 0;
  const seen = new Map<string, number>();
  for (const f of files) {
    const alone = files.every((o) => o === f || o.format !== f.format);
    // Two equal rows inside one file are two trades; the same row in the next file is an overlap.
    const here = new Map<string, number>();
    for (const r of f.rows) {
      const t = fromClock(r.t, f.clock);
      if (alone) {
        rows.push(t === r.t ? r : { ...r, t });
        continue;
      }
      const key = `${f.format}|${r.place}|${t}|${r.type}|${r.got}|${r.gotCoin}|${r.gave}|${r.gaveCoin}|${r.id}`;
      const n = (here.get(key) ?? 0) + 1;
      here.set(key, n);
      if (n <= (seen.get(key) ?? 0)) twice++;
      else rows.push(t === r.t ? r : { ...r, t });
    }
    for (const [k, n] of here) if (n > (seen.get(k) ?? 0)) seen.set(k, n);
  }
  rows.sort((a, b) => a.t - b.t);
  return { rows, twice };
}

function doubledPlaces(files: readonly TaxFile[]): TaxCheck["doubled"] {
  const spans = new Map<string, { place: string; format: string; from: number; to: number }>();
  for (const f of files) {
    for (const r of f.rows) {
      if (r.kind !== "trade") continue;
      const k = `${r.place.toLowerCase()}|${f.format}`;
      const s = spans.get(k);
      if (!s) spans.set(k, { place: r.place, format: f.format, from: r.t, to: r.t });
      else {
        s.from = Math.min(s.from, r.t);
        s.to = Math.max(s.to, r.t);
      }
    }
  }
  const out = new Map<string, { place: string; formats: string[] }>();
  const list = [...spans.values()];
  for (const a of list) {
    for (const b of list) {
      if (a === b || a.place.toLowerCase() !== b.place.toLowerCase() || a.from > b.to || b.from > a.to) continue;
      const hit = out.get(a.place.toLowerCase()) ?? { place: a.place, formats: [] };
      if (!hit.formats.includes(a.format)) hit.formats.push(a.format);
      out.set(a.place.toLowerCase(), hit);
    }
  }
  return [...out.values()];
}

/** Withdrawals and the deposits they became at another place. The value is what arrived. */
function pairTransfers(rows: readonly TaxRow[]): Map<TaxRow, number> {
  const outs = new Map<string, TaxRow[]>();
  for (const r of rows) {
    if (r.kind !== "out" || isFiat(r.gaveCoin)) continue;
    const list = outs.get(r.gaveCoin);
    if (list) list.push(r);
    else outs.set(r.gaveCoin, [r]);
  }
  const found = new Map<TaxRow, number>();
  const start = new Map<string, number>();
  for (const r of rows) {
    if (r.kind !== "in") continue;
    const list = outs.get(r.gotCoin);
    if (!list) continue;
    let i = start.get(r.gotCoin) ?? 0;
    while (i < list.length && list[i].t < r.t - ARRIVES) i++;
    start.set(r.gotCoin, i);
    let best: TaxRow | null = null;
    // An hour ahead is allowed: exchanges write the time of the booking, not of the transfer.
    for (; i < list.length && list[i].t <= r.t + HOUR; i++) {
      const o = list[i];
      const lost = o.gave - r.got;
      const allowed = o.gave * KEPT + (o.feeCoin === o.gaveCoin ? o.fee : 0);
      if (o.place === r.place || found.has(o) || lost < -o.gave * 1e-6 || lost > allowed) continue;
      if (!best || o.gave < best.gave) best = o;
    }
    if (best) {
      found.set(best, r.got);
      found.set(r, r.got);
    }
  }
  return found;
}

/** Adds up every coin over all places and notes where more left than was there. */
function shortages(rows: readonly TaxRow[], pairs: Map<TaxRow, number>): Map<string, CoinGap> {
  const held = new Map<string, number>();
  const everIn = new Map<string, number>();
  const short = new Map<string, CoinGap>();
  const change = (r: TaxRow, coin: string, x: number) => {
    if (!coin || isFiat(coin)) return;
    if (x > 0) everIn.set(coin, (everIn.get(coin) ?? 0) + x);
    const now = (held.get(coin) ?? 0) + x;
    // Rounding in the files leaves crumbs that are no missing purchase.
    if (now < 0 && -now > Math.max(1e-8, (everIn.get(coin) ?? 0) * 1e-6)) collect(short, coin, -now, r.t, r.place);
    held.set(coin, Math.max(0, now));
  };
  for (let i = 0; i < rows.length; ) {
    let j = i;
    while (j < rows.length && rows[j].t === rows[i].t) j++;
    // Within one second the file's order says nothing: first what came in.
    for (let k = i; k < j; k++) if (!pairs.has(rows[k])) change(rows[k], rows[k].gotCoin, rows[k].got);
    for (let k = i; k < j; k++) {
      const arrived = rows[k].kind === "out" ? pairs.get(rows[k]) : undefined;
      change(rows[k], rows[k].gaveCoin, arrived == null ? -rows[k].gave : Math.min(0, arrived - rows[k].gave));
    }
    i = j;
  }
  return short;
}

function balanceJumps(files: readonly TaxFile[]): TaxCheck["jumps"] {
  const out: TaxCheck["jumps"] = [];
  const keys = new Set(files.flatMap((f) => Object.keys(f.chains)));
  for (const key of keys) {
    const with_ = files.filter((f) => f.chains[key]);
    const first = Math.min(...with_.map((f) => f.chains[key].from));
    const loose = new Map<string, { t: number; start: boolean }>();
    for (const f of with_) {
      for (const l of f.chains[key].loose) {
        if (with_.some((o) => o !== f && o.chains[key].after.some((a) => Math.abs(a - l.before) <= 1))) continue;
        loose.set(`${l.t}|${l.before}`, { t: l.t, start: l.t === first });
      }
    }
    for (const l of loose.values()) out.push({ place: "Kraken", coin: with_[0].chains[key].coin, ...l });
  }
  return out.sort((a, b) => a.t - b.t);
}

export function checkFiles(files: readonly TaxFile[]): TaxCheck {
  const { rows, twice } = merge(files);
  const pairs = pairTransfers(rows);
  const arrived = new Map<string, CoinGap>();
  const left = new Map<string, CoinGap>();
  const places = new Map<string, TaxCheck["places"][number]>();
  const quiet: TaxCheck["quiet"] = [];
  for (const r of rows) {
    if (r.kind === "in" && !isFiat(r.gotCoin) && !pairs.has(r)) collect(arrived, r.gotCoin, r.got, r.t, r.place);
    if (r.kind === "out" && !isFiat(r.gaveCoin) && !pairs.has(r)) collect(left, r.gaveCoin, r.gave, r.t, r.place);
    const p = places.get(r.place);
    if (!p) places.set(r.place, { place: r.place, from: r.t, to: r.t, rows: 1 });
    else {
      if (r.t - p.to >= QUIET) quiet.push({ place: r.place, from: p.to, to: r.t });
      p.to = r.t;
      p.rows++;
    }
  }
  return {
    rows,
    twice,
    doubled: doubledPlaces(files),
    short: listOf(shortages(rows, pairs)),
    arrived: listOf(arrived),
    left: listOf(left),
    matched: pairs.size / 2,
    pairs,
    jumps: balanceJumps(files),
    quiet,
    unclear: rows.filter((r) => r.kind === "unclear"),
    places: [...places.values()],
  };
}

/** Ten decimals at most and never more digits than a number holds; no exponent. */
const num = (x: number) => x.toFixed(Math.max(0, Math.min(10, 14 - Math.floor(Math.log10(Math.abs(x) || 1))))).replace(/(\.\d*?)0+$/, "$1").replace(/\.$/, "");
/** A cell that begins like a formula would be run by a spreadsheet. */
const safe = (s: string) => (/^[=+\-@]/.test(s) ? `'${s}` : s);
const quoted = (s: string) => `"${s.replace(/"/g, '""')}"`;

/**
 * Everything that is clear, in the columns CoinTracking reads. Times are UTC:
 * its upload page asks for the time zone, and UTC has no hour that comes twice.
 */
export function toTaxCsv(rows: readonly TaxRow[]): string {
  const out = ['"Type","Buy Amount","Buy Currency","Sell Amount","Sell Currency","Fee","Fee Currency","Exchange","Trade-Group","Comment","Date"'];
  for (const r of rows) {
    if (r.kind === "unclear") continue;
    const side = (x: number, coin: string) => (coin ? [num(x), coin] : ["", ""]);
    const date = new Date(r.t).toISOString().slice(0, 19).replace("T", " ");
    out.push([r.type, ...side(r.got, r.gotCoin), ...side(r.gave, r.gaveCoin), ...(r.fee > 0 ? side(r.fee, r.feeCoin) : ["", ""]), safe(r.place), "", safe(r.id), date].map(quoted).join(","));
  }
  return `${out.join("\r\n")}\r\n`;
}
