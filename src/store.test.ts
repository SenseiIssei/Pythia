import { describe, expect, it } from "vitest";
import { keepSame } from "./store";

describe("a pick from the store", () => {
  it("stays the same object until one of its values changes, so the frame does not draw on every price", () => {
    const same = keepSame<{ connected: string[]; on: boolean }>();
    const first = same({ connected: ["crypto"], on: false });
    expect(same({ connected: ["crypto"], on: false })).toBe(first);
    const second = same({ connected: ["crypto"], on: true });
    expect(second).toEqual({ connected: ["crypto"], on: true });
    expect(second).not.toBe(first);
  });
});
