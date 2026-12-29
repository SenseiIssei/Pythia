import { describe, expect, it } from "vitest";
import { NO_HAND, type HandStatus } from "../ticket";
import type { Market, PositionView } from "../types";
import { apartBps, movedLevels, ownCurrency, ownLines, resultOf, sameLines, tradedAs } from "./ownLines";

const ID = "crypto:BTC/USD";
const markets = [{ id: ID, venue: "crypto", symbol: "BTC/USD" }] as unknown as Market[];
const pos = (book: string, over: Partial<PositionView> = {}) =>
  ({ key: `${book}|${ID}`, book, marketId: ID, venue: "crypto", symbol: "BTC/USD", qty: 0.5, avgPrice: 100, lastPrice: 110, unrealized: 5, live: book.startsWith("hand") && !book.includes("-"), demo: book.includes("demo"), side: "buy", ...over }) as unknown as PositionView;

const hand = (over: Partial<HandStatus> = {}): HandStatus => ({ ...NO_HAND, ...over });

describe("which market a chart trades", () => {
  it("is the dollar pair of the coin, never a perp or a pair in another coin", () => {
    expect(tradedAs({ source: "binance", symbol: "BTCUSDT" }, markets)).toBe(ID);
    expect(tradedAs({ source: "binance", symbol: "BTCEUR" }, markets)).toBeNull();
    expect(tradedAs({ source: "hyperliquid", symbol: "BTC" }, markets)).toBeNull();
    expect(tradedAs({ source: "binance", symbol: "XYZUSDT" }, markets)).toBeNull();
  });
});

describe("own lines", () => {
  it("show what was paid, the stop and the target of the chosen account only", () => {
    const h = hand({ levels: [{ key: `hand|${ID}`, stopLoss: 90, takeProfit: 130 }, { key: `hand-paper|${ID}`, stopLoss: 80, takeProfit: 0 }] });
    const all = [pos("hand"), pos("hand-paper", { avgPrice: 105 }), pos("autopilot-1", { avgPrice: 50 })];
    const live = ownLines(ID, "live", all, h);
    expect(live.map((l) => [l.kind, l.price])).toEqual([["position", 100], ["stop", 90], ["target", 130]]);
    // Paper has no target: no line at 0.
    expect(ownLines(ID, "paper", all, h).map((l) => [l.kind, l.price])).toEqual([["position", 105], ["stop", 80]]);
    expect(ownLines(ID, "demo", all, h)).toEqual([]);
    expect(ownLines(null, "live", all, h)).toEqual([]);
    // Only the stop and the target can be dragged.
    expect(live.map((l) => !!l.key)).toEqual([false, true, true]);
  });

  it("say where a real stop is, because only one at the exchange works while Chartaurus is closed", () => {
    const key = `hand|${ID}`;
    const h = hand({ levels: [{ key, stopLoss: 90, takeProfit: 130 }], stops: [{ key, price: 90, qty: 0.5, place: "exchange", untilClose: false }] });
    expect(ownLines(ID, "live", [pos("hand")], h).map((l) => l.label)).toEqual(["0.5 held  +$5.00", "Stop, at the exchange", "Target, in Chartaurus"]);
  });

  it("move euro prices to where they are on a dollar chart, and show nothing while the rate is missing", () => {
    const key = `hand-eur|${ID}`;
    const h = hand({ levels: [{ key, stopLoss: 80, takeProfit: 0 }], euro: { rate: 1.1, atMs: 1, paid: { [key]: 90 } } });
    const p = pos("hand-eur");
    const l = ownLines(ID, "live", [p], h);
    expect(l[0].price).toBeCloseTo(99);
    expect(l[1].price).toBeCloseTo(88);
    expect(l[0].label).toContain("\u20ac");
    expect(resultOf(p, h)!.gain).toBeCloseTo((100 - 90) * 0.5);
    expect(ownLines(ID, "live", [p], hand())).toEqual([]);
    expect(ownCurrency(ID, "live", [p], h)).toBe("eur");
  });

  it("show orders at the exchange with what is left of them, and orders that wait in Chartaurus", () => {
    const h = hand({
      resting: [
        { id: "a", marketId: ID, symbol: "BTC/USD", side: "buy", route: "live", qty: 1, filledQty: 0.25, limit: 95, goodUntilMs: 0, cancelling: false, unclear: false },
        { id: "b", marketId: ID, symbol: "BTC/USD", side: "sell", route: "demo", qty: 1, filledQty: 0, limit: 120, goodUntilMs: 0, cancelling: false, unclear: false },
      ],
      held: [{ id: "c", createdMs: 0, symbol: "BTC/USD", qty: 2, request: { marketId: ID, side: "buy", kind: "stop", route: "live", price: 115 } }],
    });
    expect(ownLines(ID, "live", [], h).map((l) => [l.label, l.price, l.key])).toEqual([["Buy limit 0.75", 95, undefined], ["Buy stop 2", 115, undefined]]);
  });

  it("are only sent on when something changed", () => {
    const h = hand();
    expect(sameLines(ownLines(ID, "live", [pos("hand")], h), ownLines(ID, "live", [pos("hand")], h))).toBe(true);
    expect(sameLines(ownLines(ID, "live", [pos("hand")], h), ownLines(ID, "live", [pos("hand", { lastPrice: 111 })], h))).toBe(false);
  });
});

