// Candles for the chart, read by this window straight from an exchange's public
// data service. No key, no account, nothing passes through a Chartaurus server, so
// every person uses their own connection and the exchange's free allowance.
//
// Only sources whose terms allow this are here (docs/DAYTRADING.md has the
// links and dates):
//   binance      Binance's market data hosts. Their data terms allow personal,
//                non-commercial use, with the source named.
//   hyperliquid  The public API of the Hyperliquid chain. Perpetual futures,
//                also on shares, indices, metals and currencies.
// Coinbase, Kraken and OKX are left out on purpose: their terms do not allow
// building an app for others on their data without written consent.
//   alpaca       US shares and ETFs with the owner's own Alpaca key, through
//                the program's core, which keeps the key (see ./stocks.ts).
//   tiingo, alphavantage  Currencies, metals and shares of other countries,
//                also with the owner's own key through the core (./world.ts).

import type { Bar } from "./bars";
import { stockBars, streamStockBars } from "./stocks";
import { isWorld, streamWorldBars, worldBars, type World } from "./world";

export type Source = "binance" | "hyperliquid" | "alpaca" | World;

export const TIMEFRAMES = ["1m", "3m", "5m", "15m", "30m", "1h", "4h", "1d"] as const;
export type Timeframe = (typeof TIMEFRAMES)[number];

export const TF_MS: Record<Timeframe, number> = {
  "1m": 60_000,
  "3m": 180_000,
  "5m": 300_000,
  "15m": 900_000,
  "30m": 1_800_000,
  "1h": 3_600_000,
  "4h": 14_400_000,
  "1d": 86_400_000,
};

export interface MarketRef {
  source: Source;
  /** The exchange's own name: "BTCUSDT", "BTC", "xyz:NVDA". */
  symbol: string;
}

export interface MarketRow extends MarketRef {
  price: number;
  /** Change over 24 hours as a fraction. */
  change: number | null;
  /** Traded over 24 hours, in dollars (or dollar coins). */
  volume: number;
}

export const SOURCE_NAME: Record<Source, string> = { binance: "Binance spot", hyperliquid: "Hyperliquid perps", alpaca: "Alpaca", tiingo: "Tiingo", alphavantage: "Alpha Vantage" };
export const SOURCE_URL: Record<Source, string> = { binance: "https://www.binance.com", hyperliquid: "https://hyperliquid.xyz", alpaca: "https://alpaca.markets", tiingo: "https://www.tiingo.com", alphavantage: "https://www.alphavantage.co" };

/** The moneys Binance trades coins in, as the end of a symbol. */
export const QUOTES = "USDT|USDC|FDUSD|USD1|TUSD|BTC|ETH|BNB|EUR|TRY|BRL|JPY|GBP|AUD|PLN|MXN|ZAR|ARS|COP|CZK|RON|UAH|IDR";
const QUOTE = new RegExp(`(${QUOTES})$`);
/** "EUR" of "BTCEUR"; undefined when there is nothing before it. */
export const quotePart = (symbol: string): string | undefined => {
  const q = QUOTE.exec(symbol);
  return q && q.index > 0 ? q[1] : undefined;
};

export const BINANCE = "https://data-api.binance.vision/api/v3";
const BINANCE_WS = "wss://data-stream.binance.vision/ws";
const HL = "https://api.hyperliquid.xyz/info";
const HL_WS = "wss://api.hyperliquid.xyz/ws";

/** Candles per read. Binance's most; Hyperliquid counts them against its allowance. */
export const PAGE_BARS = 1000;

export function marketKey(m: MarketRef): string {
  return `${m.source}:${m.symbol}`;
}

export function parseMarketKey(key: string): MarketRef | null {
  const i = key.indexOf(":");
  const source = key.slice(0, i);
  const symbol = key.slice(i + 1);
  if (!Object.hasOwn(SOURCE_NAME, source) || !/^[A-Za-z0-9:_@/.-]{1,40}$/.test(symbol)) return null;
  return { source: source as Source, symbol };
}

/** What a person reads: "BTC/USDT", "BTC perp", "NVDA perp", "EUR/USD". */
export function marketLabel(m: MarketRef): string {
  if (m.source === "binance") {
    const q = quotePart(m.symbol);
    return q ? `${m.symbol.slice(0, -q.length)}/${q}` : m.symbol;
  }
  if (isWorld(m.source) && m.symbol.startsWith("FX:")) return `${m.symbol.slice(3, 6)}/${m.symbol.slice(6)}`;
  if (m.source !== "hyperliquid") return m.symbol;
  // Several groups offer the same share; the one without a name is the busiest.
  const group = /^(\w+):/.exec(m.symbol)?.[1];
  return `${baseOf(m)} perp${group && group !== "xyz" ? ` (${group})` : ""}`;
}

