import { expect, it } from "vitest";
import { panelShift } from "./Menu";

it("keeps a menu inside the window, on a phone too", () => {
  expect(panelShift(200, 1440)).toBe(0);
  for (const [left, wide] of [[296, 390], [12, 390], [150, 390], [300, 330], [1300, 1440]]) {
    const at = left + panelShift(left, wide);
    expect(at).toBeGreaterThanOrEqual(12);
    expect(at + Math.min(320, wide - 24)).toBeLessThanOrEqual(wide - 12);
  }
});
