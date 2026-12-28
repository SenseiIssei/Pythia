import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { readFormula } from "../trading/formula";
import { Marked } from "./FormulaSheet";

it("marks the wrong part of a formula and says what to write", () => {
  const text = "sma(clse, 20)";
  const html = renderToStaticMarkup(<Marked text={text} error={readFormula(text).error!} />);
  expect(html).toMatch(/sma\(<mark[^>]*>clse<\/mark>, 20\)/);
  expect(html).toContain("Did you mean close?");
});
