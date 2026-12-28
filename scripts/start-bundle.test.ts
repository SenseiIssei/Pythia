import { existsSync, readFileSync } from "node:fs";
import { dirname, join, normalize } from "node:path";
import { describe, expect, it } from "vitest";

/** Every own file that loads before the first page shows: the static imports from main.tsx on. */
function startFiles(): Map<string, number> {
  const seen = new Map<string, number>();
  const todo = ["src/main.tsx"];
  while (todo.length) {
    const file = todo.pop()!;
    if (seen.has(file)) continue;
    const text = readFileSync(file, "utf8");
    seen.set(file, text.length);
    for (const m of text.matchAll(/^(?:import|export)\s+(?!type\b)(?:[^"';]*?\sfrom\s+)?"(\.[^"]+)"/gm)) {
      const base = normalize(join(dirname(file), m[1])).replace(/\\/g, "/");
      const hit = [base, `${base}.ts`, `${base}.tsx`, `${base}/index.ts`, `${base}/index.tsx`].find((p) => /\.\w+$/.test(p) && existsSync(p));
      if (hit && /\.tsx?$/.test(hit)) todo.push(hit);
    }
  }
  return seen;
}

describe("the start bundle", () => {
  const files = startFiles();

  it("holds Home and the frame, and nothing that only some people open", () => {
    expect(files.has("src/pages/Home.tsx")).toBe(true);
    for (const heavy of [
      "src/pages/Autopilot.tsx",
      "src/trading/taxFiles.ts",
      "src/trading/journalImport.ts",
      "src/components/AssetDetail.tsx",
      "src/components/LegalGate.tsx",
      "src/components/Onboarding.tsx",
      "src/engine/paperEngine.ts",
      "src/engine/tauriEngine.ts",
      "src/engine/serverClient.ts",
      "src/glossary.ts",
      "src/pagekit/index.tsx",
    ])
      expect(files.has(heavy), `${heavy} loads with every start`).toBe(false);
  });
});
