// Trades out of a CSV file, from any exchange or broker. The columns are
// guessed from their names and the person confirms them, so no format is
// hard-wired. Two kinds of file: one row per finished trade, or one row per
// buy and sell, which are put together here into trades from flat to flat.

import type { JournalTrade } from "./journal";
import { cleanMistakes } from "./journal";
import type { Side } from "./risk";

export const MAX_FILE = 10_000_000;

export interface Table {
  head: string[];
  rows: string[][];
  delimiter: string;
}

export const FIELDS = {
  market: { label: "Market", names: ["symbol", "pair", "market", "coin", "product", "instrument", "ticker", "asset", "isin", "name"] },
  side: { label: "Buy or sell", names: ["dir", "side", "direction", "buy/sell", "b/s", "action", "type", "typ", "transaction type"] },
  time: { label: "Time", names: ["time", "date(utc)", "date (utc)", "transaction_time", "created at", "date/time", "datetime", "date", "timestamp", "zeit", "datum", "executed at", "filled at"] },
  price: { label: "Price", names: ["price", "px", "avg price", "average price", "fill price", "filled price", "preis", "kurs"] },
  qty: { label: "Quantity", names: ["quantity", "qty", "size", "sz", "vol", "volume", "executed", "filled", "shares", "units", "menge", "stück", "anzahl", "amount"] },
  fee: { label: "Fee", names: ["fee", "fees", "commission", "costs", "trading fee", "gebühr", "gebühren", "provision"] },
  feeUnit: { label: "Fee is paid in", names: ["fee currency", "fee coin", "feetoken", "fee asset", "commission asset", "price/fee/total unit"] },
  entryT: { label: "Entry time", names: ["entry time", "entry date", "open time", "opened", "opened at", "open date", "buy date"] },
  entry: { label: "Entry price", names: ["entry price", "open price", "avg entry price", "average entry price", "entry"] },
  exitT: { label: "Exit time", names: ["exit time", "exit date", "close time", "closed", "closed at", "close date", "sell date"] },
  exit: { label: "Exit price", names: ["exit price", "close price", "avg exit price", "average exit price", "avg close price", "exit"] },
  risk: { label: "Risk", names: ["risk", "initial risk"] },
  setup: { label: "Setup", names: ["setup", "strategy", "playbook"] },
  mistakes: { label: "Mistakes", names: ["mistakes", "mistake"] },
  note: { label: "Note", names: ["note", "notes", "comment"] },
  cur: { label: "Currency", names: ["currency", "quote currency", "währung"] },
  // Only in the journal's own files: practice trades must come back as practice trades.
  journal: { label: "Journal", names: ["journal"] },
  id: { label: "Trade id", names: ["trade id"] },
} as const satisfies Record<string, { label: string; names: readonly string[] }>;

export type Field = keyof typeof FIELDS;
/** Which column holds a field; missing when none does. */
export type Mapping = Partial<Record<Field, number>>;
export type FileKind = "fills" | "trades";

export const NEEDED: Record<FileKind, readonly Field[]> = {
  fills: ["market", "side", "time", "price", "qty"],
  trades: ["market", "side", "qty", "entryT", "entry", "exitT", "exit"],
};
export const OPTIONAL: Record<FileKind, readonly Field[]> = { fills: ["fee", "feeUnit"], trades: ["fee", "feeUnit"] };

/** The rows of a CSV text, one at a time; quoted cells may hold the separator and line breaks. */
export function* records(text: string, delimiter: string): Generator<string[]> {
  let row: string[] = [];
  let i = text.charCodeAt(0) === 0xfeff ? 1 : 0;
  const n = text.length;
  while (i < n) {
    let cell = "";
    if (text[i] === '"') {
      i++;
      for (;;) {
        const q = text.indexOf('"', i);
        if (q < 0) {
          cell += text.slice(i);
          i = n;
          break;
        }
        cell += text.slice(i, q);
        i = q + 1;
        if (text[i] !== '"') break;
        cell += '"';
        i++;
      }
    }
    let e = i;
    while (e < n && text[e] !== delimiter && text[e] !== "\n") e++;
    row.push((cell + text.slice(i, e)).trim());
    if (e >= n || text[e] === "\n") {
      if (row.some((c) => c !== "")) yield row;
      row = [];
    } else if (e === n - 1) {
      row.push("");
      if (row.some((c) => c !== "")) yield row;
      row = [];
    }
    i = e + 1;
  }
}

