import { describe, expect, it } from "vitest";
import { AFTER, CHECKED, HOUR, KINDS, MENTION, WARN, allEvents, daysAway, eventNames, eventState, zonedTime, type EventKind } from "./events";

const iso = (t: number) => new Date(t).toISOString().slice(0, 16);

describe("release times", () => {
  it("follow the clock of the office, through summer and winter time", () => {
    expect(iso(zonedTime("2027-01-13", "08:30", "America/New_York"))).toBe("2027-01-13T13:30");
    expect(iso(zonedTime("2027-07-14", "08:30", "America/New_York"))).toBe("2027-07-14T12:30");
    // The weeks in which New York has changed its clock and Europe has not.
    expect(iso(zonedTime("2027-03-17", "14:00", "America/New_York"))).toBe("2027-03-17T18:00");
    expect(iso(zonedTime("2027-03-18", "14:15", "Europe/Berlin"))).toBe("2027-03-18T13:15");
    expect(iso(zonedTime("2027-06-10", "14:15", "Europe/Berlin"))).toBe("2027-06-10T12:15");
  });
});

describe("the dates", () => {
  const all = allEvents();

  it("are real weekdays, in order, each once, and reach a year ahead", () => {
    expect(new Set(all.map((e) => e.id)).size).toBe(all.length);
    for (const [i, e] of all.entries()) {
      expect(new Date(e.id.split(":")[1]).toISOString().slice(0, 10), e.id).toBe(e.id.split(":")[1]);
      expect([1, 2, 3, 4, 5], e.id).toContain(new Date(e.t).getUTCDay());
      if (i > 0) expect(e.t).toBeGreaterThanOrEqual(all[i - 1].t);
    }
    expect(all[all.length - 1].t - CHECKED).toBeGreaterThan(360 * 24 * HOUR);
  });

  it("come as often as the offices publish", () => {
    const in2027 = (k: EventKind) => all.filter((e) => e.kind === k && e.id.includes(":2027")).length;
    expect({ cpi: in2027("cpi"), jobs: in2027("jobs"), ppi: in2027("ppi"), gdp: in2027("gdp"), fed: in2027("fed"), ecb: in2027("ecb") }).toEqual({ cpi: 12, jobs: 12, ppi: 12, gdp: 12, fed: 8, ecb: 8 });
    // One a month, never two in the same.
    for (const k of ["cpi", "jobs", "ppi", "gdp"] as const) expect(new Set(all.filter((e) => e.kind === k).map((e) => e.id.slice(-10, -3))).size).toBe(15);
  });

  it("say which month and which estimate", () => {
    const note = (id: string) => all.find((e) => e.id === id)?.note;
    expect(note("cpi:2027-01-13")).toBe("For December");
    expect(note("gdp:2027-01-28")).toBe("Inflation of December, first estimate of growth");
    expect(note("gdp:2027-03-31")).toBe("Inflation of February, third estimate of growth");
    expect(note("fed:2027-03-17")).toBe("With new projections");
    expect(note("fed:2027-01-27")).toBe("");
  });
});

describe("what the chart page says", () => {
  const t = zonedTime("2027-01-13", "08:30", "America/New_York");
  const at = (now: number) => {
    const { state, next } = eventState(now);
    return [state?.phase ?? null, next];
  };

  it("mentions, warns, says it is out, and knows when to look again", () => {
    expect(at(t - MENTION - 1)).toEqual([null, t - MENTION]);
    expect(at(t - MENTION)).toEqual(["ahead", t - WARN]);
    expect(at(t - WARN)).toEqual(["soon", t]);
    expect(at(t)).toEqual(["out", t + AFTER]);
    // The next one is a day later.
    expect(at(t + AFTER)[0]).toBe("ahead");
    expect(eventState(Date.UTC(2030, 0, 1))).toEqual({ state: null, next: Infinity });
  });

  it("names what comes out at the same moment together", () => {
    const e = { id: "a", kind: "cpi", t, note: "" } as const;
    const { state } = eventState(t - 1, [e, { ...e, id: "b", kind: "jobs" }]);
    expect(eventNames(state!.events)).toBe(`${KINDS.cpi.title} and ${KINDS.jobs.title}`);
  });

  it("counts days by the calendar, not by 24 hours", () => {
    const evening = new Date(2027, 0, 12, 23, 30).getTime();
    expect(daysAway(new Date(2027, 0, 13, 0, 30).getTime(), evening)).toBe("tomorrow");
    expect(daysAway(new Date(2027, 0, 12, 23, 59).getTime(), evening)).toBe("today");
    expect(daysAway(new Date(2027, 3, 1, 9).getTime(), evening)).toBe("in 79 days");
  });
});
