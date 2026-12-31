// Currencies, metals and shares of other countries, with the person's own free
// data key. The program's core asks the service and keeps the key
// (crates/pythia-core/src/world.rs); this window only sees candles.
//
//   tiingo        Currencies, metals and US shares. Free: 50 reads an hour.
//   alphavantage  Shares of many countries, days only. Free: 25 reads a day.
//
// Neither pushes prices on its free plan, so the newest candles are read again
// every few minutes, and only while a chart shows them.

import { call } from "../ticket";
import { getLanguage } from "../i18n/t";
import { liveMode } from "../live";
import type { Bar } from "./bars";
import type { StreamState, Timeframe } from "./feeds";

export type World = "tiingo" | "alphavantage";
export const isWorld = (source: string): source is World => source === "tiingo" || source === "alphavantage";

/** The pairs offered before anything is typed. Any other pair of two currencies can be typed. */
export const PAIRS = ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD", "USDCAD", "NZDUSD", "EURGBP", "EURJPY", "EURCHF", "GBPJPY", "USDCNH", "USDTRY", "USDPLN", "XAUUSD", "XAGUSD"] as const;
const METAL: Record<string, string> = { XAU: "Gold", XAG: "Silver" };

let names: { lang: string; of: Intl.DisplayNames } | null = null;

/** "Euro / US Dollar" in the language of the app. The browser knows the names of all moneys, so they need no translation. */
export function pairName(pair: string, lang: string = getLanguage()): string {
  if (names?.lang !== lang) names = { lang, of: new Intl.DisplayNames([lang, "en"], { type: "currency" }) };
  const one = (c: string) => {
    const name = names!.of.of(c === "CNH" ? "CNY" : c) ?? c;
    return name === c ? (METAL[c] ?? c) : name;
  };
  return `${one(pair.slice(0, 3))} / ${one(pair.slice(3))}`;
}

/** The English names, for whoever types "gold" in another language. */
const PLAIN: Record<string, string> = Object.fromEntries(PAIRS.map((p) => [p, pairName(p, "en")]));

/** The pairs that fit what was typed; six letters are a pair even when it is not in the list. */
export function pairsFor(query: string): string[] {
  const q = query.toUpperCase().replace(/[^A-Z]/g, "");
  const words = query.trim().toLowerCase();
  const found = PAIRS.filter((p) => !q || p.includes(q) || `${pairName(p)} ${PLAIN[p]}`.toLowerCase().includes(words)) as string[];
  return found.length === 0 && /^[A-Z]{3}[/ -]?[A-Z]{3}$/.test(query.trim().toUpperCase()) ? [q] : found;
}

export interface WorldHit {
  symbol: string;
  name: string;
  /** The country, or the kind of paper. */
  place: string;
  currency: string;
}

const NAME: Record<World, string> = { tiingo: "Tiingo", alphavantage: "Alpha Vantage" };
const ENV: Record<World, string> = { tiingo: "TIINGO_TOKEN", alphavantage: "ALPHAVANTAGE_KEY" };
/** Where a person gets a key of their own. */
export const KEY_PAGE: Record<World, string> = { tiingo: "https://www.tiingo.com", alphavantage: "https://www.alphavantage.co/support/#api-key" };

/** What the core's short answer means. `code` stays on it for whoever wants to act on it. */
export class WorldError extends Error {
  constructor(
    readonly code: string,
    source: World,
  ) {
    super(wordsFor(code, source));
  }
}

function wordsFor(code: string, source: World): string {
  const name = NAME[source];
  switch (code) {
    case "none":
      return "These markets need the desktop app or a backend of your own, because they keep your key.";
    case "nokey":
      return liveMode() === "native" ? `This needs a free key of your own from ${name}. Put it in under Settings, Connections.` : `This needs a free key of your own from ${name}. Your backend reads it from ${ENV[source]}.`;
    case "refused":
      return `${name} did not accept the key. Check it under Settings, Connections.`;
    case "limit":
      return source === "tiingo" ? "Tiingo's free plan allows 50 reads an hour, and they are used up. It goes on by itself later." : "Alpha Vantage's free plan allows 25 reads a day, and they are used up. It goes on tomorrow.";
    case "paid":
      return `${name} gives this only to paying customers.`;
    case "unknown":
      return `${name} does not know this market.`;
    case "days":
      return "This market has daily candles only. Choose 1d.";
    default:
      return `${name} cannot be reached right now.`;
  }
}

const CODES = /^(nokey|refused|limit|paid|unknown|days|down)$/;

