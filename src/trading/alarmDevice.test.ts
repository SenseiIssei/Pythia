import { afterEach, describe, expect, it, vi } from "vitest";
import { tellDevice } from "./alarmWatch";
import type { Fired } from "./alarmStore";

const fired: Fired = { key: "a:1", at: Date.parse("2026-12-23T21:00:00Z"), market: "binance:BTCUSDT", what: { kind: "price", up: true, level: 100, price: 101 }, sent: "waiting" };

/** Runs it where the device answers `permission`; returns how many notifications it showed. */
function shown(permission: string, desktop: boolean): number {
  const made = vi.fn();
  vi.stubGlobal("window", desktop ? { __TAURI_INTERNALS__: {} } : {});
  vi.stubGlobal("Notification", Object.assign(function (title: string) { made(title); }, { permission }));
  tellDevice(fired);
  return made.mock.calls.length;
}

describe("the notification of the device", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("needs the browser's permission", () => {
    expect(shown("granted", false)).toBe(1);
    expect(shown("denied", false)).toBe(0);
  });
  it("comes in the desktop app although its plugin says denied after a start on Windows", () => {
    expect(shown("denied", true)).toBe(1);
  });
});
