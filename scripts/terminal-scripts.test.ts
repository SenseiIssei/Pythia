import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import { file, pack } from "./terminal-scripts.mjs";

it("is packed for the command line; otherwise run `npm run scripts:terminal`", async () => {
  const packed = await pack();
  expect(packed === readFileSync(file, "utf8").replaceAll("\r\n", "\n")).toBe(true);
  expect(packed.length).toBeLessThan(200_000);
  expect(packed).not.toMatch(/Intl\.|localStorage|document\.|import\.meta/);
}, 60_000);
