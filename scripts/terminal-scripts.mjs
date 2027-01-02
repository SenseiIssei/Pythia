// Packs src/script/terminal.ts for the command line and puts it where
// pythia-server loads it from: `npm run scripts:terminal`, after a change to
// anything in src/script. A test says when it was forgotten.

import { writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { build } from "vite";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
export const file = join(root, "server", "src", "scripts.js");

// Prices of the app come over its window or its network. In a terminal they come
// from the program around it, so these files stay out.
const OUT = {
  "trading/stocks": "export const stockBars = no, streamStockBars = no;",
  "trading/world": 'export const isWorld = (s) => s === "tiingo" || s === "alphavantage", streamWorldBars = no, worldBars = no;',
};
const without = {
  name: "without-window",
  enforce: "pre",
  resolveId(id, from) {
    const at = from && id.startsWith(".") && join(dirname(from), id).replaceAll("\\", "/").split("/src/")[1];
    return at && Object.hasOwn(OUT, at) ? `\0${at}` : null;
  },
  load(id) {
    return id[0] === "\0" && Object.hasOwn(OUT, id.slice(1)) ? `const no = () => { throw new Error("not in a terminal"); };\n${OUT[id.slice(1)]}` : null;
  },
};

export async function pack() {
  const made = await build({
    root,
    configFile: false,
    envFile: false,
    publicDir: false,
    logLevel: "error",
    plugins: [without],
    build: {
      write: false,
      target: "es2023",
      minify: "esbuild",
      lib: { entry: join(root, "src", "script", "terminal.ts"), formats: ["iife"], name: "chartaurus" },
      rollupOptions: { treeshake: { moduleSideEffects: false } },
    },
  });
  const { code } = [made].flat()[0].output[0];
  return `// Made by \`npm run scripts:terminal\` from src/script. Do not change it here.\n${code.trim()}\n`;
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const code = await pack();
  writeFileSync(file, code);
  console.log(`server/src/scripts.js, ${(code.length / 1024).toFixed(0)} kB`);
}
