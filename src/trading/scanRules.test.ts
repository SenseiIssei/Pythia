import { beforeEach, describe, expect, it, vi } from "vitest";
import { cleanAlarms } from "./alarmStore";
import { ruleText, scanLabel, shows } from "./alarms";
import { BarSeries } from "./bars";
import { MAX_CONDITIONS, MAX_RULES, cleanCondition, cleanRules, conditionText, ruleHits, saveScanRules, scanRules, type Condition, type ScanRule } from "./scanRules";
import { findingsOf } from "./scanner";

const M15 = 900_000;
const NOW = Date.UTC(2026, 11, 22, 12, 0, 3);
const rule = (...all: Condition[]): ScanRule => ({ id: "a1", name: "Mine", all });

/** 150 calm candles, then what each test adds. */
function series(...tail: { c: number; v?: number }[]): BarSeries {
  const s = new BarSeries(400);
  const end = Math.floor(NOW / M15) * M15;
  const n = 150 + tail.length;
  for (let i = 0; i < n; i++) {
    const x = tail[i - 150] ?? { c: 100 };
    const before = i > 150 ? tail[i - 151].c : 100;
    s.push({ t: end - (n - i) * M15, o: before, h: Math.max(before, x.c) + 0.5, l: Math.min(before, x.c) - 0.5, c: x.c, v: x.v ?? 10 });
  }
  return s;
}
const at = (r: ScanRule, s: BarSeries) => [...ruleHits([r], s, s.n - 12, s.n, M15).keys()].map((i) => i - s.n);

const BREAK: Condition = { kind: "break", up: true, n: 50 };
const LOUD: Condition = { kind: "volume", times: 3 };

describe("a rule of one's own", () => {
  it("needs every condition in the same candle, and says so once", () => {
    // Loud first, higher later: never both. Then both, and again both.
    expect(at(rule(BREAK, LOUD), series({ c: 100, v: 90 }, { c: 102 }))).toEqual([]);
    expect(at(rule(BREAK, LOUD), series({ c: 102, v: 90 }, { c: 104, v: 90 }, { c: 104 }))).toEqual([-3]);
    // It holds, stops holding and holds again: two events.
    expect(at(rule(BREAK), series({ c: 102 }, { c: 101 }, { c: 104 }))).toEqual([-3, -1]);
  });

  it("never looks at a later candle", () => {
    const whole = series({ c: 102, v: 90 }, { c: 90, v: 500 }, { c: 130, v: 900 });
    const cut = series({ c: 102, v: 90 });
    const r = rule(BREAK, LOUD, { kind: "rsi", up: true, level: 60 }, { kind: "line", up: true, line: "vwap" });
    expect(ruleHits([r], whole, 145, 151, M15).has(150)).toBe(true);
    expect([...ruleHits([r], cut, 145, 151, M15).keys()]).toEqual([...ruleHits([r], whole, 145, 151, M15).keys()]);
  });

  it("knows both directions of each condition", () => {
    const up = series({ c: 103 });
    const down = series({ c: 97 });
    const pairs: [Condition, Condition][] = [
      [BREAK, { ...BREAK, up: false }],
      [{ kind: "line", up: true, line: "sma50" }, { kind: "line", up: false, line: "sma50" }],
      [{ kind: "rsi", up: true, level: 60 }, { kind: "rsi", up: false, level: 40 }],
      [{ kind: "move", up: true, times: 1.5 }, { kind: "move", up: false, times: 1.5 }],
      [{ kind: "day", up: true, pct: 2 }, { kind: "day", up: false, pct: 2 }],
    ];
    for (const [a, b] of pairs) {
      expect([at(rule(a), up), at(rule(b), up)], conditionText(a)).toEqual([[-1], []]);
      expect([at(rule(a), down), at(rule(b), down)], conditionText(b)).toEqual([[], [-1]]);
    }
  });

  it("finds nothing where there are too few candles for a condition", () => {
    const s = new BarSeries(400);
    for (let i = 0; i < 20; i++) s.push({ t: i * M15, o: 100, h: 101, l: 99, c: 100 + i, v: 10 });
    for (const c of [BREAK, { kind: "line", up: true, line: "sma50" }, { kind: "day", up: true, pct: 0.1 }, LOUD] as Condition[]) expect(ruleHits([rule(c)], s, 0, 20, M15).size).toBe(0);
  });

  it("stands first in the scanner's list, beside what else stands out", () => {
    const [f] = findingsOf({ source: "binance", symbol: "BTCUSDT" }, series({ c: 104, v: 90 }), M15, "coins", NOW, [rule(BREAK, LOUD)]);
    expect(f.hits[0]).toEqual({ kind: "own", rule: "a1", name: "Mine" });
    expect(f.hits.map((h) => h.kind)).toContain("high");
  });
});

describe("rules that are kept", () => {
  beforeEach(() => {
    const kept = new Map<string, string>();
    vi.stubGlobal("localStorage", { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => kept.set(k, v) });
    saveScanRules([]);
  });

  it("drop a rule that is broken instead of running a part of it", () => {
    expect(cleanRules([rule(BREAK, { kind: "rsi", up: true, level: 200 })])).toEqual([]);
    expect(cleanRules([{ id: "a", name: "x", all: [] }, { id: "../", name: "x", all: [BREAK] }, null, 7])).toEqual([]);
    expect(cleanRules([rule(...Array<Condition>(MAX_CONDITIONS + 1).fill(BREAK))])).toEqual([]);
    expect(cleanRules([rule(BREAK), rule(LOUD)])).toHaveLength(1);
    expect(cleanRules(Array.from({ length: 20 }, (_, i) => ({ ...rule(BREAK), id: `r${i}` })))).toHaveLength(MAX_RULES);
    expect(cleanCondition({ kind: "line", up: true, line: "constructor" })).toBeNull();
  });

  it("can be listened to by an alert, which only hears that rule", () => {
    saveScanRules([rule(BREAK)]);
    const [a] = cleanAlarms([{ id: "1", market: "", rule: { kind: "scan", group: "coins", tf: "15m", show: "own:a1" }, on: true, since: 1 }]);
    expect(ruleText(a.rule)).toBe('Coins, 15m: "Mine"');
    expect(shows("own:a1", { kind: "own", rule: "a1" })).toBe(true);
    expect(shows("own:a1", { kind: "own", rule: "b2" })).toBe(false);
    expect(shows("own:a1", { kind: "high" })).toBe(false);
    expect(shows("breakout", { kind: "own", rule: "a1" })).toBe(false);
    saveScanRules([]);
    expect(scanRules()).toEqual([]);
    expect(scanLabel("own:a1")).toContain("removed");
    expect(cleanAlarms([{ id: "1", market: "", rule: { kind: "scan", group: "coins", tf: "15m", show: "own:<b>" }, on: true, since: 1 }])).toEqual([]);
  });
});
