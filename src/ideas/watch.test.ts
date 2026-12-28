import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BarSeries } from "../trading/bars";
import type { PatternHit } from "../trading/scanner";
import type { PatternMark } from "../trading/patterns";
import { EMPTY, readLog, type Idea, type Log } from "./log";
import { HOUR, spent } from "./rules";
import { MOST_NEW, newIdeas, running, seeAll, sideCost, watchIdeas, type IdeasView } from "./watch";

const NOW = Date.UTC(2026, 11, 22, 14, 0, 3);
const OPEN = Math.floor(NOW / HOUR) * HOUR;
const ref = (coin: string) => ({ source: "binance", symbol: `${coin}USDT` }) as const;

/** 100 quiet hours; `rise` in the last closed one, `wide` the size of a usual candle. */
function market(coin: string, rise = 0, wide = 1) {
  const s = new BarSeries(400);
  for (let b = 100; b >= 0; b--) {
    const c = b <= 1 ? 100 + rise : 100;
    s.push({ t: OPEN - b * HOUR, o: b === 1 ? 100 : c, h: c + wide / 2, l: (b === 1 ? 100 : c) - wide / 2, c, v: 10 });
  }
  return { ref: ref(coin), s };
}
const pattern = (coin: string, direction: "up" | "down", at = OPEN): PatternHit => ({
  key: coin, market: ref(coin), at, close: 100, since: 0,
  pattern: { id: "p", name: "Double bottom", direction, state: "triggered", points: [], joined: true, lines: [], zone: null, knownAt: 0, broke: null, endedAt: null, stats: { market: "crypto", tf: "1h", n: 3306, hit: 0.358, random: 0.331, netBps: -11.9 } } as PatternMark,
});

describe("new ideas", () => {
  const held = [market("AAA"), market("BBB", 1.5, 1), market("CCC", 3, 2), market("DDD", 4, 3), market("EEE", 5, 4), market("FFF")];
  const seen = seeAll(held, NOW);

  it("takes at most three an hour, where costs take the least, each with a bet on another coin", () => {
    const list = newIdeas(seen, [], EMPTY, "binance", NOW);
    expect(list.map((x) => x.m)).toEqual(["binance:EEEUSDT", "binance:DDDUSDT", "binance:CCCUSDT"]);
    expect(list).toHaveLength(MOST_NEW);
    for (const x of list) {
      expect(x.twin.m).not.toBe(x.m);
      expect(x).toMatchObject({ rule: "breakout", bar: OPEN, r: null, c: sideCost("binance", "EEE") });
    }
  });

  it("draws the same coin again for the same idea", () => {
    expect(newIdeas(seen, [], EMPTY, "binance", NOW)).toEqual(newIdeas(seen, [], EMPTY, "binance", NOW));
  });

  it("does not write the same hour twice, nor a coin whose idea still runs", () => {
    const list = newIdeas(seen, [], EMPTY, "binance", NOW);
    expect(newIdeas(seen, [], { ...EMPTY, open: list }, "binance", NOW)).toEqual([]);
    const older: Log = { ...EMPTY, open: [{ ...list[0], id: "x", bar: OPEN - HOUR, at: NOW - HOUR }] };
    expect(newIdeas(seen, [], older, "binance", NOW).map((x) => x.m)).toEqual(["binance:DDDUSDT", "binance:CCCUSDT", "binance:BBBUSDT"]);
    const ended: Log = { ...EMPTY, open: [{ ...older.open[0], r: { how: "stop", net: -0.1 } }] };
    expect(newIdeas(seen, [], ended, "binance", NOW)[0].m).toBe("binance:EEEUSDT");
  });

  it("names a pattern of the last candle with its measured numbers, and no older or falling one", () => {
    const [x] = newIdeas(seen, [pattern("AAA", "up")], EMPTY, "binance", NOW).filter((i) => i.rule === "pattern").concat(newIdeas(seeAll([held[0], held[5]], NOW), [pattern("AAA", "up")], EMPTY, "binance", NOW));
    expect(x).toMatchObject({ m: "binance:AAAUSDT", rule: "pattern", name: "Double bottom up" });
    expect(x.stats).toContain("35.8 % of 3306 cases, random entries 33.1 %");
    const quiet = seeAll([held[0], held[5]], NOW);
    expect(newIdeas(quiet, [pattern("AAA", "down")], EMPTY, "binance", NOW)).toEqual([]);
    expect(newIdeas(quiet, [pattern("AAA", "up", OPEN - HOUR)], EMPTY, "binance", NOW)).toEqual([]);
  });

  it("shows nothing where even the target would not pay the costs", () => {
    const tight = seeAll([market("AAA"), market("BBB", 0.06, 0.04)], NOW);
    expect(tight[1].l.up).toContain("breakout");
    expect(newIdeas(tight, [], EMPTY, "coinbase", NOW)).toEqual([]);
  });

  it("needs a coin to compare with", () => {
    expect(newIdeas(seeAll([held[4]], NOW), [], EMPTY, "binance", NOW)).toEqual([]);
  });

  it("starts no bet that the running hour has already decided", () => {
    const m = market("BBB", 1.5);
    m.s.push({ ...m.s.at(m.s.n - 1), l: 80 });
    const all = seeAll([held[0], m], NOW);
    expect(spent({ p: all[1].l.price, u: all[1].l.usual, c: 1 }, m.s)).toBe(true);
    expect(newIdeas(all, [], EMPTY, "binance", NOW)).toEqual([]);
  });
});

