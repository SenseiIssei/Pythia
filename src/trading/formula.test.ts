import { describe, expect, it } from "vitest";
import { BarSeries, type Bar } from "./bars";
import { FormulaRun, MAX_CALLS, MAX_CANDLES, MAX_DEPTH, MAX_TEXT, fitsPrice, readFormula, type Formula } from "./formula";
import { atrLine, emaLine, rsiLine, smaLine } from "./indicators";

const bar = (i: number): Bar => {
  const o = 100 + Math.sin(i / 7) * 9 + Math.sin(i * 1.3);
  const c = o + Math.sin(i * 2.1) * 2;
  return { t: (i + 1) * 60_000, o, c, h: Math.max(o, c) + 1, l: Math.min(o, c) - 1, v: i % 11 === 0 ? 0 : 50 + 40 * Math.cos(i) };
};
const market = (n: number, cap = n + 50) => {
  const s = new BarSeries(cap);
  s.merge(Array.from({ length: n }, (_, i) => bar(i)));
  return s;
};
const ok = (text: string): Formula => {
  const r = readFormula(text);
  if (r.error) throw new Error(`${text}: ${r.error.message}`);
  return r.formula;
};
const wrong = (text: string) => {
  const r = readFormula(text);
  if (!r.error) throw new Error(`${text} was understood`);
  return { say: r.error.message, at: text.slice(r.error.from, r.error.to) };
};
const line = (text: string, s: BarSeries) => new FormulaRun(ok(text), s).line().slice(0, s.n);
const last = (text: string, s = market(80)) => line(text, s)[s.n - 1];
const close = (a: ArrayLike<number>, b: ArrayLike<number>) => {
  expect(a.length).toBe(b.length);
  for (let i = 0; i < a.length; i++) {
    if (Number.isNaN(b[i])) expect(a[i], `candle ${i}`).toBeNaN();
    else expect(Math.abs(a[i] - b[i]), `candle ${i}`).toBeLessThan(1e-8);
  }
};

