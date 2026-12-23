import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BarSeries } from "./bars";
import type { MarketRow } from "./feeds";
import { SHOWN_CANDLES, Scanner, findingsOf, nextRound, pickMarkets, scannerFor, sortFindings, type ScanState } from "./scanner";

const M15 = 900_000;
const NOW = Date.UTC(2026, 11, 22, 12, 0, 3);
const BTC = { source: "binance", symbol: "BTCUSDT" } as const;

function series(last: number, end = NOW): BarSeries {
  const s = new BarSeries(400);
  const close = Math.floor(end / M15) * M15;
  for (let i = 100; i > 0; i--) s.push({ t: close - i * M15, o: 100, h: i === 1 ? Math.max(101, last) : 101, l: 99, c: i === 1 ? last : 100, v: 10 });
  return s;
}

describe("what the scanner lists", () => {
  it("says when a candle closed and what came after it", () => {
    const s = series(102);
    s.push({ t: s.t[s.n - 1] + M15, o: 102, h: 102, l: 101, c: 101, v: 1 });
    const [f, ...rest] = findingsOf(BTC, s, M15, "coins", NOW);
    expect(rest).toEqual([]);
    expect(f).toMatchObject({ at: Date.UTC(2026, 11, 22, 12), close: 102, hits: [{ kind: "high" }, { kind: "openHigh" }] });
    expect(f.since).toBeCloseTo(101 / 102 - 1, 12);
  });

  it("does not show an old candle of a silent market as new", () => {
    expect(findingsOf(BTC, series(102), M15, "coins", NOW + SHOWN_CANDLES * M15 + M15)).toEqual([]);
  });

  it("leaves out coins that are a dollar", () => {
    const s = new BarSeries(400);
    const close = Math.floor(NOW / M15) * M15;
    for (let i = 100; i > 0; i--) s.push({ t: close - i * M15, o: 1, h: 1.0001, l: 1, c: 1, v: i === 1 ? 999 : 10 });
    expect(findingsOf(BTC, s, M15, "coins", NOW)).toEqual([]);
  });

  it("puts the newest first, then the one with more against it", () => {
    const f = (key: string, at: number, ...times: number[]) => ({ key, market: BTC, at, hits: times.map((t) => ({ kind: "volume" as const, times: t })), close: 1, since: 0, usual: 0 });
    expect(sortFindings([f("old", 1, 99), f("a", 2, 3), f("b", 2, 8), f("c", 2, 3, 3)]).map((x) => x.key)).toEqual(["c", "b", "a", "old"]);
  });

  it("keeps coins and shares apart on the perps exchange", () => {
    const rows = ["BTC", "xyz:NVDA", "ETH"].map((symbol) => ({ source: "hyperliquid", symbol, price: 1, change: 0, volume: 1 }) as MarketRow);
    expect(pickMarkets(rows, "perps").map((m) => m.symbol)).toEqual(["BTC", "ETH"]);
    expect(pickMarkets(rows, "shares").map((m) => m.symbol)).toEqual(["xyz:NVDA"]);
  });

  it("looks again shortly after the next close", () => {
    expect(nextRound(NOW, M15)).toBe(Date.UTC(2026, 11, 22, 12, 15, 2, 500));
  });
});

describe("the reading round", () => {
  let asked: string[] = [];
  let status = 200;
  let hidden = false;
  const listeners = new Set<() => void>();

  beforeEach(() => {
    vi.useFakeTimers({ now: NOW });
    asked = [];
    status = 200;
    hidden = false;
    vi.stubGlobal("window", { setTimeout: (f: () => void, ms: number) => setTimeout(f, ms), clearTimeout: (id: number) => clearTimeout(id) });
    vi.stubGlobal("document", { get hidden() { return hidden; }, addEventListener: (_: string, f: () => void) => listeners.add(f), removeEventListener: (_: string, f: () => void) => listeners.delete(f) });
    vi.stubGlobal("fetch", async (url: string) => {
      asked.push(url);
      const u = new URL(url);
      const body = u.pathname.endsWith("24hr")
        ? ["AAAUSDT", "BBBUSDT"].map((symbol) => ({ symbol, openPrice: "90", lastPrice: "100", highPrice: "110", lowPrice: "80", quoteVolume: "1000" }))
        : (() => {
            const open = Math.floor(Date.now() / M15) * M15;
            const n = Number(u.searchParams.get("limit"));
            return Array.from({ length: n }, (_, i) => [open - (n - 1 - i) * M15, "100", "101", "99", "100", "10"]);
          })();
      return { ok: status === 200, status, json: async () => body };
    });
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("reads the history once, then three candles a market after each close, and nothing when stopped or hidden", async () => {
    let state: ScanState | null = null;
    const s = scannerFor("coins", "15m");
    const stop = s.attach((x) => (state = x));
    await vi.advanceTimersByTimeAsync(10);
    expect(asked).toHaveLength(3);
    expect(asked[1]).toContain("limit=345");
    expect(state).toMatchObject({ reading: false, total: 2, failed: 0, error: null, findings: [] });

    await vi.advanceTimersByTimeAsync(M15);
    expect(asked).toHaveLength(5);
    expect(asked[4]).toContain("limit=3");

    hidden = true;
    await vi.advanceTimersByTimeAsync(2 * M15);
    expect(asked).toHaveLength(5);
    hidden = false;
    listeners.forEach((f) => f());
    await vi.advanceTimersByTimeAsync(10);
    expect(asked).toHaveLength(7);

    // An alarm listens to the same one, also while the window is hidden.
    const quiet = scannerFor("coins", "15m").attach(() => {}, true);
    stop();
    hidden = true;
    await vi.advanceTimersByTimeAsync(M15);
    expect(asked).toHaveLength(9);

    quiet();
    const n = asked.length;
    expect(listeners.size).toBe(0);
    await vi.advanceTimersByTimeAsync(5 * M15);
    expect(asked).toHaveLength(n);
  });

  it("stops asking at once when the exchange wants a pause, and tries again a minute later", async () => {
    const s = new Scanner("coins", "15m");
    const stop = s.attach(() => {});
    await vi.advanceTimersByTimeAsync(10);
    status = 429;
    await vi.advanceTimersByTimeAsync(M15);
    expect(s.state.error).toMatch(/pause/);
    const n = asked.length;
    status = 200;
    await vi.advanceTimersByTimeAsync(50_000);
    expect(asked).toHaveLength(n);
    await vi.advanceTimersByTimeAsync(11_000);
    expect(s.state.error).toBeNull();
    stop();
  });
});
