// One open line per exchange for everything the chart page shows: every chart
// and the list of one's own markets. Hyperliquid allows ten lines per internet
// address, and each line costs memory, so they share.
//
// Each message is read once and handed to whoever asked for that market and
// candle length. The line closes when nobody has listened for a moment, so
// changing the market or the candle length does not open a new one.

import type { Bar } from "./bars";
import { TF_MS, keepLine, type MarketRef, type Source, type StreamState, type Timeframe } from "./feeds";
import { streamStockBars, streamStockDay } from "./stocks";
import { isWorld, streamWorldBars, streamWorldDay, type World } from "./world";

/** Price now, change over 24 hours as a fraction. */
export interface DayPrice {
  price: number;
  change: number | null;
  /** Perps: what buyers pay sellers an hour, as a fraction, and all open positions in dollars. */
  funding?: number;
  open?: number;
  /** Binance: the highest and lowest price of the 24 hours. */
  high?: number;
  low?: number;
  /** What was traded in the 24 hours, in the money of the market. */
  volume?: number;
}

/** One trade: when, how much, and whether the buyer was the one in a hurry. */
export interface Trade {
  t: number;
  q: number;
  buy: boolean;
}

/** `last` is the newest trade in it (Binance numbers them), 0 when unknown; `done`: the candle is over and final. */
type Push = { key: string; bar: Bar; last: number; done: boolean } | { key: string; day: DayPrice } | { key: string; trades: Trade[] } | { key: string; price: number; t: number; last: number };

interface Listener {
  key: string;
  /** What the exchange has to be asked for. */
  topic: string;
  push: (p: Push) => void;
  state?: (s: StreamState) => void;
  gap?: () => void;
}

const barKey = (symbol: string, tf: string) => `bar|${symbol}|${tf}`;
const dayKey = (symbol: string) => `day|${symbol}`;
const tradesKey = (symbol: string) => `trades|${symbol}`;
/** Binance: single trades, for the newest price. */
const tradeKey = (symbol: string) => `trade|${symbol}`;

export function dayPrice(price: unknown, before: unknown, day: { high?: unknown; low?: unknown; volume?: unknown } = {}): DayPrice | null {
  const p = Number(price);
  const b = Number(before);
  if (!(p > 0)) return null;
  const out: DayPrice = { price: p, change: b > 0 ? p / b - 1 : null };
  for (const k of ["high", "low", "volume"] as const) {
    const n = Number(day[k]);
    if (n > 0) out[k] = n;
  }
  return out;
}

/** How long a line without listeners stays open. */
export const LINGER_MS = 2000;

type Raw = Record<string, unknown>;

/** What one message says and whom it concerns; null for greetings and anything unknown. */
export function parsePush(source: Source, text: string): Push | null {
  let d: Raw | null;
  try {
    d = JSON.parse(text) as Raw | null;
  } catch {
    return null;
  }
  if (!d) return null;
  if (source === "binance" && d.e === "aggTrade") {
    const price = Number(d.p);
    return typeof d.s === "string" && price > 0 ? { key: tradeKey(d.s), price, t: Number(d.T), last: Number(d.l) } : null;
  }
  const inner = (source === "binance" ? (d.k ?? d) : d.data) as Raw | undefined;
  if (!inner) return null;
  if (source === "binance" ? d.e === "24hrMiniTicker" : d.channel === "activeAssetCtx") {
    const c = (source === "binance" ? { markPx: d.c, prevDayPx: d.o, high: d.h, low: d.l, volume: d.q } : inner.ctx) as Raw | undefined;
    const day = dayPrice(c?.markPx, c?.prevDayPx, { high: c?.high, low: c?.low, volume: c?.volume ?? c?.dayNtlVlm });
    const symbol = source === "binance" ? d.s : inner.coin;
    if (day && source === "hyperliquid") {
      const [f, oi] = [c?.funding, c?.openInterest].map((x) => (typeof x === "string" && x !== "" ? Number(x) : NaN));
      if (Number.isFinite(f)) day.funding = f;
      if (oi >= 0) day.open = oi * day.price;
    }
    return day && typeof symbol === "string" ? { key: dayKey(symbol), day } : null;
  }
  if (source === "hyperliquid" && d.channel === "trades" && Array.isArray(d.data)) {
    const rows = d.data as Raw[];
    const coin = rows[0]?.coin;
    return typeof coin === "string" ? { key: tradesKey(coin), trades: rows.map((r) => ({ t: Number(r.time), q: Number(r.sz), buy: r.side === "B" })) } : null;
  }
  if (source === "binance" ? !d.k : d.channel !== "candle") return null;
  const { s, i, t, o, h, l, c, v, V } = inner;
  if (typeof s !== "string" || typeof i !== "string") return null;
  return { key: barKey(s, i), last: source === "binance" ? Number(inner.L) || 0 : 0, done: source === "binance" && inner.x === true, bar: { t: Number(t), o: Number(o), h: Number(h), l: Number(l), c: Number(c), v: Number(v), b: V == null ? undefined : Number(V) } };
}

export class SharedLine {
  private readonly listeners = new Set<Listener>();
  /** Handed to the line, which asks for all of them whenever it opens. */
  private readonly topics: string[] = [];
  private line: ReturnType<typeof keepLine> | null = null;
  private state: StreamState = "connecting";
  private id = 2;
  private closing: ReturnType<typeof setTimeout> | undefined;

  constructor(
    private readonly source: Source,
    private readonly open: typeof keepLine = keepLine,
  ) {}

