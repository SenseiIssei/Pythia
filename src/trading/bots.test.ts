import { describe, expect, it } from "vitest";
import { BarSeries } from "./bars";
import { DAY, gapOf, holdValue, linesOf, newState, planProblem, rangeOf, runBot, stepNet, sumUp, tryPast, valueOf, type BotPlan, type BotState, type GridPlan, type StepsPlan } from "./bots";

const H = 3_600_000;
type Row = [o: number, h: number, l: number, c: number];
const series = (rows: Row[], t0 = 0, tf = H) => {
  const s = new BarSeries(rows.length);
  rows.forEach(([o, h, l, c], i) => s.push({ t: t0 + (i + 1) * tf, o, h, l, c, v: 1 }));
  return s;
};
const flat = (x: number): Row => [x, x, x, x];

const free = { atOnceBps: 0, waitBps: 0 };
const grid = (x: Partial<GridPlan & typeof free> = {}): BotPlan & GridPlan => ({ kind: "grid", budget: 1000, below: 0.2, above: 0.25, cells: 2, ...free, ...x });
const steps = (x: Partial<StepsPlan & typeof free> = {}): BotPlan & StepsPlan => ({ kind: "steps", budget: 1000, parts: 4, every: DAY, ...free, ...x });
const run = (p: BotPlan, rows: Row[], tf = H): BotState => {
  const s = newState(p, tf);
  runBot(p, s, series(rows, 0, tf), tf);
  return s;
};

describe("grid", () => {
  it("has lines the same percentage apart, from the lowest to the highest", () => {
    const l = linesOf(grid(), 100);
    expect(l[0]).toBeCloseTo(80);
    expect(l[1]).toBeCloseTo(100);
    expect(l[2]).toBeCloseTo(125);
    expect(gapOf(grid())).toBeCloseTo(0.25);
  });

  it("starts with coins for the steps above the price and money for those below", () => {
    const s = run(grid(), [flat(100)]);
    expect(s.held).toEqual([0, 1]);
    expect(s.coin).toBeCloseTo(5);
    expect(s.cash).toBeCloseTo(500);
    expect(valueOf(grid(), s)).toBeCloseTo(1000);
  });

  it("buys at a line, sells one line higher and counts what that brought", () => {
    const s = run(grid(), [flat(100), [100, 100, 79, 79], [79, 101, 79, 101]]);
    expect([s.buys, s.sells]).toEqual([2, 1]);
    expect(s.made).toBeCloseTo(125); // 6.25 coins, 20 each
    expect(s.cash).toBeCloseTo(625);
    expect(s.coin).toBeCloseTo(5);
  });

  it("does not fill on a touch", () => {
    const s = run(grid(), [flat(100), [100, 125, 80, 100]]);
    expect([s.buys, s.sells]).toEqual([1, 0]);
  });

  it("fills at its line when the market jumped past it, not better", () => {
    const s = run(grid(), [flat(100), flat(60)]);
    expect(s.cash).toBeCloseTo(0);
    expect(s.coin).toBeCloseTo(11.25);
    expect(rangeOf(grid(), s)).toBe("below");
  });

  it("takes the shortest way through a candle", () => {
    // Up candle: down first, then up. The step below is bought and sold again, the one above sold.
    expect(run(grid(), [flat(100), [100, 126, 79, 101]]).sells).toBe(2);
    // Down candle: up first, then down. The lower one is bought and stays.
    const s = run(grid(), [flat(100), [100, 126, 79, 99]]);
    expect([s.sells, s.held]).toEqual([1, [1, 1]]);
  });

  it("is all money above the range and holding goes on without it", () => {
    const s = run(grid(), [flat(100), flat(200)]);
    expect(s.coin).toBeCloseTo(0);
    expect(rangeOf(grid(), s)).toBe("above");
    expect(valueOf(grid(), s)).toBeCloseTo(1125);
    expect(holdValue(grid(), s)).toBeCloseTo(2000);
  });

  it("never spends more than it has, and the books agree at every candle", () => {
    const p = grid({ cells: 20, atOnceBps: 12, waitBps: 10 });
    let x = 100;
    let seed = 7;
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    const rows: Row[] = Array.from({ length: 4000 }, () => {
      const o = x;
      x = Math.max(20, x * (1 + (rnd() - 0.5) * 0.04));
      return [o, Math.max(o, x) * (1 + rnd() * 0.01), Math.min(o, x) * (1 - rnd() * 0.01), x];
    });
    const bars = series(rows);
    const s = newState(p, H);
    const lines = linesOf(p, 100);
    for (let i = 0; i < bars.n; i++) {
      runBot(p, s, bars, H, i, i + 1);
      expect(s.cash).toBeGreaterThan(-1e-6);
      expect(s.coin).toBeGreaterThan(-1e-6);
    }
    expect(s.sells).toBeGreaterThan(100);
    // Coins held are exactly those of the steps that hold.
    const per = lines.slice(0, 20).map((l) => 1 / l);
    const scale = s.coin / per.reduce((a, c, i) => a + c * s.held[i], 0);
    expect(scale * per[0] * lines[0]).toBeGreaterThan(40);
    // A fresh run in one go gives the same as candle by candle.
    const once = newState(p, H);
    runBot(p, once, bars, H);
    expect(once).toEqual(s);
    expect(s.curve.length).toBeLessThanOrEqual(241);
  });

  it("goes on from a saved state as if it had never stopped, and skips what it has seen", () => {
    const p = grid({ cells: 4, waitBps: 10 });
    const rows: Row[] = [flat(100), [100, 112, 85, 110], [110, 111, 88, 90], [90, 108, 89, 107], [107, 126, 100, 120]];
    const whole = run(p, rows);
    const s = newState(p, H);
    runBot(p, s, series(rows.slice(0, 3)), H);
    const back = JSON.parse(JSON.stringify(s)) as BotState;
    runBot(p, back, series(rows), H);
    expect(back).toEqual(whole);
  });

  it("says when fees eat a step", () => {
    const tight = grid({ below: 0.02, above: 0.02, cells: 40, waitBps: 10 });
    expect(stepNet(tight)).toBeLessThan(0);
    expect(planProblem(tight)).toMatch(/fees take more/);
    expect(planProblem(grid({ cells: 20, waitBps: 10 }))).toBeNull();
    expect(planProblem(grid({ budget: 100, cells: 20 }))).toMatch(/below \$10/);
  });
});

