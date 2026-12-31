// Reads a script without candles: what is wrong, which settings it has, what
// was left out. Cheap enough to do after every pause while typing.

import { BarSeries } from "../trading/bars";
import { compile, type InputValues, type Program } from "./compile";
import { ScriptError } from "./parse";
import { Run } from "./run";

export type Checked = { ok: Pick<Program, "title" | "strategy" | "inputs" | "notes">; error: null } | { ok: null; error: ScriptError };

export function check(text: string, values: InputValues): Checked {
  try {
    const { title, strategy, inputs, notes } = compile(text, new Run(new BarSeries(1), 3_600_000), values, "");
    return { ok: { title, strategy, inputs, notes }, error: null };
  } catch (error) {
    if (error instanceof ScriptError) return { ok: null, error };
    throw error;
  }
}
