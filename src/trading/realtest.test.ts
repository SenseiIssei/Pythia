import { afterEach, describe, expect, it, vi } from "vitest";
import { defaultStrategies } from "../engine/strategies";
import { BarSeries, type Bar } from "./bars";
import { TF_MS } from "./feeds";
import { MIN_BARS, WARMUP, lengthsFor, loadHistory, luckAfter, realTest, ruleOf, verdictOf, walk, type PartResult, type TestOpts, type TestTrade } from "./realtest";
import { cleanLog, fingerprint, loadLog, note } from "./testLog";

const H = TF_MS["1h"];
const T0 = 1_700_000_000_000 - (1_700_000_000_000 % H);
const series = (rows: [number, number, number, number][]): BarSeries => {
  const s = new BarSeries(Math.max(1, rows.length));
  rows.forEach(([o, h, l, c], i) => s.push({ t: T0 + i * H, o, h, l, c, v: 1 }));
  return s;
};
const free: TestOpts = { costBps: 0, exits: { stopAtr: 0, follow: false, targetAtr: 0 }, shorts: true };

/** One order: `side` at the close of the first candle, then nothing. */
function once(rows: [number, number, number, number][], side: "long" | "short", o: Partial<TestOpts["exits"]> & { costBps?: number; shorts?: boolean } = {}) {
  const s = series(rows);
  const list: TestTrade[] = [];
  const { costBps = 0, shorts = true, ...exits } = o;
  const w = walk(s, new Float64Array(s.n).fill(1), 1, s.n, { costBps, shorts, exits: { ...free.exits, ...exits } }, (i) => (i === 0 ? side : null), undefined, (t) => list.push(t));
  return { w, t: list[0], n: list.length };
}

/** A random walk with a fixed start, so runs repeat. */
function wander(n: number, seed = 7, drift = 0): BarSeries {
  let a = seed;
  const r = () => ((a = (a * 16807) % 2147483647) / 2147483647);
  const rows: [number, number, number, number][] = [];
  let p = 100;
  for (let i = 0; i < n; i++) {
    const o = p;
    const c = o * (1 + drift + (r() - 0.5) * 0.02);
    rows.push([o, Math.max(o, c) * (1 + r() * 0.004), Math.min(o, c) * (1 - r() * 0.004), c]);
    p = c;
  }
  return series(rows);
}
const ema = defaultStrategies().find((s) => s.kind === "ema-cross")!;

describe("fills", () => {
  it("enters at the open after the signal and closes at the end", () => {
    const { t, w } = once([[90, 91, 89, 90], [100, 103, 99, 102], [102, 111, 101, 110]], "long");
    expect(t).toMatchObject({ entry: 100, exit: 110, how: "end" });
    expect(w.net).toBeCloseTo(0.1, 12);
  });

  it("pays both sides on what was really traded", () => {
    const { w } = once([[90, 91, 89, 90], [100, 111, 99, 110]], "long", { costBps: 10 });
    expect(w.gross).toBeCloseTo(0.1, 12);
    expect(w.net).toBeCloseTo(0.1 - 0.001 - 0.0011, 12);
  });

  it("checks the stop already in the candle it entered in", () => {
    expect(once([[100, 101, 99, 100], [100, 101, 97, 100], [100, 120, 99, 120]], "long", { stopAtr: 2 }).t).toMatchObject({ exit: 98, how: "stop" });
  });

  it("counts a candle that touches both as the stop", () => {
    expect(once([[100, 101, 99, 100], [100, 100.5, 99.5, 100], [100, 110, 90, 105]], "long", { stopAtr: 2, targetAtr: 3 }).t).toMatchObject({ exit: 98, how: "stop" });
    expect(once([[100, 101, 99, 100], [100, 100.5, 99.5, 100], [100, 110, 90, 105]], "short", { stopAtr: 2, targetAtr: 3 }).t).toMatchObject({ exit: 102, how: "stop" });
  });

  it("fills a jumped stop at the open behind it", () => {
    expect(once([[100, 101, 99, 100], [100, 100.5, 99.5, 100], [90, 91, 89, 90]], "long", { stopAtr: 2 }).t).toMatchObject({ exit: 90, how: "stop" });
  });

  it("fills a target only when the price goes through it, and never better", () => {
    expect(once([[100, 101, 99, 100], [100, 103, 99.5, 102]], "long", { targetAtr: 3 }).t.how).toBe("end");
    expect(once([[100, 101, 99, 100], [100, 100.5, 99.5, 100], [108, 109, 107, 108]], "long", { targetAtr: 3 }).t).toMatchObject({ exit: 103, how: "target" });
  });

  it("moves a following stop only for the candles after the new high", () => {
    // The high of 110 and the low of 104 are in one candle: the stop of 108 counts from the next one.
    const { t } = once([[100, 101, 99, 100], [100, 110, 99, 109], [109, 109.5, 107, 109]], "long", { stopAtr: 2, follow: true });
    expect(t).toMatchObject({ exit: 108, how: "stop", exitT: T0 + 2 * H });
  });

  it("leaves short trades out when they are switched off", () => {
    expect(once([[100, 101, 99, 100], [100, 101, 90, 91]], "short", { shorts: false }).n).toBe(0);
  });

  it("cannot lose more than everything", () => {
    const { w } = once([[100, 101, 99, 100], [100, 400, 99, 400], [400, 401, 399, 400]], "short", { costBps: 10 });
    expect(w.net).toBe(-1);
    expect(w.maxFall).toBeLessThanOrEqual(1);
  });
});

