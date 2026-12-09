import { describe, expect, it } from "vitest";
import type { EngineState } from "./client";
import { applyPush, type StatePush } from "./push";

const base = (journal: unknown[], orders: unknown[]) =>
  ({ journal, orders, markets: [{ id: "a" }] }) as unknown as EngineState;

describe("applyPush", () => {
  it("takes a whole push as it is", () => {
    const prev = base([1], [2]);
    const push = base([3], [4]) as StatePush;
    const next = applyPush(prev, push);
    expect(next.journal).toEqual([3]);
    expect(next.orders).toEqual([4]);
    expect("unchanged" in next).toBe(false);
  });

  it("keeps the journal and orders it already has when they are named unchanged", () => {
    const prev = base([1], [2]);
    const push = { ...base([], []), unchanged: ["journal", "orders"] } as StatePush;
    const next = applyPush(prev, push);
    expect(next.journal).toBe(prev.journal);
    expect(next.orders).toBe(prev.orders);
    expect(next.markets).toBe(push.markets);
    expect("unchanged" in next).toBe(false);
  });

  it("keeps only the part named", () => {
    const prev = base([1], [2]);
    const next = applyPush(prev, { ...base([], [5]), unchanged: ["journal"] } as StatePush);
    expect(next.journal).toBe(prev.journal);
    expect(next.orders).toEqual([5]);
  });
});
