import { describe, expect, it } from "vitest";
import { toCsv } from "./journal";
import { buildTrades, commaDecimals, currencyOf, datesOf, guessMapping, kindOf, readNumber, readSide, readTable, readTime, type ImportOptions } from "./journalImport";

const OPT: ImportOptions = { order: "dmy", utc: true, shorts: false, currency: "USD" };
const load = (text: string, o: Partial<ImportOptions> = {}) => {
  const t = readTable(text)!;
  const m = guessMapping(t.head);
  return { t, m, r: buildTrades(t, m, { ...OPT, ...o }) };
};

describe("cells", () => {
  it("numbers with units, signs and both decimal marks", () => {
    const en: [string, number, string][] = [["0.0005 BNB", 0.0005, "BNB"], ["0.5BTC", 0.5, "BTC"], ["$1,234.50", 1234.5, "$"], ["(12.5)", -12.5, ""], ["-3", -3, ""], ["\u22123.1", -3.1, ""], ["1e-7", 1e-7, ""], ["-$4.20", -4.2, "-$"], [".5", 0.5, ""]];
    for (const [s, x, unit] of en) {
      const r = readNumber(s, false);
      expect([s, r.x]).toEqual([s, x]);
      if (unit !== "-$") expect(r.unit).toBe(unit);
    }
    expect(readNumber("1.234,56 €", true)).toEqual({ x: 1234.56, unit: "€" });
    for (const s of ["", "abc", "-"]) expect(readNumber(s, false).x).toBeNaN();
  });
  it("the decimal mark is read off the numbers, then off the separator", () => {
    expect(commaDecimals(["1,234", "12,5"], ",")).toBe(true);
    expect(commaDecimals(["1,234", "1,234.5"], ";")).toBe(false);
    expect(commaDecimals(["1,234"], ",")).toBe(false);
    expect(commaDecimals(["1,234"], ";")).toBe(true);
  });
  it("dates in the usual spellings", () => {
    const t = Date.UTC(2026, 11, 3, 14, 30, 5);
    for (const s of ["2026-12-03 14:30:05", "2026-12-03T14:30:05Z", "2026-12-03T15:30:05+01:00", "03.12.2026 14:30:05", "03/12/2026, 14:30:05", "03/12/2026 02:30:05 PM", "2026-12-03 14:30:05 UTC", String(t), String(t / 1000)]) expect([s, readTime(s, "dmy", true)]).toEqual([s, t]);
    expect(readTime("12/03/2026 - 14:30:05", "mdy", true)).toBe(t);
    expect(readTime("2026-12-03 14:30:05.2500", "dmy", true)).toBe(t + 250);
    expect(readTime("2026-12-03 14:30", "dmy", false)).toBe(new Date(2026, 11, 3, 14, 30).getTime());
    for (const s of ["", "31/02/2026", "2026-13-01", "soon"]) expect(readTime(s, "dmy", true)).toBeNaN();
  });
  it("sides, also the words of perps", () => {
    const sign = (s: string) => readSide(s).sign;
    expect(["buy", "BUY", "B", "Open Long", "Close Short", "Short > Long", "Kauf"].map(sign)).toEqual([1, 1, 1, 1, 1, 1, 1]);
    expect(["sell", "A", "S", "Close Long", "Open Short", "Long > Short", "Verkauf"].map(sign)).toEqual([-1, -1, -1, -1, -1, -1, -1]);
    expect(["deposit", "bonus", "dividend", "settlement", ""].map(sign)).toEqual([0, 0, 0, 0, 0]);
    expect(readSide("Open Short").short).toBe(true);
  });
  it("the currency a market is priced in", () => {
    expect(["BTC/EUR", "SOLUSDT", "BTC-USD", "ETHBTC", "XXBTZUSD", "NVDA", "BTC", "BRK/B", "EUR"].map(currencyOf)).toEqual(["EUR", "USD", "USD", "BTC", "USD", null, null, null, null]);
  });
});