describe("the whole test", () => {
  const opts: TestOpts = { costBps: 6, exits: { stopAtr: 3, follow: true, targetAtr: 0 }, shorts: true };

  it("never uses a candle that has not happened yet", () => {
    const a = wander(900);
    const b = wander(900);
    // Everything after candle 500 is different in the second market.
    for (let i = 500; i < b.n; i++) for (const k of ["o", "h", "l", "c"] as const) b[k][i] *= 1.5;
    const trades = (s: BarSeries) => {
      const list: TestTrade[] = [];
      walk(s, new Float64Array(s.n).fill(1), WARMUP, s.n, opts, ruleOf(ema, s), undefined, (t) => list.push(t));
      return list.filter((t) => t.exitT < T0 + 500 * H);
    };
    expect(trades(a).length).toBeGreaterThan(5);
    expect(trades(b)).toEqual(trades(a));
  });

  it("splits without overlap and keeps the newest part apart", () => {
    const r = realTest(ema, wander(1070), "1h", opts, 20)!;
    expect(r.first.bars).toBe(700);
    expect(r.later.bars).toBe(300);
    expect(r.first.to).toBe(r.later.from);
    expect(r.first.list.every((t) => t.exitT < r.later.from)).toBe(true);
    expect(r.later.list.every((t) => t.entryT >= r.later.from)).toBe(true);
    expect(r.first.curve.length).toBeLessThanOrEqual(302);
    expect(r.first.curve[r.first.curve.length - 1]).toBeCloseTo(1 + r.first.net, 10);
  });

  it("gives a paused strategy its signals, and the same answer twice", () => {
    const s = wander(1200);
    const one = realTest({ ...ema, state: "paused" }, s, "1h", opts, 30)!;
    expect(one.first.trades).toBeGreaterThan(0);
    expect(realTest({ ...ema, state: "paused" }, s, "1h", opts, 30)).toEqual(one);
  });

  it("finds nothing worth believing where nothing is", () => {
    let good = 0;
    for (let seed = 1; seed <= 12; seed++) {
      const r = realTest(ema, wander(1500, seed * 1013), "1h", { ...opts, costBps: 0 }, 100)!;
      if (verdictOf(r.later, 1, true).tone === "success") good++;
    }
    expect(good).toBeLessThanOrEqual(2);
  });

  it("does not credit the rule with a market that only rose", () => {
    const always = realTest({ ...ema, kind: "composed", rules: { direction: "long", rules: [{ left: { kind: "price", period: 1 }, op: ">", rightMode: "const", rightConst: 0, rightOperand: { kind: "price", period: 1 } }] } }, wander(1500, 5, 0.002), "1h", { ...opts, exits: { stopAtr: 2, follow: true, targetAtr: 0 } }, 100)!;
    expect(always.first.net).toBeGreaterThan(0);
    expect(verdictOf(always.first, 1, false).title).toBe("It made money, but luck explains it");
  });

  it("refuses too little history", () => {
    expect(realTest(ema, wander(MIN_BARS - 1), "1h", opts, 5)).toBeNull();
  });
});

describe("the reading of a result", () => {
  const base = { trades: 100, net: 0.2, gross: 0.3, random: { runs: 500, median: 0, winRate: 0.4, asGood: 0.004 } } as PartResult;
  it("says what the numbers allow and no more", () => {
    expect(verdictOf({ ...base, trades: 0 }, 1, false).title).toMatch(/never traded/);
    expect(verdictOf({ ...base, trades: 29 }, 1, true).title).toMatch(/Too few/);
    expect(verdictOf({ ...base, net: -0.1, gross: 0.05 }, 1, false).title).toMatch(/costs took more/);
    expect(verdictOf({ ...base, net: -0.1, gross: -0.02 }, 1, false).title).toMatch(/lost money/);
    expect(verdictOf(base, 1, false).tone).toBe("info");
    expect(verdictOf(base, 1, true)).toMatchObject({ tone: "success", text: expect.stringMatching(/less than 1 in 100.*no promise/) });
  });
  it("believes less the more was tried", () => {
    expect(luckAfter(0.004, 1)).toBeCloseTo(0.004, 12);
    expect(luckAfter(0.004, 50)).toBeCloseTo(0.1816, 3);
    expect(verdictOf(base, 50, true).title).toMatch(/luck explains it/);
  });
});