describe("reading a formula", () => {
  it("multiplies before it adds, goes from left to right, and takes brackets first", () => {
    expect(last("2 + 3 * 4")).toBe(14);
    expect(last("(2 + 3) * 4")).toBe(20);
    expect(last("10 - 3 - 2")).toBe(5);
    expect(last("16 / 4 / 2")).toBe(2);
    expect(last("-2 * -3 + .5")).toBe(6.5);
  });

  it("compares after everything else, to 1 or 0", () => {
    expect(last("1 + 1 > 1")).toBe(1);
    expect(last("3 <= 2")).toBe(0);
    expect(last("2 = 2")).toBe(1);
    expect(last("2 == 2")).toBe(1);
    expect(last("2 != 2")).toBe(0);
    expect(last("(3 >= 3) * (1 < 2) * 7")).toBe(7);
  });

  it("knows the candle's numbers in any spelling of capitals", () => {
    const s = market(5);
    const b = s.at(4);
    for (const [w, v] of [["open", b.o], ["HIGH", b.h], ["Low", b.l], ["close", b.c], ["volume", b.v]] as const) expect(last(w, s)).toBe(v);
  });

  it("says what is wrong, at the place where it is", () => {
    expect(wrong("sma(clse, 20)")).toEqual({ say: '"clse" is not known. Did you mean close?', at: "clse" });
    expect(wrong("close + ema20")).toEqual({ say: "Write it as ema(close, 20).", at: "ema20" });
    expect(wrong("sma(close)")).toEqual({ say: "Over how many candles? Like this: sma(close, 20)", at: "sma(close)" });
    expect(wrong("2 * (close + 1")).toEqual({ say: "This bracket is never closed.", at: "(" });
    expect(wrong("close + 1)")).toEqual({ say: 'This ")" closes nothing.', at: ")" });
    expect(wrong("close ^ 2")).toEqual({ say: '"^" has no meaning here.', at: "^" });
    expect(wrong("close * 1,5")).toEqual({ say: "A comma belongs inside a function. Numbers take a point: 1.5", at: "," });
    expect(wrong("close open")).toEqual({ say: "Something is missing before this, like + or *.", at: "open" });
    expect(wrong("* close")).toEqual({ say: 'Something is missing before "*".', at: "*" });
    expect(wrong("close +")).toEqual({ say: "Something is missing at the end.", at: "" });
    expect(wrong("   ").say).toBe("Write a formula, like sma(close, 20)");
    expect(wrong("low < close < high").at).toBe("<");
    expect(wrong("atr(close, 14)")).toEqual({ say: `Here goes a number of candles, a whole one from 1 to ${MAX_CANDLES}. Like this: atr(14)`, at: "close" });
    expect(wrong("sma(close, 20, 3)").at).toBe(",");
    expect(wrong("sma close").at).toBe("sma");
    expect(wrong("close(5)").at).toBe("close");
  });

  it("takes only whole numbers of candles within the limit", () => {
    for (const len of ["0", "1.5", "501", "-3", "close", "2 + 3"]) expect(wrong(`sma(close, ${len})`).say).toContain("a whole one from 1 to 500");
    expect(ok("sma(close, 500)")).toBeTruthy();
  });

  it("stops at its limits", () => {
    expect(wrong("1".padEnd(MAX_TEXT + 1, " ")).say).toContain("Too long");
    const deep = (n: number) => "(".repeat(n) + "1" + ")".repeat(n);
    expect(last(deep(MAX_DEPTH))).toBe(1);
    expect(wrong(deep(MAX_DEPTH + 1)).say).toContain("Too many brackets");
    expect(wrong("-".repeat(MAX_DEPTH + 1) + "1").say).toContain("Too many brackets");
    const calls = (n: number) => Array.from({ length: n }, (_, i) => `atr(${i + 1})`).join("+");
    expect(ok(calls(MAX_CALLS))).toBeTruthy();
    expect(wrong(calls(MAX_CALLS + 1)).say).toContain("Too many functions");
    expect(wrong("9".repeat(20)).say).toBe("This number is too large.");
  });

  it("has a message for anything typed, and never an exception", () => {
    const parts = ["sma", "ema(", "rsi", "atr(", "close", "volume", "(", ")", ",", "1", ".5", "..", "+", "-", "*", "/", "<", "<=", "=", "!", "constructor", "__proto__", "😀", " "];
    let seed = 7;
    for (let k = 0; k < 20_000; k++) {
      let text = "";
      for (let j = 0; j < 1 + (k % 9); j++) text += parts[(seed = (seed * 48271) % 2147483647) % parts.length];
      const r = readFormula(text);
      if (r.error) {
        expect(r.error.message.length).toBeGreaterThan(5);
        expect(r.error.from).toBeGreaterThanOrEqual(0);
        expect(r.error.to).toBeLessThanOrEqual(text.length);
      }
    }
  });
});

