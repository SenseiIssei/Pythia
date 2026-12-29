// The lines of an order that is being planned. Apart from the chart, which is
// big and only loaded where one is shown.

/** The trade being planned: prices a person can drag. */
export interface PlanLines {
  entry: number | null;
  stop: number | null;
  target: number | null;
  /** When it is sold in parts. */
  target2?: number | null;
  target3?: number | null;
  /** What it would bring there, beside the name. */
  notes?: Partial<Record<PlanField, string>>;
}
export type PlanField = "entry" | "stop" | TargetField;
export type TargetField = "target" | "target2" | "target3";
/** The same line of a plan that has one target. */
export const oneTarget = (f: PlanField) => (f === "entry" || f === "stop" ? f : "target");
export const TARGETS: readonly TargetField[] = ["target", "target2", "target3"];
