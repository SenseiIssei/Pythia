import { describe, expect, it } from "vitest";
import { checkFiles, fromClock, toTaxCsv } from "./taxCheck";
import { FileProblem, krakenCoin, readTaxFile, splitPair, type TaxRow } from "./taxFiles";

const T = (s: string) => Date.parse(`${s}Z`);
/** The parts of a row that say something. */
const short = (r: TaxRow) => [r.kind, r.type, r.got || "", r.gotCoin, r.gave || "", r.gaveCoin, r.fee || "", r.feeCoin].join(" ").replace(/ +/g, " ").trim();
const read = (text: string, name = "file.csv") => readTaxFile(name, text);
const near = (x: number) => Number(x.toPrecision(12));

const BINANCE = `"User_ID","UTC_Time","Account","Operation","Coin","Change","Remark"
1,2026-01-01 10:00:00,Spot,Deposit,EUR,1000,""
1,2026-01-02 10:00:00,Spot,Transaction Buy,BTC,0.01,""
1,2026-01-02 10:00:00,Spot,Transaction Spend,EUR,-500,""
1,2026-01-02 10:00:00,Spot,Transaction Fee,BTC,-0.00001,""
1,2026-01-03 10:00:00,Spot,Transaction Sold,BTC,-0.004,""
1,2026-01-03 10:00:01,Spot,Transaction Revenue,EUR,220,""
1,2026-01-03 10:00:01,Spot,Transaction Fee,BNB,-0.0003,""
1,2026-01-04 10:00:00,Spot,Simple Earn Flexible Subscription,BTC,-0.002,""
1,2026-01-05 10:00:00,Earn,Simple Earn Flexible Interest,BTC,0.0000001,""
1,2026-01-06 10:00:00,Spot,Binance Convert,EUR,-100,""
1,2026-01-06 10:00:00,Spot,Binance Convert,SOL,1,""
1,2026-01-07 10:00:00,Spot,Buy,SOL,1,""
1,2026-01-07 10:00:00,Spot,Buy,ADA,10,""
1,2026-01-07 10:00:00,Spot,Transaction Related,EUR,-120,""
1,2026-01-08 10:00:00,Spot,Something New,SOL,-0.5,""
1,2026-01-08 10:00:00,USD-M Futures,Realized Profit and Loss,USDT,-3,""
1,2026-01-09 10:00:00,Spot,Withdraw,BTC,-0.005,"Withdraw fee is included"
broken,line`;

describe("Binance", () => {
  const f = read(BINANCE);
  it("puts the single rows of an order together, the fee inside the amounts", () => {
    expect(f.format).toBe("Binance statement");
    expect(f.rows.map(short)).toEqual([
      "in Deposit 1000 EUR",
      "trade Trade 0.00999 BTC 500 EUR 0.00001 BTC",
      "trade Trade 220 EUR 0.004 BTC",
      "fee Other Fee 0.0003 BNB",
      "income Interest Income 1e-7 BTC",
      "trade Trade 1 SOL 100 EUR",
      "unclear Several trades in the same second 1 SOL",
      "unclear Several trades in the same second 10 ADA",
      "unclear Several trades in the same second 120 EUR",
      "unclear Something New 0.5 SOL",
      "unclear USD-M Futures: Realized Profit and Loss 3 USDT",
      "out Withdrawal 0.005 BTC",
    ]);
    expect(f.unreadable).toBe(1);
    expect(f.inside).toEqual({ "Simple Earn Flexible Subscription": 1 });
  });
  it("reads the newer spelling with a two digit year, newest row first", () => {
    const g = read(`\ufeffUser ID,Time,Account,Operation,Coin,Change,Remark\n1,26-01-03 10:00:00,Spot,Transaction Buy,ETH,1,\n1,26-01-03 10:00:00,Spot,Transaction Spend,USDT,-3000,\n1,26-01-02 10:00:00,Spot,Deposit,USDT,3000,`);
    expect(g.rows.map((r) => r.t)).toEqual([T("2026-01-02T10:00:00"), T("2026-01-03T10:00:00")]);
    expect(short(g.rows[1])).toBe("trade Trade 1 ETH 3000 USDT");
  });
  it("two orders in neighbouring seconds stay two orders", () => {
    const g = read(`UTC_Time,Account,Operation,Coin,Change,Remark\n2026-01-03 10:00:00,Spot,Buy,ETH,1,\n2026-01-03 10:00:00,Spot,Transaction Related,EUR,-10,\n2026-01-03 10:00:01,Spot,Buy,ETH,2,\n2026-01-03 10:00:01,Spot,Transaction Related,EUR,-20,`);
    expect(g.rows.map(short)).toEqual(["trade Trade 1 ETH 10 EUR", "trade Trade 2 ETH 20 EUR"]);
  });
  it("the list of trades, also for coins that begin with a digit, and another time zone", () => {
    const g = read(`"Date(UTC+2)","Pair","Side","Price","Executed","Amount","Fee"\n"2026-01-02 10:00:00","1INCHUSDT","BUY","0.5","101INCH","5USDT","0.0101INCH"\n"2026-01-02 11:00:00","BTCEUR","SELL","50,000","0.01BTC","500EUR","0.5EUR"`);
    expect(g.rows[0].t).toBe(T("2026-01-02T08:00:00"));
    expect(short(g.rows[0])).toContain("5 USDT");
    expect(near(g.rows[0].got)).toBe(9.99);
    expect(short(g.rows[1])).toBe("trade Trade 499.5 EUR 0.01 BTC 0.5 EUR");
  });
});

