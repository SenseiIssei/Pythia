import { afterEach, describe, expect, it, vi } from "vitest";
import { ENOUGH, MAX_TRADES, cleanTrades, groupTrades, loadTrades, mergeTrades, recordPractice, saveTrades, statsOf, toCsv, type JournalTrade } from "./journal";

const at = (d: number, h: number, m = 0) => new Date(2026, 11, d, h, m).getTime();
const trade = (p: Partial<JournalTrade> = {}): JournalTrade => {
  const t = { id: "a", book: "own" as const, market: "BTCUSDT", cur: "USD", side: "long" as const, qty: 1, entryT: at(21, 9), entry: 100, exitT: at(21, 9, 10), exit: 110, gross: 10, costs: 2, net: 8, risk: null, setup: "", mistakes: [], note: "", ...p };
  return t;
};

describe("the journal's sums", () => {
  it("count costs and the deepest fall", () => {
    const s = statsOf([trade({ risk: 4 }), trade({ gross: -10, net: -12, risk: 12 }), trade({ gross: -3, net: -5 }), trade({ net: 1, gross: 3 })]);
    expect(s).toMatchObject({ n: 4, wins: 2, gross: 0, costs: 8, net: -8, avg: -2, avgWin: 4.5, avgLoss: -8.5, avgR: 0.5, drop: 17, range: null });
    expect(statsOf([])).toMatchObject({ n: 0, avg: 0, avgWin: null, avgLoss: null, avgR: null, drop: 0 });
  });

  it("say how far luck reaches, once there is enough", () => {
    const list = Array.from({ length: ENOUGH }, (_, i) => trade({ net: i % 2 ? 10 : -8 }));
    const [lo, hi] = statsOf(list).range!;
    // Mean 1, spread 9 around it: 1.96 * 9 / sqrt(29).
    expect(lo).toBeCloseTo(1 - 3.2757, 3);
    expect(hi).toBeCloseTo(1 + 3.2757, 3);
    expect(statsOf(list.slice(1)).range).toBeNull();
  });

  it("group by the clock of the entry, in its order", () => {
    const list = [trade({ entryT: at(22, 15, 59), net: -4 }), trade(), trade({ entryT: at(20, 9, 30), net: 2 })];
    expect(groupTrades(list, "hour").map((g) => [g.key, g.n, g.wins, g.net, g.avg])).toEqual([
      ["09:00 to 09:59", 2, 2, 10, 5],
      ["15:00 to 15:59", 1, 0, -4, -4],
    ]);
    expect(groupTrades(list, "weekday").map((g) => g.key)).toEqual(["Monday", "Tuesday", "Sunday"]);
  });

  it("count a trade with two mistakes in both, and name what is missing", () => {
    const list = [trade({ mistakes: ["Too big", "No plan"], net: -5 }), trade({ mistakes: ["Too big"], net: -1 }), trade({ setup: "Breakout" })];
    expect(groupTrades(list, "mistake").map((g) => [g.key, g.n, g.net])).toEqual([["Too big", 2, -6], ["No mistake noted", 1, 8], ["No plan", 1, -5]]);
    expect(groupTrades(list, "setup").map((g) => g.key)).toEqual(["No setup noted", "Breakout"]);
    expect(groupTrades([trade(), trade({ exitT: at(23, 9) })], "held").map((g) => g.key)).toEqual(["5 to 30 minutes", "Longer than a day"]);
  });
});

describe("the journal's store", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("takes a finished practice trade by itself, and says when there is no room", () => {
    const box = new Map<string, string>();
    vi.stubGlobal("localStorage", { getItem: (k: string) => box.get(k) ?? null, setItem: (k: string, v: string) => void box.set(k, v) });
    const p = { market: "binance:BTCUSDT", tf: "5m" as const, side: "long" as const, qty: 1, entryT: at(1, 9), entry: 100, exitT: at(1, 10), exit: 90, how: "stop" as const, gross: -10, costs: 1, net: -11, risk: 10 };
    recordPractice(p, 1);
    recordPractice(p, 2);
    expect(loadTrades("practice")).toMatchObject([{ id: "p1", book: "practice", net: -11, risk: 10 }, { id: "p2" }]);
    expect(loadTrades("own")).toEqual([]);
    vi.stubGlobal("localStorage", { setItem: () => { throw new Error("full"); } });
    expect(saveTrades("own", [])).toBe(false);
    expect(loadTrades("own")).toEqual([]);
  });

  it("keeps notes when the same file comes again, and drops the oldest when full", () => {
    const old = [trade({ note: "kept" })];
    expect(mergeTrades(old, [trade(), trade({ id: "b" }), trade({ id: "b" })])).toMatchObject({ added: 1, known: 2, left: 0, list: [{ id: "a", note: "kept" }, { id: "b" }] });
    const many = Array.from({ length: MAX_TRADES }, (_, i) => trade({ id: `m${i}`, exitT: at(22, 1) + i }));
    const r = mergeTrades(old, many);
    expect([r.list.length, r.added, r.left, r.list[0].id]).toEqual([MAX_TRADES, MAX_TRADES, 1, "m0"]);
    // Too old for a full journal: nothing was added, and it does not say so.
    expect(mergeTrades(r.list, old)).toMatchObject({ added: 0, known: 0, left: 1 });
  });

  it("drops what cannot be a trade", () => {
    expect(cleanTrades(null, "own")).toEqual([]);
    expect(cleanTrades([null, 3, { id: "x" }, { ...trade(), net: "8" }, { ...trade(), side: "up" }], "own")).toEqual([]);
    expect(cleanTrades([{ ...trade(), risk: -1, mistakes: ["A", "A", 3, " "], note: "n".repeat(900), setup: 5 }], "own")[0]).toMatchObject({ risk: null, mistakes: ["A"], setup: "" });
  });

  it("writes words that cannot run as a formula", () => {
    const csv = toCsv([trade({ note: '=1+1, "x"', mistakes: ["No plan", "Too big"] })]).split("\r\n");
    expect(csv[1]).toContain(`"'=1+1, ""x"""`);
    expect(csv[1]).toContain('"No plan; Too big"');
  });
});
