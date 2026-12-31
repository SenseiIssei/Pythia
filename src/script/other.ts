// Candles of another length or another market inside a script
// (request.security). Two rules keep this honest: a value counts only once its
// candle is finished, and a candle still being made is known only as far as
// the chart has seen it. So no script can look into the future here, and what
// a test shows is what would have been on the screen.

import { validBar, BarSeries, type Bar } from "../trading/bars";
import { baseOf, QUOTES, TF_MS, TIMEFRAMES, type MarketRef, type Timeframe } from "../trading/feeds";
import type { At } from "./parse";
import type { Run, Value } from "./run";

const DAY = 86_400_000;

/** A candle length as scripts write it: "15", "240", "D", "3D", "W", "M". */
export interface Length {
  text: string;
  /** Months count as thirty days; only for comparing lengths. */
  ms: number;
  /** What is read from the exchange and put together. */
  base: Timeframe;
  /** The number of the candle a time falls into. */
  no: (t: number) => number;
  /** When candle `no` is over. */
  end: (no: number) => number;
}

/** Null when it is no length, or one of seconds. */
export function lengthOf(text: string): Length | null {
  const m = /^(\d*)([DWM]?)$/.exec(text.trim().toUpperCase());
  if (!m || !(m[1] || m[2])) return null;
  let n = Number(m[1] || 1);
  let unit = m[2];
  if (!(n >= 1) || n > 100_000) return null;
  if (!unit && n % 1440 === 0) {
    n /= 1440;
    unit = "D";
  }
  if (unit === "M") {
    const no = (t: number) => {
      const d = new Date(t);
      return Math.floor((d.getUTCFullYear() * 12 + d.getUTCMonth()) / n);
    };
    return { text: n > 1 ? `${n}M` : "M", ms: n * 30 * DAY, base: "1d", no, end: (k) => Date.UTC(1970, (k + 1) * n - 1970 * 12) };
  }
  // Weeks start on Monday; 1970 began on a Thursday.
  if (unit === "W") return { text: n > 1 ? `${n}W` : "W", ms: n * 7 * DAY, base: "1d", no: (t) => Math.floor((t / DAY + 3) / (7 * n)), end: (k) => ((k + 1) * 7 * n - 3) * DAY };
  const ms = unit === "D" ? n * DAY : n * 60_000;
  const base = [...TIMEFRAMES].reverse().find((f) => ms % TF_MS[f] === 0)!;
  return { text: unit === "D" ? (n > 1 ? `${n}D` : "D") : String(n), ms, base, no: (t) => Math.floor(t / ms), end: (k) => (k + 1) * ms };
}

const SHARES = /^(NASDAQ|NYSE|AMEX|ARCA|NYSEARCA|BATS|CBOE)$/;
const QUOTED = new RegExp(`^[A-Z0-9]{2,15}(${QUOTES})$`);
/** Exchanges whose shares have daily candles (../trading/world.ts), and how that service writes them. */
const ABROAD: Record<string, string> = { XETR: "DEX", FWB: "FRK", LSE: "LON", TSX: "TRT", BSE: "BSE" };
const PAIR = /^(FX|FX_IDC|OANDA|FOREXCOM|SAXO|PEPPERSTONE|CAPITALCOM|TVC)$/;

/** The market a script names: "BINANCE:BTCUSDT", "ETHUSD", "NASDAQ:AAPL", "BTCUSDT.P". `like` says when another one stands in for it. */
export function marketOf(text: string): { market: MarketRef; like: boolean } | null {
  const [, where = "", rest] = /^(?:([A-Z0-9_]+):)?(.+)$/.exec(text.trim().toUpperCase()) ?? [];
  if (!rest) return null;
  const s = rest.replace("/", "");
  if (SHARES.test(where)) return /^[A-Z.]{1,8}$/.test(s) ? { market: { source: "alpaca", symbol: s }, like: false } : null;
  if (Object.hasOwn(ABROAD, where)) return /^[A-Z0-9-]{1,10}$/.test(s) ? { market: { source: "alphavantage", symbol: `${s}.${ABROAD[where]}` }, like: false } : null;
  if (PAIR.test(where)) {
    const p = s === "GOLD" ? "XAUUSD" : s === "SILVER" ? "XAGUSD" : s;
    return /^[A-Z]{6}$/.test(p) ? { market: { source: "tiingo", symbol: `FX:${p}` }, like: true } : null;
  }
  const perp = /^([A-Z0-9]{2,12}?)(USDT|USDC|USD)(\.P|PERP)$/.exec(s);
  if (perp) return { market: { source: "hyperliquid", symbol: perp[1] }, like: true };
  if (/^(TVC|SP|FX|FX_IDC|OANDA|CRYPTOCAP|INDEX|DJ|ECONOMICS|FRED|CME|COMEX|NYMEX|CBOT)/.test(where)) return null;
  if (QUOTED.test(s)) return { market: { source: "binance", symbol: s }, like: !!where && where !== "BINANCE" };
  if (/^[A-Z0-9]{2,12}USD$/.test(s)) return { market: { source: "binance", symbol: `${s}T` }, like: true };
  return !where && /^[A-Z.]{1,5}$/.test(s) ? { market: { source: "alpaca", symbol: s }, like: false } : null;
}

export interface Want {
  key: string;
  market: MarketRef;
  len: Length;
  /** Smoothed candles (Heikin Ashi). */
  smooth: boolean;
  at: At;
}

export interface Other {
  s: BarSeries;
  /** When each candle is over. */
  end: Float64Array;
  /** So many of them, from the front, were finished when they were read. */
  done: number;
}
/** The candles for a wish, or null while they are not here yet. */
export type Others = (w: Want) => Other | null;

