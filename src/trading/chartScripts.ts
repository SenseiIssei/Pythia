// How a script meets the chart. Only this shape is known here; the code that
// reads and runs scripts (src/script) is loaded when somebody uses one.

import type { Palette } from "../design/tokens";
import type { BarSeries } from "./bars";
import type { FlowArea } from "./flow";

export interface ScriptValue {
  name: string;
  value: number;
  color: string;
}

export interface ChartScript {
  title: string;
  /** Has something for a strip of its own under the candles. */
  strip: boolean;
  /** Goes on with the candles for a moment. False when there is more to do. */
  ready(s: BarSeries, tfMs: number): boolean;
  /** Draws onto the candles: first what lies behind them, then the rest. */
  onPrice(ctx: CanvasRenderingContext2D, pal: Palette, ser: readonly string[], a: FlowArea, y: (p: number) => number, behind: boolean): void;
  under(ctx: CanvasRenderingContext2D, pal: Palette, ser: readonly string[], a: FlowArea): void;
  values(i: number, pal: Palette, ser: readonly string[]): ScriptValue[];
}

/** One script with its settings. `key` changes with every change that matters. */
export interface ScriptSpec {
  key: string;
  /** `redraw` is called when something a script waited for is here. */
  make: (redraw?: () => void) => ChartScript;
}
