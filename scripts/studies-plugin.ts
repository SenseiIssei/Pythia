// Vite plugin: the lab's write-ups for the Research page.
//
// There are hundreds of them, several megabytes of text. The app gets a small
// index (what the list shows, worked out by src/studies.ts) as the module
// `virtual:study-index`, and the texts in packs of about 150 kB, of which it
// reads one when somebody opens a study.

import { createHash } from "node:crypto";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import type { Plugin } from "vite";
import { studyFacts, studyTable, type StudyFacts, type StudyIndex } from "../src/studies";

const LAB = "research/lab";
const PACK = 150_000;
const ID = "virtual:study-index";

export function packStudies(docs: Record<string, string>, readme: string): { index: StudyIndex; packs: Record<string, string> } {
  const names = Object.keys(docs).sort();
  const facts: Record<string, StudyFacts> = {};
  const packs: Record<string, string> = {};
  const files: string[] = [];
  let part: Record<string, string> = {};
  let size = 0;
  const close = () => {
    if (!size) return;
    const text = JSON.stringify(part);
    const file = `assets/studies-${createHash("sha256").update(text).digest("hex").slice(0, 10)}.json`;
    packs[file] = text;
    files.push(file);
    part = {};
    size = 0;
  };
  const inPack: Record<string, number> = {};
  for (const name of names) {
    if (size + docs[name].length > PACK) close();
    facts[name] = studyFacts(docs[name], name);
    part[name] = docs[name];
    size += docs[name].length;
    inPack[name] = files.length;
  }
  close();
  return { index: { table: studyTable(readme, names), facts, files, inPack }, packs };
}

export function studies(root = process.cwd()): Plugin {
  let made: ReturnType<typeof packStudies> | null = null;
  const make = () => {
    if (made) return made;
    const dir = join(root, LAB, "results");
    const docs: Record<string, string> = {};
    for (const f of readdirSync(dir)) if (f.endsWith(".md")) docs[f.slice(0, -3)] = readFileSync(join(dir, f), "utf8");
    return (made = packStudies(docs, readFileSync(join(root, LAB, "README.md"), "utf8")));
  };
  return {
    name: "pythia-studies",
    resolveId: (id) => (id === ID ? `\0${ID}` : null),
    // Parsed from a string: quicker than the same data written out as code.
    load: (id) => (id === `\0${ID}` ? `export default JSON.parse(${JSON.stringify(JSON.stringify(make().index))})` : null),
    generateBundle() {
      for (const [fileName, source] of Object.entries(make().packs)) this.emitFile({ type: "asset", fileName, source });
    },
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const text = made?.packs[(req.url ?? "").split("?")[0].replace(/^\//, "")];
        if (!text) return next();
        res.setHeader("content-type", "application/json");
        res.end(text);
      });
    },
  };
}
