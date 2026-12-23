import { describe, expect, it } from "vitest";
import { BarSeries } from "./bars";
import { indexToTime, niceStep, priceDigits, segmentDistance, stepDigits, timeStep, timeTicks, timeToIndex } from "./chartView";
import { MAX_PER_MARKET, cleanDrawings } from "./drawings";
import { MAX_PATTERNS, parsePatterns } from "./patterns";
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

describe("patterns from outside", () => {
  const p = { id: "x", name: "Double bottom", direction: "up", complete: true, points: [{ t: 1, p: 5 }, { t: 2, p: 6 }], lines: [{ a: { t: 1, p: 6 }, b: { t: 2, p: 6 }, role: "neckline" }], tested: { cases: 120, hitRate: 0.48, note: "after costs" } };
  it("are read with and without the wrapper", () => {
    const [m] = parsePatterns({ patterns: [p] });
    expect(m).toMatchObject({ name: "Double bottom", direction: "up", complete: true, start: 1, end: 2, tested: { cases: 120, hitRate: 0.48 } });
    expect(parsePatterns([p])).toHaveLength(1);
  });
  it("never break the chart", () => {
    expect(parsePatterns(null)).toEqual([]);
    expect(parsePatterns([null, 3, { name: "x" }, { name: "y", points: [{ t: 1, p: -1 }] }])).toEqual([]);
    expect(parsePatterns([{ ...p, direction: "moon", complete: "yes", lines: "no", tested: { cases: "many" } }])[0]).toMatchObject({ direction: "none", complete: false, lines: [], tested: null });
    expect(parsePatterns(new Array(300).fill(p))).toHaveLength(MAX_PATTERNS);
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
