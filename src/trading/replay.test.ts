import { describe, expect, it } from "vitest";
import { finished, startRange, surprise } from "./replay";

const bar = (t: number) => ({ t, o: 1, h: 2, l: 1, c: 1, v: 1 });
const btc = { source: "binance", symbol: "BTCUSDT" } as const;
const nvda = { source: "hyperliquid", symbol: "xyz:NVDA" } as const;
const NOW = 1_798_030_000_000;

describe("practice on the past", () => {
  it("never shows the running candle or one from before the start", () => {
    expect(finished([bar(100), bar(200), bar(300), bar(400)], 200, 100, 450).map((b) => b.t)).toEqual([200, 300]);
  });

  it("starts where the exchange still has candles and enough of them follow", () => {
    for (const m of [btc, nvda]) {
      for (const tf of ["1m", "5m", "1h", "1d"] as const) {
        const { min, max } = startRange(m, tf, NOW);
        expect(min).toBeLessThanOrEqual(max);
        expect(max).toBeLessThan(NOW);
        for (const r of [0, 0.5, 0.999]) {
          const s = surprise(m, tf, NOW, r);
          expect(s % 3_600_000).toBe(0);
          expect(s).toBeLessThanOrEqual(max);
          expect(s).toBeGreaterThan(min - 3_600_001);
        }
      }
    }
    // 5000 candles of 5 minutes are about 17 days.
    expect(NOW - startRange(nvda, "5m", NOW).min).toBeLessThan(17 * 86_400_000);
  });
});
