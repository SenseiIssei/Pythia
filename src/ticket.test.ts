import { describe, expect, it } from "vitest";
import { formFrom, marketIdFor, offerTicket, parseNumber, prefillFrom, stopPlace, takeTicket, toRequest, type HandStop } from "./ticket";
import type { Market } from "./types";

describe("parseNumber", () => {
  it("reads a point and a comma as the decimal sign", () => {
    expect(parseNumber("1234.5")).toBe(1234.5);
    expect(parseNumber(" 0,25 ")).toBe(0.25);
    expect(parseNumber("0,125")).toBe(0.125);
    expect(parseNumber("$20")).toBe(20);
  });

  it("refuses what could mean two amounts, and anything that is not a positive number", () => {
    for (const t of ["1,234", "12,000", "1.234,5", "1,234.5", "", ".", "0", "-5", "1e9", "abc", "Infinity"]) expect(parseNumber(t)).toBeNull();
  });
});

describe("toRequest", () => {
  const f = formFrom({ marketId: "crypto:BTC/USD", notional: 25 }, "paper");

  it("sends dollars or units, never both", () => {
    expect(toRequest(f)).toEqual({ request: { marketId: "crypto:BTC/USD", side: "buy", kind: "market", route: "paper", notional: 25 } });
    expect(toRequest({ ...f, unit: "qty", amount: "0.5" })).toEqual({
      request: { marketId: "crypto:BTC/USD", side: "buy", kind: "market", route: "paper", qty: 0.5 },
    });
  });

  it("names the field that cannot be read", () => {
    expect(toRequest({ ...f, amount: "1,234" })).toMatchObject({ field: "amount" });
    expect(toRequest({ ...f, kind: "limit" })).toMatchObject({ field: "price" });
    expect(toRequest({ ...f, stopLoss: "x" })).toMatchObject({ field: "stopLoss" });
    expect(toRequest({ ...f, marketId: "" })).toMatchObject({ field: "market" });
  });

  it("sells everything without an amount and leaves a buy's levels out of a sell", () => {
    expect(toRequest({ ...f, side: "sell", all: true, amount: "", stopLoss: "5" })).toEqual({
      request: { marketId: "crypto:BTC/USD", side: "sell", kind: "market", route: "paper" },
    });
    // "All" is a choice for a sell only.
    expect(toRequest({ ...f, all: true, amount: "" })).toMatchObject({ field: "amount" });
  });

  it("does not send a price that a market order would ignore", () => {
    expect(toRequest({ ...f, price: "100" })).not.toHaveProperty("request.price");
  });
});

it("finds the market of a chart pair", () => {
  const markets = [{ id: "crypto:BTC/USD", venue: "crypto", symbol: "BTC/USD" }] as Market[];
  expect(marketIdFor(markets, "btc", "USDT")).toBe("crypto:BTC/USD");
  expect(marketIdFor(markets, "BTC", "EUR")).toBeNull();
});

it("hands a prefill over once", () => {
  offerTicket({ marketId: "m" });
  expect(takeTicket()).toEqual({ marketId: "m" });
  expect(takeTicket()).toBeNull();
});

describe("prefillFrom", () => {
  it("opens a draft with practice money, whatever account the window was on", () => {
    const d = { id: "d1", createdMs: 1, client: "x", reason: "y", marketId: "crypto:BTC/USD", symbol: "BTC/USD", side: "buy", kind: "limit", notional: 50, price: 90, stopLoss: 80 } as const;
    // Even a field that has no business in a draft changes nothing.
    const f = formFrom(prefillFrom({ ...d, route: "live" } as typeof d), "live");
    expect(f).toMatchObject({ route: "paper", side: "buy", kind: "limit", amount: "50", unit: "usd", price: "90", stopLoss: "80", takeProfit: "" });
  });
});

describe("stopPlace", () => {
  const s: HandStop = { key: "hand|crypto:BTC/USD", price: 90, qty: 1, place: "exchange", untilClose: false };
  const say = (x: Partial<HandStop>) => stopPlace({ ...s, ...x }, String);

  it("only promises to work with Pythia closed when the stop is at the exchange", () => {
    expect(say({})).toMatch(/also works while Pythia is closed/);
    expect(say({ untilClose: true, limit: 85.5 })).toMatch(/until the end of the trading day.*down to 85.5/);
    for (const place of ["pythia", "moving", "unclear"] as const) expect(say({ place })).not.toMatch(/closed/);
  });

  it("says why Pythia has to watch it", () => {
    expect(say({ place: "pythia", note: "the exchange takes no order under about $5.00" })).toBe(
      "Pythia watches the stop at 90, only while it runs. The exchange takes no order under about $5.00.",
    );
  });
});
