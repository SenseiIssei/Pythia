import { describe, expect, it } from "vitest";
import { BarSeries, type Bar } from "./bars";
import { BoughtCount, boughtShare, netFlow } from "./flow";
import { parsePush, SharedLine, streamTrades, type Trade } from "./line";

const M = 60_000;
const bar = (t: number, v: number, b?: number): Bar => ({ t, o: 1, h: 2, l: 0.5, c: 1.5, v, b });
const tr = (t: number, q: number, buy: boolean): Trade => ({ t, q, buy });

describe("bought at once, in the candles", () => {
  it("is kept only where it is asked for, and unknown is not zero", () => {
    const plain = new BarSeries(8);
    plain.push(bar(M, 10, 7));
    expect(plain.b).toHaveLength(0);
    expect(boughtShare(plain, 0)).toBeNaN();
    const s = new BarSeries(8, true);
    s.merge([bar(M, 10, 7), bar(2 * M, 10), bar(3 * M, 0, 0)]);
    expect(boughtShare(s, 0)).toBe(0.7);
    expect(netFlow(s, 0)).toBeCloseTo(4, 12);
    expect(boughtShare(s, 1)).toBeNaN();
    expect(boughtShare(s, 2)).toBeNaN();
  });
  it("moves with its candle when others go in front or fall off", () => {
    const s = new BarSeries(8, true);
    s.push(bar(5 * M, 10, 3));
    s.prepend([bar(3 * M, 10, 1), bar(4 * M, 10, 2)]);
    expect([...s.b.subarray(0, 3)]).toEqual([1, 2, 3]);
    for (let k = 6; k <= 11; k++) s.push(bar(k * M, 10, k));
    expect([...s.b.subarray(0, s.n)]).toEqual(Array.from(s.t.subarray(0, s.n), (t) => (t / M > 5 ? t / M : t / M - 2)));
    expect(s.setBought(11 * M, 4)).toBe(true);
    expect(s.setBought(12 * M, 4)).toBe(false);
    expect(s.b[s.n - 1]).toBe(4);
  });
  it("never says more was bought than traded", () => {
    const s = new BarSeries(2, true);
    s.push(bar(M, 10, 11));
    expect(boughtShare(s, 0)).toBe(1);
  });
});

describe("counting trades", () => {
  const count = () => {
    const c = new BoughtCount(M);
    const got = new Map<number, number>();
    return { c, got, add: (...l: Trade[]) => c.add(l, (t, b) => got.set(t, b)) };
  };
  it("starts with the first candle it saw from the beginning", () => {
    const { c, got, add } = count();
    add(tr(0.2 * M, 5, true), tr(1.5 * M, 5, true));
    add(tr(1.9 * M, 5, true));
    expect(got.size).toBe(0);
    add(tr(2 * M, 1, true), tr(2.5 * M, 2, false), tr(2.6 * M, 3, true));
    expect([...got]).toEqual([[2 * M, 4]]);
    expect(c.of(2 * M)).toBe(4);
    expect(c.of(M)).toBeUndefined();
  });
  it("puts a late trade into the candle it belongs to", () => {
    const { got, add } = count();
    add(tr(0.5 * M, 1, true));
    add(tr(M, 1, true));
    add(tr(2.1 * M, 2, true), tr(1.99 * M, 4, true), tr(2.2 * M, 1, false));
    expect(got).toEqual(new Map([[M, 5], [2 * M, 2]]));
  });
  it("a candle with sellers only has zero bought, not nothing", () => {
    const { got, add } = count();
    add(tr(0.5 * M, 1, true));
    add(tr(M, 1, false));
    expect(got).toEqual(new Map([[M, 0]]));
  });
  it("starts over after the line broke", () => {
    const { c, got, add } = count();
    add(tr(0.5 * M, 1, true));
    add(tr(M, 1, true));
    expect(c.broke()).toBe(M);
    got.clear();
    add(tr(1.8 * M, 9, true));
    expect(got.size).toBe(0);
    add(tr(2 * M, 3, true));
    expect(got).toEqual(new Map([[2 * M, 3]]));
  });
});

describe("the exchange's messages", () => {
  // Shape as Hyperliquid sent it on 2026-12-28.
  const TRADES = '{"channel":"trades","data":[{"coin":"BTC","side":"B","px":"47000.0","sz":"0.5","time":90000,"hash":"0x0","tid":1},{"coin":"BTC","side":"A","px":"47000.0","sz":"0.25","time":90001,"hash":"0x0","tid":2}]}';
  it("tell buyers from sellers", () => {
    expect(parsePush("hyperliquid", TRADES)).toEqual({ key: "trades|BTC", trades: [tr(90000, 0.5, true), tr(90001, 0.25, false)] });
    expect(parsePush("hyperliquid", '{"channel":"trades","data":[]}')).toBeNull();
    expect(parsePush("binance", '{"e":"kline","k":{"t":5,"s":"X","i":"1m","o":"1","c":"2","h":"3","l":"0.5","v":"9","V":"4"}}')).toMatchObject({ bar: { b: 4 } });
  });
  it("reach only who asked for them", () => {
    let push: (t: string) => boolean = () => false;
    const line = new SharedLine("hyperliquid", (_s, topics, on) => {
      expect(JSON.parse(topics[0]).subscription).toEqual({ type: "trades", coin: "BTC" });
      push = on.message;
      return { stop: () => {}, restart: () => {}, send: () => {} };
    });
    const got: Trade[] = [];
    streamTrades("BTC", { trades: (l) => got.push(...l), state: () => {} }, line);
    push(TRADES);
    push(TRADES.replaceAll('"BTC"', '"ETH"'));
    expect(got).toHaveLength(2);
  });
});
