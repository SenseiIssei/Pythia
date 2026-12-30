// Vite plugin: puts the lookup of a translation around every text that a file in src/i18n/lang knows (i18n-core.ts).
// Texts nobody has translated keep their code as it is.

import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import type { Plugin } from "vite";
import { hash } from "../src/i18n/hash";
import { isDataFile, translateCalls } from "./i18n-core";

const LANG = "src/i18n/lang";

/** A text from right to left that begins with a name like "Chartaurus" gets an invisible mark, so the whole line still runs from the right. */
export const startsRight = (s: string) => (/^[^\p{L}]*\p{Script=Latin}/u.test(s) && /[\u0590-\u08ff]/.test(s) ? `\u200f${s}` : s);

/** The English texts at least one language has. `all` treats every text as known: the tests use it to show that the calls change nothing. */
export function knownTexts(root = process.cwd()): Set<string> {
  const keys = new Set<string>();
  for (const f of readdirSync(join(root, LANG))) for (const k of Object.keys(JSON.parse(readFileSync(join(root, LANG, f), "utf8")))) keys.add(k);
  return keys;
}

export function translations(all = process.env.I18N_ALL === "1"): Plugin {
  let known: { has(key: string): boolean };
  let root = process.cwd();
  let base = "/";
  return {
    name: "chartaurus-i18n",
    enforce: "pre",
    configResolved(c) {
      root = c.root;
      base = c.base;
    },
    buildStart() {
      known = all ? { has: (k) => !k.includes("|") } : knownTexts(root);
    },
    transform(code, id) {
      const file = id.split("?")[0].replace(/\\/g, "/");
      if (file.includes(`/${LANG}/`)) return { code: JSON.stringify(Object.fromEntries(Object.entries(JSON.parse(code) as Record<string, string>).map(([k, v]) => [hash(k), startsRight(v)]))), map: null };
      if (!/\/src\/.*\.tsx?$/.test(file) || /\/src\/i18n\/|\.(test|fixture|d)\.tsx?$|node_modules/.test(file) || isDataFile(file.slice(file.lastIndexOf("/src/") + 1))) return null;
      const out = translateCalls(code, file, known);
      return out === null ? null : { code: out, map: null };
    },
    // boot.ts reads the language first and asks for the app afterwards. The browser may fetch the app at once.
    transformIndexHtml: {
      order: "post",
      handler(_html, { bundle, chunk: boot }) {
        const main = Object.values(bundle ?? {}).find((c) => c.type === "chunk" && c.moduleIds.some((m) => m.replace(/\\/g, "/").endsWith("/src/main.tsx")));
        if (!main || main.type !== "chunk") return;
        const css = [...(main.viteMetadata?.importedCss ?? [])].map((f) => ({ tag: "link", attrs: { rel: "stylesheet", crossorigin: true, href: base + f }, injectTo: "head" as const }));
        const js = [main.fileName, ...main.imports].filter((f) => f !== boot?.fileName);
        return [...js.map((f) => ({ tag: "link", attrs: { rel: "modulepreload", crossorigin: true, href: base + f }, injectTo: "head" as const })), ...css];
      },
    },
  };
}
