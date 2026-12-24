import { describe, expect, it } from "vitest";
import type { Bar } from "./bars";
import { dayLevels, weekStart } from "./levels";

const DAY = 86_400_000;
const at = (d: string) => Date.parse(`${d}Z`);
/** Fifteen daily candles up to `today`; the n-th before it is 100 - n, with a range of 1 to each side. */
const days = (today: number): Bar[] => Array.from({ length: 15 }, (_, i) => ({ t: today - (14 - i) * DAY, o: 86 + i, h: 87 + i, l: 85 + i, c: 86.5 + i, v: 1 }));
const read = (list: ReturnType<typeof dayLevels>) => Object.fromEntries(list.map((l) => [l.label, l.p]));

describe("levels of the day", () => {
  it("weeks begin on Monday, 00:00 UTC", () => {
    expect(weekStart(at("2026-12-24T07:40:00"))).toBe(at("2026-12-21T00:00:00"));
    expect(weekStart(at("2026-12-21T00:00:00"))).toBe(at("2026-12-21T00:00:00"));
    expect(weekStart(at("2026-12-20T23:59:59"))).toBe(at("2026-12-14T00:00:00"));
  });

  it("come from yesterday, this Monday and the whole week before", () => {
    // A Thursday: yesterday is 1 back, Monday 3 back, last week 4 to 10 back.
    expect(read(dayLevels(days(at("2026-12-24T00:00:00")), at("2026-12-24T07:40:00")))).toEqual({ "Yesterday high": 100, "Yesterday low": 98, "Yesterday close": 99.5, "Week open": 97, "Last week high": 97, "Last week low": 89 });
  });

  it("fifteen days reach far enough on a Sunday, and on a Monday the week opened today", () => {
    expect(read(dayLevels(days(at("2026-12-20T00:00:00")), at("2026-12-20T23:00:00")))).toMatchObject({ "Week open": 94, "Last week high": 94, "Last week low": 86 });
    expect(read(dayLevels(days(at("2026-12-21T00:00:00")), at("2026-12-21T00:00:10")))).toMatchObject({ "Week open": 100, "Last week high": 100, "Last week low": 92 });
  });

  it("leave out what a young market does not have", () => {
    const now = at("2026-12-24T07:40:00");
    const all = days(at("2026-12-24T00:00:00"));
    expect(dayLevels(all.slice(-1), now)).toEqual([]);
    expect(dayLevels(all.slice(-9), now).map((l) => l.label)).toEqual(["Yesterday high", "Yesterday low", "Yesterday close", "Week open"]);
    expect(dayLevels([], now)).toEqual([]);
  });
});
