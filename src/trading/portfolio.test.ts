import { beforeEach, describe, expect, it } from "vitest";
import type { WalletAccount } from "../types";
import { DAY, clearDays, coinOf, coinsIn, everyDay, firstDay, holdNow, loadDays, localDay, noteDay, whatItBrought, type DailyPrices } from "./portfolio";
import { parseRates } from "./portfolioPrices";
import type { RowKind, TaxRow } from "./taxFiles";

const D0 = 20_000;
const row = (d: number, kind: RowKind, got: number, gotCoin: string, gave: number, gaveCoin: string, more: Partial<TaxRow> = {}): TaxRow => ({ t: (D0 + d) * DAY + 3_600_000, kind, type: "", got, gotCoin, gave, gaveCoin, fee: 0, feeCoin: "", place: "A", id: "", ...more });
const prices = (days: number, of: Record<string, number[]>): DailyPrices => ({ first: D0, days, of: new Map(Object.entries(of).map(([c, l]) => [c, Float64Array.from({ length: days }, (_, i) => l[i] ?? NaN)])) });
const none = new Map<TaxRow, number>();

describe("what it brought", () => {
  it("counts a gain after the fee that is inside the amounts", () => {
    // 1000 in, 505 paid for 0.01 BTC with a fee of 5, price goes from 50,000 to 60,000.
    const rows = [row(0, "in", 1000, "USD", 0, ""), row(0, "trade", 0.01, "BTC", 505, "USD", { fee: 5, feeCoin: "USD" })];
    const b = whatItBrought(rows, none, prices(3, { BTC: [50_000, 55_000, 60_000] }), "USD");
    expect([b.paidIn, b.takenOut, b.now, b.costs]).toEqual([1000, 0, 1095, 5]);
    expect(b.result).toBeCloseTo(95, 9);
    expect([...b.value]).toEqual([995, 1045, 1095]);
    expect([...b.put]).toEqual([1000, 1000, 1000]);
    // 1000 / 50,000 = 0.02 BTC, worth 1200 at the end.
    expect(b.bitcoin).toBeCloseTo(200, 9);
  });

  it("uses the rate of each day for the person's own currency", () => {
    const rows = [row(0, "in", 100, "EUR", 0, ""), row(0, "trade", 110, "USDT", 100, "EUR"), row(2, "out", 0, "", 60, "USDT")];
    const b = whatItBrought(rows, none, prices(3, { BTC: [100, 100, 100], EUR: [1.1, 1.1, 1.2] }), "EUR");
    expect(b.paidIn).toBeCloseTo(100, 9);
    expect(b.takenOut).toBeCloseTo(50, 9);
    expect(b.now).toBeCloseTo(50 / 1.2, 9);
  });

  it("a transfer between own places is no payment, only what the network kept is a cost", () => {
    const buy = row(0, "in", 1, "ETH", 0, "");
    const out = row(1, "out", 0, "", 1, "ETH");
    const back = row(1, "in", 0.99, "ETH", 0, "", { place: "B" });
    const b = whatItBrought([buy, out, back], new Map([[out, 0.99], [back, 0.99]]), prices(2, { ETH: [2000, 2000], BTC: [1, 1] }), "USD");
    expect([b.paidIn, b.takenOut]).toEqual([2000, 0]);
    expect(b.costs).toBeCloseTo(20, 9);
    expect(b.result).toBeCloseTo(-20, 9);
  });

  it("names what has no sure price instead of counting it silently", () => {
    const rows = [
      row(0, "in", 300, "USD", 0, ""),
      row(0, "trade", 100, "TINY", 100, "USD"),
      row(0, "trade", 1, "SAME", 100, "USD"),
      row(0, "trade", 10, "GONE", 100, "USD"),
      row(1, "income", 5, "WHAT", 0, ""),
      row(2, "out", 0, "", 2, "SOL"),
      row(3, "unclear", 1, "X", 0, ""),
    ];
    const b = whatItBrought(rows, none, prices(12, { SAME: Array(12).fill(9000), GONE: [10, 8], SOL: Array(12).fill(50) }), "USD");
    expect([b.ownPrice, b.doubt, b.oldPrice, b.noPrice, b.missing, b.unclear]).toEqual([["TINY"], ["SAME"], ["GONE"], ["WHAT"], ["SOL"], 1]);
    // The missing 2 SOL came in and went out on the same day: no gain out of nothing.
    expect(b.paidIn).toBe(400);
    expect(b.takenOut).toBe(100);
    expect(b.bitcoin).toBeNull();
    expect(coinsIn(rows)).toEqual(["TINY", "SAME", "GONE", "WHAT", "SOL"]);
    expect(firstDay(rows)).toBe(D0);
  });

  it("gives no comparison when Bitcoin alone would have run out", () => {
    const rows = [row(0, "in", 100, "USD", 0, ""), row(1, "out", 0, "", 90, "USD")];
    expect(whatItBrought(rows, none, prices(2, { BTC: [100, 50] }), "USD").bitcoin).toBeNull();
  });
});

