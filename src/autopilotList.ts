// The autopilots for pages that only show them. The Autopilot page has the
// full set with its actions (useAutopilotApi in pages/Autopilot.tsx); taking it
// from there would load that whole page with Home.

import { useMemo } from "react";
import { useMockAutopilot } from "./autopilotMock";
import { useStore } from "./store";
import type { AutopilotStatus } from "./types";

export function useAutopilotList(): { loading: boolean; mocked: boolean; autopilots: AutopilotStatus[] } {
  const store = useStore();
  const names = useMemo(() => Object.fromEntries(store.strategies.map((s) => [s.id, s.name])), [store.strategies]);
  // A build-time constant: a production build leaves the sample data out.
  const mock = import.meta.env.DEV ? useMockAutopilot(names) : null; // eslint-disable-line react-hooks/rules-of-hooks
  if (mock) return { loading: mock.loading, mocked: true, autopilots: mock.autopilots };
  return { loading: store.portfolio.equity <= 0 && store.markets.length === 0, mocked: false, autopilots: store.autopilots };
}
