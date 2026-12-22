import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ShortNote, ShortTitle } from "./ShortHolding";
import { explain } from "../glossary";

describe("a short in a holdings list", () => {
  it("carries a Short label beside the coin", () => {
    const html = renderToStaticMarkup(<ShortTitle coin="DOT" />);
    expect(html).toContain("DOT");
    expect(html).toContain("Short");
  });

  it("says once that it gains when the price falls and that the amount is no loss", () => {
    const text = renderToStaticMarkup(<ShortNote />).replace(/<[^>]+>/g, "");
    expect(text).toContain("gains when the price falls");
    expect(text).toContain("not a loss");
  });

  it("has a plain glossary entry", () => {
    expect(explain("Short")).toMatch(/price falls/);
  });
});
