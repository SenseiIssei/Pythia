// @ts-expect-error the app itself has no Node types
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import fixture from "../../crates/pythia-core/tests/fixtures/chart_patterns_parity.json";
import rates from "../../crates/pythia-core/src/engine/chart_pattern_stats.json";
import { BarSeries } from "./bars";
import { LEAST_BARS, SEARCH_BARS, columnsOf, measuredFor, openSearch, type Columns } from "./patternScan";
import { parsePatterns } from "./patterns";
import { patternHitsOf } from "./scanner";

interface Fixture {
  t0: number;
  step: number;
  series: Record<"o" | "h" | "l" | "c", (number | null)[]>[];
  scan: { bars: number; patterns: Record<string, unknown>[] };
}
const lab = fixture as unknown as Fixture;

const colsOf = (k: number): Columns => {
  const s = lab.series[k];
  return [s.o.map((_, i) => lab.t0 + i * lab.step), s.o, s.h, s.l, s.c].map((x) => Float64Array.from(x, (v) => v ?? NaN));
};

/** Equal but for the last digits, where reading a number back may differ. */
function same(a: unknown, b: unknown, at = ""): void {
  if (typeof a === "number" && typeof b === "number") expect(Math.abs(a - b), at).toBeLessThanOrEqual(1e-12 * Math.max(1, Math.abs(b)));
  else if (a && b && typeof a === "object" && typeof b === "object") {
    expect(Object.keys(a).sort(), at).toEqual(Object.keys(b).sort());
    for (const k of Object.keys(a)) same((a as Record<string, unknown>)[k], (b as Record<string, unknown>)[k], `${at}.${k}`);
  } else expect(a, at).toEqual(b);
}

describe("the pattern search of the browser", async () => {
  const search = await openSearch(readFileSync(new URL("./patterns.wasm", import.meta.url)) as BufferSource);

  it("answers like the lab, so the compiled file is not older than the engine", () => {
    same(search(colsOf(0), "", 20), lab.scan);
  });

  it("carries the lab's newest numbers", () => {
    let seen = 0;
    for (const tf of ["1h", "4h", "1d"] as const)
      for (let k = 0; k < lab.series.length; k++)
        for (const p of (search(colsOf(k), tf, 1000) as { patterns: { name: string; dir: number; stats: unknown }[] }).patterns) {
          const r = rates.find((x) => x.market === "crypto" && x.tf === tf && x.name === p.name && x.dir === p.dir);
          if (!r) expect(p.stats).toBeNull();
          else {
            expect(p.stats).toMatchObject({ tf, n: r.n, hit: r.hit, random: r.random });
            seen++;
          }
        }
    expect(seen).toBeGreaterThan(100);
  });

  it("takes any length and starts clean each time", () => {
    const empty = search([0, 1, 2, 3, 4].map(() => new Float64Array(0)), "", 5) as { patterns: unknown[] };
    expect(empty.patterns).toEqual([]);
    const first = search(colsOf(1), "1h", 5);
    search(colsOf(0), "", 5);
    expect(search(colsOf(1), "1h", 5)).toEqual(first);
  });

  it("lists only what was confirmed in the last candles, with the close of the breaking one", () => {
    const [t, o, h, l, c] = colsOf(0);
    const s = new BarSeries(t.length);
    s.merge(Array.from(t, (x, i) => ({ t: x, o: o[i], h: h[i], l: l[i], c: c[i], v: 1 })));
    const now = t[t.length - 1] + lab.step;
    const found = parsePatterns(search(columnsOf(s, s.n), "", 40));
    const m = { source: "binance", symbol: "BTCUSDT" } as const;
    const hits = patternHitsOf(m, s, lab.step, found, now);
    const want = found.filter((p) => p.broke && p.broke.t >= t[t.length - 12]);
    expect(hits.map((x) => x.pattern.id)).toEqual(want.map((p) => p.id));
    for (const x of hits) expect(x.close).toBeCloseTo(c[t.indexOf(x.at - lab.step)], 9);
    // An hour later than the last shown candle nothing is new any more.
    expect(patternHitsOf(m, s, lab.step, found, now + 13 * lab.step)).toEqual([]);
  });
});

describe("what the search is given", () => {
  it("the newest closed candles, up to its limit", () => {
    const s = new BarSeries(700);
    s.merge(Array.from({ length: 700 }, (_, i) => ({ t: (i + 1) * 1000, o: 1, h: 2, l: 0.5, c: 1, v: 0 })));
    const cols = columnsOf(s, 699);
    expect(cols.map((c) => c.length)).toEqual(Array(5).fill(SEARCH_BARS));
    expect(cols[0][SEARCH_BARS - 1]).toBe(699_000);
    expect(columnsOf(s, 40)[0].length).toBe(40);
    expect(LEAST_BARS).toBe(60);
  });

  it("the lab's numbers only for coins and the measured candle lengths", () => {
    expect(measuredFor({ source: "binance", symbol: "BTCUSDT" }, "1h")).toBe("1h");
    expect(measuredFor({ source: "hyperliquid", symbol: "BTC" }, "4h")).toBe("4h");
    expect(measuredFor({ source: "binance", symbol: "BTCUSDT" }, "15m")).toBe("");
    expect(measuredFor({ source: "hyperliquid", symbol: "xyz:NVDA" }, "1d")).toBe("");
  });
});