const KRAKEN_HEAD = `"txid","refid","time","type","subtype","aclass","asset","wallet","amount","fee","balance"`;
const KRAKEN = `${KRAKEN_HEAD}
"","D1","2026-01-01 09:00:00","deposit","","currency","ZEUR","spot / main","1000","0",""
"L1","D1","2026-01-01 09:05:00","deposit","","currency","ZEUR","spot / main","1000","0","1000"
"L2","T1","2026-01-02 09:00:00","trade","tradespot","currency","ZEUR","spot / main","-500","1.3","498.7"
"L3","T1","2026-01-02 09:00:00","trade","tradespot","currency","XXBT","spot / main","0.01","0","0.01"
"L4","S1","2026-01-03 09:00:00","staking","","currency","DOT28.S","spot / main","0.1","0.01","5.09"
"L5","E1","2026-01-04 09:00:00","earn","allocation","currency","XXBT","spot / main","-0.002","0","0.008"
"L6","W1","2026-01-05 09:00:00","withdrawal","","currency","XXBT","spot / main","-0.001","0.0001","0.0049"
"L7","M1","2026-01-06 09:00:00","margin","","currency","ZEUR","spot / main","-5","1","492.7"`;

describe("Kraken", () => {
  const f = read(KRAKEN);
  it("joins both halves by their number and skips announcements", () => {
    expect(f.rows.map(short)).toEqual([
      "in Deposit 1000 EUR",
      "trade Trade 0.01 BTC 501.3 EUR 1.3 EUR",
      "income Staking 0.09000000000000001 DOT",
      "out Withdrawal 0.0011 BTC 0.0001 BTC",
      "unclear margin 6 EUR",
    ]);
    expect(f.inside).toEqual({ "earn, allocation": 1 });
  });
  it("its running balances prove what is missing", () => {
    const c = checkFiles([f]);
    // DOT was there before the first row; between L5 and L6 0.002 BTC went away without a row.
    expect(c.jumps.map((j) => [j.coin, j.start])).toEqual([["DOT", true], ["BTC", false]]);
  });
  it("the file of the year before explains the first balance", () => {
    const early = read(`${KRAKEN_HEAD}\n"L0","S0","2025-12-03 09:00:00","staking","","currency","DOT28.S","spot / main","5","0","5"`);
    expect(checkFiles([f, early]).jumps.map((j) => j.coin)).toEqual(["BTC"]);
  });
  it("names", () => {
    expect(["XXBT", "XBT.M", "ZEUR", "DOT28.S", "XDG", "ETH2.S", "XRP", "ZEC", "SOL03.S", "ETH.F"].map(krakenCoin)).toEqual(["BTC", "BTC", "EUR", "DOT", "DOGE", "ETH", "XRP", "ZEC", "SOL", "ETH"]);
    expect(["BTC/EUR", "ETHBTC", "XXBTZEUR", "SOL-USDC", "XYZ"].map(splitPair)).toEqual([["BTC", "EUR"], ["ETH", "BTC"], ["XBT", "EUR"], ["SOL", "USDC"], null]);
  });
});

