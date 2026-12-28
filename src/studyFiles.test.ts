import { afterEach, describe, expect, it, vi } from "vitest";
import { studyDesk, studyText } from "./studyFiles";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("studyDesk", () => {
  it("puts the engine's copies on top, asks for them only now and then, and stays the same object while nothing changes", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    const plain = await studyDesk();
    expect(plain.studies.length).toBeGreaterThan(100);
    expect(await studyDesk()).toBe(plain);

    const copies = [
      { name: "zz_new_study", markdown: "# A new question\n\n**Verdict:** No. It costs more than it earns in every year tested." },
      { name: "zz_empty", markdown: " " },
    ];
    const ask = vi.fn(async () => copies.map((c) => ({ ...c })));
    const first = await studyDesk(ask);
    expect(first).not.toBe(plain);
    expect(first.has("zz_new_study")).toBe(true);
    expect(first.has("zz_empty")).toBe(false);
    expect(first.studies.find((s) => s.id === "zz_new_study")).toMatchObject({ title: "A new question", kind: "ruled_out" });
    expect(await studyText("zz_new_study")).toBe(copies[0].markdown);

    // The page asks every 30 seconds: no new read, no new list.
    expect(await studyDesk(ask)).toBe(first);
    expect(ask).toHaveBeenCalledTimes(1);
    // Asked by hand: read again, and still the same list, because nothing is new.
    expect(await studyDesk(ask, true)).toBe(first);
    expect(ask).toHaveBeenCalledTimes(2);
    vi.setSystemTime(Date.now() + 11 * 60_000);
    copies[0].markdown = "# A newer question\n\n**Verdict:** Partly.";
    expect((await studyDesk(ask)).studies.find((s) => s.id === "zz_new_study")?.title).toBe("A newer question");
  });

  it("keeps what it has when the engine does not answer", async () => {
    const before = await studyDesk();
    expect(await studyDesk(() => Promise.reject(new Error("offline")), true)).toBe(before);
  });
});

describe("studyText", () => {
  it("reads one file and takes one text from it", async () => {
    const get = vi.fn(async (_url: string) => new Response(JSON.stringify({ breakout_study: "# Breakout" })));
    vi.stubGlobal("fetch", get);
    expect(await studyText("breakout_study")).toBe("# Breakout");
    expect(get).toHaveBeenCalledTimes(1);
    expect(get.mock.calls[0][0]).toMatch(/assets\/studies-[0-9a-f]{10}\.json$/);
    await expect(studyText("no_such_study")).rejects.toThrow(/no write-up/);
  });
});