/** The asset alone: "BTC", "NVDA". */
export function baseOf(m: MarketRef): string {
  if (m.source === "binance") return m.symbol.slice(0, m.symbol.length - (quotePart(m.symbol)?.length ?? 0));
  if (isWorld(m.source)) return m.symbol.startsWith("FX:") ? m.symbol.slice(3, 6) : m.symbol.replace(/\.[A-Z]+$/, "");
  return m.symbol.slice(m.symbol.indexOf(":") + 1);
}

/** The exchange wants fewer requests; asking on would make it worse. */
export class TooManyRequests extends Error {}

export async function getJson(url: string, init: RequestInit): Promise<unknown> {
  const r = await fetch(url, { ...init, credentials: "omit", referrerPolicy: "no-referrer" });
  if (r.status === 429 || r.status === 418) throw new TooManyRequests("The exchange asks for a pause: too many requests. Try again in a minute.");
  if (!r.ok) throw new Error(`The exchange answered with an error (${r.status}).`);
  return r.json();
}

export const hlPost = (body: unknown, signal?: AbortSignal) =>
  getJson(HL, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });

/** The order book of a Binance market, best prices first, `limit` levels a side at most. */
export const fetchDepth = (symbol: string, limit: number, signal?: AbortSignal) => getJson(`${BINANCE}/depth?${new URLSearchParams({ symbol, limit: String(limit) })}`, { signal });

/** Binance rows: [open time, open, high, low, close, volume, close time, dollars, trades, bought at once, ...]. */
export function parseBinance(raw: unknown): Bar[] {
  if (!Array.isArray(raw)) return [];
  return raw.map((r) => ({ t: Number(r?.[0]), o: Number(r?.[1]), h: Number(r?.[2]), l: Number(r?.[3]), c: Number(r?.[4]), v: Number(r?.[5]), b: Number(r?.[9]) }));
}

interface RawHl {
  t?: unknown;
  o?: unknown;
  h?: unknown;
  l?: unknown;
  c?: unknown;
  v?: unknown;
}

const hlBar = (r: RawHl): Bar => ({ t: Number(r?.t), o: Number(r?.o), h: Number(r?.h), l: Number(r?.l), c: Number(r?.c), v: Number(r?.v) });

export function parseHl(raw: unknown): Bar[] {
  return Array.isArray(raw) ? raw.map(hlBar) : [];
}

/** Up to `count` candles, oldest first; those before `before` (ms), or the newest ones. */
export async function fetchBars(m: MarketRef, tf: Timeframe, before: number | null, signal?: AbortSignal, count = PAGE_BARS): Promise<Bar[]> {
  if (m.source === "alpaca") return stockBars(m.symbol, tf, before, count);
  if (isWorld(m.source)) return worldBars(m.source, m.symbol, tf, before, count);
  const end = before != null ? before - 1 : null;
  if (m.source === "binance") {
    const q = new URLSearchParams({ symbol: m.symbol, interval: tf, limit: String(count) });
    if (end != null) q.set("endTime", String(end));
    return parseBinance(await getJson(`${BINANCE}/klines?${q}`, { signal }));
  }
  const endTime = end ?? Date.now();
  const req = { coin: m.symbol, interval: tf, startTime: endTime - count * TF_MS[tf], endTime };
  return parseHl(await hlPost({ type: "candleSnapshot", req }, signal));
}

/** One candle out of a stream message and the market it belongs to; null for anything else. */
export function parseStream(source: Source, text: string): { symbol: string; bar: Bar } | null {
  let d: { k?: RawHl & { s?: unknown }; channel?: string; data?: RawHl & { s?: unknown } };
  try {
    d = JSON.parse(text);
  } catch {
    return null;
  }
  const k = source === "binance" ? d.k : d.channel === "candle" ? d.data : undefined;
  return k && typeof k.s === "string" ? { symbol: k.s, bar: hlBar(k) } : null;
}

export type StreamState = "connecting" | "live" | "lost";

/**
 * One line to an exchange that opens itself again with growing pauses after it
 * breaks. `open` runs on every opening and says what to subscribe to; `again`
 * tells it apart from the first. `message` returns true once real data came,
 * which ends the growing of the pauses. `topics` is read at each opening, so its
 * owner may change it meanwhile.
 */