describe("Coinbase and Bitpanda", () => {
  it("Coinbase: lines above the table, signs, another coin paid, conversions", () => {
    const f = read(`\nTransactions\nUser,Some One,1234\nID,Timestamp,Transaction Type,Asset,Quantity Transacted,Price Currency,Price at Transaction,Subtotal,Total (inclusive of fees and/or spread),Fees and/or Spread,Notes
a1,2026-01-01 09:00:00 UTC,Buy,BTC,0.01,EUR,€50000.00,€500.00,€507.45,€7.45,Bought 0.01 BTC for 507.45 EUR
a2,2026-01-02 09:00:00 UTC,Advanced Trade Buy,ETH,0.5,EUR,€1850.00,€925.00,€934.00,€9.00,Bought 0.5 ETH for 1010 USDC on ETH-USDC at 2000 USDC/ETH
a3,2026-01-03 09:00:00 UTC,Sell,BTC,-0.004,EUR,€50000.00,-€200.00,-€197.00,€3.00,Sold 0.004 BTC for 197 EUR
a4,2026-01-04 09:00:00 UTC,Convert,ETH,-0.1,EUR,€1850.00,€185.00,€185.00,€0.00,"Converted 0.1 ETH to 1,200.5 ADA"
a5,2026-01-05 09:00:00 UTC,Send,BTC,-0.001,EUR,€50000.00,€50.00,€50.00,€0.00,Sent 0.001 BTC
a6,2026-01-06 09:00:00 UTC,Staking Income,ETH,0.001,EUR,€1850.00,€1.85,€1.85,€0.00,
a7,2026-01-07 09:00:00 UTC,Mystery,ETH,-0.2,EUR,€1850.00,€1.85,€1.85,€0.00,`);
    expect(f.rows.map(short)).toEqual([
      "trade Trade 0.01 BTC 507.45 EUR 7.45 EUR",
      "trade Trade 0.5 ETH 1010 USDC 10 USDC",
      "trade Trade 197 EUR 0.004 BTC 3 EUR",
      "trade Trade 1200.5 ADA 0.1 ETH",
      "out Withdrawal 0.001 BTC",
      "income Staking 0.001 ETH",
      "unclear Mystery 0.2 ETH",
    ]);
  });
  it("Coinbase files of earlier years name the currency in the heading", () => {
    const f = read(`Timestamp,Transaction Type,Asset,Quantity Transacted,EUR Spot Price at Transaction,EUR Subtotal,EUR Total (inclusive of fees),EUR Fees,Notes\n2021-01-01T09:00:00Z,Buy,BTC,0.01,25000.00,250.00,253.00,3.00,Bought 0.01 BTC for €253.00 EUR`);
    expect(f.rows.map(short)).toEqual(["trade Trade 0.01 BTC 253 EUR 3 EUR"]);
  });
  it("Bitpanda: a fee in its own coin gets its own row", () => {
    const f = read(`Disclaimer: all data is without guarantee\n"Transaction ID",Timestamp,"Transaction Type",In/Out,"Amount Fiat",Fiat,"Amount Asset",Asset,"Asset market price","Asset market price currency","Asset class","Product ID",Fee,"Fee asset",Spread,"Spread Currency"
C1,2026-01-01T10:00:00+01:00,deposit,incoming,100.00,EUR,-,EUR,-,-,Fiat,-,0.00,EUR,-,-
T1,2026-01-02T10:00:00+01:00,buy,outgoing,50.00,EUR,0.001,BTC,50000.00,EUR,Cryptocurrency,1,-,-,-,-
T2,2026-01-03T10:00:00+01:00,sell,incoming,25.00,EUR,0.0004,BTC,62500.00,EUR,Cryptocurrency,1,0.5,BEST,-,-
W1,2026-01-04T10:00:00+01:00,withdrawal,outgoing,0.00,EUR,0.0003,BTC,60000.00,EUR,Cryptocurrency,1,0.0001,BTC,-,-
X1,2026-01-05T10:00:00+01:00,transfer,incoming,0.00,EUR,2,DOT,5.00,EUR,Cryptocurrency,1,-,-,-,-`);
    expect(f.rows[0].t).toBe(T("2026-01-01T09:00:00"));
    expect(f.rows.map(short)).toEqual(["in Deposit 100 EUR", "trade Trade 0.001 BTC 50 EUR", "trade Trade 25 EUR 0.0004 BTC", "fee Other Fee 0.5 BEST", `out Withdrawal ${0.0003 + 0.0001} BTC 0.0001 BTC`, "unclear transfer 2 DOT"]);
  });
});

