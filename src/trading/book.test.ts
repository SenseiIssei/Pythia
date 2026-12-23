import { describe, expect, it } from "vitest";
import { Book, DepthSync, groupSide, hlBook, hlDiff, parseDepth, stepOf, takeCost, type DepthEvent, type Level } from "./book";

const book = (bids: Level[], asks: Level[], limit = 100) => {
  const b = new Book();
  b.reset(bids, asks, limit);
  return b;
};
const ev = (from: number, to: number, bids: Level[] = [], asks: Level[] = []): DepthEvent => ({ from, to, bids, asks });

describe("the order book", () => {
  it("keeps both sides best first through changes", () => {
    const b = book([[100, 1], [98, 2]], [[101, 1], [103, 2]]);
    b.set(true, 99, 5);
    b.set(true, 98, 3);
    b.set(true, 100, 0);
    b.set(true, 97.5, 0);
    b.set(false, 102, 4);
    b.set(false, 100.5, 1);
    b.set(false, 103, 0);
    expect(b.bids).toEqual([[99, 5], [98, 3]]);
    expect(b.asks).toEqual([[100.5, 1], [101, 1], [102, 4]]);
  });

  it("does not take prices beyond what was read, because their neighbours are unknown", () => {
    const b = book([[100, 1], [99, 1]], [[101, 1], [102, 1]], 2);
    b.set(true, 98, 9);
    b.set(false, 103, 9);
    b.set(true, 100.5, 2);
    expect(b.bids).toEqual([[100.5, 2], [100, 1], [99, 1]]);
    expect(b.asks.length).toBe(2);
  });

  it("is not sound when a side is missing or the sides cross", () => {
    expect(book([[100, 1]], [[101, 1]]).sound).toBe(true);
    expect(book([[101, 1]], [[101, 1]]).sound).toBe(false);
    expect(book([], [[101, 1]]).sound).toBe(false);
  });
});

describe("price steps", () => {
  it("follow the size of the price", () => {
    expect([stepOf("fine", 46815), stepOf("medium", 46815), stepOf("coarse", 46815)]).toEqual([1, 10, 100]);
    expect(stepOf("fine", 1505.6)).toBe(0.1);
    expect(stepOf("fine", 0.04865)).toBe(0.000001);
    expect(stepOf("fine", 100000)).toBe(10);
  });

  it("round buyers down and sellers up, and add up dollars", () => {
    const b = book([[100.9, 1], [100.1, 2], [99.5, 1]], [[101, 1], [101.2, 1], [102, 3]]);
    expect(groupSide(b.bids, true, 1, 5, null)).toEqual([
      { price: 100, size: 3, sum: 100.9 + 200.2 },
      { price: 99, size: 1, sum: 100.9 + 200.2 + 99.5 },
    ]);
    expect(groupSide(b.asks, false, 1, 5, null).map((r) => [r.price, r.size])).toEqual([[101, 1], [102, 4]]);
    expect(groupSide(b.asks, false, 1, 1, null).length).toBe(1);
  });

  it("do not slip on fractions that a computer cannot hold exactly", () => {
    expect(groupSide([[0.3, 1], [0.7, 1]], false, 0.1, 9, null).map((r) => r.price)).toEqual([0.3, 0.7]);
    expect(groupSide([[0.7, 1], [0.3, 1]], true, 0.1, 9, null).map((r) => r.price)).toEqual([0.7, 0.3]);
  });

  it("leave out a step that is only partly known", () => {
    // Known down to 98.5: the step 98 would lack what lies between 98 and 98.5.
    expect(groupSide([[100, 1], [99, 1], [98.5, 1]], true, 1, 9, 98.5).map((r) => r.price)).toEqual([100, 99]);
    expect(groupSide([[101, 1], [102.5, 1]], false, 1, 9, 102.5).map((r) => r.price)).toEqual([101]);
  });
});

describe("cost of taking", () => {
  const b = book([[99, 1], [98, 10]], [[101, 1], [102, 10]]);
  it("is half the gap for little and grows with the size", () => {
    expect(takeCost(b, true, 50)).toBeCloseTo(0.01, 10);
    expect(takeCost(b, false, 50)).toBeCloseTo(0.01, 10);
    // One coin at 101 and one at 102.
    expect(takeCost(b, true, 203)).toBeCloseTo(203 / 2 / 100 - 1, 10);
  });
  it("is unknown when the orders are not enough", () => {
    expect(takeCost(b, true, 1e6)).toBeNull();
    expect(takeCost(b, true, 0)).toBeNull();
    expect(takeCost(new Book(), true, 10)).toBeNull();
  });
});

describe("Binance's changes", () => {
  const read = { lastUpdateId: 10, bids: [["100", "1"]], asks: [["101", "1"]] };

  it("wait for the read, then go on top of it, old ones left out", () => {
    const b = new Book();
    const s = new DepthSync(b);
    expect(s.event(ev(5, 8, [[100, 7]]))).toBe(true);
    s.ask();
    s.event(ev(9, 12, [[99, 2]]));
    expect(s.read(read, 100)).toBe(true);
    expect(b.bids).toEqual([[100, 1], [99, 2]]);
    expect(s.event(ev(13, 14, [], [[101, 0], [102, 3]]))).toBe(true);
    expect(b.asks).toEqual([[102, 3]]);
  });

  it("ask for a new read when one is missing", () => {
    const s = new DepthSync(new Book());
    s.ask();
    expect(s.read(read, 100)).toBe(true);
    expect(s.event(ev(12, 13))).toBe(false);
    // The read is older than the first change kept.
    s.ask();
    s.event(ev(20, 21));
    expect(s.read(read, 100)).toBe(false);
    expect(s.read({ code: -1121 }, 100)).toBe(false);
  });

  it("are read from the exchange's own words only", () => {
    expect(parseDepth('{"e":"depthUpdate","E":1,"s":"BTCUSDT","U":7,"u":9,"b":[["100.10","0.5"]],"a":[]}')).toEqual(ev(7, 9, [[100.1, 0.5]]));
    for (const t of ['{"result":null,"id":1}', "x", "{}"]) expect(parseDepth(t)).toBeNull();
  });
});

describe("Hyperliquid's changes", () => {
  const start = { levels: [[{ px: "100", sz: "1" }, { px: "99", sz: "2" }, { px: "98", sz: "3" }], [{ px: "101", sz: "1" }, { px: "102", sz: "2" }]] };

  it("remove by the old places first, then add", () => {
    const b = new Book();
    expect(hlBook(b, start)).toBe(true);
    expect(hlDiff(b, { r: [[0, 2], []], l: [[{ p: "97", s: "4" }], [{ p: "101", s: "5" }]] })).toBe(true);
    expect(b.bids).toEqual([[99, 2], [97, 4]]);
    expect(b.asks).toEqual([[101, 5], [102, 2]]);
  });

  it("say so when they do not fit", () => {
    const b = new Book();
    hlBook(b, start);
    expect(hlDiff(b, { r: [[3], []], l: [[], []] })).toBe(false);
    hlBook(b, start);
    expect(hlDiff(b, { r: [[], []], l: [[{ p: "101.5", s: "1" }], []] })).toBe(false);
    expect(hlBook(b, {})).toBe(false);
  });
});
