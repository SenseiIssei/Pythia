import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const said: boolean[] = [];
vi.mock("@tauri-apps/api/core", () => ({ invoke: async (cmd: string, a: { free: boolean }) => void (cmd === "page_free" && said.push(a.free)) }));

const settle = () => new Promise((r) => setTimeout(r, 30));
const last = (free: boolean) => vi.waitFor(() => expect(said.at(-1)).toBe(free));

describe("whether the page may close in the tray", () => {
  let hidden = false;
  let look: () => void = () => undefined;
  beforeEach(() => {
    said.length = 0;
    hidden = false;
    vi.resetModules();
    vi.stubGlobal("window", { __TAURI_INTERNALS__: {} });
    vi.stubGlobal("document", { get hidden() { return hidden; }, addEventListener: (_: string, f: () => void) => (look = f), removeEventListener: () => (look = () => undefined) });
  });
  afterEach(() => vi.unstubAllGlobals());

  it("says nothing before the app is up, then what holds", async () => {
    const k = await import("./keepOpen");
    const a = k.keepOpen();
    await settle();
    expect(said).toEqual([]);
    k.pageReady();
    const b = k.keepOpen();
    a();
    a(); // Twice counts once.
    await last(false);
    b();
    await last(true);
  });

  it("holds a calculation until the person has seen it, also a failed one", async () => {
    const k = await import("./keepOpen");
    k.pageReady();
    hidden = true;
    await expect(k.keepUntilSeen(Promise.reject(new Error("no")))).rejects.toThrow("no");
    await last(false);
    await settle();
    expect(said.at(-1)).toBe(false);
    hidden = false;
    look();
    await last(true);
  });

  it("does nothing in a browser", async () => {
    vi.stubGlobal("window", {});
    const k = await import("./keepOpen");
    k.pageReady();
    k.keepOpen()();
    await settle();
    expect(said).toEqual([]);
  });
});
