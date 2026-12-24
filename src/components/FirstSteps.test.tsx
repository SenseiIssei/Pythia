import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { PositionCalc } from "./PositionCalc";
import { FirstSteps } from "./FirstSteps";

const stored = (values: Record<string, string>) => vi.stubGlobal("localStorage", { getItem: (k: string) => values[k] ?? null, setItem: () => {} });
const text = (html: string) => html.replace(/<[^>]+>/g, " ");

afterEach(() => vi.unstubAllGlobals());

describe("first steps", () => {
  it("shows a new person four steps, practice before the size and the journal last", () => {
    stored({});
    const t = text(renderToStaticMarkup(<FirstSteps />));
    const at = ["Read the chart", "Practise on a past day", "Work out how much to buy", "Look back"].map((s) => t.indexOf(s));
    expect(at.every((i) => i >= 0)).toBe(true);
    expect([...at].sort((a, b) => a - b)).toEqual(at);
  });

  it("stays away once closed", () => {
    stored({ "pythia.firstSteps": "closed" });
    expect(renderToStaticMarkup(<FirstSteps />)).toBe("");
  });
});

describe("the position calculator for a beginner", () => {
  const calc = (help: boolean, entry = "", stop = "") =>
    text(renderToStaticMarkup(<PositionCalc draft={{ side: "long", entry, stop, target: "" }} onChange={() => {}} base={null} venue={null} help={help} />));

  it("explains the fields and offers an example while the prices are empty", () => {
    stored({});
    expect(calc(true)).toContain("Where you give up, below the entry.");
    expect(calc(true)).toContain("Show me an example");
  });

  it("never puts the example over a price that was typed", () => {
    stored({});
    expect(calc(true, "100")).not.toContain("Show me an example");
  });

  it("stays short next to the chart", () => {
    stored({});
    expect(calc(false)).not.toContain("Show me an example");
    expect(calc(false)).not.toContain("Where you give up");
  });
});
