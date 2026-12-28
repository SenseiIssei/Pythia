// What holding a perpetual future costs, and how much money is in it. Both
// from Hyperliquid's public data, without a key: the current numbers are
// pushed with the price, the last seven days are read once.

import { baseOf, hlPost, type MarketRef } from "./feeds";

/** Hyperliquid counts these coins in thousands and says so with a "k". */
const THOUSANDS = new Set(["PEPE", "SHIB", "BONK", "FLOKI", "LUNC", "NEIRO", "DOGS"]);

/** The perp to look at beside this chart: its own market, or the coin's on Hyperliquid. */
export function perpOf(m: MarketRef): MarketRef {
  if (m.source === "hyperliquid") return m;
  const base = baseOf(m);
  return { source: "hyperliquid", symbol: THOUSANDS.has(base) ? `k${base}` : base };
}

/** Funding is paid every hour on Hyperliquid. */
export const perDay = (hourly: number) => hourly * 24;

/** What a holder of `usd` dollars pays a day; positive: the buyers pay the sellers. */
export const dailyCost = (hourly: number, usd: number) => perDay(hourly) * usd;

const DAY = 86_400_000;

/** The average hourly rate, and how many hours it covers. */
export function averageRate(raw: unknown): { rate: number; hours: number } | null {
  if (!Array.isArray(raw)) return null;
  const r = raw.map((x) => Number((x as { fundingRate?: unknown } | null)?.fundingRate)).filter(Number.isFinite);
  return r.length ? { rate: r.reduce((a, b) => a + b, 0) / r.length, hours: r.length } : null;
}

/** The last seven days of one perp, 168 numbers. */
export async function readWeek(coin: string, now: number, signal?: AbortSignal) {
  return averageRate(await hlPost({ type: "fundingHistory", coin, startTime: now - 7 * DAY }, signal));
}