export function keepLine(
  source: Source,
  topics: readonly string[],
  on: { open?: (again: boolean) => void; message: (text: string) => boolean; state: (s: StreamState) => void },
): { stop: () => void; restart: () => void; send: (text: string) => void } {
  let ws: WebSocket | null = null;
  let timer = 0;
  let ping = 0;
  let tries = 0;
  let ended = false;
  let was = false;

  const open = () => {
    on.state(was ? "lost" : "connecting");
    const first = topics.length > 0 ? topics[0] : null;
    ws = new WebSocket(source === "binance" ? (first ? `${BINANCE_WS}/${first}` : BINANCE_WS) : HL_WS);
    ws.onopen = () => {
      if (source === "hyperliquid") {
        // It closes a line that says nothing for a minute; quiet markets need the ping.
        ping = window.setInterval(() => ws?.readyState === WebSocket.OPEN && ws.send('{"method":"ping"}'), 50_000);
        for (const t of topics) ws?.send(t);
      } else {
        const rest = topics.filter((t) => t !== first);
        if (rest.length > 0) ws?.send(JSON.stringify({ method: "SUBSCRIBE", params: rest, id: 1 }));
        // Given up while the line was opening.
        if (first && !topics.includes(first)) ws?.send(JSON.stringify({ method: "UNSUBSCRIBE", params: [first], id: 2 }));
      }
      on.state("live");
      on.open?.(was);
      was = true;
    };
    ws.onmessage = (e) => {
      if (on.message(String(e.data))) tries = 0;
    };
    ws.onclose = () => {
      window.clearInterval(ping);
      if (ended) return;
      on.state("lost");
      timer = window.setTimeout(open, Math.min(60_000, 1000 * 2 ** tries++));
    };
  };
  open();
  return {
    stop: () => {
      ended = true;
      window.clearTimeout(timer);
      window.clearInterval(ping);
      if (ws) {
        ws.onmessage = null;
        ws.close();
      }
    },
    /** Closes the line; it opens anew after the usual pause. */
    restart: () => ws?.close(),
    /** Nothing while it is closed: every opening asks for all of `topics`. */
    send: (text) => ws?.readyState === WebSocket.OPEN && ws.send(text),
  };
}

/**
 * Live candles of one or more markets of a source over one line, pushed by the
 * exchange. `gap` fires after every reconnect so the caller can read what was
 * missed. Returns the function that ends it.
 */
export function streamMany(source: Source, symbols: readonly string[], tf: Timeframe, on: { bar: (symbol: string, b: Bar) => void; state: (s: StreamState) => void; gap: () => void }): () => void {
  if (source === "alpaca") {
    const ends = symbols.map((s) => streamStockBars(s, tf, TF_MS[tf], { bar: (b) => on.bar(s, b), state: on.state, gap: on.gap }));
    return () => ends.forEach((end) => end());
  }
  if (isWorld(source)) {
    const ends = symbols.map((s) => streamWorldBars(source, s, tf, { bar: (b) => on.bar(s, b), state: on.state }));
    return () => ends.forEach((end) => end());
  }
  const topic = (s: string) =>
    source === "binance" ? `${s.toLowerCase()}@kline_${tf}` : JSON.stringify({ method: "subscribe", subscription: { type: "candle", coin: s, interval: tf } });
  return keepLine(source, symbols.map(topic), {
    state: on.state,
    open: (again) => again && on.gap(),
    message: (text) => {
      const m = parseStream(source, text);
      if (m) on.bar(m.symbol, m.bar);
      return m != null;
    },
  }).stop;
}

// ── the market list ──

/** The most markets kept per source, the busiest first. */
const LIST_MAX = 400;
/** A list this young is shown again without asking. */
const LIST_TTL = 60_000;
const lists = new Map<Source, { at: number; rows: MarketRow[] }>();

const byVolume = (rows: MarketRow[]) => rows.filter((r) => r.price > 0 && r.volume > 0).sort((a, b) => b.volume - a.volume).slice(0, LIST_MAX);

interface RawTicker {
  symbol?: string;
  openPrice?: string;
  lastPrice?: string;
  highPrice?: string;
  lowPrice?: string;
  quoteVolume?: string;
}

