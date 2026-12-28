import { describe, expect, it, vi } from "vitest";
import {
  bookCurrency,
  formFrom,
  handBook,
  isHandBook,
  marketIdFor,
  offerTicket,
  parseNumber,
  prefillFrom,
  rememberCurrency,
  stopPlace,
  symbolCurrency,
  takeTicket,
  toRequest,
  type HandStop,
} from "./ticket";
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

describe("euros", () => {
  const f = { ...formFrom({ marketId: "crypto:BTC/USD" }, "demo"), amount: "25" };

  it("says euros in the request and says nothing for dollars", () => {
    expect(toRequest({ ...f, currency: "eur" })).toMatchObject({ request: { currency: "eur", notional: 25 } });
    expect(toRequest({ ...f, currency: "usd" })).not.toHaveProperty("request.currency");
    expect(parseNumber("€ 25,50")).toBe(25.5);
  });

  it("starts in the money used last, but never reads another page's dollars as euros", () => {
    const store = new Map<string, string>();
    vi.stubGlobal("localStorage", { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => store.set(k, v) });
    rememberCurrency("eur");
    expect(formFrom({ marketId: "crypto:BTC/USD" }, "demo").currency).toBe("eur");
    expect(formFrom({ marketId: "alpaca:AAPL" }, "demo").currency).toBe("usd");
    for (const p of [{ price: 90 }, { notional: 50 }, { stopLoss: 80 }, { takeProfit: 99 }]) {
      expect(formFrom({ marketId: "crypto:BTC/USD", ...p }, "demo").currency).toBe("usd");
    }
    expect(formFrom({ marketId: "crypto:BTC/USD", price: 90, currency: "eur" }, "demo").currency).toBe("eur");
    vi.unstubAllGlobals();
  });

  it("knows the books the engine keeps", () => {
    const books = (["paper", "demo", "live"] as const).flatMap((r) => [handBook(r, "usd"), handBook(r, "eur")]);
    expect(books).toEqual(["hand-paper", "hand-paper-eur", "hand-demo", "hand-demo-eur", "hand", "hand-eur"]);
    expect(books.every(isHandBook)).toBe(true);
    expect(isHandBook("autopilot-eur")).toBe(false);
    expect(books.map(bookCurrency)).toEqual(["usd", "eur", "usd", "eur", "usd", "eur"]);
    expect(bookCurrency("autopilot-eur")).toBe("usd");
    expect([symbolCurrency("BTC/EUR"), symbolCurrency("BTC/USD"), symbolCurrency("EURX/USD")]).toEqual(["eur", "usd", "usd"]);
  });
});

describe("prefillFrom", () => {
  it("opens a draft with practice money, whatever account the window was on", () => {
    const d = { id: "d1", createdMs: 1, client: "x", reason: "y", marketId: "crypto:BTC/USD", symbol: "BTC/USD", side: "buy", kind: "limit", notional: 50, price: 90, stopLoss: 80 } as const;
    // Even a field that has no business in a draft changes nothing.
    const f = formFrom(prefillFrom({ ...d, route: "live" } as typeof d), "live");
    expect(f).toMatchObject({ route: "paper", side: "buy", kind: "limit", amount: "50", unit: "money", currency: "usd", price: "90", stopLoss: "80", takeProfit: "" });
  });
});

describe("stopPlace", () => {
  const s: HandStop = { key: "hand|crypto:BTC/USD", price: 90, qty: 1, place: "exchange", untilClose: false };
  const say = (x: Partial<HandStop>) => stopPlace({ ...s, ...x }, String);

  it("only promises to work with Chartaurus closed when the stop is at the exchange", () => {
    expect(say({})).toMatch(/also works while Chartaurus is closed/);
    expect(say({ untilClose: true, limit: 85.5 })).toMatch(/until the end of the trading day.*down to 85.5/);
    for (const place of ["pythia", "moving", "unclear"] as const) expect(say({ place })).not.toMatch(/closed/);
  });

  it("says of the target what is true of it", () => {
    expect(say({ target: 120 })).toMatch(/stop at 90 and the target at 120 rest at the exchange together.*cancels the other/);
    expect(stopPlace(s, String, true)).toMatch(/Chartaurus watches the target, only while it runs/);
    expect(stopPlace({ ...s, target: 120 }, String, true)).not.toMatch(/watches/);
    expect(say({})).not.toMatch(/target/);
  });

  it("says why Chartaurus has to watch it", () => {
    expect(say({ place: "pythia", note: "the exchange takes no order under about $5.00" })).toBe(
      "Chartaurus watches the stop at 90, only while it runs. The exchange takes no order under about $5.00.",
    );
  });
});