describe("a file of buys and sells", () => {
  it("is put together from flat to flat, costs and part sales included", () => {
    const { m, r } = load(`"txid","ordertxid","pair","time","type","ordertype","price","cost","fee","vol"
1,a,SOLUSD,2026-12-01 10:00:00.1234,buy,limit,100,200,1,2
2,b,SOLUSD,2026-12-01 10:05:00.0000,buy,limit,110,220,1,2
3,c,SOLUSD,2026-12-01 11:00:00.0000,sell,limit,120,120,0.5,1
4,d,SOLUSD,2026-12-01 12:00:00.0000,sell,market,90,270,1.5,3
5,e,ETHUSD,2026-12-01 12:00:00.0000,buy,market,90,270,1.5,3
6,f,ADAUSD,2026-12-01 12:00:00.0000,sell,market,1,2,0,3`);
    expect(kindOf(m)).toBe("fills");
    expect(r).toMatchObject({ skipped: 0, open: 1, unmatched: 1, feesUnknown: 0 });
    expect(r.trades).toHaveLength(1);
    expect(r.trades[0]).toMatchObject({ market: "SOLUSD", cur: "USD", side: "long", qty: 4, entry: 105, exit: 97.5, gross: -30, costs: 4, net: -34, entryT: Date.UTC(2026, 11, 1, 10, 0, 0, 123), exitT: Date.UTC(2026, 11, 1, 12) });
  });

  it("with units in the cells, the newest first, and dust from a fee taken in the coin", () => {
    const { r } = load(`Date(UTC),Pair,Side,Price,Executed,Amount,Fee
2026-12-02 11:00:00,BTCUSDT,SELL,110,0.999BTC,109.89USDT,0.11USDT
2026-12-02 10:30:00,BTCUSDT,BUY,100,1BTC,100USDT,0.001BTC
2026-12-02 09:00:00,ETHUSDT,SELL,50,1ETH,50USDT,0.0001BNB
2026-12-02 08:00:00,ETHUSDT,BUY,40,1ETH,40USDT,0.0001BNB`);
    expect(r).toMatchObject({ open: 0, unmatched: 0, feesUnknown: 2 });
    expect(r.trades.map((t) => [t.market, t.qty, t.gross, t.costs].map((x) => (typeof x === "number" ? Number(x.toFixed(6)) : x)))).toEqual([["ETHUSDT", 1, 10, 0], ["BTCUSDT", 0.999, 9.99, 0.21]]);
  });

  it("knows shorts by their words, and a turn from long to short in one order", () => {
    const { r } = load(`time,coin,dir,px,sz,ntl,fee,closedPnl
12/15/2026 - 10:00:00,xyz:NVDA,Open Long,100,1,100,0.1,0
12/15/2026 - 11:00:00,xyz:NVDA,Long > Short,110,3,330,0.3,10
12/15/2026 - 12:00:00,xyz:NVDA,Close Short,105,2,210,0.2,10`, { order: "mdy" });
    expect(r.trades.map((t) => [t.side, t.qty, t.gross, Number(t.costs.toFixed(6))])).toEqual([["long", 1, 10, 0.2], ["short", 2, 10, 0.4]]);
  });

  it("opens a short on a plain sale only when told so", () => {
    const csv = "time;symbol;side;price;qty\n2026-12-01 10:00;ABC;sell;10,5;2\n2026-12-01 11:00;ABC;buy;10,0;2";
    expect(load(csv).r).toMatchObject({ trades: [], unmatched: 1, open: 1 });
    expect(load(csv, { shorts: true, currency: "EUR" }).r.trades).toMatchObject([{ side: "short", gross: 1, cur: "EUR" }]);
  });

  it("skips other rows, finds the header below a preamble and settles day and month", () => {
    const { t, m, r } = load(`Account statement\nCreated,2026-12-20\nDate;Symbol;Type;Price;Quantity\n`.replace(/;/g, ",") + "05/12/2026 10:00,ABC,Buy,10,1\n06/12/2026 10:00,ABC,Dividend,1,1\n25/12/2026 10:00,ABC,Sell,12,1\n,,,,\n");
    expect(t.head[0]).toBe("Date");
    expect(datesOf(t, m)).toEqual({ slash: true, order: "dmy" });
    expect(r).toMatchObject({ skipped: 1, trades: [{ net: 2 }] });
  });
});

describe("a file of finished trades", () => {
  it("comes back out of our own file as it was", () => {
    const { r } = load(`market,currency,side,quantity,entry time,entry price,exit time,exit price,costs,risk,setup,mistakes,note
DAX,EUR,short,2,2026-12-01T10:00:00Z,100,2026-12-01T10:20:00Z,90,1.5,10,Range,"No plan; Too big","He said ""no"",
twice"`);
    expect(r.trades).toMatchObject([{ cur: "EUR", side: "short", gross: 20, costs: 1.5, net: 18.5, risk: 10, setup: "Range", mistakes: ["No plan", "Too big"], note: 'He said "no",\ntwice' }]);
    const again = load(toCsv(r.trades)).r.trades;
    expect(again).toEqual(r.trades);
    // Practice stays practice, under its own name.
    const practice = r.trades.map((t) => ({ ...t, id: "p17", book: "practice" as const, costs: 1.8050000000000002, net: 18.195 }));
    expect(toCsv(practice)).toContain(",1.805,");
    expect(load(toCsv(practice)).r.trades).toMatchObject([{ id: "p17", book: "practice" }]);
  });

  it("gives the same trades the same names, and two equal ones two", () => {
    const row = "ABC,long,1,2026-12-01 10:00,10,2026-12-01 11:00,11";
    const csv = `symbol,side,qty,entry time,entry price,exit time,exit price\n${row}\n${row}`;
    const ids = load(csv).r.trades.map((t) => t.id);
    expect(new Set(ids).size).toBe(2);
    expect(load(csv).r.trades.map((t) => t.id)).toEqual(ids);
  });
});

describe("a file that is no table", () => {
  it("is refused, or left to the person when only the names are unknown", () => {
    expect(readTable("")).toBeNull();
    expect(readTable("hello\nworld")).toBeNull();
    const t = readTable("a;b;c;d;e\n1;2;3;4;5")!;
    expect(t.head).toHaveLength(5);
    expect(buildTrades(t, guessMapping(t.head), OPT).trades).toEqual([]);
  });
});
