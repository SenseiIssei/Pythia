import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Bar } from "./bars";
import { marketLabel, parseMarketKey } from "./feeds";
import { streamBook } from "./book";
import { StockLine, foldTick, searchStocks, streamStockBars, type StockEvent } from "./stocks";

const MIN = 60_000;
const T0 = Date.UTC(2026, 11, 24, 15, 0);

describe("a trade folded into the candle", () => {
  const bar: Bar = { t: T0, o: 10, h: 11, l: 9, c: 10.5, v: 100 };
  it("moves close, high, low and volume within its minute", () => {
    expect(foldTick(bar, T0 + 30_000, 12, 5, MIN)).toEqual({ t: T0, o: 10, h: 12, l: 9, c: 12, v: 105 });
    expect(foldTick(bar, T0 + 59_999, 8, 1, MIN)).toEqual({ t: T0, o: 10, h: 11, l: 8, c: 8, v: 101 });
  });
  it("starts a new candle in the next minute and drops an older one", () => {
    expect(foldTick(bar, T0 + MIN + 1, 13, 2, MIN)).toEqual({ t: T0 + MIN, o: 13, h: 13, l: 13, c: 13, v: 2 });
    expect(foldTick(bar, T0 - 1, 13, 2, MIN)).toBeNull();
    expect(foldTick(null, T0 + 5, 13, 2, MIN)).toEqual({ t: T0, o: 13, h: 13, l: 13, c: 13, v: 2 });
  });
});

describe("US shares as a chart source", () => {
  it("reads a saved market key and names it by its symbol", () => {
    expect(parseMarketKey("alpaca:AAPL")).toEqual({ source: "alpaca", symbol: "AAPL" });
    expect(parseMarketKey("alpaca:BRK.B")).toEqual({ source: "alpaca", symbol: "BRK.B" });
    expect(marketLabel({ source: "alpaca", symbol: "AAPL" })).toBe("AAPL");
  });
  it("shows no order book, which IEX alone would show far too thin", () => {
    const problem = vi.fn();
    streamBook({ source: "alpaca", symbol: "AAPL" }, "fine", 20, { change: vi.fn(), state: vi.fn(), problem });
    expect(String(problem.mock.calls[0][0])).toContain("No order book");
  });
  it("does not ask the core for an empty search", async () => {
    expect(await searchStocks("  ")).toEqual([]);
  });
});

function nativeLine() {
  const asked: string[][] = [];
  let emit: ((e: { payload: StockEvent }) => void) | null = null;
  const line = new StockLine(() => "native", {
    invoke: async (_cmd, args) => {
      asked.push(args.symbols as string[]);
    },
    listen: async (_event, cb) => {
      emit = cb;
      return () => (emit = null);
    },
  });
  return { line, asked, send: (ev: StockEvent) => emit?.({ payload: ev }), listening: () => emit != null };
}

describe("one line for every chart of the page", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("asks the core once per set of shares and hands each trade to its share", async () => {
    const { line, asked, send } = nativeLine();
    const a: StockEvent[] = [];
    const b: StockEvent[] = [];
    const endA = line.add("AAPL", (e) => a.push(e));
    line.add("AAPL", () => {});
    line.add("MSFT", (e) => b.push(e));
    await Promise.resolve();
    expect(asked).toEqual([["AAPL"], ["AAPL", "MSFT"]]);
    send({ kind: "tick", symbol: "MSFT", t: T0, p: 400, s: 1 });
    send({ kind: "state", state: "live", note: null });
    expect(a.map((e) => e.kind)).toEqual(["state", "state"]);
    expect(b.map((e) => e.kind)).toEqual(["state", "tick", "state"]);
    // One of two AAPL charts going changes nothing.
    endA();
    vi.advanceTimersByTime(2500);
    expect(asked.length).toBe(2);
  });

  it("lets a share go a moment after its last chart closes, and stops listening when none is left", async () => {
    const { line, asked, listening } = nativeLine();
    const end = line.add("AAPL", () => {});
    await Promise.resolve();
    expect(listening()).toBe(true);
    end();
    vi.advanceTimersByTime(1000);
    expect(asked).toEqual([["AAPL"]]);
    // Coming back within the moment keeps the line as it is.
    const again = line.add("AAPL", () => {});
    vi.advanceTimersByTime(3000);
    expect(asked).toEqual([["AAPL"]]);
    again();
    vi.advanceTimersByTime(2500);
    expect(asked).toEqual([["AAPL"], []]);
    expect(listening()).toBe(false);
  });

  it("says why without the desktop app or a backend", () => {
    const line = new StockLine(() => "none");
    const got: StockEvent[] = [];
    line.add("AAPL", (e) => got.push(e));
    expect(got.at(-1)).toMatchObject({ kind: "state", state: "lost" });
  });
});

