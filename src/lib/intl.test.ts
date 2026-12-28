import { describe, expect, it } from "vitest";
import { dateOptions, fmtClock, fmtDateTime, fmtDay, fmtNumber, numberFormat } from "./intl";

// The helpers must read exactly like the toLocale* methods they replace.
const nums = [0, -0, 1, -1.005, 1234.5678, -98765.4321, 1e9, 0.000123, NaN, Infinity];
const numOpts: (Intl.NumberFormatOptions | undefined)[] = [
  undefined,
  { minimumFractionDigits: 2, maximumFractionDigits: 2 },
  { style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 2 },
  { style: "currency", currency: "EUR", minimumFractionDigits: 2, maximumFractionDigits: 2 },
  { maximumFractionDigits: 4 },
];

describe("fmtNumber", () => {
  it("matches Number.prototype.toLocaleString", () => {
    for (const loc of [undefined, "en-US", "de-DE", "en-GB"])
      for (const o of numOpts) for (const n of nums) expect(fmtNumber(n, loc, o)).toBe(n.toLocaleString(loc, o));
  });
  it("reuses one formatter per locale and options", () => {
    expect(numberFormat("en-US", { maximumFractionDigits: 2 })).toBe(numberFormat("en-US", { maximumFractionDigits: 2 }));
    expect(numberFormat("en-US", { maximumFractionDigits: 2 })).not.toBe(numberFormat("en-US", { maximumFractionDigits: 3 }));
  });
});

const times = [0, 1_765_270_000_000, Date.UTC(2026, 11, 9, 7, 5, 3)];
const dateOpts: (Intl.DateTimeFormatOptions | undefined)[] = [
  undefined,
  { hour: "2-digit", minute: "2-digit" },
  { day: "numeric", month: "short" },
  { weekday: "short", hour: "2-digit", minute: "2-digit" },
  { weekday: "long" },
  { dateStyle: "medium", timeStyle: "short" },
  { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit" },
];

describe("date helpers", () => {
  it("match Date's toLocaleString, toLocaleDateString and toLocaleTimeString", () => {
    for (const loc of [undefined, "en-GB", "en"])
      for (const o of dateOpts)
        for (const t of times) {
          const d = new Date(t);
          expect(fmtDateTime(d, loc, o)).toBe(d.toLocaleString(loc, o));
          // A day in words is English when no language is asked for.
          const words = !!(o?.month || o?.weekday);
          if (!o?.timeStyle) expect(fmtDay(d, loc, o)).toBe(d.toLocaleDateString(loc ?? (words ? "en-GB" : undefined), o));
          if (!o?.dateStyle) expect(fmtClock(d, loc, o)).toBe(d.toLocaleTimeString(loc, o));
          expect(fmtClock(t, loc, o?.dateStyle ? undefined : o)).toBe(d.toLocaleTimeString(loc, o?.dateStyle ? undefined : o));
        }
  });
  it("names months in English on a computer in any language", () => {
    expect(fmtDay(Date.UTC(2026, 11, 28, 12), undefined, { day: "numeric", month: "short", year: "numeric" })).toBe("28 Dec 2026");
  });
  it("reads an invalid date the way Date does", () => {
    expect(fmtDateTime(new Date("nope"))).toBe("Invalid Date");
    expect(fmtClock(NaN)).toBe("Invalid Date");
  });
  it("adds the default fields only when none is given", () => {
    expect(dateOptions("time", { hour: "2-digit" })).toEqual({ hour: "2-digit" });
    expect(dateOptions("date", { weekday: "long" })).toEqual({ weekday: "long" });
    expect(dateOptions("any", undefined)).toEqual({ year: "numeric", month: "numeric", day: "numeric", hour: "numeric", minute: "numeric", second: "numeric" });
  });
});
