// Lists the texts of the app for translation: node scripts/i18n-list.ts [--missing zh-CN] [part of a path ...]
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { isDataFile, parse, sites } from "./i18n-core.ts";

export function sources(dir = "src"): string[] {
  return readdirSync(dir, { recursive: true, encoding: "utf8" })
    .map((f) => join(dir, f).replace(/\\/g, "/"))
    .filter((f) => /\.tsx?$/.test(f) && !/\.(test|fixture|d)\.tsx?$/.test(f) && !f.startsWith("src/i18n/") && !isDataFile(f))
    .sort();
}

/** Each text with the files it is in. */
export function texts(files = sources()): Map<string, string[]> {
  const all = new Map<string, string[]>();
  for (const f of files)
    for (const s of sites(parse(readFileSync(f, "utf8"), f)).values()) {
      const at = all.get(s.key);
      if (!at) all.set(s.key, [f]);
      else if (!at.includes(f)) at.push(f);
    }
  return all;
}

if (process.argv[1]?.replace(/\\/g, "/").endsWith("scripts/i18n-list.ts")) {
  const args = process.argv.slice(2);
  const at = args.indexOf("--missing");
  const lang = at < 0 ? null : args.splice(at, 2)[1];
  const have = lang ? JSON.parse(readFileSync(`src/i18n/lang/${lang}.json`, "utf8")) : {};
  for (const [key, files] of texts(sources().filter((f) => !args.length || args.some((a) => f.includes(a))))) if (!(key in have)) console.log(`${files[0].slice(4)}\t${JSON.stringify(key)}`);
}