describe("the live candle of a share", () => {
  it("keeps trades that come before the newest candle is read and folds them in after", async () => {
    const { line, send } = nativeLine();
    let done: (b: Bar[]) => void = () => {};
    const read = vi.fn(() => new Promise<Bar[]>((r) => (done = r)));
    const bars: Bar[] = [];
    streamStockBars("AAPL", "1m", MIN, { bar: (b) => bars.push(b), state: () => {}, gap: () => {} }, read, line);
    await Promise.resolve();
    send({ kind: "tick", symbol: "AAPL", t: T0 + 1000, p: 12, s: 3 });
    expect(bars).toEqual([]);
    done([{ t: T0, o: 10, h: 11, l: 9, c: 10, v: 50 }]);
    await Promise.resolve();
    expect(bars).toEqual([{ t: T0, o: 10, h: 12, l: 9, c: 12, v: 53 }]);
    send({ kind: "tick", symbol: "AAPL", t: T0 + MIN, p: 11, s: 1 });
    expect(bars.at(-1)).toEqual({ t: T0 + MIN, o: 11, h: 11, l: 11, c: 11, v: 1 });
    expect(read).toHaveBeenCalledWith("AAPL", "1m", null, 2);
  });

  it("folds the early trades in when the newest candle cannot be read, and keeps none back", async () => {
    const { line, send } = nativeLine();
    let fail: (e: Error) => void = () => {};
    const read = vi.fn(() => new Promise<Bar[]>((_, r) => (fail = r)));
    const bars: Bar[] = [];
    streamStockBars("AAPL", "1m", MIN, { bar: (b) => bars.push(b), state: () => {}, gap: () => {} }, read, line);
    await Promise.resolve();
    send({ kind: "tick", symbol: "AAPL", t: T0 + 1000, p: 12, s: 3 });
    send({ kind: "tick", symbol: "AAPL", t: T0 + 2000, p: 11, s: 2 });
    expect(bars).toEqual([]);
    fail(new Error("offline"));
    await Promise.resolve();
    await Promise.resolve();
    expect(bars.at(-1)).toEqual({ t: T0, o: 12, h: 12, l: 11, c: 11, v: 5 });
    const n = bars.length;
    send({ kind: "tick", symbol: "AAPL", t: T0 + 3000, p: 13, s: 1 });
    expect(bars.length).toBe(n + 1);
    expect(bars.at(-1)).toEqual({ t: T0, o: 12, h: 13, l: 11, c: 13, v: 6 });
  });

  it("reads what was missed after the line came back", async () => {
    const { line, send } = nativeLine();
    const read = vi.fn(async () => [] as Bar[]);
    const gap = vi.fn();
    streamStockBars("AAPL", "5m", 5 * MIN, { bar: () => {}, state: () => {}, gap }, read, line);
    await Promise.resolve();
    send({ kind: "state", state: "live", note: null });
    expect(gap).not.toHaveBeenCalled();
    send({ kind: "state", state: "lost", note: null });
    send({ kind: "state", state: "live", note: null });
    expect(gap).toHaveBeenCalledTimes(1);
    expect(read).toHaveBeenCalledTimes(2);
  });
});
