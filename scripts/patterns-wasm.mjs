// Compiles the engine's chart pattern search for the browser and puts it where
// the app loads it from: `npm run patterns`, after a change to
// crates/pythia-core/src/engine/chart_patterns.rs or its numbers. Needs
// `rustup target add wasm32-unknown-unknown`. Paths of this computer stay out
// of the file.

import { execFileSync } from "node:child_process";
import { copyFileSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const cargo = process.env.CARGO_HOME ?? join(homedir(), ".cargo");
const sysroot = execFileSync("rustc", ["--print", "sysroot"], { cwd: root }).toString().trim();
const flags = [[root, "."], [cargo, "cargo"], [sysroot, "rust"]].map(([from, to]) => `--remap-path-prefix=${from}=${to}`);
const out = join(root, "target", "wasm");
execFileSync("cargo", ["build", "--release", "--locked", "--target", "wasm32-unknown-unknown", "-p", "pythia-patterns-wasm", "--target-dir", out], {
  cwd: root,
  stdio: "inherit",
  env: { ...process.env, CARGO_ENCODED_RUSTFLAGS: flags.join("\x1f") },
});
const file = join(root, "src", "trading", "patterns.wasm");
copyFileSync(join(out, "wasm32-unknown-unknown", "release", "pythia_patterns_wasm.wasm"), file);
console.log(`src/trading/patterns.wasm, ${(statSync(file).size / 1024).toFixed(0)} kB`);