const account = (label: string, over: Partial<WalletAccount>): WalletAccount => ({ id: label, kind: "exchange", provider: label, label, connected: true, canTrade: false, balances: [], usdTotal: 0, ...over });
const bal = (asset: string, total: number, usdValue?: number) => ({ asset, free: total, total, usdValue });
const price = (c: string) => ({ BTC: 50_000, EUR: 1.1 })[c] ?? null;

describe("held now", () => {
  it("adds up one coin over all places under the exchanges' own names", () => {
    const now = holdNow(
      [
        account("Kraken", { balances: [bal("BTC.F", 0.1), bal("EUR", 1000, 1000)] }),
        account("Binance", { balances: [bal("LDBTC", 0.1), bal("USDT", 900, 900), bal("ODD", 5)] }),
        account("Alpaca", { kind: "broker", balances: [bal("USD", -500, -500), bal("AAPL", 2, 500), bal("BTC/USD", 0.1, 4999)] }),
        account("Paper", { kind: "broker", practice: true, balances: [bal("USD", 1e6, 1e6)] }),
        account("Bybit", { error: "no answer" }),
      ],
      price,
    );
    expect(now.holdings.map((h) => [h.name, h.usd])).toEqual([["BTC", 15_000], ["Cash", 1500], ["AAPL", 500], ["ODD", null]]);
    expect(now.holdings[0].places.map((p) => p.place)).toEqual(["Kraken", "Binance", "Alpaca"]);
    expect(now.usd).toBe(17_000);
    expect([now.unpriced, now.silent.length, now.practice.length, now.real]).toEqual([["ODD"], 1, 1, 4]);
  });

  it("leaves names alone that only look like an exchange's prefix", () => {
    expect(coinOf("LDO", { provider: "Binance", kind: "exchange" })).toBe("LDO");
    expect(coinOf("LDBTC", { provider: "OKX", kind: "exchange" })).toBe("LDBTC");
  });
});

describe("one value a day", () => {
  const mem = new Map<string, string>();
  beforeEach(() => {
    mem.clear();
    globalThis.localStorage = { getItem: (k: string) => mem.get(k) ?? null, setItem: (k: string, v: string) => void mem.set(k, v), removeItem: (k: string) => void mem.delete(k) } as unknown as Storage;
  });
  const now = (usd: number, over = {}) => ({ ...holdNow([account("K", { balances: [bal("USD", usd)] })], price), ...over });

  it("keeps the last look of a day and skips sums with holes", () => {
    const t = Date.UTC(2026, 5, 1, 12);
    noteDay(now(100), t);
    noteDay(now(120), t + 3_600_000);
    noteDay(now(130), t + 2 * DAY);
    noteDay(now(1, { unpriced: ["ODD"] }), t + 3 * DAY);
    noteDay(now(1, { silent: [account("K", {})] }), t + 3 * DAY);
    expect(loadDays()).toEqual([{ day: localDay(t), usd: 120 }, { day: localDay(t) + 2, usd: 130 }]);
    clearDays();
    expect(loadDays()).toEqual([]);
  });

  it("keeps a place for days without a look", () => {
    expect(everyDay([{ day: 5, usd: 1 }, { day: 8, usd: 4 }])).toEqual({ usd: [1, 1, 1, 4], looked: [true, false, false, true] });
    expect(everyDay([])).toEqual({ usd: [], looked: [] });
  });

  it("survives a broken entry", () => {
    mem.set("pythia.portfolio.days", '[[1,2],["x",3],[4]]');
    expect(loadDays()).toEqual([{ day: 1, usd: 2 }]);
    mem.set("pythia.portfolio.days", "{");
    expect(loadDays()).toEqual([]);
  });
});

it("reads the central bank's table as dollars for one unit", () => {
  const head = "KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\r\n";
  const line = (c: string, d: string, x: string) => `EXR.D.${c}.EUR.SP00.A,D,${c},EUR,SP00,A,${d},${x}\r\n`;
  const r = parseRates(head + line("GBP", "2026-12-23", "0.8") + line("GBP", "2026-12-22", "0.8") + line("USD", "2026-12-23", "1.2") + line("USD", "2026-12-22", "NaN"));
  const day = Date.UTC(2026, 11, 23) / DAY;
  expect([...r.get("EUR")!]).toEqual([[day, 1.2]]);
  expect(r.get("GBP")!.size).toBe(1);
  expect(r.get("GBP")!.get(day)).toBeCloseTo(1.5, 9);
});
