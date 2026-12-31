// One of the smaller charts beside the first one (trading/split.ts). It has
// its own candle length and, if wanted, its own market. Indicators, tools and
// drawings are those of the page: a line drawn on one hour shows on five
// minutes too.

import { useMemo } from "react";
import { ChevronDown, Link2 } from "lucide-react";
import { useAlarms } from "../trading/alarmStore";
import { isPrice } from "../trading/alarms";
import { TIMEFRAMES, marketLabel, parseMarketKey, type Timeframe } from "../trading/feeds";
import { useDayLevels, type DayLevels } from "../trading/levels";
import { PANE_BARS, type Pane } from "../trading/split";
import { CandleChart } from "./CandleChart";
import type { ChartView } from "./ChartCanvas";
import type { OwnScript } from "../script/store";
import type { PatternMark } from "../trading/patterns";

const NONE: PatternMark[] = [];
const ignore = () => {};

export interface SidePaneProps extends Omit<ChartView, "tf" | "alerts" | "levels" | "scripts"> {
  scripts?: readonly OwnScript[];
  pane: Pane;
  /** The first chart's market, its day levels, and whether they are wanted at all. */
  main: string;
  mainLevels: DayLevels | null;
  wantLevels: boolean;
  onChange: (p: Partial<Pane>) => void;
  onChoose: () => void;
}

export function SidePane({ pane, main, mainLevels, wantLevels, plan, onChange, onChoose, ...view }: SidePaneProps) {
  const key = pane.market ?? main;
  const market = useMemo(() => parseMarketKey(key)!, [key]);
  const same = key === main;
  const { alarms } = useAlarms();
  const alerts = useMemo(() => alarms.flatMap((a) => (a.on && isPrice(a) && a.market === key ? [a.rule.level] : [])), [alarms, key]);
  const own = useDayLevels(market, wantLevels && !same);
  const name = marketLabel(market);
  return (
    <>
      <div className="flex h-9 items-center gap-1">
        <button type="button" onClick={onChoose} title="Choose a market for this chart" className="flex min-w-0 items-center gap-1 rounded-control px-1 text-start text-[15px] font-semibold text-ink hover:text-accent">
          <span className="truncate">{name}</span>
          <ChevronDown size={15} aria-hidden className="shrink-0 text-muted" />
        </button>
        {pane.market && (
          <button type="button" onClick={() => onChange({ market: null })} aria-label="Follow the first chart's market again" title="Follow the first chart's market again" className="inline-flex h-8 w-8 items-center justify-center rounded-control text-muted hover:bg-surface-2 hover:text-ink">
            <Link2 size={15} aria-hidden />
          </button>
        )}
        <select aria-label={`Candle length of ${name}`} value={pane.tf} onChange={(e) => onChange({ tf: e.target.value as Timeframe })} className="ms-auto h-8 rounded-control bg-surface-2 px-2 text-[13px] font-semibold text-ink">
          {TIMEFRAMES.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
      </div>
      <div className="min-h-0 flex-1">
        <CandleChart {...view} market={market} tf={pane.tf} cap={PANE_BARS} plan={same ? plan : null} alerts={alerts} levels={(same ? mainLevels : own)?.list ?? undefined} patterns={NONE} onLast={ignore} />
      </div>
    </>
  );
}
