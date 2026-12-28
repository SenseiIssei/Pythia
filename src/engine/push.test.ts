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

  it("keeps any part named, not only the two largest", () => {
    const prev = { ...base([1], [2]), history: { a: [1, 2] }, strategies: [{ id: "s" }] } as unknown as EngineState;
    const next = applyPush(prev, { markets: [], unchanged: ["journal", "orders", "history", "strategies"] });
    expect(next.history).toBe(prev.history);
    expect(next.strategies).toBe(prev.strategies);
    expect(next.markets).toEqual([]);
  });

  it("takes over only the rows that changed", () => {
    const prev = { ...base([1], [2]), history: { a: [1, 2], b: [3, 4] } } as unknown as EngineState;
    const next = applyPush(prev, { history: { b: [4, 5] }, unchanged: ["journal", "orders"], merge: ["history"] });
    expect(next.history).toEqual({ a: [1, 2], b: [4, 5] });
    expect(next.history.a).toBe(prev.history.a);
    expect(next).not.toHaveProperty("merge");
  });

  it("keeps only the part named", () => {
    const prev = base([1], [2]);
    const next = applyPush(prev, { ...base([], [5]), unchanged: ["journal"] } as StatePush);
    expect(next.journal).toBe(prev.journal);
    expect(next.orders).toEqual([5]);
  });
});