describe("other files", () => {
  it("CoinTracking's import form and its own export", () => {
    const a = read(`"Type","Buy Amount","Buy Currency","Sell Amount","Sell Currency","Fee","Fee Currency","Exchange","Trade-Group","Comment","Date"\n"Trade","1","BTC","505","USD","5","USD","Kraken","","x","2026-01-02 10:00:00"\n"Other Fee","","","0.1","BNB","","","Binance","","","2026-01-02 10:00:00"\n"Nonsense","1","BTC","","","","","Kraken","","","2026-01-03 10:00:00"`);
    const b = read(`"Type","Buy","Cur.","Sell","Cur.","Fee","Cur.","Exchange","Group","Comment","Date"\n"Trade","1.00000000","BTC","505.00000000","USD","5.00000000","USD","Kraken","","x","02.01.2026 10:00:00"\n"Staking","0.10000000","ETH","-","","-","","Kraken","","","03.01.2026 10:00:00"`);
    expect(a.rows.map(short)).toEqual(["trade Trade 1 BTC 505 USD 5 USD", "fee Other Fee 0.1 BNB", "unclear Nonsense 1 BTC"]);
    expect(b.rows.map(short)).toEqual(["trade Trade 1 BTC 505 USD 5 USD", "income Staking 0.1 ETH"]);
    expect([a.clock, a.rows[0].t, b.rows[0].t]).toEqual(["local", T("2026-01-02T10:00:00"), T("2026-01-02T10:00:00")]);
  });
  it("any list of buys and sells, also with commas as decimal marks", () => {
    const f = read(`Zeit;Market;Side;Price;Quantity;Fee\n03.01.2026 10:00:00;BTC/EUR;buy;50000,5;0,01;1,25`, "My exchange.csv");
    expect(f.rows.map((r) => [r.place, near(r.gave), r.got, r.fee, r.feeCoin])).toEqual([["My exchange", 501.255, 0.01, 1.25, "EUR"]]);
  });
  it("says why a file is of no use", () => {
    const why = (s: string) => {
      try {
        read(s);
      } catch (e) {
        return e instanceof FileProblem ? e.message : "wrong error";
      }
      return "read";
    };
    expect(why("hello")).toMatch(/No table/);
    expect(why("Time,Symbol,Side,Price,Quantity,Fee,Realized Profit\n2026-01-01 10:00:00,BTCUSDT,BUY,1,1,0,0")).toMatch(/futures/);
    expect(why("a,b,c,d\n1,2,3,4")).toMatch(/does not know/);
    expect(why("Time,Symbol,Side,Price,Quantity\n03/01/2026 10:00:00,BTCUSDT,BUY,1,1")).toMatch(/day first/);
  });
});

const ct = (rows: string[], name = "a.csv") => ({ ...read(`Type,Buy Amount,Buy Currency,Sell Amount,Sell Currency,Fee,Fee Currency,Exchange,Trade-Group,Comment,Date\n${rows.join("\n")}`, name), clock: "utc" as const });

