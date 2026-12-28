import { describe, expect, it } from "vitest";
import { spanOf, ownNumber } from "./formulaDraw";
import { MAX_FORMULAS, cleanFormulas, formulaLines, withFormula, type OwnFormula } from "./formulaStore";

const add = (list: OwnFormula[], text: string, name = "") => withFormula(list, { name, text, pane: false }, null);

describe("indicators of one's own", () => {
  it("a new one is on, gets a name and a colour no other has", () => {
    let list: OwnFormula[] = [];
    for (let i = 0; i < MAX_FORMULAS + 2; i++) list = add(list, `sma(close, ${i + 1})`);
    expect(list).toHaveLength(MAX_FORMULAS);
    expect(list[0]).toEqual({ id: 1, name: "My line", text: "sma(close, 1)", pane: false, on: true, slot: 0 });
    expect(new Set(list.map((x) => x.slot)).size).toBe(MAX_FORMULAS);
    // One goes, the others keep their colour and the next one takes the free place.
    const left = list.filter((x) => x.slot !== 2);
    expect(add(left, "close").at(-1)).toMatchObject({ slot: 2, id: 7 });
  });

  it("a changed one keeps its colour and place", () => {
    const list = add(add([], "close"), "open");
    expect(withFormula(list, { name: "x", text: " high ", pane: true }, 1)).toEqual([{ id: 1, name: "x", text: "high", pane: true, on: true, slot: 0 }, list[1]]);
  });

  it("what is stored may be anything", () => {
    for (const raw of [null, 5, {}, "x", [null, 3, {}, { name: 1, text: "close" }, { name: "a", text: "" }, { name: "a", text: "x".repeat(500) }]]) expect(cleanFormulas(raw)).toEqual([]);
    const two = cleanFormulas([{ name: "a", text: "close", slot: 4, on: true }, { name: "b", text: "open", slot: 4 }]);
    expect(two.map((x) => [x.slot, x.on])).toEqual([[4, true], [0, false]]);
    expect(cleanFormulas(JSON.parse(JSON.stringify(two)))).toEqual(two);
  });

  it("draws only what is on and understood, and leaves the text of the rest alone", () => {
    const list = cleanFormulas([{ name: "a", text: "close", on: true }, { name: "b", text: "clse", on: true }, { name: "c", text: "open" }]);
    expect(list).toHaveLength(3);
    expect(formulaLines(list).map((x) => x.name)).toEqual(["a"]);
  });

  it("the strip has room for a line that never moves, and none when there is nothing to show", () => {
    expect(spanOf([1, NaN, 3], 0, 2)).toEqual([1, 3]);
    expect(spanOf([0, 0], 0, 1)).toEqual([-1, 1]);
    expect(spanOf([NaN, NaN], 0, 1)).toBeNull();
    expect([ownNumber(1.23456), ownNumber(-0.000012345), ownNumber(NaN), ownNumber(1)]).toEqual(["1.235", "-0.00001234", "n/a", "1"]);
  });
});
