// Things a script can hold besides plain values: lists, maps, tables of
// numbers and objects. They are changed in place, and the newest candle is
// worked out again on every price. So the first change of a thing on the
// newest candle keeps a copy, and the next round starts from that.

import { ScriptError, type At, type TypeName } from "./parse";
import type { Kind, Run, Value } from "./run";

const MOST = 100_000;

export abstract class Thing {
  /** The round in which it was made or last kept. */
  mark = 0;
  /** Keeps what is in it now, and gives back how to return to that. */
  abstract keep(): () => void;
}

export class List extends Thing {
  constructor(public a: Value[]) {
    super();
  }
  keep(): () => void {
    const was = this.a.slice();
    return () => (this.a = was);
  }
}

export class Dict extends Thing {
  constructor(public m = new Map<Value, Value>()) {
    super();
  }
  keep(): () => void {
    const was = new Map(this.m);
    return () => (this.m = was);
  }
}

export class Grid extends Thing {
  constructor(
    public rows: number,
    public cols: number,
    public a: Value[],
  ) {
    super();
  }
  keep(): () => void {
    const { rows, cols } = this;
    const was = this.a.slice();
    return () => {
      this.rows = rows;
      this.cols = cols;
      this.a = was;
    };
  }
}

export interface Field {
  name: string;
  kind: Kind;
}

/** What an object is made of: a type of the script, or something drawn. */
export interface Def {
  name: string;
  fields: Field[];
  index: Map<string, number>;
  /** Types of the script: what stands in the field when nothing is given. */
  source?: { name: string; type: TypeName | null; or: unknown }[];
}

export function def(name: string, fields: Field[]): Def {
  return { name, fields, index: new Map(fields.map((f, i) => [f.name, i])) };
}

export class Obj extends Thing {
  gone = false;
  constructor(
    readonly def: Def,
    public f: Value[],
  ) {
    super();
  }
  keep(): () => void {
    const was = this.f.slice();
    const { gone } = this;
    return () => {
      this.f = was;
      this.gone = gone;
    };
  }
  get(name: string): Value {
    return this.f[this.def.index.get(name)!];
  }
}

export function born<T extends Thing>(r: Run, x: T): T {
  x.mark = r.round;
  return x;
}

export const full = (n: number, at: At) => {
  if (n > MOST) throw new ScriptError(`A list can hold up to ${MOST} values.`, { line: at.line, col: at.col });
};
