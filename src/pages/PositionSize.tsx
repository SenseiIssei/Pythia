import { useState } from "react";
import { Page } from "../design";
import { EMPTY_PLAN, PositionCalc } from "../components/PositionCalc";
import type { PlanDraft } from "../trading/planState";
import { HonestNote } from "../components/HonestNote";

/** The position calculator on its own, for anything: coins, shares, funds. */
export function PositionSize() {
  const [draft, setDraft] = useState<PlanDraft>(EMPTY_PLAN);
  return (
    <Page title="Position size" subtitle="How much to buy so that a wrong trade costs only what you decided beforehand. Nothing is ordered here.">
      <PositionCalc draft={draft} onChange={setDraft} base={null} venue={null} title="Your trade" help />
      <HonestNote />
    </Page>
  );
}
