// The person's own markets above the chart, with live prices. A click shows
// one on the chart. Nothing runs while the page or the window is hidden.

import { useEffect, useState } from "react";
import { ArrowUp, Pencil, Plus, X } from "lucide-react";
import { Button, Change, IconButton, List, ListRow, Sheet, changeTone } from "../design";
import { baseOf, marketLabel, parseMarketKey, type MarketRef } from "../trading/feeds";
import { streamDay, type DayPrice } from "../trading/line";
import { priceIn } from "../trading/quote";
import { MAX_WATCH, raiseWatch, readDays, toggleWatch } from "../trading/watchlist";

/** Prices come every second for each market; the strip is drawn once for all of them. */
const DRAW_MS = 1000;

export function useDays(list: readonly string[]): ReadonlyMap<string, DayPrice> {
  const [days, setDays] = useState<ReadonlyMap<string, DayPrice>>(new Map());
  const id = list.join(",");
  useEffect(() => {
    const markets = list.flatMap((key) => {
      const m = parseMarketKey(key);
      return m ? [{ key, m }] : [];
    });
    const got = new Map<string, DayPrice>();
    let ctrl = new AbortController();
    let stops: (() => void)[] = [];
    let timer = 0;
    const draw = () => {
      timer = 0;
      const fresh = new Map(got);
      got.clear();
      setDays((old) => new Map(markets.flatMap(({ key }) => { const d = fresh.get(key) ?? old.get(key); return d ? [[key, d] as const] : []; })));
    };
    const put = (key: string, d: DayPrice) => {
      got.set(key, d);
      timer ||= window.setTimeout(draw, DRAW_MS);
    };
    const end = () => {
      ctrl.abort();
      stops.forEach((s) => s());
      stops = [];
      window.clearTimeout(timer);
      timer = 0;
    };
    const start = () => {
      ctrl = new AbortController();
      const { signal } = ctrl;
      stops = markets.map(({ key, m }) => streamDay(m, (d) => put(key, d)));
      readDays(markets.filter((x) => x.m.source === "binance").map((x) => x.m.symbol), signal).then(
        (first) => {
          if (signal.aborted) return;
          first.forEach((d, key) => !got.has(key) && got.set(key, d));
          window.clearTimeout(timer);
          draw();
        },
        // The line brings them too, a little later.
        () => {},
      );
    };
    const onVisible = () => {
      end();
      if (document.visibilityState !== "hidden") start();
    };
    onVisible();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      end();
      document.removeEventListener("visibilitychange", onVisible);
    };
    // `id` is the list.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);
  return days;
}

export function WatchStrip({ list, value, onPick, onList, onAdd }: { list: readonly string[]; value: string; onPick: (m: MarketRef) => void; onList: (list: string[]) => void; onAdd: () => void }) {
  const days = useDays(list);
  const [editing, setEditing] = useState(false);
  const rows = list.flatMap((key) => {
    const m = parseMarketKey(key);
    return m ? [{ key, m, day: days.get(key) }] : [];
  });
  return (
    <nav aria-label="My markets" className="pt-noscrollbar -mx-1 flex gap-1 overflow-x-auto px-1 sm:flex-wrap sm:overflow-visible">
      {rows.map(({ key, m, day }) => (
        <button
          key={key}
          type="button"
          aria-pressed={key === value}
          onClick={() => onPick(m)}
          title={`Show ${marketLabel(m)} on the chart`}
          className={`inline-flex min-h-[36px] shrink-0 items-center gap-1.5 rounded-control border px-2.5 text-[13px] transition-colors ${key === value ? "border-accent bg-surface" : "border-transparent hover:bg-surface-2"}`}
        >
          <span className="font-semibold text-ink">{marketLabel(m)}</span>
          <span className="tabular text-muted">{day ? priceIn(m, day.price) : "..."}</span>
          {day?.change != null && <Change pct={day.change * 100} tone={changeTone(day.change * 100)} size="sm" />}
        </button>
      ))}
      <button
        type="button"
        onClick={rows.length ? () => setEditing(true) : onAdd}
        aria-label={rows.length ? "Edit my markets" : undefined}
        title={rows.length ? "Edit my markets" : undefined}
        className="inline-flex min-h-[36px] min-w-[36px] shrink-0 items-center justify-center rounded-control px-2.5 text-[13px] font-semibold text-muted hover:bg-surface-2 hover:text-ink"
      >
        {rows.length ? <Pencil size={15} aria-hidden /> : "Add markets to keep an eye on"}
      </button>
      <Sheet
        open={editing}
        onClose={() => setEditing(false)}
        title="My markets"
        footer={
          <Button
            icon={Plus}
            disabled={rows.length >= MAX_WATCH}
            onClick={() => {
              setEditing(false);
              onAdd();
            }}
          >
            Add a market
          </Button>
        }
      >
        <p className="text-[13px] leading-snug text-muted">Up to {MAX_WATCH}, with the change over 24 hours. <span className="hidden sm:inline">The star beside the market's name on the chart adds and removes it too. </span>Kept on this device.</p>
        {rows.length === 0 ? (
          <p className="py-6 text-center text-sm text-muted">The list is empty.</p>
        ) : (
          <List>
            {rows.map(({ key, m }, i) => (
              <ListRow
                key={key}
                ticker={baseOf(m)}
                title={marketLabel(m)}
                right={
                  <span className="flex gap-2">
                    {i > 0 && <IconButton icon={ArrowUp} label={`Move ${marketLabel(m)} up`} onClick={() => onList(raiseWatch(list, key))} />}
                    <IconButton icon={X} label={`Remove ${marketLabel(m)}`} onClick={() => onList(toggleWatch(list, key))} />
                  </span>
                }
              />
            ))}
          </List>
        )}
      </Sheet>
    </nav>
  );
}