  add(l: Listener): () => void {
    clearTimeout(this.closing);
    this.listeners.add(l);
    if (!this.topics.includes(l.topic)) {
      this.topics.push(l.topic);
      this.ask(true, l.topic);
    }
    l.state?.(this.state);
    this.line ??= this.open(this.source, this.topics, {
      state: (s) => {
        this.state = s;
        for (const x of this.listeners) x.state?.(s);
      },
      open: (again) => {
        if (again) for (const x of [...this.listeners]) x.gap?.();
      },
      message: (text) => {
        const p = parsePush(this.source, text);
        if (!p) return false;
        for (const x of this.listeners) if (x.key === p.key) x.push(p);
        return true;
      },
    });
    return () => this.remove(l);
  }

  private remove(l: Listener): void {
    if (!this.listeners.delete(l)) return;
    if (![...this.listeners].some((x) => x.topic === l.topic)) {
      this.topics.splice(this.topics.indexOf(l.topic), 1);
      this.ask(false, l.topic);
    }
    if (this.listeners.size > 0) return;
    this.closing = setTimeout(() => {
      this.line?.stop();
      this.line = null;
      this.state = "connecting";
    }, LINGER_MS);
  }

  private ask(on: boolean, topic: string): void {
    this.line?.send(
      this.source === "binance"
        ? JSON.stringify({ method: on ? "SUBSCRIBE" : "UNSUBSCRIBE", params: [topic], id: ++this.id })
        : on
          ? topic
          : topic.replace('"subscribe"', '"unsubscribe"'),
    );
  }
}

/** Shares and currencies go through the program's core (./stocks.ts, ./world.ts), not a line of this window. */
type Exchange = Exclude<Source, "alpaca" | World>;
const lines: Record<Exchange, SharedLine> = { binance: new SharedLine("binance"), hyperliquid: new SharedLine("hyperliquid") };

const hlTopic = (subscription: Raw) => JSON.stringify({ method: "subscribe", subscription });

/**
 * The live candle of one market, pushed by the exchange. `gap` fires after
 * every reconnect so the caller can read what was missed. Returns the function
 * that ends it.
 *
 * Binance pushes a candle only every two seconds, so a new price would show
 * one second late on average. Its trades come at once and are laid over the
 * candle that is running; the next candle corrects everything else. A trade
 * begins a new candle only when the exchange has sent the old one as final,
 * or the end of the old one would be lost.
 */
export function streamBars(m: MarketRef, tf: Timeframe, on: { bar: (b: Bar) => void; state: (s: StreamState) => void; gap: () => void }, line = lines[m.source as Exchange]): () => void {
  if (m.source === "alpaca") return streamStockBars(m.symbol, tf, TF_MS[tf], on);
  if (isWorld(m.source)) return streamWorldBars(m.source, m.symbol, tf, on);
  let cur: Bar | null = null;
  let newest = 0;
  let done = false;
  const end = line.add({
    key: barKey(m.symbol, tf),
    topic: m.source === "binance" ? `${m.symbol.toLowerCase()}@kline_${tf}` : hlTopic({ type: "candle", coin: m.symbol, interval: tf }),
    push: (p) => {
      if (!("bar" in p)) return;
      // Written before the newest trade: that trade still counts.
      const b = cur && p.last < newest && cur.t === p.bar.t ? { ...p.bar, c: cur.c, h: Math.max(p.bar.h, cur.h), l: Math.min(p.bar.l, cur.l) } : p.bar;
      cur = { ...b };
      done = p.done;
      on.bar(b);
    },
    state: on.state,
    gap: on.gap,
  });
  if (m.source !== "binance") return end;
  const endTrades = line.add({
    key: tradeKey(m.symbol),
    topic: `${m.symbol.toLowerCase()}@aggTrade`,
    push: (p) => {
      if (!("price" in p) || !cur || p.t < cur.t) return;
      const next = cur.t + TF_MS[tf];
      if (p.t >= next) {
        if (!done || p.t >= next + TF_MS[tf]) return;
        done = false;
        newest = p.last;
        cur = { t: next, o: p.price, h: p.price, l: p.price, c: p.price, v: 0 };
        on.bar(cur);
        return;
      }
      newest = p.last;
      if (p.price === cur.c) return;
      cur.c = p.price;
      cur.h = Math.max(cur.h, p.price);
      cur.l = Math.min(cur.l, p.price);
      on.bar(cur);
    },
  });
  return () => {
    end();
    endTrades();
  };
}

/** Every trade of a Hyperliquid market. Binance puts the sum into its candles, so nobody needs them there. */
export function streamTrades(symbol: string, on: { trades: (list: Trade[]) => void; state: (s: StreamState) => void }, line = lines.hyperliquid): () => void {
  return line.add({ key: tradesKey(symbol), topic: hlTopic({ type: "trades", coin: symbol }), push: (p) => "trades" in p && on.trades(p.trades), state: on.state });
}

/** Price and 24 hour change of one market, about once a second while it trades. */
export function streamDay(m: MarketRef, push: (d: DayPrice) => void, line = lines[m.source as Exchange]): () => void {
  if (m.source === "alpaca") return streamStockDay(m.symbol, push);
  if (isWorld(m.source)) return streamWorldDay(m.source, m.symbol, push);
  return line.add({
    key: dayKey(m.symbol),
    topic: m.source === "binance" ? `${m.symbol.toLowerCase()}@miniTicker` : hlTopic({ type: "activeAssetCtx", coin: m.symbol }),
    push: (p) => "day" in p && push(p.day),
  });
}
