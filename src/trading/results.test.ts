import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Filing } from "./filings";
import { allExpected, cleanKnown, expected, inNewYork, nextResults, untilWords, type Known } from "./results";

const DAY = 86_400_000;
const at = (s: string) => Date.parse(s);
const f = (when: string, form: string, items = ""): Filing => ({ form, items, t: at(when), url: "" });
const dayOf = (s: string) => Date.parse(`${s}T00:00:00Z`) / DAY;

/** A company that reports after the close on a Wednesday, its 10-Q the day after. */
const YEAR = [
  f("2025-01-29T21:10:00Z", "8-K", "2.02,9.01"),
  f("2025-01-30T21:00:00Z", "10-K"),
  f("2025-04-30T20:10:00Z", "8-K", "2.02,9.01"),
  f("2025-05-01T20:00:00Z", "10-Q"),
  f("2025-07-30T20:10:00Z", "8-K", "2.02,9.01"),
  f("2025-07-31T20:00:00Z", "10-Q"),
  f("2025-10-29T20:10:00Z", "8-K", "2.02,9.01"),
  f("2025-10-30T20:00:00Z", "10-Q"),
];

describe("the next quarterly results", () => {
  it("are expected 52 weeks after last year's, on the same weekday", () => {
    expect(nextResults(YEAR, at("2025-12-23T12:00:00Z"))).toEqual({ day: dayOf("2026-01-28"), was: at("2025-01-29T21:10:00Z"), part: "after" });
    // The order of the list does not matter.
    expect(nextResults([...YEAR].reverse(), at("2025-12-23T12:00:00Z"))?.day).toBe(dayOf("2026-01-28"));
  });

  it("move on as soon as the numbers are out, before the full report", () => {
    const out = [...YEAR, f("2026-01-27T21:10:00Z", "8-K", "2.02")];
    expect(nextResults(out, at("2026-01-28T12:00:00Z"))?.day).toBe(dayOf("2026-04-29"));
  });

  it("do not take an early hint for the numbers", () => {
    const hint = [...YEAR, f("2026-01-05T13:00:00Z", "8-K", "2.02,7.01")];
    expect(nextResults(hint, at("2026-01-06T12:00:00Z"))?.day).toBe(dayOf("2026-01-28"));
  });

  it("take the report itself where a company sends no notice", () => {
    expect(nextResults(YEAR.filter((x) => x.form !== "8-K"), at("2025-12-23T12:00:00Z"))?.day).toBe(dayOf("2026-01-29"));
  });

  it("stay unknown when the filings do not say enough", () => {
    expect(nextResults([], at("2025-12-23T12:00:00Z"))).toBeNull();
    expect(nextResults(YEAR.slice(-4), at("2025-12-23T12:00:00Z"))).toBeNull();
    expect(nextResults(YEAR.map((x) => ({ ...x, form: "6-K", items: "" })), at("2025-12-23T12:00:00Z"))).toBeNull();
    // Long past without numbers: something changed.
    expect(nextResults(YEAR, at("2026-02-12T12:00:00Z"))).toBeNull();
    expect(nextResults(YEAR, at("2026-02-10T12:00:00Z"))).not.toBeNull();
  });

  it("count days in New York, winter and summer", () => {
    expect(inNewYork(at("2026-01-29T03:30:00Z"))).toEqual({ day: dayOf("2026-01-28"), hour: 22.5 });
    expect(inNewYork(at("2026-07-29T04:15:00Z"))).toEqual({ day: dayOf("2026-07-29"), hour: 0.25 });
  });
});

const k = (over: Partial<Known>): Known => ({ cik: 1, name: "A", guess: null, own: null, ...over });
const guess = (day: number) => ({ day, was: 0, part: "before" as const });

describe("the day that counts", () => {
  it("is the typed one until it has passed", () => {
    expect(expected(k({ guess: guess(107), own: 103 }), 100)).toMatchObject({ day: 103, own: true, part: null });
    expect(expected(k({ guess: guess(107), own: 103 }), 103)?.day).toBe(103);
    // The numbers are out; the estimate meant the same ones.
    expect(expected(k({ guess: guess(107), own: 103 }), 104)).toBeNull();
    expect(expected(k({ guess: guess(195), own: 103 }), 104)).toMatchObject({ day: 195, own: false });
  });
  it("puts the soonest first and leaves out what is long past", () => {
    const l = allExpected([k({ name: "late", guess: guess(150) }), k({ name: "gone", guess: guess(80) }), k({ name: "soon", guess: guess(98) })], 100);
    expect(l.map((x) => [x.name, untilWords(x.day, 100)])).toEqual([["soon", "expected 2 days ago"], ["late", "in 50 days"]]);
    expect([100, 101, 99].map((d) => untilWords(d, 100))).toEqual(["today", "tomorrow", "expected yesterday"]);
  });
});

describe("what is kept on the device", () => {
  const mem = new Map<string, string>();
  beforeEach(() => {
    mem.clear();
    vi.resetModules();
    globalThis.localStorage = { getItem: (x: string) => mem.get(x) ?? null, setItem: (x: string, v: string) => void mem.set(x, v), removeItem: (x: string) => void mem.delete(x) } as unknown as Storage;
  });

  it("survives broken entries", () => {
    expect(cleanKnown([null, { cik: 5 }, { cik: 5, name: "X", own: -1, guess: { day: "a" } }, { cik: 6, name: "Y", own: 9, guess: { day: 8, was: 1, part: "<b>" } }])).toEqual([k({ cik: 5, name: "X" }), { cik: 6, name: "Y", own: 9, guess: { day: 8, was: 1, part: null } }]);
    expect(cleanKnown("x")).toEqual([]);
  });

  it("tells listeners only about changes, keeps a typed day and forgets empty companies", async () => {
    const r = await import("./results");
    const heard = vi.fn();
    r.onKnown(heard);
    const c = { cik: 7, name: "Seven" };
    r.setOwnDay(c, 120);
    r.noteGuess(c, guess(119));
    r.noteGuess(c, guess(119));
    expect(heard).toHaveBeenCalledTimes(2);
    expect(JSON.parse(mem.get("pythia.results")!)).toEqual([{ ...c, guess: guess(119), own: 120 }]);
    r.setOwnDay(c, null);
    r.noteGuess(c, null);
    expect(r.known()).toEqual([]);
    for (let i = 1; i < 80; i++) r.noteGuess({ cik: i, name: "n" }, guess(100));
    expect([r.known().length, r.known()[0].cik]).toEqual([60, 20]);
  });
});
