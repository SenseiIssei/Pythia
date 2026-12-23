// The engine's chart pattern search on the candles of a window. In the desktop
// app the engine itself answers; a browser has none, so there the same source
// file runs as WebAssembly (crates/pythia-patterns-wasm, 130 kB, loaded with
// the first search). Either way one call reads closed candles once and keeps
// nothing.

import { isTauri } from "../engine";
import type { BarSeries } from "./bars";
import { TF_MS, type MarketRef, type Timeframe } from "./feeds";
import { parsePatterns, type PatternMark } from "./patterns";
import wasmUrl from "./patterns.wasm?url";
import { closedCount } from "./scan";

/** The newest closed candles one search reads. */
export const SEARCH_BARS = 500;
/** The engine finds nothing in fewer. */
export const LEAST_BARS = 60;
/** Ended patterns asked for, the newest ones. */
const ENDED = 20;

/** The candle lengths the lab measured on coins, in the order the search knows them; "" for none. */
const MEASURED = ["", "1h", "4h", "1d"] as const;
export type Measured = (typeof MEASURED)[number];

/** Which of the lab's numbers fit a market. Perps on shares and the rest were not measured. */
export function measuredFor(m: MarketRef, tf: Timeframe): Measured {
  return m.symbol.includes(":") ? "" : (MEASURED.find((x) => x === tf) ?? "");
}

/** Closed candles as columns: open times, opens, highs, lows, closes. */
export type Columns = Float64Array[];

export function columnsOf(s: BarSeries, n: number): Columns {
  return [s.t, s.o, s.h, s.l, s.c].map((c) => c.subarray(Math.max(0, n - SEARCH_BARS), n));
}

interface Exports {
  memory: WebAssembly.Memory;
  room(n: number): number;
  find(measured: number, ended: number): number;
  answer(): number;
}

export type Search = (cols: Columns, measured: Measured, ended: number) => unknown;

export async function openSearch(file: BufferSource): Promise<Search> {
  const { instance } = await WebAssembly.instantiate(file);
  const x = instance.exports as unknown as Exports;
  return (cols, measured, ended) => {
    const n = cols[0].length;
    // Its memory may move when it grows, so it is looked up after each call.
    const at = x.room(n);
    const room = new Float64Array(x.memory.buffer, at, n * cols.length);
    cols.forEach((c, k) => room.set(c, k * n));
    const size = x.find(MEASURED.indexOf(measured), ended);
    const answer = x.answer();
    return JSON.parse(new TextDecoder().decode(new Uint8Array(x.memory.buffer, answer, size)));
  };
}

let opened: Promise<Search> | null = null;

async function inBrowser(): Promise<Search> {
  opened ??= fetch(wasmUrl).then(async (r) => {
    if (!r.ok) throw new Error(`patterns.wasm: ${r.status}`);
    return openSearch(await r.arrayBuffer());
  });
  return opened;
}

/** The patterns on a market's closed candles, the living ones and the last that ended. Throws when the search cannot run. */
export async function findPatterns(s: BarSeries, m: MarketRef, tf: Timeframe): Promise<PatternMark[]> {
  const measured = measuredFor(m, tf);
  const closed = () => closedCount(s, TF_MS[tf], Date.now());
  if (closed() < LEAST_BARS) return [];
  if (isTauri()) {
    const { invoke } = await import("@tauri-apps/api/core");
    return parsePatterns(await invoke("chart_patterns", { columns: columnsOf(s, closed()).map((c) => Array.from(c)), measured, ended: ENDED }));
  }
  try {
    const search = await inBrowser();
    return parsePatterns(search(columnsOf(s, closed()), measured, ENDED));
  } catch (e) {
    // The next candle starts afresh.
    opened = null;
    throw e;
  }
}
