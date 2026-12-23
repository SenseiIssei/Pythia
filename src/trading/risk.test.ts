import { describe, expect, it } from "vitest";
import { otherSide, plan, roundQty, type Plan, type PlanInput } from "./risk";

const per = (bps: number) => ({ entryBps: bps, stopBps: bps, targetBps: bps });
const base: PlanInput = { side: "long", account: 10_000, riskPct: 1, entry: 100, stop: 98, target: 106, ...per(0), leverage: 1 };
const ok = (p: Partial<PlanInput>) => {
  const r = plan({ ...base, ...p });
  if (!r.ok) throw new Error(r.why);
  return r as Plan;
};

describe("plan", () => {
  it("sizes from the risk: 100 at risk over 2 per unit is 50 units", () => {
    const r = ok({});
    expect(r.qty).toBeCloseTo(50, 10);
    expect(r.loss).toBeCloseTo(100, 10);
    expect(r.ratio).toBeCloseTo(3, 10);
    expect(r.winRate).toBeCloseTo(0.25, 10);
    expect(r.breakEven).toBe(100);
    expect(r.capped).toBe(false);
  });

  it("keeps the loss at the stop at the chosen risk with costs inside", () => {
    const r = ok(per(10));
    expect(r.loss).toBeCloseTo(100, 10);
    expect(r.qty).toBeLessThan(50);
    // Checked the long way: price move plus 0.1 % of each side's amount.
    expect(r.qty * 2 + r.qty * 0.001 * (100 + 98)).toBeCloseTo(100, 10);
    expect(r.net!).toBeCloseTo(r.qty * 6 - r.qty * 0.001 * 206, 10);
  });

  it("ends at exactly zero at the break-even price, both ways", () => {
    for (const side of ["long", "short"] as const) {
      const r = ok({ side, stop: side === "long" ? 98 : 102, target: null, ...per(10) });
      const gross = (r.breakEven - 100) * (side === "long" ? 1 : -1);
      expect(gross - 0.001 * (100 + r.breakEven)).toBeCloseTo(0, 10);
    }
  });

  it("charges a stop as an order at once, also when the entry waited", () => {
    const r = ok({ entryBps: 2, stopBps: 10, targetBps: 2 });
    expect(r.costAtStop).toBeCloseTo(r.qty * (100 * 0.0002 + 98 * 0.001), 10);
    expect(r.costAtTarget!).toBeCloseTo(r.qty * 0.0002 * 206, 10);
    expect((r.breakEven - 100) - 0.02 - r.breakEven * 0.001).toBeCloseTo(0, 10);
  });

  it("never plans more than the account can pay for", () => {
    const r = ok({ stop: 99.9 });
    expect(r.capped).toBe(true);
    expect(r.notional).toBeCloseTo(10_000, 8);
    expect(r.loss).toBeCloseTo(10, 6);
    expect(ok({ stop: 99.9, leverage: 3 }).notional).toBeCloseTo(30_000, 6);
  });

  it("says that a target inside the costs cannot win", () => {
    const r = ok({ target: 100.1, ...per(10) });
    expect(r.net!).toBeLessThan(0);
    expect(r.winRate).toBeNull();
    expect(r.costShare!).toBeGreaterThan(1);
  });

  it("refuses prices on the wrong side and missing numbers in plain words", () => {
    for (const p of [{ stop: 101 }, { target: 99 }, { side: "short" as const }, { account: NaN }, { riskPct: 0 }, { entry: 0 }, { leverage: 0 }, { stopBps: NaN }, { target: NaN }]) {
      const r = plan({ ...base, ...p });
      expect(r.ok).toBe(false);
    }
  });
});

describe("roundQty", () => {
  it("rounds down to four digits, never up", () => {
    expect(roundQty(1.23456)).toBe(1.234);
    expect(roundQty(0.000123999)).toBe(0.0001239);
    expect(roundQty(98_765)).toBe(98_760);
    expect(roundQty(3)).toBe(3);
    expect(roundQty(0.3 / 0.1)).toBe(3);
    expect(roundQty(NaN)).toBe(0);
  });
});

describe("otherSide", () => {
  it("keeps the distances and swaps the sides of the entry", () => {
    expect(otherSide(100, 98)).toBe(102);
    expect(otherSide(100, 106)).toBe(94);
    expect(otherSide(1, 3)).toBeNull();
    expect(otherSide(NaN, 3)).toBeNull();
  });
});