describe("loading", () => {
  afterEach(() => vi.unstubAllGlobals());
  const bar = (t: number): Bar => ({ t, o: 1, h: 2, l: 0.5, c: 1, v: 1 });

  it("reads backwards in pages, without gaps or the candle still being made", async () => {
    const now = T0 + 10_000 * H + H / 2;
    const fetchMock = vi.fn(async (url: string) => {
      const q = new URL(url).searchParams;
      const last = Math.floor(Number(q.get("endTime") ?? now) / H) * H;
      const rows = Array.from({ length: Number(q.get("limit")) }, (_, i) => bar(last - (Number(q.get("limit")) - 1 - i) * H));
      return new Response(JSON.stringify(rows.map((b) => [b.t, b.o, b.h, b.l, b.c, b.v])));
    });
    vi.stubGlobal("fetch", fetchMock);
    const s = await loadHistory({ source: "binance", symbol: "BTCUSDT" }, "1h", 2500, new AbortController().signal, () => undefined, now);
    expect(s.n).toBe(2500);
    expect(s.t[s.n - 1]).toBe(T0 + 9_999 * H);
    for (let i = 1; i < s.n; i++) expect(s.t[i] - s.t[i - 1]).toBe(H);
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("stops where the market begins", async () => {
    let asked = 0;
    vi.stubGlobal("fetch", async () => new Response(JSON.stringify(asked++ ? [] : [bar(T0), bar(T0 + H)].map((b) => [b.t, 1, 2, 0.5, 1, 1]))));
    const s = await loadHistory({ source: "binance", symbol: "NEWUSDT" }, "1h", 20_000, new AbortController().signal, () => undefined);
    expect(s.n).toBe(2);
    expect(asked).toBe(4);
  });

  it("closes a hole in the exchange's candles without losing or doubling any", async () => {
    const now = T0 + 9_000 * H;
    const all = Array.from({ length: 9000 }, (_, i) => T0 + i * H).filter((_, i) => i < 7600 || i > 7650);
    vi.stubGlobal("fetch", async (url: string) => {
      const end = Number(new URL(url).searchParams.get("endTime"));
      return new Response(JSON.stringify(all.filter((t) => t <= end).slice(-1000).map((t) => [t, 1, 2, 0.5, 1, 1])));
    });
    const s = await loadHistory({ source: "binance", symbol: "BTCUSDT" }, "1h", 6000, new AbortController().signal, () => undefined, now);
    expect(Array.from(s.t.subarray(0, s.n))).toEqual(all.slice(-6000));
  });

  it("offers Hyperliquid only what it has", () => {
    expect(lengthsFor({ source: "hyperliquid", symbol: "BTC" }, "1h")).toEqual([2000, 5000]);
  });

  it("offers no length beyond everything there is", () => {
    expect(lengthsFor({ source: "binance", symbol: "BTCUSDT" }, "1h")).toEqual([2000, 6000, 20_000]);
    expect(lengthsFor({ source: "binance", symbol: "BTCUSDT" }, "1d")).toEqual([2000, 6000]);
  });
});

describe("the count of tries", () => {
  const store = new Map<string, string>();
  afterEach(() => {
    store.clear();
    vi.unstubAllGlobals();
  });
  it("counts each setting once and keeps looks apart", () => {
    vi.stubGlobal("localStorage", { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v) });
    const a = fingerprint(["BTC", 9]);
    const b = fingerprint(["BTC", 10]);
    expect(a).not.toBe(b);
    note("ema", "tests", a);
    note("ema", "tests", a);
    note("ema", "tests", b);
    note("ema", "looks", b);
    note("rsi", "tests", a);
    expect(loadLog()).toEqual({ ema: { tests: [a, b], looks: [b] }, rsi: { tests: [a], looks: [] } });
  });
  it("stays bounded and survives rubbish", () => {
    expect(cleanLog("x")).toEqual({});
    expect(cleanLog({ a: null, b: { tests: ["1", 2, null], looks: 3 } })).toEqual({ a: { tests: [], looks: [] }, b: { tests: [2], looks: [] } });
    expect(cleanLog({ a: { tests: Array.from({ length: 999 }, (_, i) => i), looks: [] } }).a.tests).toHaveLength(300);
    expect(Object.keys(cleanLog(Object.fromEntries(Array.from({ length: 99 }, (_, i) => [`s${i}`, {}]))))).toHaveLength(40);
  });
});