describe("buy in steps", () => {
  it("buys the same amount at every due time, at the open, and then stops", () => {
    const s = run(steps(), [flat(100), flat(50), flat(200), flat(100), flat(100), flat(100)], DAY);
    expect(s.buys).toBe(4);
    expect(s.cash).toBeCloseTo(0);
    expect(s.coin).toBeCloseTo(2.5 + 5 + 1.25 + 2.5);
    expect(holdValue(steps(), s)).toBeCloseTo(1000);
  });
  it("pays costs on every purchase out of the same money", () => {
    const p = steps({ atOnceBps: 100 });
    const s = run(p, [flat(100), flat(100), flat(100), flat(100)], DAY);
    expect(s.cash).toBeCloseTo(0);
    expect(s.costs).toBeCloseTo(1000 - 1000 / 1.01);
  });
  it("makes up for purchases missed in a hole of the data", () => {
    const b = new BarSeries(2);
    b.push({ t: DAY, ...{ o: 100, h: 100, l: 100, c: 100 }, v: 1 });
    b.push({ t: 3 * DAY, ...{ o: 50, h: 50, l: 50, c: 50 }, v: 1 });
    const s = newState(steps(), DAY);
    runBot(steps(), s, b, DAY);
    expect(s.buys).toBe(3);
  });
  it("refuses purchases exchanges would refuse", () => {
    expect(planProblem(steps({ budget: 30 }))).toMatch(/below \$10/);
    expect(planProblem(steps({ parts: 1 }))).toMatch(/2 to/);
    expect(planProblem(steps())).toBeNull();
  });
});

describe("on past prices", () => {
  it("starts anew in stretches that do not overlap, the newest ending at the end", () => {
    const rows = Array.from({ length: 10 }, (_, i) => flat(100 + i));
    const got = tryPast(steps(), series(rows, 0, DAY), DAY);
    expect(got.map((x) => x.from / DAY)).toEqual([3, 7]);
    expect(got[1].hold).toBeCloseTo(109 / 106 - 1);
    expect(got[1].net).toBeCloseTo((250 / 106 + 250 / 107 + 250 / 108 + 250 / 109) * 0.109 - 1);
  });
  it("sums up", () => {
    const x = (net: number, hold: number) => ({ from: 0, net, hold, fall: 0.1, holdFall: 0.2, made: 0 });
    expect(sumUp([])).toBeNull();
    expect(sumUp([x(0.1, 0.3), x(-0.2, -0.3), x(0.05, 0.04)])).toMatchObject({ n: 3, gained: 2, beatHold: 2, beatHalf: 1, net: 0.05, hold: 0.04, worst: -0.2, worstHold: -0.3 });
  });
});