export const norm = (s: string) => s.toLowerCase().replace(/\s+/g, " ").trim();

/** Columns by name: the exact name first, then without what stands in brackets behind it. */
export function guessMapping(head: readonly string[]): Mapping {
  const names = head.map(norm);
  const bare = names.map((s) => s.replace(/\s*[([].*$/, ""));
  const out: Mapping = {};
  const used = new Set<number>();
  for (const f of Object.keys(FIELDS) as Field[]) {
    for (const list of [names, bare]) {
      if (out[f] != null) break;
      for (const want of FIELDS[f].names) {
        const i = list.findIndex((s, k) => s === want && !used.has(k));
        if (i >= 0) {
          out[f] = i;
          used.add(i);
          break;
        }
      }
    }
  }
  return out;
}

export const kindOf = (m: Mapping): FileKind => (m.entry != null && m.exit != null ? "trades" : "fills");

/** Finds the separator and the header; some files have a few lines above it. Null when nothing looks like a table. */
export function readTable(text: string): Table | null {
  let best: { delimiter: string; at: number; score: number } | null = null;
  const top = text.slice(0, 20_000);
  for (const delimiter of [",", ";", "\t"]) {
    let at = 0;
    for (const r of records(top, delimiter)) {
      if (at >= 20) break;
      const score = Object.keys(guessMapping(r)).length;
      if (score >= 3 && score > (best?.score ?? 0)) best = { delimiter, at, score };
      at++;
    }
  }
  if (!best) {
    // Unknown names: take the first line as the header and let the person say what is what.
    const delimiter = [";", "\t", ","].find((d) => (records(top, d).next().value?.length ?? 0) >= 4);
    if (!delimiter) return null;
    best = { delimiter, at: 0, score: 0 };
  }
  const rows: string[][] = [];
  let head: string[] | null = null;
  let k = 0;
  for (const r of records(text, best.delimiter)) {
    if (k++ < best.at) continue;
    if (!head) head = r;
    else rows.push(r);
  }
  return head && { head, rows, delimiter: best.delimiter };
}

/** True when 1,5 is one and a half in these cells. Three digits behind the mark say nothing, so the separator decides. */
export function commaDecimals(cells: Iterable<string>, delimiter: string): boolean {
  for (const c of cells) {
    const m = /([.,])(\d+)\D*$/.exec(c);
    if (!m) continue;
    if (c.includes(".") && c.includes(",")) return m[1] === ",";
    if (m[2].length !== 3) return m[1] === ",";
  }
  return delimiter === ";";
}

/** A number and what stands behind it: "0.0005 BNB", "$1,234.50", "(12.5)", "-3". */
export function readNumber(s: string, comma: boolean): { x: number; unit: string } {
  const m = /^([^\d.,\-\u2212(]*)(\(?)\s*([-\u2212]?)\s*[^\d.,]{0,3}?((?:\d[\d.,'\s]*|[.,]\d+)(?:e[-+]?\d+)?)\)?\s*([^\d\s]*)$/i.exec(s.trim());
  if (!m) return { x: NaN, unit: "" };
  const digits = comma ? m[4].replace(/[.'\s]/g, "").replace(",", ".") : m[4].replace(/[,'\s]/g, "");
  const x = Number(digits);
  return { x: m[3] || m[2] ? -x : x, unit: (m[5] || m[1]).trim().toUpperCase() };
}

export type DayOrder = "dmy" | "mdy";

/** Reads the order of day and month off dates like 22/12/2026; null when none settles it. */
export function dayOrder(cells: Iterable<string>): DayOrder | null {
  for (const c of cells) {
    const m = /^(\d{1,2})[/-](\d{1,2})[/-]\d{4}/.exec(c);
    if (m && Number(m[1]) > 12) return "dmy";
    if (m && Number(m[2]) > 12) return "mdy";
  }
  return null;
}

/** Whether any date needs that answer at all. */
export const slashDates = (cells: Iterable<string>) => [...cells].some((c) => /^\d{1,2}[/-]\d{1,2}[/-]\d{4}/.test(c));

/** ms since 1970; NaN when it is no date. Without a zone in the text, `utc` says which clock it is. */
export function readTime(s: string, order: DayOrder, utc: boolean): number {
  const x = s.trim();
  if (/^\d{9,10}(\.\d+)?$/.test(x)) return Number(x) * 1000;
  if (/^\d{12,13}$/.test(x)) return Number(x);
  const m = /^(?:(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})|(\d{1,2})([-/.])(\d{1,2})[-/.](\d{4}))(?:[T,\s-]+(\d{1,2}):(\d{2})(?::(\d{2})(?:[.,](\d+))?)?\s*(am|pm)?)?\s*(z|utc|gmt|[+-]\d{2}:?\d{2})?$/i.exec(x);
  if (!m) return NaN;
  let y: number, mo: number, d: number;
  if (m[1]) [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  else {
    // With dots the day always comes first.
    const first = m[5] === "." || order === "dmy";
    [y, d, mo] = first ? [Number(m[7]), Number(m[4]), Number(m[6])] : [Number(m[7]), Number(m[6]), Number(m[4])];
  }
  let h = Number(m[8] ?? 0);
  if (m[12]) h = (h % 12) + (m[12].toLowerCase() === "pm" ? 12 : 0);
  const mi = Number(m[9] ?? 0);
  const se = Number(m[10] ?? 0);
  if (mo < 1 || mo > 12 || d < 1 || d > new Date(Date.UTC(y, mo, 0)).getUTCDate() || h > 23 || mi > 59 || se > 59) return NaN;
  const ms = m[11] ? Math.floor(Number(`0.${m[11]}`) * 1000) : 0;
  const zone = m[13];
  if (zone && /^[+-]/.test(zone)) {
    const off = Number(zone.slice(1, 3)) * 60 + Number(zone.slice(-2));
    return Date.UTC(y, mo - 1, d, h, mi, se, ms) - (zone[0] === "-" ? -off : off) * 60_000;
  }
  return zone || utc ? Date.UTC(y, mo - 1, d, h, mi, se, ms) : new Date(y, mo - 1, d, h, mi, se, ms).getTime();
}

const DOLLARS = new Set(["USD", "USDT", "USDC", "FDUSD", "BUSD", "DAI", "$"]);
const unify = (c: string) => (DOLLARS.has(c) ? "USD" : c === "€" ? "EUR" : c);

/** What a market is priced in, when its name says so: "BTC/EUR", "SOLUSDT", "BTC-USD". */
export function currencyOf(market: string): string | null {
  const s = market.toUpperCase();
  const split = /^[A-Z0-9.]+[/_-]([A-Z]{3,5})$/.exec(s);
  if (split && /^(USD[TC]?|FDUSD|BUSD|DAI|EUR|GBP|CHF|JPY|TRY|AUD|CAD|BTC|ETH|BNB)$/.test(split[1])) return unify(split[1]);
  const end = /^[A-Z0-9]{2,}?(USDT|USDC|FDUSD|BUSD)$/.exec(s) ?? /^[A-Z0-9]{3,}(USD|EUR|GBP|BTC|ETH)$/.exec(s);
  return end ? unify(end[1]) : null;
}

/** 1 buys, -1 sells, 0 is neither (a deposit, a dividend). `short` when the text itself speaks of shorts. */
export function readSide(s: string): { sign: 1 | -1 | 0; short: boolean } {
  const x = norm(s);
  const short = /short/.test(x);
  // The two-word forms first: "long > short" starts like a buy and is a sale.
  if (/^(open long|close short|short > long)/.test(x)) return { sign: 1, short };
  if (/^(open short|close long|long > short)/.test(x)) return { sign: -1, short };
  if (/^(b$|buy|bid|bought|bot$|long|kauf)/.test(x)) return { sign: 1, short };
  if (/^(s$|a$|sell|ask|sold|sld$|short|verkauf)/.test(x)) return { sign: -1, short };
  return { sign: 0, short: false };
}

export interface ImportOptions {
  order: DayOrder;
  utc: boolean;
  /** Fills only: a sale without a purchase before it opens a short. */
  shorts: boolean;
  /** For markets whose name does not say it. */
  currency: string;
}

export interface ImportResult {
  trades: JournalTrade[];
  /** Rows that hold something else, or cannot be read. */
  skipped: number;
  /** Markets still holding something at the end of the file. */
  open: number;
  /** Sales of something bought before the file begins. */
  unmatched: number;
  /** Fees paid in a coin that is neither side of the trade. */
  feesUnknown: number;
}

interface Fill {
  t: number;
  market: string;
  cur: string;
  sign: 1 | -1;
  qty: number;
  price: number;
  fee: number;
}

/** Less than this share of a position left over is dust from fees and rounding. */
const DUST = 0.01;

/** Buys and sells of one market, in time order, put together from flat to flat. Prices are averages. */
export function matchFills(fills: readonly Fill[], shorts: boolean): { trades: Omit<JournalTrade, "id">[]; open: boolean; unmatched: number } {
  const trades: Omit<JournalTrade, "id">[] = [];
  let unmatched = 0;
  let p: { side: Side; t: number; in: number; inCost: number; out: number; outCost: number; fees: number } | null = null;
  for (const f of fills) {
    let qty = f.qty;
    let fee = f.fee;
    while (qty > 0) {
      if (!p) {
        if (f.sign < 0 && !shorts) {
          unmatched++;
          break;
        }
        p = { side: f.sign > 0 ? "long" : "short", t: f.t, in: 0, inCost: 0, out: 0, outCost: 0, fees: 0 };
      }
      const adds: boolean = (p.side === "long") === f.sign > 0;
      if (adds) {
        p.in += qty;
        p.inCost += qty * f.price;
        p.fees += fee;
        break;
      }
      const held: number = p.in - p.out;
      const part: number = Math.min(qty, held);
      const partFee: number = fee * (part / qty);
      p.out += part;
      p.outCost += part * f.price;
      p.fees += partFee;
      qty -= part;
      fee -= partFee;
      if (p.in - p.out > DUST * p.in) break;
      const entry = p.inCost / p.in;
      const exit = p.outCost / p.out;
      const gross = p.out * (exit - entry) * (p.side === "long" ? 1 : -1);
      trades.push({ book: "own", market: f.market, cur: f.cur, side: p.side, qty: p.out, entryT: p.t, entry, exitT: f.t, exit, gross, costs: p.fees, net: gross - p.fees, risk: null, setup: "", mistakes: [], note: "" });
      const size: number = p.in;
      p = null;
      if (qty <= DUST * size) break;
    }
  }
  return { trades, open: p != null, unmatched };
}

const column = (t: Table, i: number | undefined): string[] => (i == null ? [] : t.rows.map((r) => r[i] ?? ""));

/** What the file says about its own dates. */
export function datesOf(t: Table, m: Mapping): { slash: boolean; order: DayOrder | null } {
  const cells = [...column(t, m.time), ...column(t, m.entryT), ...column(t, m.exitT)];
  return { slash: slashDates(cells), order: dayOrder(cells) };
}

export function buildTrades(t: Table, m: Mapping, o: ImportOptions): ImportResult {
  const kind = kindOf(m);
  const res: ImportResult = { trades: [], skipped: 0, open: 0, unmatched: 0, feesUnknown: 0 };
  if (NEEDED[kind].some((f) => m[f] == null)) return res;
  const get = (r: string[], f: Field) => (m[f] == null ? "" : (r[m[f]!] ?? ""));
  const comma = commaDecimals([...column(t, m.price), ...column(t, m.entry), ...column(t, m.exit), ...column(t, m.fee), ...column(t, m.qty)], t.delimiter);
  const num = (r: string[], f: Field) => readNumber(get(r, f), comma);
  const feeOf = (r: string[], market: string, cur: string, price: number): number => {
    const { x, unit } = num(r, "fee");
    if (!(Math.abs(x) > 0)) return 0;
    // Files write a paid fee as 1.2 or as -1.2; a rebate cannot be told from that and is rare.
    const paid = Math.abs(x);
    const u = unify(get(r, "feeUnit").toUpperCase() || unit);
    if (!u || u === cur) return paid;
    if (market.toUpperCase().startsWith(u)) return paid * price;
    res.feesUnknown++;
    return 0;
  };
  const drafts: (Omit<JournalTrade, "id"> & { id?: string })[] = [];

  if (kind === "trades") {
    for (const r of t.rows) {
      const market = get(r, "market");
      const { sign } = readSide(get(r, "side"));
      const qty = Math.abs(num(r, "qty").x);
      const entry = num(r, "entry").x;
      const exit = num(r, "exit").x;
      const entryT = readTime(get(r, "entryT"), o.order, o.utc);
      const exitT = readTime(get(r, "exitT"), o.order, o.utc);
      if (!market || !sign || !(qty > 0) || !(entry > 0) || !(exit > 0) || !(exitT >= entryT)) {
        res.skipped++;
        continue;
      }
      const cur = unify(get(r, "cur").toUpperCase()) || currencyOf(market) || o.currency;
      const costs = feeOf(r, market, cur, exit);
      const gross = qty * (exit - entry) * sign;
      const risk = num(r, "risk").x;
      const plain = (f: Field, max: number) => get(r, f).replace(/^'(?=[=+\-@])/, "").slice(0, max);
      const journal = get(r, "journal");
      const ours = journal === "practice" || journal === "own" ? journal : null;
      drafts.push({ id: (ours && plain("id", 200)) || undefined, book: ours ?? "own", market: market.slice(0, 40), cur, side: sign > 0 ? "long" : "short", qty, entryT, entry, exitT, exit, gross, costs, net: gross - costs, risk: risk > 0 ? risk : null, setup: plain("setup", 40), mistakes: cleanMistakes(get(r, "mistakes").split(/;\s*/)), note: plain("note", 500) });
    }
  } else {
    const by = new Map<string, Fill[]>();
    let shorts = o.shorts;
    for (const r of t.rows) {
      const market = get(r, "market").slice(0, 40);
      const side = readSide(get(r, "side"));
      const qty = Math.abs(num(r, "qty").x);
      const price = num(r, "price").x;
      const time = readTime(get(r, "time"), o.order, o.utc);
      if (!market || !side.sign || !(qty > 0) || !(price > 0) || !Number.isFinite(time)) {
        res.skipped++;
        continue;
      }
      shorts ||= side.short;
      const cur = unify(get(r, "cur").toUpperCase()) || currencyOf(market) || o.currency;
      const f: Fill = { t: time, market, cur, sign: side.sign, qty, price, fee: feeOf(r, market, cur, price) };
      const list = by.get(market);
      if (list) list.push(f);
      else by.set(market, [f]);
    }
    for (const list of by.values()) {
      // Many files start with the newest; at the same moment the file's own order is all there is.
      if (list[0].t > list[list.length - 1].t) list.reverse();
      list.sort((a, b) => a.t - b.t);
      const x = matchFills(list, shorts);
      drafts.push(...x.trades);
      res.unmatched += x.unmatched;
      if (x.open) res.open++;
    }
  }

  // The same trade read twice gets the same name, so a second import adds nothing.
  const seen = new Map<string, number>();
  for (const { id, ...d } of drafts.sort((a, b) => a.exitT - b.exitT)) {
    if (id) {
      res.trades.push({ ...d, id });
      continue;
    }
    const base = `${d.market}|${d.side}|${d.entryT}|${d.exitT}|${Number(d.qty.toPrecision(10))}`;
    const n = (seen.get(base) ?? 0) + 1;
    seen.set(base, n);
    res.trades.push({ ...d, id: n > 1 ? `${base}|${n}` : base });
  }
  return res;
}
