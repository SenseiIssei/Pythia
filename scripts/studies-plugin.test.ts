import { describe, expect, it } from "vitest";
import { packStudies } from "./studies-plugin";

describe("packStudies", () => {
  it("puts every text into exactly one file and says into which", () => {
    const docs = Object.fromEntries(["b", "a", "c", "d"].map((n, i) => [n, `# ${n}\n\n${"x".repeat(60_000 + i)}`]));
    const { index, packs } = packStudies(docs, "");
    expect(index.files.length).toBe(2);
    expect(Object.keys(packs).sort()).toEqual([...index.files].sort());
    for (const [name, text] of Object.entries(docs)) expect(JSON.parse(packs[index.files[index.inPack[name]]])[name]).toBe(text);
    expect(Object.values(packs).flatMap((p) => Object.keys(JSON.parse(p))).sort()).toEqual(["a", "b", "c", "d"]);
  });
});
