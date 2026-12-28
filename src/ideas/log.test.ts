import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BarSeries } from "../trading/bars";
import { EMPTY, changeLog, cleanLog, follow, overAt, readLog, scoreOf, total, wanted, type Idea, type Log } from "./log";
import { HOLD, HOUR } from "./rules";

const BAR = Date.UTC(2026, 11, 22, 14);
const idea = (id: string, over: Partial<Idea> = {}): Idea => ({
  id, m: "binance:AAAUSDT", rule: "breakout", also: [], at: BAR + 5000, bar: BAR, p: 100, u: 1, c: 10, up: true, vol: 1, day: 0, r: null,
  twin: { m: "binance:BBBUSDT", p: 50, u: 0.5, c: 10, r: null }, ...over,
});
/** Flat candles; from `hit` on the price is `to`. */
function series(p: number, hit = Infinity, to = p): BarSeries {
  const s = new BarSeries(200);
  for (let i = 0; i < HOLD + 10; i++) {
    const c = i >= hit ? to : p;
    s.push({ t: BAR + i * HOUR, o: p, h: Math.max(p, c), l: Math.min(p, c), c, v: 1 });
  }
  return s;
}
const from = (a: BarSeries, b: BarSeries) => (m: string) => (m === "binance:AAAUSDT" ? a : b);
const END = BAR + HOLD * HOUR;

describe("following ideas", () => {
  it("shows a result at once but counts the pair only when its time is over", () => {
    const log: Log = { ...EMPTY, open: [idea("a")] };
    const both = from(series(100, 3, 110), series(50, 4, 40));
    const early = follow(log, both, BAR + 10 * HOUR);
    expect(early.open[0].r?.how).toBe("target");
    expect(early.open[0].twin.r?.how).toBe("stop");
    expect(total(early)).toBeNull();

    const late = follow(early, both, END);
    expect(late.open).toEqual([]);
    expect(late.done.map((x) => x.id)).toEqual(["a"]);
    expect(total(late)).toMatchObject({ n: 1, hit: 1, twinHit: 0, lead: null });
    // Counted once.
    expect(follow(late, both, END + HOUR)).toBe(late);
  });

  it("counts losers like winners", () => {
    const log: Log = { ...EMPTY, open: [idea("a")] };
    const r = total(follow(log, from(series(100, 3, 90), series(50)), END))!;
    expect(r.hit).toBe(0);
    expect(r.net).toBeCloseTo(-0.04 - 0.001 - 0.00096, 9);
    expect(r.twinNet).toBeCloseTo(-0.002, 9);
  });

  it("keeps waiting without candles, then says it lost track instead of hiding it", () => {
    const log: Log = { ...EMPTY, open: [idea("a")] };
    expect(follow(log, () => null, END + 24 * HOUR)).toBe(log);
    expect(wanted(log)).toEqual([{ m: "binance:AAAUSDT", bar: BAR }, { m: "binance:BBBUSDT", bar: BAR }]);
    expect(follow(log, () => null, END + 15 * 24 * HOUR)).toMatchObject({ open: [], done: [], lost: 1 });
    expect(overAt(idea("a"))).toBe(END);
  });

  it("stays small however many end", () => {
    let log = EMPTY;
    const both = from(series(100), series(50));
    for (let k = 0; k < 100; k++) log = follow({ ...log, open: [idea(`i${k}`)] }, both, END);
    expect(log.done).toHaveLength(30);
    expect(total(log)?.n).toBe(100);
  });
});

describe("the score", () => {
  const sum = (d: number[]) => ({ n: d.length, hit: 0, net: d.reduce((a, b) => a + b, 0), twinHit: 0, twinNet: 0, d2: d.reduce((a, b) => a + b * b, 0) });
  it("gives a range for luck from 30 pairs on", () => {
    const mixed = Array.from({ length: 40 }, (_, i) => (i % 2 ? 0.03 : -0.028));
    const s = scoreOf([sum(mixed)])!;
    expect(s.lead![0]).toBeLessThan(0);
    expect(s.lead![1]).toBeGreaterThan(0);
    // By hand: sd of the 40 differences over the root of 40, times 1.96.
    const sd = Math.sqrt(mixed.reduce((a, b) => a + (b - 0.001) ** 2, 0) / 39);
    expect(s.lead![1] - s.lead![0]).toBeCloseTo((2 * 1.96 * sd) / Math.sqrt(40), 12);
    expect(scoreOf([sum(mixed.slice(0, 29))])!.lead).toBeNull();
  });
  it("adds the rules up", () => {
    expect(scoreOf([sum([0.1]), undefined, sum([0.3])])).toMatchObject({ n: 2, net: 0.2 });
    expect(scoreOf([undefined])).toBeNull();
  });
});

describe("on the device", () => {
  let store: Record<string, string> = {};
  beforeEach(() => {
    store = {};
    vi.stubGlobal("localStorage", { getItem: (k: string) => store[k] ?? null, setItem: (k: string, v: string) => void (store[k] = v) });
  });
  afterEach(() => vi.unstubAllGlobals());

  it("comes back as it was written, also when another window wrote it", () => {
    changeLog((l) => ({ ...l, open: [idea("a", { name: "Double bottom up", stats: "x" })] }));
    expect(cleanLog(JSON.parse(store["pythia.ideas.v1"]))).toEqual(readLog());
    store["pythia.ideas.v1"] = JSON.stringify({ ...EMPTY, open: [idea("b")], lost: 2 });
    expect(readLog().open[0].id).toBe("b");
    changeLog((l) => ({ ...l, lost: l.lost + 1 }));
    expect(JSON.parse(store["pythia.ideas.v1"])).toMatchObject({ lost: 3, open: [{ id: "b" }] });
  });

  it("drops what is broken", () => {
    const bad = { ...idea("c"), p: -1 };
    const { twin: _, ...alone } = idea("d");
    expect(cleanLog({ open: [idea("a"), bad, alone, null, 5], done: "x", sums: { breakout: { n: "1" }, foo: {} }, lost: NaN })).toEqual({ open: [idea("a")], done: [], sums: {}, lost: 0 });
    expect(cleanLog("nonsense")).toEqual(EMPTY);
    store["pythia.ideas.v1"] = "{";
    expect(readLog()).toEqual(EMPTY);
  });
});
