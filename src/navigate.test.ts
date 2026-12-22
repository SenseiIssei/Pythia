import { describe, expect, it } from "vitest";
import { requestNewAutopilot, takeNewAutopilotRequest } from "./navigate";

describe("new autopilot request", () => {
  it("is taken once, so the form opens once and not on every later visit", () => {
    expect(takeNewAutopilotRequest()).toBe(false);
    requestNewAutopilot(false);
    expect(takeNewAutopilotRequest()).toBe(true);
    expect(takeNewAutopilotRequest()).toBe(false);
  });
});