describe("several targets", () => {
  const key = `hand|${ID}`;
  const targets = [{ price: 120, pct: 30 }, { price: 140, pct: 70 }];
  const h = hand({ levels: [{ key, stopLoss: 90, takeProfit: 0, targets }] });
  const lines = ownLines(ID, "live", [pos("hand")], h).filter((l) => l.kind === "target");
  it("are a line each, with their share", () => {
    expect(lines.map((l) => [l.price, l.label])).toEqual([[120, "Target 1, 30 %, in Chartaurus"], [140, "Target 2, 70 %, in Chartaurus"]]);
  });
  it("move one at a time", () => {
    expect(movedLevels({ line: lines[1], price: 150 }, h, 1)).toEqual({ levels: { stopLoss: 90, targets: [targets[0], { price: 150, pct: 70 }] }, at: 150, was: 140, targets: 2 });
  });
  it("stay when the stop moves", () => {
    const stop = ownLines(ID, "live", [pos("hand")], h).find((l) => l.kind === "stop")!;
    expect(movedLevels({ line: stop, price: 95 }, h, 1)!.levels).toEqual({ stopLoss: 95, keepTargets: true });
  });
  it("one that was reached during the drag is not mistaken for the next", () => {
    const later = hand({ levels: [{ key, stopLoss: 90, takeProfit: 0, targets: [{ price: 140, pct: 60 }] }] });
    expect(movedLevels({ line: lines[0], price: 125 }, later, 1)).toBeNull();
  });
});

describe("a dropped line", () => {
  const key = `hand|${ID}`;
  const line = { id: `s:${key}`, kind: "stop" as const, price: 90, label: "Stop", key };
  it("keeps the other level as it is now, not as it was", () => {
    const h = hand({ levels: [{ key, stopLoss: 90, takeProfit: 140 }] });
    expect(movedLevels({ line, price: 95 }, h, 1)).toEqual({ levels: { stopLoss: 95, takeProfit: 140 }, at: 95, was: 90, targets: 1 });
    expect(movedLevels({ line: { ...line, kind: "target" }, price: 150 }, h, 1)).toEqual({ levels: { stopLoss: 90, takeProfit: 150 }, at: 150, was: 140, targets: 1 });
  });
  it("never turns a missing target into one at 0", () => {
    expect(movedLevels({ line, price: 95 }, hand({ levels: [{ key, stopLoss: 90, takeProfit: 0 }] }), 1)!.levels.takeProfit).toBeUndefined();
  });
  it("is in the money of the position", () => {
    expect(movedLevels({ line, price: 99 }, hand({ levels: [{ key, stopLoss: 80, takeProfit: 0 }] }), 1.1)!.levels.stopLoss).toBeCloseTo(90);
  });
  it("means nothing without the position, the rate or a price", () => {
    const h = hand({ levels: [{ key, stopLoss: 90, takeProfit: 0 }] });
    expect(movedLevels({ line, price: 95 }, hand(), 1)).toBeNull();
    expect(movedLevels({ line, price: 95 }, h, 0)).toBeNull();
    expect(movedLevels({ line, price: 0 }, h, 1)).toBeNull();
  });
});

it("the distance to the own exchange is in hundredths of a percent", () => {
  expect(apartBps(100, 100.1)).toBeCloseTo(10);
  expect(apartBps(100, 99.9)).toBeCloseTo(-10);
  expect(apartBps(0, 100)).toBeNull();
});
