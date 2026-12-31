import { describe, expect, it } from "vitest";
import { check } from "./check";
import { EXAMPLES, EXAMPLE_NAMES, EMPTY } from "./examples";
import { MAX_ON, MAX_SCRIPTS, cleanScripts, switched } from "./store";

const one = (id: number, on = false) => ({ id, name: `S${id}`, text: "x", values: {}, on });

describe("saved scripts", () => {
  it("drops what is not a script and keeps ids apart", () => {
    const got = cleanScripts([null, 3, { text: 5 }, { text: "a", id: 1, values: { a: 1, b: { x: 1 }, c: "t" } }, { text: "b", id: 1, on: "yes" }, { text: "x".repeat(70_000) }]);
    expect(got.map((x) => [x.id, x.text, x.on])).toEqual([
      [1, "a", false],
      [2, "b", false],
    ]);
    expect(got[0].values).toEqual({ a: 1, c: "t" });
    expect(cleanScripts("nonsense")).toEqual([]);
    expect(cleanScripts(Array.from({ length: 50 }, (_, i) => one(i + 1, true)))).toHaveLength(MAX_SCRIPTS);
  });

  it("shows only so many at once, in the store and on the switch", () => {
    const many = cleanScripts(Array.from({ length: 6 }, (_, i) => one(i + 1, true)));
    expect(many.filter((x) => x.on)).toHaveLength(MAX_ON);
    const next = switched(many, 6);
    expect(next.filter((x) => x.on).map((x) => x.id)).toEqual([2, 3, 4, 6]);
    expect(switched(next, 6).filter((x) => x.on).map((x) => x.id)).toEqual([2, 3, 4]);
  });
});

describe("the examples", () => {
  it("have no mistakes, leave nothing out and carry their name", () => {
    expect(EXAMPLES).toHaveLength(EXAMPLE_NAMES.length);
    [...EXAMPLES, EMPTY].forEach((text, i) => {
      const { ok, error } = check(text, {});
      expect(error?.message).toBeUndefined();
      expect(ok!.notes).toEqual([]);
      if (i < EXAMPLES.length) expect(ok!.title).toBe(EXAMPLE_NAMES[i]);
    });
  });
});
