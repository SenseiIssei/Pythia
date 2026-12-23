import { describe, expect, it } from "vitest";
import { BarSeries } from "./bars";
import { indexToTime, niceStep, priceDigits, segmentDistance, stepDigits, timeStep, timeTicks, timeToIndex } from "./chartView";
import { MAX_PER_MARKET, cleanDrawings } from "./drawings";
import { MAX_PATTERNS, drawnPatterns, parsePatterns, readableName, shownPatterns, statsText } from "./patterns";
import { parseAmount, priceText, quotedDigits } from "./planState";

const MIN = 60_000;
const DAY = 86_400_000;
const series = (times: number[]) => {
  const s = new BarSeries(5000);
  for (const t of times) s.push({ t, o: 1, h: 1, l: 1, c: 1, v: 1 });
  return s;
};

describe("axes", () => {
  it("steps are round and show every digit they need", () => {
    expect(niceStep(100, 5)).toBe(20);
    expect(niceStep(0.9, 4)).toBeCloseTo(0.25, 12);
    expect([500, 0.25, 0.1, 0.00002].map(stepDigits)).toEqual([0, 2, 1, 5]);
  });
  it("prices keep five digits, tiny coins too", () => {
    expect([47000, 135.2, 1.5, 0.05, 0.0000123].map(priceDigits)).toEqual([2, 2, 4, 6, 9]);
  });
  it("labels keep their distance and mark a new day", () => {
    expect(timeStep(MIN, 8, 76)).toBe(15 * MIN);
    const s = series(Array.from({ length: 120 }, (_, i) => DAY - 60 * MIN + i * MIN));
    const t = timeTicks(s, 0, 119, 30 * MIN, () => 0);
    expect(t.map((x) => x.t - DAY)).toEqual([-30 * MIN, 0, 30 * MIN]);
    expect(t.map((x) => x.major)).toEqual([false, true, false]);
  });
  it("time and place are inverse, across a gap and beyond both ends", () => {
    const s = series([10 * MIN, 11 * MIN, 20 * MIN]);
    for (const t of [5 * MIN, 10 * MIN, 10.5 * MIN, 15 * MIN, 20 * MIN, 26 * MIN]) expect(indexToTime(s, timeToIndex(s, t, MIN), MIN)).toBeCloseTo(t, 3);
    expect(timeToIndex(s, 15.5 * MIN, MIN)).toBeCloseTo(1.5, 10);
  });
  it("measures the distance to a line, not to its extension", () => {
    expect(segmentDistance(5, 3, 0, 0, 10, 0)).toBe(3);
    expect(segmentDistance(13, 4, 0, 0, 10, 0)).toBe(5);
  });
});

describe("saved drawings", () => {
  const good = { kind: "trend", a: { t: 1, p: 2 }, b: { t: 3, p: 4 } };
  it("drop what is broken and stay bounded", () => {
    expect(cleanDrawings([good, { kind: "evil", a: good.a, b: good.b }, { kind: "ray", a: { t: "x", p: 1 }, b: good.b }, null])).toEqual([{ id: 1, ...good }]);
    expect(cleanDrawings(new Array(500).fill(good))).toHaveLength(MAX_PER_MARKET);
    expect(cleanDrawings("no")).toEqual([]);
  });
});

