// The market on the chart and its day in one line: at the top of the window on
// a wide screen, above the chart on a phone.

import { _t } from "../i18n/t";
import { memo, useMemo } from "react";
import { ChevronDown, Star } from "lucide-react";
import { signedPct } from "../design";
import { accountFor, useChosenAccount } from "../account";
import { useFreeCash } from "../freeCash";
import { liveMode } from "../live";
import { useStorePick } from "../store";
import { inMoney, lastCurrency } from "../ticket";
import { marketKey, marketLabel, type MarketRef } from "../trading/feeds";
import { priceIn, sumIn } from "../trading/quote";
import { MAX_WATCH } from "../trading/watchlist";
import { Menu } from "./Menu";
import { WatchStrip, useDays } from "./WatchStrip";

export interface MarketBarProps {
  market: MarketRef;
  watch: readonly string[];
  onWatch: (list: string[]) => void;
  onStar: () => void;
  onPick: (m: MarketRef) => void;
  onChoose: () => void;
  onAdd: () => void;
}

export function MarketBar({ market, watch, onWatch, onStar, onPick, onChoose, onAdd }: MarketBarProps) {
  const key = marketKey(market);
  const day = useDays(useMemo(() => [key], [key])).get(key);
  const tone = (day?.change ?? 0) > 0 ? "text-up" : (day?.change ?? 0) < 0 ? "text-down" : "text-ink";
  const watched = watch.includes(key);
  const full = !watched && watch.length >= MAX_WATCH;
  const fact = (name: string, value: string | undefined, wide: string) =>
    value && (
      <span className={`hidden whitespace-nowrap text-muted ${wide}`}>
        {name} <span className="text-ink">{value}</span>
      </span>
    );
  return (
    <div className="tabular flex min-w-0 items-center gap-x-4 gap-y-1 text-[13px] max-lg:flex-wrap">
      <div className="flex items-center">
        <button type="button" onClick={onChoose} title="Choose a market (S)" className="flex h-9 items-center gap-1 whitespace-nowrap rounded-control px-2 text-[15px] font-bold text-ink hover:bg-surface-2 lg:h-8">
          {marketLabel(market)}
          <ChevronDown size={15} aria-hidden className="text-faint" />
        </button>
        <button
          type="button"
          aria-pressed={watched}
          aria-label={watched ? "Remove from my markets" : "Add to my markets"}
          title={full ? `My markets holds ${MAX_WATCH}. Remove one first.` : `${watched ? "Remove from" : "Add to"} my markets (W)`}
          disabled={full}
          onClick={onStar}
          className={`inline-flex h-9 w-8 items-center justify-center rounded-control hover:bg-surface-2 disabled:opacity-40 lg:h-8 ${watched ? "text-warn" : "text-faint hover:text-ink"}`}
        >
          <Star size={15} aria-hidden fill={watched ? "currentColor" : "none"} />
        </button>
      </div>
      <span className={`text-[16px] font-bold ${tone}`}>{day ? priceIn(market, day.price) : "..."}</span>
      {day?.change != null && (
        <span className={tone} title="Over 24 hours">
          {signedPct(day.change * 100)}
        </span>
      )}
      {fact(_t("High"), day?.high ? priceIn(market, day.high) : undefined, "xl:inline")}
      {fact(_t("Low"), day?.low ? priceIn(market, day.low) : undefined, "xl:inline")}
      {fact(_t("Volume"), day?.volume ? sumIn(market, day.volume) : undefined, "2xl:inline")}
      <Menu label="My markets" title="The markets you marked with the star, with live prices">
        {(close) => (
          <WatchStrip
            list={watch}
            value={key}
            onPick={(m) => {
              onPick(m);
              close();
            }}
            onList={onWatch}
            onAdd={onAdd}
          />
        )}
      </Menu>
      {liveMode() !== "none" && <Free />}
    </div>
  );
}

/** Kept as it is when the price beside it moves. */
const Free = memo(function Free() {
  const chosen = useChosenAccount();
  const { route, currency } = useStorePick((s) => ({ route: accountFor(chosen, s.live), currency: lastCurrency() }));
  const free = useFreeCash("crypto", route, currency);
  if (free == null) return null;
  return (
    <span className="ms-auto whitespace-nowrap text-muted" title="Free money in the account chosen at the right">
      Free <span className="text-ink">{inMoney(currency).money(free)}</span>
    </span>
  );
});
