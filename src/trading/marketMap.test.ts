import { describe, expect, it } from "vitest";
import { PALETTES, contrast } from "../design/tokens";
import type { MarketRow } from "./feeds";
import { breadth, mapRows, squarify, tileColour } from "./marketMap";

const row = (symbol: string, volume: number, change: number | null): MarketRow => ({ source: symbol.includes(":") ? "hyperliquid" : "binance", symbol, price: 1, change, volume });

describe("tiles", () => {
  it("fill the box, each with its share, none over another", () => {
    const v = [500, 300, 120, 60, 60, 30, 10, 5, 1, 0.5];
    const total = v.reduce((a, b) => a + b, 0);
    for (const [W, H] of [[900, 500], [340, 420]]) {
      const r = squarify(v, W, H);
      expect(r).toHaveLength(v.length);
      r.forEach((q, i) => {
        expect(q.w * q.h).toBeCloseTo((v[i] / total) * W * H, 4);
        expect(q.x >= -1e-6 && q.y >= -1e-6 && q.x + q.w <= W + 1e-6 && q.y + q.h <= H + 1e-6).toBe(true);
        for (const p of r.slice(0, i)) expect(Math.min(p.x + p.w, q.x + q.w) - Math.max(p.x, q.x) > 1e-6 && Math.min(p.y + p.h, q.y + q.h) - Math.max(p.y, q.y) > 1e-6).toBe(false);
      });
    }
  });
  it("stay close to squares", () => {
    // The example of the paper that described the method.
    const r = squarify([6, 6, 4, 3, 2, 2, 1], 6, 4);
    expect(r[0]).toEqual({ x: 0, y: 0, w: 3, h: 2 });
    expect(Math.max(...r.map((q) => Math.max(q.w / q.h, q.h / q.w)))).toBeLessThan(3);
  });
  it("take nothing amiss", () => {
    expect(squarify([], 10, 10)).toEqual([]);
    expect(squarify([1], 0, 10)).toEqual([]);
    expect(squarify([1], 10, 5)).toEqual([{ x: 0, y: 0, w: 10, h: 5 }]);
  });
});

describe("what is on the map", () => {
  it("splits perps into coins and the rest and leaves out what has no change", () => {
    const rows = [row("BTC", 5, 0.1), row("xyz:NVDA", 9, 0.1), row("ETH", 7, null), row("SOL", 6, -0.1)];
    expect(mapRows(rows, "perps", 9).map((r) => r.symbol)).toEqual(["SOL", "BTC"]);
    expect(mapRows(rows, "shares", 9).map((r) => r.symbol)).toEqual(["xyz:NVDA"]);
    expect(mapRows(rows, "coins", 2).map((r) => r.symbol)).toEqual(["xyz:NVDA", "SOL"]);
  });
  it("counts who rose", () => {
    expect(breadth([row("A", 1, 0.1), row("B", 1, -0.3), row("C", 1, 0), row("D", 1, 0.2)])).toEqual({ up: 2, down: 1, middle: 0.05 });
    expect(breadth([])).toEqual({ up: 0, down: 0, middle: 0 });
  });
  it("keeps the text readable on every colour, in both themes", () => {
    for (const pal of [PALETTES.light, PALETTES.dark]) {
      expect(tileColour(0, 0.06, pal)).toBe(pal["surface-2"]);
      expect(tileColour(0.5, 0.06, pal)).toBe(tileColour(0.06, 0.06, pal));
      for (const c of [-0.06, -0.03, 0.03, 0.06]) expect(contrast(pal.text, tileColour(c, 0.06, pal))).toBeGreaterThan(4.5);
    }
  });
});
