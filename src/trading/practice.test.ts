import { describe, expect, it } from "vitest";
import type { Bar } from "./bars";
import { IDLE, MAX_TRADES, addTrade, balanceOf, cleanBook, moveExit, openResult, step, summarize, type PracticeState, type PracticeTrade, type Ticket } from "./practice";

const bar = (o: number, h: number, l: number, c: number, t = 1): Bar => ({ t, o, h, l, c, v: 1 });
const buy: Ticket = { side: "long", waiting: false, qty: 2, entry: 100, stop: 98, target: 104, risk: 4, entryBps: 10, atOnceBps: 10, targetBps: 10 };
const sell: Ticket = { ...buy, side: "short", stop: 102, target: 96 };
const order = (o: Ticket): PracticeState => ({ ...IDLE, order: o });
const opened = (o: Ticket) => step(order(o), bar(100, 101, 99, 100)).state;

describe("getting in", () => {
  it("fills an order at once at the next open, not at the price seen before", () => {
    const { state, done } = step(order(buy), bar(100.5, 101, 100, 100.8, 7));
    expect(done).toBeNull();
    expect(state.position).toMatchObject({ fill: 100.5, since: 7 });
    expect(state.position!.entryCost).toBeCloseTo(2 * 100.5 * 0.001, 12);
    expect(state.order).toBeNull();
  });

  it("fills a waiting order only when the price goes through it", () => {
    const wait = { ...buy, waiting: true, entry: 99, entryBps: 2 };
    expect(step(order(wait), bar(100, 101, 99, 100)).state.position).toBeNull();
    const p = step(order(wait), bar(100, 101, 98.9, 100)).state.position!;
    expect(p.fill).toBe(99);
    expect(p.entryCost).toBeCloseTo(2 * 99 * 0.0002, 12);
    // Already better at the open: filled there, with the costs of an order at once.
    const q = step(order(wait), bar(98.5, 99, 98.2, 98.8)).state.position!;
    expect(q.fill).toBe(98.5);
    expect(q.entryCost).toBeCloseTo(2 * 98.5 * 0.001, 12);
  });

  it("does not count a target in the candle that filled a waiting order, but does count the stop", () => {
    const wait = { ...buy, waiting: true, entry: 99 };
    expect(step(order(wait), bar(100, 105, 98.5, 104)).state.position).not.toBeNull();
    expect(step(order(wait), bar(100, 105, 97, 104)).done).toMatchObject({ how: "stop", exit: 98 });
  });
});

describe("getting out", () => {
  it("stops at the stop, or at the open after a jump", () => {
    const d = step(opened(buy), bar(100, 100, 97, 99, 9)).done!;
    expect(d).toMatchObject({ how: "stop", exit: 98, exitT: 9 });
    expect(d.gross).toBeCloseTo(-4, 12);
    expect(d.costs).toBeCloseTo(2 * 0.001 * (100 + 98), 12);
    expect(d.net).toBeCloseTo(d.gross - d.costs, 12);
    expect(step(opened(buy), bar(95, 99, 94, 98)).done).toMatchObject({ how: "stop", exit: 95 });
    expect(step(opened(sell), bar(103, 104, 100, 101)).done).toMatchObject({ how: "stop", exit: 103 });
  });

  it("takes the target only when the price goes through it", () => {
    expect(step(opened(buy), bar(100, 104, 99, 103)).done).toBeNull();
    expect(step(opened(buy), bar(100, 104.1, 99, 103)).done).toMatchObject({ how: "target", exit: 104 });
    expect(step(opened(sell), bar(100, 101, 95.9, 97)).done).toMatchObject({ how: "target", exit: 96, gross: 8 });
    // Opened beyond it: a waiting order still gets its own price.
    expect(step(opened(buy), bar(106, 107, 97, 100)).done).toMatchObject({ how: "target", exit: 104 });
  });

  it("counts the stop when one candle holds both", () => {
    expect(step(opened(buy), bar(100, 110, 90, 100)).done).toMatchObject({ how: "stop", exit: 98 });
  });

  it("gives nothing away when the market opens past the target or the stop before the fill", () => {
    expect(step(order(buy), bar(105, 106, 104.5, 105)).done).toMatchObject({ entry: 105, exit: 105, gross: 0 });
    expect(step(order(buy), bar(97, 99, 96, 98)).done).toMatchObject({ entry: 97, exit: 97, gross: 0 });
  });

  it("closes by hand at the next open", () => {
    const { done, state } = step({ ...opened(buy), closing: true }, bar(101, 110, 90, 100));
    expect(done).toMatchObject({ how: "closed", exit: 101 });
    expect(state).toEqual(IDLE);
  });

  it("moves a stop or target only to where the price is not yet", () => {
    const p = opened(buy).position!;
    expect(moveExit(p, "stop", 100.5, 101).stop).toBe(100.5);
    expect(moveExit(p, "stop", 101.5, 101).stop).toBe(98);
    expect(moveExit(p, "target", 100, 101).target).toBe(104);
    const q = opened(sell).position!;
    expect(moveExit(q, "stop", 99.5, 99).stop).toBe(99.5);
    expect(moveExit(q, "target", 98, 99).target).toBe(98);
  });

  it("values an open position as if it were closed now", () => {
    expect(openResult(opened(buy).position!, 101)).toBeCloseTo(2 - 0.2 - 0.202, 12);
  });
});

describe("the account", () => {
  const t = (net: number): PracticeTrade => ({ market: "binance:BTCUSDT", tf: "5m", side: "long", qty: 1, entryT: 1, entry: 1, exitT: 2, exit: 1, how: "closed", gross: net + 1, costs: 1, net, risk: 10 });

  it("adds up trades, costs and the deepest fall", () => {
    expect(summarize([t(10), t(-5), t(-10), t(20)])).toEqual({ n: 4, wins: 2, gross: 19, costs: 4, net: 15, avgR: 0.375, drop: 15 });
    expect(summarize([]).avgR).toBeNull();
  });

  it("never grows past its limit and never loses money by it", () => {
    let b = cleanBook(null);
    for (let i = 0; i < MAX_TRADES + 7; i++) b = addTrade(b, t(1));
    expect(b.trades).toHaveLength(MAX_TRADES);
    expect(balanceOf(b)).toBe(10_000 + MAX_TRADES + 7);
  });

  it("drops broken entries of a stored file", () => {
    const b = cleanBook({ start: 500, trades: [t(1), { ...t(2), net: "x" }, null, { ...t(3), side: "up" }] });
    expect(b).toEqual({ start: 500, trades: [t(1)] });
  });
});
