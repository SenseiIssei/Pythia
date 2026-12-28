import { describe, expect, it } from "vitest";
import { BarSeries } from "../trading/bars";
import { HOLD, HOUR, STOP, TARGET, look, netOf, settle, spent, stopOf, targetOf } from "./rules";

const DAY = 24 * HOUR;
/** 14:00 UTC; the candle that began then is running. */
const NOW = Date.UTC(2026, 11, 22, 14, 0, 3);
const OPEN = Math.floor(NOW / HOUR) * HOUR;

type Row = Partial<{ o: number; h: number; l: number; c: number; v: number }>;
/** `n` quiet closed candles around 100 and the running one; `at` changes some, counted back from the running one (0). */
function series(n: number, at: Record<number, Row> = {}, base: (back: number) => number = () => 100): BarSeries {
  const s = new BarSeries(400);
  for (let back = n; back >= 0; back--) {
    const c = at[back]?.c ?? base(back);
    const o = at[back]?.o ?? base(back);
    s.push({ t: OPEN - back * HOUR, o, h: at[back]?.h ?? Math.max(o, c) + 0.5, l: at[back]?.l ?? Math.min(o, c) - 0.5, c, v: at[back]?.v ?? 10 });
  }
  return s;
}

describe("what the rules see", () => {
  it("names a breakout only for the candle that did it, and takes the running price as the entry", () => {
    const l = look(series(100, { 1: { c: 101 }, 0: { o: 101, c: 100.8 } }), NOW)!;
    expect(l.up).toEqual(["breakout", "level"]);
    expect(l.down).toEqual([]);
    expect(l.price).toBe(100.8);
    expect(look(series(100, { 2: { c: 101 }, 1: { o: 101, c: 101.1 }, 0: { o: 101, c: 101 } }), NOW)!.up).toEqual([]);
  });

  it("uses nothing of the running candle but its price", () => {
    const calm = look(series(100, { 0: { v: 1 } }), NOW)!;
    const wild = look(series(100, { 0: { h: 140, l: 60, v: 9_000 } }), NOW)!;
    expect(wild).toEqual(calm);
    expect(calm.up).toEqual([]);
  });

  it("says what fell the same way", () => {
    const l = look(series(100, { 1: { c: 96, v: 80 } }), NOW)!;
    expect(l.up).toEqual([]);
    expect(l.down).toEqual(["breakout", "level", "move", "volume"]);
    expect(l.volume).toBe(8);
  });

  it("counts yesterday's high once a day, and not when an hour of yesterday is missing", () => {
    // Yesterday was lower than the days before, so its high is no high of 50 hours.
    const low = (back: number) => (back > 14 + 24 || back < 1 ? 105 : 100);
    const hit = { 1: { o: 100, c: 101 }, 0: { o: 101, c: 101 } };
    expect(look(series(100, hit, low), NOW)!.up).toEqual(["level"]);
    expect(look(series(100, { ...hit, 5: { c: 101 } }, low), NOW)!.up).not.toContain("level");
    const s = series(100, hit, low);
    const gap = new BarSeries(400);
    for (let i = 0; i < s.n; i++) if (s.t[i] !== OPEN - 20 * HOUR) gap.push(s.at(i));
    expect(look(gap, NOW)!.yesterday).toBeNull();
    expect(look(gap, NOW)!.up).toEqual([]);
  });

  it("tells a trend that turns from one that lasts", () => {
    const turn = (back: number) => (back > 40 ? 100 + (back - 40) * 0.05 : 100 + (40 - back) * 0.1);
    let turned = 0;
    for (let end = 0; end < 40; end++) if (look(series(300, {}, (b) => turn(b + end)), NOW)!.up.includes("trend")) turned++;
    expect(turned).toBe(1);
    expect(look(series(300, {}, (b) => turn(b)), NOW)!.trendUp).toBe(true);
    expect(look(series(100), NOW)!.trendUp).toBeNull();
  });

  it("leaves out what is too short, too old, silent or a dollar", () => {
    expect(look(series(40), NOW)).toBeNull();
    expect(look(series(100), NOW + HOUR)).toBeNull();
    expect(look(series(100, {}, () => 100_000), NOW)).toBeNull();
  });
});

describe("how a bet ends", () => {
  const bet = { p: 100, u: 1, c: 10 };
  const run = (rows: Row[], now = OPEN + 200 * HOUR) => {
    const s = new BarSeries(400);
    rows.forEach((r, i) => s.push({ t: OPEN + i * HOUR, o: 100, h: 101, l: 99, c: 100, v: 1, ...r }));
    return settle(bet, OPEN, s, now);
  };

  it("keeps the stop and the target where the rules say", () => {
    expect([stopOf(100, 1), targetOf(100, 1)]).toEqual([100 - STOP, 100 + TARGET]);
  });

  it("charges both sides", () => {
    expect(netOf(100, 106, 10)).toBeCloseTo(0.06 - 0.001 - 0.00106, 12);
    expect(netOf(100, 100, 10)).toBeCloseTo(-0.002, 12);
  });

  it("wants the price to go through the target, not touch it", () => {
    expect(run([{}, { h: 106 }])).toBe("open");
    expect(run([{}, { h: 106.1 }])).toEqual({ how: "target", net: netOf(100, 106, 10) });
  });

  it("counts stop and target in one hour as the stop, and fills a jumped stop behind it", () => {
    expect(run([{}, { h: 120, l: 90 }])).toEqual({ how: "stop", net: netOf(100, 96, 10) });
    expect(run([{}, { o: 92, h: 93, l: 90, c: 92 }])).toEqual({ how: "stop", net: netOf(100, 92, 10) });
    // In the hour of the entry the open came before it.
    expect(run([{ o: 92, l: 90 }])).toEqual({ how: "stop", net: netOf(100, 96, 10) });
  });

  it("closes at the end of the last hour, and does not look beyond it", () => {
    const rows = Array.from({ length: HOLD + 5 }, (_, i): Row => (i === HOLD - 1 ? { c: 100.5 } : i === HOLD ? { h: 200 } : {}));
    expect(run(rows)).toEqual({ how: "time", net: netOf(100, 100.5, 10) });
    expect(run(rows.slice(0, HOLD - 1))).toBe("open");
    // The last hour is still running.
    expect(run(rows.slice(0, HOLD), OPEN + (HOLD - 1) * HOUR + 5)).toBe("open");
  });

  it("does not guess when the candles begin later", () => {
    const s = new BarSeries(400);
    s.push({ t: OPEN + HOUR, o: 100, h: 200, l: 99, c: 100, v: 1 });
    expect(settle(bet, OPEN, s, OPEN + DAY)).toBe("missing");
  });

  it("knows when the running hour has been at the stop before the entry", () => {
    expect(spent(bet, series(60, { 0: { l: 95 } }))).toBe(true);
    expect(spent(bet, series(60))).toBe(false);
  });
});