describe("patterns from the engine", () => {
  // The example of docs/CHART-PATTERNS.md, version 1.
  const p = {
    id: "double_bottom:1:2:1764633600000", name: "double_bottom", dir: 1, scale: 2, state: "triggered",
    points: [{ ts: 1764028800000, price: 104, label: "0" }, { ts: 1764633600000, price: 92.1, label: "1" }, { ts: 1765238400000, price: 98.4, label: "2" }],
    lines: [{ role: "trigger", ts0: 1765238400000, p0: 98.4, ts1: 1766188800000, p1: 98.4 }],
    zone: null, known_ts: 1765929600000, trigger: { price: 98.4, ts: 1766188800000, close: 98.9 }, invalid: 92.1, target: 104.7, expires_ts: 1767139200000, end_ts: null,
    stats: { tf: "1h", market: "crypto", n: 412, hit: 0.358, random: 0.331, net_bps: -11.9 },
  };
  const file = (...patterns: unknown[]) => ({ v: 1, bars: 500, last_ts: 1766448000000, patterns });

  it("are read as the engine writes them", () => {
    const [m] = parsePatterns(file(p));
    expect(m).toMatchObject({ name: "Double bottom", direction: "up", state: "triggered", zone: null, knownAt: 1765929600000, endedAt: null });
    expect(m.points[1]).toEqual({ t: 1764633600000, p: 92.1, label: "1" });
    expect(m.lines).toEqual([{ role: "trigger", a: { t: 1765238400000, p: 98.4 }, b: { t: 1766188800000, p: 98.4 } }]);
    expect(statsText(m.stats!)).toBe("In our tests on coins: target reached in 35.8 % of 412 cases, random entries 33.1 %. Lost 0.12 % a trade after costs on average.");
  });

  it("never show a hit rate without the random one", () => {
    expect(parsePatterns(file({ ...p, stats: { ...p.stats, random: undefined } }))[0].stats).toBeNull();
  });

  it("never break the chart", () => {
    for (const x of [null, [p], { patterns: [p] }, { ...file(p), v: 2 }, file(null, 3, { name: "x" }, { ...p, state: "moon" }, { ...p, points: [{ ts: 1, price: -1 }] })]) expect(parsePatterns(x)).toEqual([]);
    expect(parsePatterns(file({ ...p, dir: "up", lines: "no", zone: [5, 4], stats: 3 }))[0]).toMatchObject({ direction: "none", lines: [], zone: null, stats: null });
    expect(parsePatterns(file(...new Array(300).fill(p)))).toHaveLength(MAX_PATTERNS);
  });

  it("show the living, the last few ended and the one a person picked", () => {
    const list = parsePatterns(file(p, ...Array.from({ length: 9 }, (_, i) => ({ ...p, id: `e${i}`, state: "failed", known_ts: 100 + i, end_ts: 200 + i }))));
    expect(shownPatterns(list).map((x) => x.id)).toEqual([p.id, "e8", "e7", "e6", "e5", "e4"]);
    expect(shownPatterns(list, "e0").map((x) => x.id)).toEqual([p.id, "e8", "e7", "e6", "e5", "e4", "e0"]);
  });

  it("are drawn three at a time, or the one a person picked", () => {
    const list = shownPatterns(parsePatterns(file(...Array.from({ length: 6 }, (_, i) => ({ ...p, id: `a${i}`, known_ts: i + 1 })), { ...p, id: "old", state: "target", end_ts: 9 })));
    expect(drawnPatterns(list, null).map((x) => x.id)).toEqual(["a5", "a4", "a3"]);
    expect(drawnPatterns(list, "old").map((x) => x.id)).toEqual(["old"]);
    expect(drawnPatterns(list, "gone")).toHaveLength(3);
  });

  it("have names a person would write", () => {
    expect(["inverse_head_shoulders", "cup_handle", "abcd", "pop_gun"].map(readableName)).toEqual(["Inverse head and shoulders", "Cup and handle", "ABCD", "Pop gun"]);
  });
});

describe("typed numbers", () => {
  it("are read the German and the English way", () => {
    expect(["1000", "1,5", "1.234,56", "1,234.56", "1,234,567", " 0.5 ", "$20"].map(parseAmount)).toEqual([1000, 1.5, 1234.56, 1234.56, 1234567, 0.5, 20]);
    for (const x of ["", ".", "abc", "1e5", "-3", "1.2.3"]) expect(parseAmount(x)).toBeNaN();
  });
  it("prices become plain text", () => {
    expect(priceText(47372.234567)).toBe("47372.23");
    expect(priceText(0.000012345678)).toBe("0.00001234568");
    expect(priceText(NaN)).toBe("");
    expect(priceText(58.745714, 2)).toBe("58.75");
    expect(priceText(0.00000012345, 9)).toBe("0.000000123");
    expect(quotedDigits([59.14, 59, 58.9])).toBe(2);
    expect(quotedDigits([0.00000771, 0.0000077])).toBe(8);
    expect(quotedDigits([47368, 47000])).toBe(0);
  });
});