describe("the hourly look", () => {
  let asked: string[] = [];
  let store: Record<string, string> = {};
  let price = 103;
  beforeEach(() => {
    vi.useFakeTimers({ now: NOW });
    asked = [];
    store = {};
    price = 103;
    vi.stubGlobal("localStorage", { getItem: (k: string) => store[k] ?? null, setItem: (k: string, v: string) => void (store[k] = v) });
    vi.stubGlobal("window", { setTimeout: (f: () => void, ms: number) => setTimeout(f, ms), clearTimeout: (id: number) => clearTimeout(id) });
    vi.stubGlobal("document", { hidden: false, addEventListener: () => {}, removeEventListener: () => {} });
    vi.stubGlobal("fetch", async (url: string) => {
      asked.push(url);
      const u = new URL(url, "http://x");
      if (u.pathname.endsWith(".wasm")) return { ok: false, status: 404 };
      const coin = u.searchParams.get("symbol");
      const body = u.pathname.endsWith("24hr")
        ? ["AAAUSDT", "BBBUSDT"].map((symbol) => ({ symbol, openPrice: "90", lastPrice: "100", highPrice: "110", lowPrice: "80", quoteVolume: "1000" }))
        : Array.from({ length: Number(u.searchParams.get("limit")) }, (_, i, a = Number(u.searchParams.get("limit"))) => {
            const t = Math.floor(Date.now() / HOUR) * HOUR - (a - 1 - i) * HOUR;
            const c = coin === "AAAUSDT" && t >= OPEN - HOUR ? (t > OPEN ? price : 103) : 100;
            return [t, String(t === OPEN - HOUR ? 100 : c), String(Math.max(c, 100.5)), String(Math.min(c, 99.5)), String(c), "10"];
          });
      return { ok: true, status: 200, json: async () => body };
    });
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("writes an idea down, asks nothing in between, and settles it from the next candles", async () => {
    let view: IdeasView | null = null;
    const stop = watchIdeas("binance", (v) => (view = v));
    await vi.advanceTimersByTimeAsync(50);
    const log = readLog();
    expect(running(log, Date.now()).map((x: Idea) => [x.m, x.rule, x.p, x.twin.m])).toEqual([["binance:AAAUSDT", "breakout", 103, "binance:BBBUSDT"]]);
    expect(view!.now.get("binance:AAAUSDT")?.price).toBe(103);
    const n = asked.length;
    await vi.advanceTimersByTimeAsync(50 * 60_000);
    expect(asked).toHaveLength(n);

    price = 130;
    await vi.advanceTimersByTimeAsync(2 * HOUR);
    expect(readLog().open.find((x) => x.id === log.open[0].id)?.r).toMatchObject({ how: "target" });
    stop();
    const m = asked.length;
    await vi.advanceTimersByTimeAsync(3 * HOUR);
    expect(asked).toHaveLength(m);
  });
});
