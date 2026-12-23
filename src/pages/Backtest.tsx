import { useState } from "react";
import { useStore } from "../store";
import { Page, Segmented } from "../design";
import { MadeUpBacktest } from "../components/MadeUpBacktest";
import { RealBacktest } from "../components/RealBacktest";

/** Kinds that need several markets, a model or their own candles. */
const NOT_HERE = ["pairs", "prob-edge", "manual", "arb", "candles"];

export function Backtest() {
  const { strategies } = useStore();
  const [prices, setPrices] = useState<"real" | "made-up">("real");
  const testable = strategies.filter((s) => !NOT_HERE.includes(s.kind));
  return (
    <Page title="Backtest" subtitle="Replay a strategy on past prices, with the same signal code as the live engine and with real costs, to see how it would have done.">
      <Segmented
        label="Prices"
        value={prices}
        onChange={setPrices}
        options={[
          { id: "real", label: "Real prices" },
          { id: "made-up", label: "Made-up market" },
        ]}
      />
      {prices === "real" ? <RealBacktest strategies={testable} /> : <MadeUpBacktest strategies={testable} />}
    </Page>
  );
}
