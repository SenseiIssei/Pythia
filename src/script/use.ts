// Loads what runs scripts only once a chart really has one.

import { useEffect, useMemo, useRef, useState } from "react";
import type { ScriptSpec } from "../trading/chartScripts";
import type { MarketRef } from "../trading/feeds";
import type { ScriptError } from "./parse";
import type { OwnScript } from "./store";

type Live = typeof import("./live");
let loaded: Live | null = null;
const NONE: readonly ScriptSpec[] = [];

export function useScriptSpecs(list: readonly OwnScript[] | undefined, symbol: string, market: MarketRef, tell?: (e: ScriptError | null) => void): readonly ScriptSpec[] {
  const wanted = !!list?.length;
  const [live, setLive] = useState(loaded);
  const told = useRef(tell);
  told.current = tell;
  useEffect(() => {
    if (!wanted || live) return;
    let gone = false;
    // Without a connection a web page may miss it; the chart itself still works.
    void import("./live").then(
      (m) => {
        loaded = m;
        if (!gone) setLive(m);
      },
      () => {},
    );
    return () => {
      gone = true;
    };
  }, [wanted, live]);
  return useMemo(() => (live && list?.length ? list.map((x, i) => live.specOf(String(x.id), x.text, x.values, symbol, i === 0 && tell ? (e) => told.current?.(e) : undefined, market)) : NONE), [live, list, symbol, market.source, market.symbol, !tell]);
}