describe("the check", () => {
  it("finds sales of coins that were never bought, whatever order rows of one second stand in", () => {
    const c = checkFiles([ct(["Trade,100,EUR,1,ETH,,,A,,,2026-01-03 10:00:00", "Trade,0.4,ETH,40,EUR,,,A,,,2026-01-03 10:00:00", "Trade,10,EUR,0.1,ETH,,,A,,,2026-01-04 10:00:00", "Trade,1,BTC,50000,EUR,,,A,,,2026-01-04 10:00:00"])]);
    expect(c.short.map((s) => [s.coin, near(s.amount), s.count, s.places])).toEqual([["ETH", 0.7, 2, ["A"]]]);
  });
  it("finds both ends of a transfer and only asks about the others", () => {
    const c = checkFiles([ct(["Trade,1,BTC,50000,EUR,,,A,,,2026-01-01 10:00:00", "Withdrawal,,,0.5,BTC,,,A,,,2026-01-02 10:00:00", "Withdrawal,,,0.2,BTC,,,A,,,2026-01-05 10:00:00"]), ct(["Deposit,0.4999,BTC,,,,,B,,,2026-01-02 10:40:00", "Deposit,3,SOL,,,,,B,,,2026-01-02 10:40:00", "Deposit,100,EUR,,,,,B,,,2026-01-02 10:40:00", "Trade,25000,EUR,0.4999,BTC,,,B,,,2026-01-03 10:00:00"], "b.csv")]);
    expect(c.matched).toBe(1);
    expect(c.arrived.map((g) => [g.coin, g.amount])).toEqual([["SOL", 3]]);
    expect(c.left.map((g) => [g.coin, g.amount])).toEqual([["BTC", 0.2]]);
    expect(c.short).toEqual([]);
  });
  it("a row in two overlapping files counts once, two equal rows in one file count twice", () => {
    const row = "Trade,1,BTC,50000,EUR,,,A,,,2026-01-01 10:00:00";
    const one = checkFiles([ct([row, row]), ct([row, row, "Trade,2,BTC,50000,EUR,,,A,,,2026-01-02 10:00:00"], "b.csv")]);
    expect([one.rows.length, one.twice]).toEqual([3, 2]);
  });
  it("warns when one exchange is there in two kinds of files", () => {
    const trades = read(`Date(UTC),Pair,Side,Price,Executed,Amount,Fee\n2026-01-02 10:00:00,BTCEUR,BUY,50000,0.01BTC,500EUR,0.00001BTC`);
    expect(checkFiles([read(BINANCE), trades]).doubled).toEqual([{ place: "Binance", formats: ["Binance statement", "Binance trades"] }]);
    expect(checkFiles([read(BINANCE), read(KRAKEN)]).doubled).toEqual([]);
  });
  it("points at long stretches without a row", () => {
    const c = checkFiles([ct(["Trade,1,BTC,50000,EUR,,,A,,,2026-01-01 10:00:00", "Trade,1,BTC,50000,EUR,,,A,,,2026-06-01 10:00:00", "Trade,1,BTC,50000,EUR,,,A,,,2026-07-01 10:00:00"])]);
    expect(c.quiet).toEqual([{ place: "A", from: T("2026-01-01T10:00:00"), to: T("2026-06-01T10:00:00") }]);
  });
  it("German clock times, also around the change of clocks", () => {
    const at = (s: string) => new Date(fromClock(T(s), "berlin")).toISOString().slice(0, 16);
    expect(["2026-01-01T00:30", "2026-07-01T00:15", "2026-03-29T01:59", "2026-03-29T03:00", "2026-10-25T01:59", "2026-10-25T03:00"].map((s) => at(`${s}:00`))).toEqual(["2025-12-31T23:30", "2026-06-30T22:15", "2026-03-29T00:59", "2026-03-29T01:00", "2026-10-24T23:59", "2026-10-25T02:00"]);
    expect(fromClock(T("2026-03-05T10:00:00"), "local")).toBe(new Date(2026, 2, 5, 10).getTime());
  });
  it("writes what it read, without the unclear rows, and reads it back", () => {
    const f = read(BINANCE);
    const csv = toTaxCsv(checkFiles([f]).rows);
    expect(csv.split("\r\n")[2]).toBe(`"Trade","0.00999","BTC","500","EUR","0.00001","BTC","Binance","","","2026-01-02 10:00:00"`);
    const back = { ...read(csv), clock: "utc" as const };
    expect(back.rows.map(short)).toEqual(f.rows.filter((r) => r.kind !== "unclear").map(short));
    expect(toTaxCsv([{ ...f.rows[0], id: "=1+1", got: 123456789.12 }])).toContain(`"123456789.12","EUR","","","","","Binance","","'=1+1"`);
  });
});