async function ask<T>(source: World, cmd: string, args: Record<string, unknown>, path: string): Promise<T> {
  if (liveMode() === "none") throw new WorldError("none", source);
  try {
    return await call<T>(cmd, args, path);
  } catch (e) {
    const text = (e instanceof Error ? e.message : String(e)).trim();
    throw new WorldError(CODES.test(text) ? text : "down", source);
  }
}

export function searchWorld(source: World, query: string): Promise<WorldHit[]> {
  const q = query.trim();
  return q ? ask<WorldHit[]>(source, "world_search", { source, query: q }, `/api/world/search?${new URLSearchParams({ source, q })}`) : Promise.resolve([]);
}

/** Coming back to the window reads the chart anew; for this long the last answer does. */
const FRESH_MS = 2 * 60_000;
const KEPT = 4;
const kept = new Map<string, { at: number; bars: Bar[] }>();

/** Up to `count` candles before `before` (ms), oldest first. */
export async function worldBars(source: World, symbol: string, tf: string, before: number | null, count: number): Promise<Bar[]> {
  const id = `${source}|${symbol}|${tf}|${count}`;
  const had = before == null ? kept.get(id) : undefined;
  if (had && Date.now() - had.at < FRESH_MS) return had.bars;
  const q = new URLSearchParams({ source, symbol, tf, count: String(count) });
  if (before != null) q.set("before", String(before));
  const bars = await ask<Bar[]>(source, "world_bars", { source, symbol, tf, before, count }, `/api/world/bars?${q}`);
  if (before == null) {
    kept.delete(id);
    kept.set(id, { at: Date.now(), bars });
    if (kept.size > KEPT) kept.delete(kept.keys().next().value!);
  }
  return bars;
}

const MINUTE = 60_000;
/** How often the newest candles are read again; 0: not at all. */
export const pollEvery = (source: World, tf: Timeframe) => (source === "alphavantage" ? 0 : tf === "1d" ? 30 * MINUTE : tf === "4h" || tf === "1h" ? 5 * MINUTE : 3 * MINUTE);

/** What stands beside the chart instead of "Live". */
export const freshness = (source: World, tf: Timeframe): { label: string; title: string } => {
  const every = pollEvery(source, tf) / MINUTE;
  return every ? { label: `Every ${every} min`, title: `Tiingo's free plan does not push prices. The newest candles are read again every ${every} minutes.` } : { label: "Daily", title: "One candle a day, after the exchange has closed" };
};

/** The newest candles, read again and again until the returned function is called. */
export function streamWorldBars(source: World, symbol: string, tf: Timeframe, on: { bar: (b: Bar) => void; state: (s: StreamState) => void }, read: typeof worldBars = worldBars): () => void {
  const every = pollEvery(source, tf);
  let ended = false;
  let tries = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  on.state("live");
  const again = () => {
    if (!ended && every) timer = setTimeout(go, Math.min(60 * MINUTE, every * 2 ** tries));
  };
  const go = () =>
    void read(source, symbol, tf, null, 3)
      .then(
        (bars) => {
          if (ended) return;
          tries = 0;
          on.state("live");
          bars.forEach(on.bar);
        },
        () => {
          if (ended) return;
          tries++;
          on.state("lost");
        },
      )
      .finally(again);
  again();
  return () => {
    ended = true;
    clearTimeout(timer);
  };
}

const DAY = 86_400_000;
/** The newest price, and the change since the day before it closed. */
export function dayOf(bars: readonly Bar[]): { price: number; change: number | null } | null {
  const last = bars[bars.length - 1];
  if (!last) return null;
  const today = Math.floor(last.t / DAY);
  let before = 0;
  for (const b of bars) if (Math.floor(b.t / DAY) < today) before = b.c;
  return { price: last.c, change: before > 0 ? last.c / before - 1 : null };
}

/** Price and change of a market in the list or above the chart: once an hour is enough and spares the allowance. */
export function streamWorldDay(source: World, symbol: string, push: (d: { price: number; change: number | null }) => void, read: typeof worldBars = worldBars): () => void {
  let ended = false;
  const go = () =>
    void read(source, symbol, source === "tiingo" ? "1h" : "1d", null, source === "tiingo" ? 48 : 3).then(
      (bars) => {
        const d = dayOf(bars);
        if (d && !ended) push(d);
      },
      () => {},
    );
  go();
  const timer = source === "tiingo" ? setInterval(go, 60 * MINUTE) : undefined;
  return () => {
    ended = true;
    clearInterval(timer);
  };
}
