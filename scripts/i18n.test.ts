import { readFileSync, readdirSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { parse, sites, translateCalls } from "./i18n-core";
import { sources, texts } from "./i18n-list";
import { readme, readmeLanguages, readmePath } from "./readme";

const keys = (code: string) => [...sites(parse(code, "a.tsx")).values()].map((s) => s.key);
const all = { has: (k: string) => !k.includes("|") };
const places = (s: string) => [...new Set([...s.matchAll(/\{(\d+)\}/g)].map((m) => m[1]))].sort();

describe("finding the texts", () => {
  it("numbers the values, joins the lines and leaves icons outside", () => {
    expect(keys('<p><Icon /> Target {i + 1} sells{" "}\n   <b>half</b> of it.</p>')).toEqual(["Target {0} sells {1} of it.", "half"]);
    expect(keys('const a = "It sells " + n + " of " + `${m} coins` + ".";')).toEqual(["It sells {0} of {1} coins."]);
  });

  it("leaves alone what no person reads", () => {
    for (const code of [
      'import x from "Some file";',
      '<p className="flex items-center" id="Main part" />',
      'if (a === "Real account") b();',
      'switch (a) { case "Real account": b(); }',
      'type A = "Real account";',
      'a["Real account"]; a.includes("Real account");',
      'const P = "START LIVE TEST";',
      '// i18n: keep\nconst HEAD = ["trade id"];',
      'const k = "buy";',
    ])
      expect(keys(code), code).toEqual([]);
  });
});

describe("putting the calls in", () => {
  const calls = (code: string) => translateCalls(code, "a.tsx", all)?.replace(/^import .*?;/, "");
  it("keeps the values, the spaces and the line numbers", () => {
    expect(calls('const a = ok ? `Sells ${f("Now it")} coins` : "";')).toBe('const a = ok ? _tr("Sells {0} coins", (f(_tr("Now it")))) : "";');
    expect(calls("<p> Fee {x} now </p>")).toBe('<p>{" "}{_x("Fee {0} now", (x))}{" "}</p>');
    const long = 'function a() {\n  return "One line " +\n    "and another";\n}\nb();';
    expect(calls(long)!.split("\n").length).toBe(long.split("\n").length);
    // A line break right after `return` would end the statement there.
    expect(calls(long)).toMatch(/return _tr\(/);
  });

  it("changes nothing when no language knows a text, nor in what is stored", () => {
    expect(translateCalls('const a = "Real account";', "a.tsx", new Set())).toBeNull();
    expect(translateCalls('// i18n: data\nconst A = ["No plan"];', "a.tsx", all)).toBeNull();
  });
});

describe("the languages", () => {
  const known = texts(sources());
  const files = readdirSync("src/i18n/lang");
  const read = (f: string) => JSON.parse(readFileSync(`src/i18n/lang/${f}`, "utf8")) as Record<string, string>;

  it.each(files)("%s: every text is still in the app, and no value is made up", (f) => {
    const bad: string[] = [];
    for (const [k, v] of Object.entries(read(f))) {
      const at = k.lastIndexOf("|");
      if (!known.has(k) && !(at > 0 && known.get(k.slice(0, at))?.includes(`src/${k.slice(at + 1)}`))) bad.push(`no longer in the app: ${k}`);
      if (!v.trim()) bad.push(`empty: ${k}`);
      const had = places(k);
      if (places(v).some((p) => !had.includes(p))) bad.push(`a value the text does not have: ${v}`);
      if (v.includes("\u2014")) bad.push(`dash: ${v}`);
    }
    expect(bad).toEqual([]);
  });

  it("all have the same texts", () => {
    const [first, ...rest] = files.map((f) => Object.keys(read(f)).filter((k) => !/\|[\w/]+\.tsx?$/.test(k)).sort());
    for (const r of rest) expect(r).toEqual(first);
  });
});

describe("the READMEs", () => {
  const shape = (v: unknown): unknown => (Array.isArray(v) ? v.map(shape) : v && typeof v === "object" ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, shape(x)])) : [...String(v).matchAll(/\{\w+\}/g)].map((m) => m[0]).sort().join());
  const read = (l: string) => shape(JSON.parse(readFileSync(`docs/readme/${l}.json`, "utf8")));

  it.each(readmeLanguages())("%s: says everything the English one says, and is written out", (l) => {
    expect(read(l)).toEqual(read("en"));
    expect(readFileSync(readmePath(l), "utf8").replace(/\r\n/g, "\n"), "run: npm run readme").toBe(readme(l));
  });
});
