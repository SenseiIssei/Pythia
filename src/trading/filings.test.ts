import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanFilings, companyOf, filingMarks, filingTitle, mergeMarks, readFilings, secPage, validContact, type Filing } from "./filings";

const H = 3_600_000;
const f = (form: string, items = "", t = 0): Filing => ({ form, items, t, url: "https://www.sec.gov/Archives/x" });

describe("the company behind a market", () => {
  it("is known for shares on any of the markets", () => {
    expect(companyOf({ source: "hyperliquid", symbol: "xyz:NVDA" })).toEqual({ name: "NVIDIA", cik: 1045810 });
    expect(companyOf({ source: "hyperliquid", symbol: "km:RTX" })?.name).toBe("RTX");
    expect(companyOf({ source: "hyperliquid", symbol: "xyz:PANW" })?.name).toBe("Palo Alto Networks");
    expect(companyOf({ source: "hyperliquid", symbol: "xyz:STRC" })?.cik).toBe(companyOf({ source: "hyperliquid", symbol: "xyz:MSTR" })?.cik);
  });
  it("is never guessed for metals, funds, coins and shares from elsewhere", () => {
    for (const symbol of ["xyz:GOLD", "xyz:CL", "km:SEMI", "xyz:TLT", "xyz:SMSN", "xyz:XYZ100", "BTC", "NVDA", "U"]) expect(companyOf({ source: "hyperliquid", symbol }), symbol).toBeNull();
    expect(companyOf({ source: "binance", symbol: "NVDA" })).toBeNull();
  });
  it("has a page at the SEC", () => {
    expect(secPage({ name: "AMD", cik: 2488 })).toContain("CIK=0000002488&");
  });
});

describe("plain words for a filing", () => {
  it("puts what says the most first and leaves formalities out", () => {
    expect(filingTitle(f("8-K", "9.01,7.01,2.02"))).toBe("Quarterly results, statement to investors");
    expect(filingTitle(f("8-K", "8.01, 5.02 ,1.03,2.03"))).toBe("Bankruptcy, new debt, change in management or board");
    expect(filingTitle(f("8-K", "9.01"))).toBe("News from the company");
    expect(filingTitle(f("8-K/A", "2.02"))).toBe("Quarterly results, corrected");
    expect(filingTitle(f("10-Q"))).toBe("Quarterly report");
    expect(filingTitle(f("10-K/A"))).toBe("Annual report, corrected");
    expect(filingTitle(f("20-F"))).toBe("Annual report");
    expect(filingTitle(f("6-K"))).toBe("News or figures from the company");
  });
});

describe("marks on the chart", () => {
  it("come oldest first and share one within an hour", () => {
    const list = [f("10-Q", "", 10 * H + 60_000), f("8-K", "2.02,9.01", 10 * H), f("8-K", "5.02", 2 * H), f("8-K", "8.01", 2 * H + 1)];
    expect(filingMarks(list)).toEqual([
      { t: 2 * H, label: "8-K" },
      { t: 10 * H, label: "Results, 10-Q" },
    ]);
  });
  it("join the calendar in the order of time, which the chart needs", () => {
    const cal = [{ t: 1, label: "CPI" }, { t: 9, label: "Fed" }];
    expect(mergeMarks(cal, [])).toBe(cal);
    expect(mergeMarks(cal, [{ t: 5, label: "8-K" }]).map((m) => m.t)).toEqual([1, 5, 9]);
  });
});

describe("the answer", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });
  const nvda = { name: "NVIDIA", cik: 1045810 };
  const ask = (r: Response | Error) => {
    vi.stubEnv("VITE_PYTHIA_SERVER", "http://localhost:8787");
    vi.stubGlobal("fetch", async () => {
      if (r instanceof Error) throw r;
      return r;
    });
    return readFilings(nvda, "", new AbortController().signal);
  };
  it("keeps only filings that link to the SEC", () => {
    expect(cleanFilings([f("8-K"), { ...f("8-K"), url: "javascript:alert(1)" }, { ...f("8-K"), url: "https://www.sec.gov.example.com/Archives/" }, null, { form: 1 }])).toHaveLength(1);
    expect(cleanFilings({ error: "x" })).toEqual([]);
  });
  it("tells apart why there is none", async () => {
    expect(await ask(Response.json([f("10-Q")]))).toEqual({ state: "ok", list: [f("10-Q")] });
    expect(await ask(new Response("", { status: 409 }))).toEqual({ state: "no-contact" });
    expect(await ask(new Response("", { status: 429 }))).toEqual({ state: "refused" });
    expect(await ask(new Response("", { status: 502 }))).toEqual({ state: "failed" });
    expect(await ask(new TypeError("offline"))).toEqual({ state: "failed" });
  });
  it("takes the same contact addresses as the engine", () => {
    for (const good of ["me@example.com", "a.b+c@mail.example.org"]) expect(validContact(good), good).toBe(true);
    for (const bad of ["", "me", "@example.com", "me@", "me@host", "me@.com", "me@example.", "me@a@example.com", "me@example.com\r\nX: 1", "mé@example.com", "me @example.com"]) expect(validContact(bad), bad).toBe(false);
  });
});
