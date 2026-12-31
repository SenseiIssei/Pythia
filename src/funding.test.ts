import { describe, expect, it } from "vitest";
import { FUNDING, guessBank, waysFor, type Bank } from "./funding";

describe("money in and out", () => {
  it("names a source on the exchange's own site for every row", () => {
    const HOSTS: Record<string, RegExp> = { kraken: /kraken\.com$/, coinbase: /coinbase\.com$/, okx: /okx\.com$/, bitvavo: /bitvavo\.com$/, binance: /binance\.com$/, bybit: /bybit\.eu$/, alpaca: /alpaca\.markets$/, hyperliquid: /^hyperliquid\.gitbook\.io$/ };
    expect(FUNDING.map((f) => f.id).sort()).toEqual(Object.keys(HOSTS).sort());
    for (const f of FUNDING) for (const url of [f.page, ...f.in.map((w) => w.page), ...f.out.map((w) => w.page)]) {
      expect(new URL(url).protocol).toBe("https:");
      expect(new URL(url).hostname, `${f.id} ${url}`).toMatch(HOSTS[f.id]);
    }
  });
  it("never calls a way free and names a fee at once, and lists no way twice", () => {
    for (const f of FUNDING) for (const list of [f.in, f.out]) {
      for (const w of list) expect(!!w.free && !!w.fee, `${f.id} ${w.way}`).toBe(false);
      expect(new Set(list.map((w) => w.way)).size).toBe(list.length);
    }
  });
  it("shows what works from there, free ones first", () => {
    const kraken = FUNDING.find((f) => f.id === "kraken")!;
    const eu = waysFor(kraken.in, "eu");
    expect(eu[0]).toMatchObject({ way: "SEPA bank transfer", free: true });
    expect(eu.map((w) => w.way)).not.toContain("ACH");
    expect(waysFor(kraken.in, "else").map((w) => w.way)).toEqual(["International wire (SWIFT)"]);
    const free = eu.map((w) => !!w.free);
    expect(free).toEqual([...free].sort((a, b) => Number(b) - Number(a)));
  });
  it("guesses the bank's country from the clock", () => {
    const of: Record<string, Bank> = { "Europe/Berlin": "eu", "Europe/London": "uk", "America/New_York": "us", "America/Sao_Paulo": "else", "Europe/Istanbul": "else", "Asia/Tokyo": "else", "": "else" };
    for (const [zone, bank] of Object.entries(of)) expect(guessBank(zone), zone).toBe(bank);
  });
});