/** One row of Binance's list. Names outside plain letters are left out. */
function binanceRow(r: RawTicker): MarketRow | null {
  if (!r.symbol || !/^[A-Z0-9]+$/.test(r.symbol)) return null;
  const open = Number(r.openPrice);
  const price = Number(r.lastPrice);
  // A coin that is a dollar has the most turnover and no chart worth reading.
  if (Math.abs(price - 1) < 0.02 && Number(r.highPrice) - Number(r.lowPrice) < 0.005) return null;
  return { source: "binance", symbol: r.symbol, price, change: open > 0 ? price / open - 1 : null, volume: Number(r.quoteVolume) };
}

/** The pairs in USDT: their volumes compare as they are. */
export function parseBinanceList(raw: unknown): MarketRow[] {
  if (!Array.isArray(raw)) return [];
  return byVolume((raw as RawTicker[]).flatMap((r) => (r.symbol?.endsWith("USDT") && r.symbol.length > 4 ? (binanceRow(r) ?? []) : [])));
}

/** Pairs in every money, with their volumes in dollars. */
export function parseBinancePairs(raw: unknown): MarketRow[] {
  if (!Array.isArray(raw)) return [];
  const prices = new Map((raw as RawTicker[]).map((r) => [r.symbol, Number(r.lastPrice)]));
  const worth = (q: string) => (q === "USDT" ? 1 : prices.get(`${q}USDT`) || 1 / (prices.get(`USDT${q}`) || Infinity));
  const rows = (raw as RawTicker[]).flatMap((r) => {
    const q = quotePart(r.symbol ?? "");
    const row = q ? binanceRow(r) : null;
    return row ? [{ ...row, volume: row.volume * worth(q!) }] : [];
  });
  return rows.filter((r) => r.price > 0 && r.volume > 0).sort((a, b) => b.volume - a.volume);
}

interface RawAsset {
  name?: string;
  isDelisted?: boolean;
}
interface RawCtx {
  markPx?: string;
  prevDayPx?: string;
  dayNtlVlm?: string;
}

export function parseHlList(raw: unknown): MarketRow[] {
  const [meta, ctxs] = Array.isArray(raw) ? (raw as [{ universe?: RawAsset[] }, RawCtx[]]) : [];
  const rows: MarketRow[] = [];
  meta?.universe?.forEach((u, i) => {
    const c = ctxs?.[i];
    if (!u.name || u.isDelisted || !c) return;
    const prev = Number(c.prevDayPx);
    const price = Number(c.markPx);
    rows.push({ source: "hyperliquid", symbol: u.name, price, change: prev > 0 ? price / prev - 1 : null, volume: Number(c.dayNtlVlm) });
  });
  return rows;
}

/** The busiest markets of a source. Read when the picker opens, not in the background. */
export async function listMarkets(source: Source, signal?: AbortSignal): Promise<MarketRow[]> {
  // US shares are searched by name in the core, not listed (see ./stocks.ts).
  if (source === "alpaca" || isWorld(source)) return [];
  const had = lists.get(source);
  if (had && Date.now() - had.at < LIST_TTL) return had.rows;
  let rows: MarketRow[];
  if (source === "binance") {
    rows = parseBinanceList(await getJson(`${BINANCE}/ticker/24hr?type=MINI`, { signal }));
  } else {
    // Coins, and the "xyz" group: shares, indices, metals, currencies.
    const [coins, other] = await Promise.all([hlPost({ type: "metaAndAssetCtxs" }, signal), hlPost({ type: "metaAndAssetCtxs", dex: "xyz" }, signal)]);
    rows = byVolume([...parseHlList(coins), ...parseHlList(other)]);
  }
  lists.set(source, { at: Date.now(), rows });
  return rows;
}

/** Groups of Hyperliquid markets run by others, with real trading in them besides "xyz" (counted 2026-12-31). */
const MORE_GROUPS = ["io", "para"];

/** Everything a source has, for choosing by hand: pairs in every money, and the smaller groups of perps. Not kept: it is long. */
export async function listAll(source: Source, signal?: AbortSignal): Promise<MarketRow[]> {
  if (source === "binance") return parseBinancePairs(await getJson(`${BINANCE}/ticker/24hr?type=MINI`, { signal }));
  if (source !== "hyperliquid") return [];
  const [main, ...more] = await Promise.all([
    listMarkets(source, signal),
    // One group that does not answer must not hide the others.
    ...MORE_GROUPS.map((dex) => hlPost({ type: "metaAndAssetCtxs", dex }, signal).then(parseHlList, () => [])),
  ]);
  return [...main, ...more.flat().filter((r) => r.price > 0 && r.volume > 0)].sort((a, b) => b.volume - a.volume);
}
