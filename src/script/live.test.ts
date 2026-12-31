import { describe, expect, it, vi } from "vitest";
import { PALETTES, SERIES } from "../design/tokens";
import { BarSeries } from "../trading/bars";
import { LiveScript, specOf } from "./live";

const H = 3_600_000;
const T0 = Date.UTC(2026, 0, 1);
const bar = (i: number, c: number) => ({ t: T0 + i * H, o: c - 1, h: c + 2, l: c - 2, c, v: 10 });
const wave = (i: number) => 100 + Math.sin(i / 5) * 10;
const series = (n: number, cap = 2000) => {
  const s = new BarSeries(cap);
  for (let i = 0; i < n; i++) s.push(bar(i, wave(i)));
  return s;
};
const done = (x: LiveScript, s: BarSeries) => {
  for (let k = 0; !x.ready(s, H); k++) if (k > 500) throw new Error("never ready");
};
const at = (x: LiveScript, i: number) => x.values(i, PALETTES.light, SERIES.light)[0].value;
const TEXT = '//@version=5\nindicator("A", overlay=true)\nvar int n = 0\nn := n + 1\nplot(ta.sma(close, 3) + n * 0)\nplot(n)';

describe("a script on a living chart", () => {
  it("works the newest candle out again and does not count it twice", () => {
    const s = series(50);
    const x = new LiveScript(TEXT, {}, "X");
    done(x, s);
    s.push(bar(49, 200));
    done(x, s);
    expect(at(x, 49)).toBeCloseTo((wave(47) + wave(48) + 200) / 3, 9);
    expect(x.values(49, PALETTES.light, SERIES.light)[1].value).toBe(50);
    s.push(bar(50, 90));
    done(x, s);
    expect(at(x, 50)).toBeCloseTo((wave(48) + 200 + 90) / 3, 9);
    expect(x.values(50, PALETTES.light, SERIES.light)[1].value).toBe(51);
  });

  it("starts over when older candles arrive", () => {
    const s = new BarSeries(2000);
    for (let i = 20; i < 40; i++) s.push(bar(i, wave(i)));
    const x = new LiveScript(TEXT, {}, "X");
    done(x, s);
    expect(x.values(19, PALETTES.light, SERIES.light)[1].value).toBe(20);
    s.prepend(Array.from({ length: 20 }, (_, i) => bar(i, wave(i))));
    done(x, s);
    expect(x.values(39, PALETTES.light, SERIES.light)[1].value).toBe(40);
  });

  it("goes on when a full chart drops its oldest candles", () => {
    const s = series(60, 60);
    const x = new LiveScript(TEXT, {}, "X");
    done(x, s);
    for (let i = 60; i < 90; i++) {
      s.push(bar(i, wave(i)));
      done(x, s);
    }
    expect(at(x, s.n - 1)).toBeCloseTo((wave(87) + wave(88) + wave(89)) / 3, 9);
  });

  it("tells what is wrong, also when it shows only while running, and draws nothing then", () => {
    vi.useFakeTimers();
    const told: (string | null)[] = [];
    const tell = (e: Error | null) => told.push(e && e.message);
    const s = series(20);
    const bad = new LiveScript("plot(", {}, "X", tell);
    done(bad, s);
    const late = specOf("1", '//@version=5\nindicator("B")\nplot(close)\nif bar_index == 5\n    runtime.error("stop here")', {}, "X", tell).make() as LiveScript;
    done(late, s);
    vi.runAllTimers();
    vi.useRealTimers();
    expect(told).toHaveLength(3);
    expect(told[0]).toBeTruthy();
    expect(told[1]).toBeNull();
    expect(told[2]).toContain("stop here");
    expect(late.values(3, PALETTES.light, SERIES.light)).toEqual([]);
    expect(late.strip).toBe(false);
  });
});
