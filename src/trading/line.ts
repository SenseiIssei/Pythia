// One open line per exchange for everything the chart page shows: every chart
// and the list of one's own markets. Hyperliquid allows ten lines per internet
// address, and each line costs memory, so they share.
//
// Each message is read once and handed to whoever asked for that market and
// candle length. The line closes when nobody has listened for a moment, so
// changing the market or the candle length does not open a new one.

import type { Bar } from "./bars";
import { keepLine, type MarketRef, type Source, type StreamState, type Timeframe } from "./feeds";

/** Price now, change over 24 hours as a fraction. */
export interface DayPrice {
  price: number;
  change: number | null;
}

/** One trade: when, how much, and whether the buyer was the one in a hurry. */
export interface Trade {
  t: number;
  q: number;
  buy: boolean;
}

type Push = { key: string; bar: Bar } | { key: string; day: DayPrice } | { key: string; trades: Trade[] };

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

export function dayPrice(price: unknown, before: unknown): DayPrice | null {
  const p = Number(price);
  const b = Number(before);
  return p > 0 ? { price: p, change: b > 0 ? p / b - 1 : null } : null;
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
  const inner = (source === "binance" ? (d.k ?? d) : d.data) as Raw | undefined;
  if (!inner) return null;
  if (source === "binance" ? d.e === "24hrMiniTicker" : d.channel === "activeAssetCtx") {
    const c = (source === "binance" ? { markPx: d.c, prevDayPx: d.o } : inner.ctx) as Raw | undefined;
    const day = dayPrice(c?.markPx, c?.prevDayPx);
    const symbol = source === "binance" ? d.s : inner.coin;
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
  return { key: barKey(s, i), bar: { t: Number(t), o: Number(o), h: Number(h), l: Number(l), c: Number(c), v: Number(v), b: V == null ? undefined : Number(V) } };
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

const lines: Record<Source, SharedLine> = { binance: new SharedLine("binance"), hyperliquid: new SharedLine("hyperliquid") };

const hlTopic = (subscription: Raw) => JSON.stringify({ method: "subscribe", subscription });

/**
 * The live candle of one market, pushed by the exchange. `gap` fires after
 * every reconnect so the caller can read what was missed. Returns the function
 * that ends it.
 */
export function streamBars(m: MarketRef, tf: Timeframe, on: { bar: (b: Bar) => void; state: (s: StreamState) => void; gap: () => void }, line = lines[m.source]): () => void {
  return line.add({
    key: barKey(m.symbol, tf),
    topic: m.source === "binance" ? `${m.symbol.toLowerCase()}@kline_${tf}` : hlTopic({ type: "candle", coin: m.symbol, interval: tf }),
    push: (p) => "bar" in p && on.bar(p.bar),
    state: on.state,
    gap: on.gap,
  });
}

/** Every trade of a Hyperliquid market. Binance puts the sum into its candles, so nobody needs them there. */
export function streamTrades(symbol: string, on: { trades: (list: Trade[]) => void; state: (s: StreamState) => void }, line = lines.hyperliquid): () => void {
  return line.add({ key: tradesKey(symbol), topic: hlTopic({ type: "trades", coin: symbol }), push: (p) => "trades" in p && on.trades(p.trades), state: on.state });
}

/** Price and 24 hour change of one market, about once a second while it trades. */
export function streamDay(m: MarketRef, push: (d: DayPrice) => void, line = lines[m.source]): () => void {
  return line.add({
    key: dayKey(m.symbol),
    topic: m.source === "binance" ? `${m.symbol.toLowerCase()}@miniTicker` : hlTopic({ type: "activeAssetCtx", coin: m.symbol }),
    push: (p) => "day" in p && push(p.day),
  });
}
