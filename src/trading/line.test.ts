import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { keepLine } from "./feeds";
import { LINGER_MS, SharedLine, parsePush, streamBars, streamDay } from "./line";

// Shapes as both exchanges sent them on 2026-12-24.
const BN_DAY = '{"e":"24hrMiniTicker","E":1798094243017,"s":"BTCUSDT","c":"47805.3","o":"47134.27","h":"47987.9","l":"46132.61","v":"19349.1","q":"910089319.4"}';
const HL_DAY = '{"channel":"activeAssetCtx","data":{"coin":"xyz:NVDA","ctx":{"funding":"0.00000625","openInterest":"2453821.1","prevDayPx":"100","dayNtlVlm":"157925570.3","markPx":"110"}}}';
const bnBar = (i: string, c: string) => `{"e":"kline","E":1,"s":"BTCUSDT","k":{"t":5,"T":6,"s":"BTCUSDT","i":"${i}","o":"1","c":"${c}","h":"3","l":"0.5","v":"9"}}`;

describe("messages on the shared line", () => {
  it("say which market and candle length they belong to", () => {
    expect(parsePush("binance", BN_DAY)).toEqual({ key: "day|BTCUSDT", day: { price: 47805.3, change: expect.closeTo(47805.3 / 47134.27 - 1, 12), high: 47987.9, low: 46132.61, volume: 910089319.4 } });
    expect(parsePush("hyperliquid", HL_DAY)).toEqual({ key: "day|xyz:NVDA", day: { price: 110, change: expect.closeTo(0.1, 12), volume: 157925570.3, funding: 0.00000625, open: expect.closeTo(2453821.1 * 110, 3) } });
    expect(parsePush("binance", bnBar("1h", "2"))).toEqual({ key: "bar|BTCUSDT|1h", last: 0, done: false, bar: { t: 5, o: 1, h: 3, l: 0.5, c: 2, v: 9 } });
    expect(parsePush("hyperliquid", '{"channel":"candle","data":{"t":5,"s":"xyz:NVDA","i":"5m","o":"1","c":"2","h":"3","l":"0.5","v":"9"}}')?.key).toBe("bar|xyz:NVDA|5m");
  });
  it("mean nothing when they are greetings, broken or without a price", () => {
    for (const t of ['{"result":null,"id":1}', "no json", '{"e":"24hrMiniTicker","s":"X","c":"0","o":"1"}', "null", "7"]) expect(parsePush("binance", t)).toBeNull();
    for (const t of ['{"channel":"pong"}', '{"channel":"subscriptionResponse","data":{"method":"subscribe"}}']) expect(parsePush("hyperliquid", t)).toBeNull();
  });
});

