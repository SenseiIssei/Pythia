import { describe, expect, it } from "vitest";
import { BarSeries } from "./bars";
import { LOOKBACK, closedCount, hitText, hitsAt, openingOf } from "./scan";

const M5 = 300_000;
const DAY = 86_400_000;
const T0 = Date.UTC(2026, 11, 22);

/** Quiet candles between 99 and 101, closing at 100. */
function quiet(n: number, t0 = T0 - n * M5): BarSeries {
  const s = new BarSeries(400);
  for (let i = 0; i < n; i++) s.push({ t: t0 + i * M5, o: 100, h: 101, l: 99, c: 100, v: 10 });
  return s;
}
const add = (s: BarSeries, c: number, v = 10) => {
  const p = s.c[s.n - 1];
  s.push({ t: s.t[s.n - 1] + M5, o: p, h: Math.max(p, c), l: Math.min(p, c), c, v });
  return hitsAt(s, s.n - 1, M5, "newYork").map((h) => h.kind);
};

describe("the scanner's checks", () => {
  it("say nothing in a quiet market or with too little history", () => {
    expect(add(quiet(80), 100.5)).toEqual([]);
    expect(add(quiet(LOOKBACK), 200, 999)).toEqual([]);
  });

  it("find a breakout once, on both sides", () => {
    const s = quiet(80);
    expect(add(s, 101)).toEqual([]);
    expect(add(s, 101.5)).toEqual(["high"]);
    expect(add(s, 102)).toEqual([]);
    expect(add(quiet(80), 98.5)).toEqual(["low"]);
  });

  it("measure volume against the middle candle, so one burst does not hide the next", () => {
    const s = quiet(80);
    expect(add(s, 100, 49)).toEqual([]);
    expect(add(s, 100, 5000)).toEqual(["volume"]);
    expect(add(s, 100, 5000)).toEqual([]);
    expect(add(s, 100)).toEqual([]);
    expect(add(s, 100, 65)).toEqual(["volume"]);
    expect(hitsAt(s, s.n - 1, M5, "newYork")[0].times).toBe(6.5);
    expect(hitText({ kind: "volume", times: 6.5 })).toBe("Volume 6.5 times the usual");
  });

  it("find a jump of two and a half usual candles", () => {
    expect(add(quiet(80), 105.1)).toEqual(["high", "move"]);
    expect(add(quiet(80), 104.9)).toEqual(["high"]);
  });

  it("do not change when later candles arrive", () => {
    const s = quiet(80);
    add(s, 106, 90);
    const i = s.n - 1;
    const before = hitsAt(s, i, M5, "utc");
    for (const c of [120, 80, 130]) add(s, c, 5000);
    expect(hitsAt(s, i, M5, "utc")).toEqual(before);
  });
});

describe("the opening range", () => {
  it("is broken by the first close beyond the first half hour", () => {
    // The day before is wide, so only the opening range can break.
    const s = new BarSeries(400);
    for (let i = 0; i < 60; i++) s.push({ t: T0 - (60 - i) * M5, o: 100, h: 110, l: 90, c: 100, v: 10 });
    for (let i = 0; i < 6; i++) s.push({ t: T0 + i * M5, o: 100, h: 101, l: 99, c: 100, v: 10 });
    const next = (c: number) => {
      s.push({ t: s.t[s.n - 1] + M5, o: 100, h: Math.max(100, c), l: Math.min(100, c), c, v: 10 });
      return hitsAt(s, s.n - 1, M5, "utc").map((h) => h.kind);
    };
    expect(hitsAt(s, s.n - 1, M5, "utc")).toEqual([]);
    expect(next(101)).toEqual([]);
    expect(next(102)).toEqual(["openHigh"]);
    expect(next(103)).toEqual([]);
    expect(next(98)).toEqual(["openLow"]);
    // One candle is too long to hold a half hour.
    expect(hitsAt(s, s.n - 1, 3_600_000, "utc").some((h) => h.kind.startsWith("open"))).toBe(false);
  });

  it("is not guessed when a candle of it is missing", () => {
    const s = quiet(60);
    for (const i of [0, 1, 2, 4, 5]) s.push({ t: T0 + i * M5, o: 100, h: 100.2, l: 99.8, c: 100, v: 10 });
    s.push({ t: T0 + 6 * M5, o: 100, h: 100.6, l: 100, c: 100.6, v: 10 });
    expect(hitsAt(s, s.n - 1, M5, "utc")).toEqual([]);
  });

  it("knows New York's hours in winter and summer, and its weekends", () => {
    const at = (m: number, d: number, h: number, min = 0) => openingOf(Date.UTC(2026, m - 1, d, h, min), "newYork");
    expect(at(12, 22, 15)).toBe(Date.UTC(2026, 11, 22, 14, 30));
    expect(at(7, 21, 15)).toBe(Date.UTC(2026, 6, 21, 13, 30));
    expect(at(12, 22, 14, 30)).toBe(Date.UTC(2026, 11, 22, 14, 30));
    for (const t of [at(12, 22, 14, 29), at(12, 22, 21), at(12, 26, 16)]) expect(t).toBeNull();
    expect(openingOf(T0 + DAY - 1, "utc")).toBe(T0);
  });
});

describe("closed candles", () => {
  it("leave out the one still running", () => {
    const s = quiet(3, T0);
    expect(closedCount(s, M5, T0 + 3 * M5 - 1)).toBe(2);
    expect(closedCount(s, M5, T0 + 3 * M5)).toBe(3);
    expect(closedCount(new BarSeries(5), M5, T0)).toBe(0);
  });
});
