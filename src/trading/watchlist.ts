// The markets a person wants to keep an eye on: their names, in their order,
// on this device only. Prices come over the chart's own line (line.ts).

import { BINANCE, getJson, parseMarketKey } from "./feeds";
import { dayPrice, type DayPrice } from "./line";

const KEY = "pythia.watch";
export const MAX_WATCH = 20;
/** What somebody new sees: three coins and two from the stock market, to try it out. */
export const FIRST_WATCH: readonly string[] = ["binance:BTCUSDT", "binance:ETHUSDT", "binance:SOLUSDT", "hyperliquid:xyz:SP500", "hyperliquid:xyz:NVDA"];

export function cleanWatch(raw: unknown): string[] {
  if (!Array.isArray(raw)) return [...FIRST_WATCH];
  return [...new Set(raw.filter((k): k is string => typeof k === "string" && parseMarketKey(k) !== null))].slice(0, MAX_WATCH);
}

export function loadWatch(): string[] {
  try {
    return cleanWatch(JSON.parse(localStorage.getItem(KEY) ?? "null"));
  } catch {
    return [...FIRST_WATCH];
  }
}

export function saveWatch(list: readonly string[]): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(list));
  } catch {
    // Not remembered next time; the list still changes.
  }
}

/** In when it is not there and there is room, out when it is. */
export const toggleWatch = (list: readonly string[], key: string): string[] => (list.includes(key) ? list.filter((k) => k !== key) : [...list, key].slice(0, MAX_WATCH));

/** One place towards the front. */
export function raiseWatch(list: readonly string[], key: string): string[] {
  const i = list.indexOf(key);
  if (i < 1) return [...list];
  const out = [...list];
  [out[i - 1], out[i]] = [out[i], out[i - 1]];
  return out;
}

export function parseDays(raw: unknown): Map<string, DayPrice> {
  const out = new Map<string, DayPrice>();
  if (!Array.isArray(raw)) return out;
  for (const r of raw as { symbol?: unknown; lastPrice?: unknown; openPrice?: unknown; highPrice?: unknown; lowPrice?: unknown; quoteVolume?: unknown }[]) {
    const day = dayPrice(r?.lastPrice, r?.openPrice, { high: r?.highPrice, low: r?.lowPrice, volume: r?.quoteVolume });
    if (day && typeof r.symbol === "string") out.set(`binance:${r.symbol}`, day);
  }
  return out;
}

/** Binance only pushes a price when something traded, so the first ones are read. Hyperliquid sends them by itself. */
export async function readDays(symbols: readonly string[], signal: AbortSignal): Promise<Map<string, DayPrice>> {
  if (symbols.length === 0) return new Map();
  const q = new URLSearchParams({ type: "MINI", symbols: JSON.stringify(symbols) });
  return parseDays(await getJson(`${BINANCE}/ticker/24hr?${q}`, { signal }));
}