/** Puts candles of the base length together. `now` says which are finished. */
export function gather(rows: BarSeries, w: Pick<Want, "len" | "smooth">, now: number): Other {
  const { len, smooth } = w;
  const base = TF_MS[len.base];
  const out: Bar[] = [];
  const ends: number[] = [];
  let last = NaN;
  for (let i = 0; i < rows.n; i++) {
    const no = len.no(rows.t[i]);
    // The day of a share starts and ends later than the day of the calendar.
    const end = Math.max(len.end(no), rows.t[i] + base);
    if (no !== last) {
      out.push(rows.at(i));
      ends.push(end);
      last = no;
      continue;
    }
    const b = out[out.length - 1];
    b.h = Math.max(b.h, rows.h[i]);
    b.l = Math.min(b.l, rows.l[i]);
    b.c = rows.c[i];
    b.v += rows.v[i];
    ends[ends.length - 1] = end;
  }
  // The first one may have begun before the first candle read.
  if (out.length > 1 && len.ms > base) {
    out.shift();
    ends.shift();
  }
  if (smooth)
    for (let i = 0; i < out.length; i++) {
      const b = out[i];
      const c = (b.o + b.h + b.l + b.c) / 4;
      const o = i ? (out[i - 1].o + out[i - 1].c) / 2 : (b.o + b.c) / 2;
      out[i] = { ...b, o, c, h: Math.max(b.h, o, c), l: Math.min(b.l, o, c) };
    }
  // Two more places: the next candle can begin before it was read.
  const s = new BarSeries(out.length + 2);
  const end = new Float64Array(out.length + 2).fill(Infinity);
  let done = 0;
  for (let i = 0; i < out.length; i++) {
    if (!validBar(out[i])) continue;
    end[s.n] = ends[i];
    s.push(out[i]);
    if (ends[i] <= now) done = s.n;
  }
  return { s, end, done };
}

/** How many candles of the base length a wish needs so that averages are settled where the chart begins. */
export function reach(w: Want, from: number, now: number, most: number): number {
  const base = TF_MS[w.len.base];
  const warm = Math.min(2000, Math.max(300, Math.ceil((300 * w.len.ms) / base)));
  return Math.min(most, Math.ceil((now - from) / base) + warm);
}

/** What the inner part of request.security needs to follow the candles of the chart. */
export interface Inner {
  step: (k: number) => Value;
  run: Run;
}

/**
 * The value for each candle of the chart. Without `ahead`: the one of the last
 * candle finished by then. With it: the one of the candle being made, worked
 * out from what the chart had seen of it, never from how it ended.
 */
export function follow(r: Run, o: Other, inner: Inner, ahead: boolean, gaps: boolean, own: boolean): () => Value {
  const { s, end } = o;
  const mine = inner.run.s;
  let at = -1;
  let k = -1;
  let out: Value = NaN;
  let fresh = -1;
  // What the chart saw of the candle before this one of its own.
  let hi = 0;
  let lo = 0;
  let vol = 0;
  const put = (i: number, h: number, l: number, c: number, v: number) => {
    mine.h[i] = h;
    mine.l[i] = l;
    mine.c[i] = c;
    mine.v[i] = v;
  };
  const finish = (i: number) => {
    if (i < o.done) put(i, s.h[i], s.l[i], s.c[i], s.v[i]);
    return inner.step(i);
  };
  const reset = () => {
    at = k = fresh = -1;
    out = NaN;
  };
  if (!ahead)
    return () => {
      if (r.i < at) reset();
      at = r.i;
      const t = r.s.t[r.i] + r.tfMs;
      while (k + 1 < o.done && end[k + 1] <= t) {
        out = inner.step(++k);
        fresh = r.i;
      }
      return gaps && fresh !== r.i ? NaN : out;
    };
  return () => {
    const { i, s: chart } = r;
    if (i < at) reset();
    const t = chart.t[i];
    const stepped = i > at;
    const p = stepped ? i - 1 : -1;
    let j = Math.max(0, k);
    while (j < s.n && end[j] <= t) j++;
    if (j >= s.n || s.t[j] > t) {
      // Not begun yet, or not read yet: what is finished still counts.
      for (; k < j - 1; ) out = finish(++k);
      at = i;
      return gaps && fresh !== i ? NaN : out;
    }
    if (j !== k) {
      if (k >= 0) finish(k);
      while (k < j - 1) finish(++k);
      k = j;
      fresh = i;
      hi = lo = mine.o[j];
      vol = 0;
    } else if (stepped && own) {
      hi = Math.max(hi, chart.h[p]);
      lo = Math.min(lo, chart.l[p]);
      vol += chart.v[p];
    }
    at = i;
    if (own) put(j, Math.max(hi, chart.h[i]), Math.min(lo, chart.l[i]), chart.c[i], vol + chart.v[i]);
    else put(j, mine.o[j], mine.o[j], mine.o[j], 0);
    out = inner.step(j);
    return gaps && fresh !== i ? NaN : out;
  };
}

/** A copy that may be written to while a candle is being made. */
export function copyOf(s: BarSeries): BarSeries {
  const c = new BarSeries(s.cap);
  for (let i = 0; i < s.n; i++) c.push(s.at(i));
  return c;
}

export const wantKey = (m: MarketRef, len: Length, smooth: boolean) => `${m.source}:${m.symbol} ${len.text}${smooth ? " smooth" : ""}`;
export const tickerOf = (m: MarketRef) => (m.source === "binance" ? m.symbol : baseOf(m));
