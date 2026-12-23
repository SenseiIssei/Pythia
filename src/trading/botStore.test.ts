import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { LIVE_TF, MAX_BOTS, addBot, catchUp, catchUpWith, cleanBots, keepState, loadBots, nextBuy, removeBot } from "./botStore";
import { DAY, newState, valueOf, type BotPlan } from "./bots";

const NOW = Date.UTC(2026, 11, 23, 12, 2);
const plan: BotPlan = { kind: "grid", budget: 1000, below: 0.2, above: 0.25, cells: 2, atOnceBps: 0, waitBps: 0 };
const steps: BotPlan = { kind: "steps", budget: 1000, parts: 4, every: DAY, atOnceBps: 0, waitBps: 0 };

beforeEach(() => {
  const m = new Map<string, string>();
  vi.stubGlobal("localStorage", { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v) });
});
afterEach(() => vi.unstubAllGlobals());

/** Binance's rows for the asked stretch, all at one price. */
const exchange = (price: (t: number) => number) => {
  const asked: URL[] = [];
  const TF: Record<string, number> = { "5m": 300_000, "15m": 900_000, "1h": 3_600_000 };
  vi.stubGlobal("fetch", async (url: string) => {
    const u = new URL(url);
    asked.push(u);
    const tf = TF[u.searchParams.get("interval") ?? ""];
    const last = Math.floor(Number(u.searchParams.get("endTime")) / tf) * tf;
    const n = Number(u.searchParams.get("limit"));
    return Response.json(Array.from({ length: n }, (_, i) => last - (n - 1 - i) * tf).map((t) => [t, price(t), price(t), price(t), price(t), 1]));
  });
  return asked;
};

describe("stored bots", () => {
  it("start with the next candle and survive a reload", () => {
    const [b] = addBot("binance:BTCUSDT", plan, NOW)!;
    expect(b.state.startT).toBe(Date.UTC(2026, 11, 23, 12, 5));
    expect(loadBots()).toEqual([b]);
    expect(removeBot(b.id)).toEqual([]);
  });
  it("are limited, and a plan that cannot run is refused", () => {
    for (let i = 0; i < MAX_BOTS; i++) expect(addBot("binance:BTCUSDT", plan, NOW + i)).not.toBeNull();
    expect(addBot("binance:BTCUSDT", plan, NOW)).toBeNull();
    removeBot(loadBots()[0].id);
    expect(addBot("binance:BTCUSDT", { ...plan, cells: 1 }, NOW)).toBeNull();
  });
  it("that are damaged are dropped", () => {
    const [b] = addBot("binance:BTCUSDT", plan, NOW)!;
    expect(cleanBots([b, null, { ...b, market: "x" }, { ...b, state: { ...b.state, cash: null } }, { ...b, state: { ...b.state, first: 5 } }, { ...b, plan: { ...plan, kind: "x" } }])).toEqual([b]);
    expect(cleanBots("x")).toEqual([]);
  });
  it("do not come back after removal, and never go backwards", () => {
    const [b] = addBot("binance:BTCUSDT", plan, NOW)!;
    const later = { ...b.state, t: b.state.t + LIVE_TF };
    expect(keepState(b.id, later)[0].state.t).toBe(later.t);
    expect(keepState(b.id, b.state)[0].state.t).toBe(later.t);
    removeBot(b.id);
    expect(keepState(b.id, later)).toEqual([]);
  });
});

describe("catching up", () => {
  it("uses the shortest candles that reach back far enough", () => {
    expect(catchUpWith(NOW - 3_600_000, NOW)).toEqual({ tf: "5m", count: 12 });
    expect(catchUpWith(NOW - 30 * DAY, NOW)).toEqual({ tf: "15m", count: 2880 });
    expect(catchUpWith(NOW - 200 * DAY, NOW).tf).toBe("1h");
    expect(catchUpWith(NOW + 60_000, NOW).count).toBe(0);
  });
  it("asks nothing before the first candle is over, then only for what is new", async () => {
    const asked = exchange((t) => (t < NOW + 20 * 60_000 ? 100 : 130));
    const [b] = addBot("binance:BTCUSDT", plan, NOW)!;
    const never = new AbortController().signal;
    expect(await catchUp(b, never, NOW + 60_000)).toBe(b.state);
    expect(asked).toHaveLength(0);
    const s = await catchUp(b, never, NOW + 9 * 60_000);
    expect([s.first, s.t]).toEqual([100, Date.UTC(2026, 11, 23, 12, 10)]);
    expect(b.state.first).toBe(0);
    const after = await catchUp({ ...b, state: s }, never, NOW + 60 * 60_000);
    expect(asked[1].searchParams.get("limit")).toBe("10");
    expect(after.sells).toBe(1);
    expect(valueOf(plan, after)).toBeCloseTo(1125);
  });
  it("gives the same after weeks away as with a look every day", async () => {
    exchange((t) => 100 + 24 * Math.sin(t / (7 * 3_600_000)));
    const never = new AbortController().signal;
    const [b] = addBot("binance:BTCUSDT", { ...plan, cells: 12 }, NOW)!;
    const once = await catchUp(b, never, NOW + 12 * DAY);
    let s = b.state;
    for (let d = 1; d <= 12; d++) s = await catchUp({ ...b, state: s }, never, NOW + d * DAY);
    expect(s).toEqual(once);
    expect(once.sells).toBeGreaterThan(20);
  });
});

it("knows when the next purchase is due", () => {
  const s = newState(steps, NOW);
  expect(nextBuy(steps, s)).toBeNull();
  expect(nextBuy(steps, { ...s, first: 1, buys: 2 })).toBe(NOW + 2 * DAY);
  expect(nextBuy(steps, { ...s, first: 1, buys: 4 })).toBeNull();
  expect(nextBuy(plan, { ...s, first: 1 })).toBeNull();
});