describe("computing a formula", () => {
  it("gives the same lines as the built-in indicators", () => {
    const s = market(200);
    const by = (f: (out: Float64Array) => void) => {
      const out = new Float64Array(s.n);
      f(out);
      return out;
    };
    close(line("sma(close, 20)", s), by((o) => smaLine(s.c, s.n, 20, o)));
    close(line("ema(high, 9)", s), by((o) => emaLine(s.h, s.n, 9, o)));
    close(line("rsi(close, 14)", s), by((o) => rsiLine(s.c, s.n, 14, o)));
    close(line("atr(14)", s), by((o) => atrLine(s.h, s.l, s.c, s.n, 14, o)));
    close(line("highest(high, 7)", s), Array.from({ length: s.n }, (_, i) => (i < 6 ? NaN : Math.max(...s.h.slice(i - 6, i + 1)))));
    close(line("lowest(low, 7)", s), Array.from({ length: s.n }, (_, i) => (i < 6 ? NaN : Math.min(...s.l.slice(i - 6, i + 1)))));
  });

  it("waits until a function inside a function has its numbers", () => {
    const s = market(60);
    // RSI starts at candle 14, its average of 5 four later.
    const v = line("sma(rsi(close, 14), 5)", s);
    expect(v.findIndex((x) => !Number.isNaN(x))).toBe(18);
    const r = line("rsi(close, 14)", s);
    expect(v[18]).toBeCloseTo((r[14] + r[15] + r[16] + r[17] + r[18]) / 5, 10);
    expect(line("sma(close, 20) > 0", s)[5]).toBeNaN();
  });

  it("leaves a gap where it cannot divide, and does not lose the rest of an average", () => {
    const s = market(60);
    const v = line("close / volume", s);
    expect(v[11]).toBeNaN();
    expect(v[12]).toBeCloseTo(s.c[12] / s.v[12], 10);
    const a = line("ema(close / volume, 5)", s);
    expect([...a.slice(10)].every(Number.isFinite)).toBe(true);
    expect(line("0 / 0", s).every(Number.isNaN)).toBe(true);
  });

  const all = ["sma(close, 20) - ema(close, 50)", "rsi(close, 14)", "sma(rsi(close, 14), 5)", "highest(high, 20) - lowest(low, 20)", "atr(14) * 2 + close", "ema(close / volume, 5)", "lowest(ema(close - open, 4), 9) < 0", "highest(rsi(low, 3) * 2, 30)", "close"];

  it("computes only the newest candles when a price comes in, with the same result as from the start", () => {
    for (const text of all) {
      const s = market(120);
      const run = new FormulaRun(ok(text), s);
      run.line();
      expect(run.from, text).toBe(0);
      for (let i = 120; i < 160; i++) {
        // The candle grows, closes elsewhere, and the next one opens.
        const b = bar(i);
        s.push({ ...b, c: b.o, h: b.h + 3 });
        run.line();
        expect(run.from, text).toBe(s.n - 2);
        s.push(b);
        close(run.line().slice(0, s.n), line(text, s));
        expect(run.from, text).toBe(s.n - 1);
      }
      s.merge([bar(159), bar(160), bar(161), bar(162)]);
      close(run.line().slice(0, s.n), line(text, s));
      expect(run.from, text).toBe(159);
    }
  });

  it("starts over when the past changed: older candles in front, a full chart, another market", () => {
    for (const text of all) {
      const s = new BarSeries(128);
      s.merge(Array.from({ length: 100 }, (_, i) => bar(i + 20)));
      const run = new FormulaRun(ok(text), s);
      run.line();
      s.prepend(Array.from({ length: 20 }, (_, i) => bar(i)));
      close(run.line().slice(0, s.n), line(text, s));
      for (let i = 120; i < 140; i++) s.push(bar(i));
      close(run.line().slice(0, s.n), line(text, s));
      // The same times and as many candles, other prices.
      const n = s.n;
      const rows = Array.from({ length: n }, (_, i) => s.at(i)).map((b) => ({ ...b, o: b.o * 3, h: b.h * 3, l: b.l * 3, c: b.c * 3 }));
      s.clear();
      s.merge(rows);
      close(run.line().slice(0, s.n), line(text, s));
    }
  });

  it("puts a line on the candles only when it runs there", () => {
    for (const t of ["sma(close, 20)", "close - 2 * atr(14)", "(high + low) / 2", "highest(high, 500)", "ema(close, 9) * 1.02"]) expect(fitsPrice(ok(t)), t).toBe(true);
    for (const t of ["rsi(close, 14)", "close - open", "close > open", "volume", "atr(14)", "ema(close, 12) - ema(close, 26)", "0 / 0"]) expect(fitsPrice(ok(t)), t).toBe(false);
  });
});