describe("the shared line", () => {
  beforeEach(() => void vi.useFakeTimers());
  afterEach(() => void vi.useRealTimers());
  function setup(source: "binance" | "hyperliquid") {
    const opened: { topics: readonly string[]; on: Parameters<typeof keepLine>[2]; sent: string[]; stopped: boolean }[] = [];
    const line = new SharedLine(source, (_s, topics, on) => {
      const l = { topics, on, sent: [] as string[], stopped: false };
      opened.push(l);
      return { stop: () => void (l.stopped = true), restart: () => {}, send: (t) => void l.sent.push(t) };
    });
    return { line, opened };
  }
  const BTC = { source: "binance", symbol: "BTCUSDT" } as const;
  const quiet = { state: () => {}, gap: () => {} };

  it("is opened once for all and closed with the last listener", () => {
    const { line, opened } = setup("binance");
    const five: number[] = [];
    const hour: number[] = [];
    const day: number[] = [];
    const a = streamBars(BTC, "5m", { ...quiet, bar: (b) => five.push(b.c) }, line);
    const b = streamBars(BTC, "1h", { ...quiet, bar: (x) => hour.push(x.c) }, line);
    const c = streamDay(BTC, (d) => day.push(d.price), line);
    expect(opened).toHaveLength(1);
    expect(opened[0].topics).toEqual(["btcusdt@kline_5m", "btcusdt@aggTrade", "btcusdt@kline_1h", "btcusdt@miniTicker"]);
    // Two lengths of one market must not mix.
    for (const t of [bnBar("5m", "1.5"), bnBar("1h", "2.5"), BN_DAY]) expect(opened[0].on.message(t)).toBe(true);
    expect([five, hour, day]).toEqual([[1.5], [2.5], [47805.3]]);
    a();
    a();
    b();
    expect(opened[0].stopped).toBe(false);
    expect(opened[0].topics).toEqual(["btcusdt@miniTicker"]);
    c();
    // Another candle length a moment later uses the same line.
    vi.advanceTimersByTime(LINGER_MS - 1);
    const d = streamBars(BTC, "1d", { ...quiet, bar: () => {} }, line);
    vi.advanceTimersByTime(LINGER_MS * 2);
    expect(opened[0].stopped).toBe(false);
    d();
    vi.advanceTimersByTime(LINGER_MS);
    expect(opened[0].stopped).toBe(true);
    streamDay(BTC, () => {}, line);
    expect(opened).toHaveLength(2);
  });

  it("shows a trade at once, over the candle that is running", () => {
    const { line, opened } = setup("binance");
    const seen: string[] = [];
    const end = streamBars(BTC, "1m", { ...quiet, bar: (b) => seen.push([b.t, b.o, b.h, b.l, b.c, b.v].join(" ")) }, line);
    const say = (t: string) => (opened[0].on.message(t), seen.splice(0));
    const trade = (p: string, last: number, t = 30_000) => `{"e":"aggTrade","E":1,"s":"BTCUSDT","a":1,"p":"${p}","q":"1","f":${last},"l":${last},"T":${t},"m":true,"M":true}`;
    const bar = (c: string, L: number, t = 0, x = false) => `{"e":"kline","E":1,"s":"BTCUSDT","k":{"t":${t},"T":${t + 59_999},"s":"BTCUSDT","i":"1m","x":${x},"L":${L},"o":"10","c":"${c}","h":"12","l":"9","v":"5"}}`;
    // Without a candle there is nothing to lay it over.
    expect(say(trade("11", 1))).toEqual([]);
    expect(say(bar("10", 2))).toEqual(["0 10 12 9 10 5"]);
    expect(say(trade("13", 3))).toEqual(["0 10 13 9 13 5"]);
    expect(say(trade("13", 4))).toEqual([]);
    // A candle written before that trade does not take it back, one after it does.
    expect(say(bar("10", 2))).toEqual(["0 10 13 9 13 5"]);
    expect(say(bar("11", 5))).toEqual(["0 10 12 9 11 5"]);
    // The next minute waits until this one is final, or its end would be lost.
    expect(say(trade("20", 6, 60_000))).toEqual([]);
    expect(say(bar("12", 5, 0, true))).toEqual(["0 10 12 9 12 5"]);
    expect(say(trade("21", 7, 60_100))).toEqual(["60000 21 21 21 21 0"]);
    expect(say(trade("22", 8, 60_200))).toEqual(["60000 21 22 21 22 0"]);
    expect(say(bar("14", 9, 60_000))).toEqual(["60000 10 12 9 14 5"]);
    // After a silent minute only the exchange knows what was between.
    expect(say(bar("14", 9, 60_000, true))).toEqual(["60000 10 12 9 14 5"]);
    expect(say(trade("30", 10, 180_000))).toEqual([]);
    expect(say(trade("8", 11, 59_999))).toEqual([]);
    end();
    expect(opened[0].topics).toEqual([]);
  });

  it("asks for a market once, and gives it up when the last one who wanted it leaves", () => {
    const { line, opened } = setup("hyperliquid");
    const nvda = { source: "hyperliquid", symbol: "xyz:NVDA" } as const;
    const keep = streamDay({ source: "hyperliquid", symbol: "BTC" }, () => {}, line);
    const a = streamDay(nvda, () => {}, line);
    const b = streamDay(nvda, () => {}, line);
    const sub = { type: "activeAssetCtx", coin: "xyz:NVDA" };
    expect(opened[0].sent.map((t) => JSON.parse(t))).toEqual([{ method: "subscribe", subscription: sub }]);
    a();
    expect(opened[0].sent).toHaveLength(1);
    b();
    expect(JSON.parse(opened[0].sent[1])).toEqual({ method: "unsubscribe", subscription: sub });
    keep();
  });

  it("tells a newcomer the state, and everyone when candles may be missing", () => {
    const { line, opened } = setup("binance");
    const states: string[] = [];
    let gaps = 0;
    streamDay(BTC, () => {}, line);
    opened[0].on.state("live");
    opened[0].on.open?.(false);
    streamBars(BTC, "1m", { bar: () => {}, state: (s) => states.push(s), gap: () => gaps++ }, line);
    opened[0].on.state("lost");
    opened[0].on.state("live");
    opened[0].on.open?.(true);
    expect(states).toEqual(["live", "lost", "live"]);
    expect(gaps).toBe(1);
  });
});
