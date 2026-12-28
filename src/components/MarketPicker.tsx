// Choosing the market for the chart: the busiest ones of a source, searchable.
// The list is read when this opens, not before.

import { useEffect, useMemo, useRef, useState } from "react";
import { Search } from "lucide-react";
import { Button, Change, List, ListRow, Notice, Segmented, Sheet, changeTone, compactMoney, inputCls, price } from "../design";
import { LoadingRows } from "../pagekit";
import { baseOf, listMarkets, marketLabel, type MarketRef, type MarketRow, type Source } from "../trading/feeds";
import { ONE_EXCHANGE, searchStocks, type StockHit } from "../trading/stocks";

const SHOWN = 60;

export function MarketPicker({ open, onClose, value, onPick }: { open: boolean; onClose: () => void; value: MarketRef; onPick: (m: MarketRef) => void }) {
  const [source, setSource] = useState<Source>(value.source);
  const [query, setQuery] = useState("");
  const [rows, setRows] = useState<MarketRow[] | null>(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const field = useRef<HTMLInputElement>(null);
  // US shares are searched by name in the program's core, a moment after typing stops.
  const [hits, setHits] = useState<StockHit[] | null>(null);
  const [hitsError, setHitsError] = useState<string | null>(null);
  const shares = source === "alpaca";
  useEffect(() => {
    if (!open || !shares) return;
    let live = true;
    const id = setTimeout(() => {
      setHitsError(null);
      searchStocks(query).then(
        (h) => live && setHits(h),
        (e) => live && setHitsError(String(e instanceof Error ? e.message : e)),
      );
    }, 200);
    return () => {
      live = false;
      clearTimeout(id);
    };
  }, [open, shares, query]);

  // Type at once with a keyboard; on a phone the list matters more than its keyboard.
  useEffect(() => {
    if (!open || !window.matchMedia?.("(pointer: fine)").matches) return;
    const id = requestAnimationFrame(() => field.current?.focus());
    return () => cancelAnimationFrame(id);
  }, [open]);

  useEffect(() => {
    if (!open) {
      setRows(null);
      setQuery("");
      return;
    }
    const ctrl = new AbortController();
    setRows(null);
    setError(false);
    listMarkets(source, ctrl.signal).then(setRows, () => !ctrl.signal.aborted && setError(true));
    return () => ctrl.abort();
  }, [open, source, attempt]);

  const shown = useMemo(() => {
    const q = query.trim().toUpperCase().replace(/[/\s-]/g, "");
    return (rows ?? []).filter((r) => !q || r.symbol.toUpperCase().includes(q)).slice(0, SHOWN);
  }, [rows, query]);

  const pick = (r: MarketRow) => {
    onPick({ source: r.source, symbol: r.symbol });
    onClose();
  };

  return (
    <Sheet open={open} onClose={onClose} title="Choose a market">
      <div className="space-y-3">
        <Segmented<Source>
          label="Source"
          value={source}
          onChange={setSource}
          options={[
            { id: "binance", label: "Coins (spot)" },
            { id: "hyperliquid", label: "Perps, also on shares" },
            { id: "alpaca", label: "US shares" },
          ]}
        />
        <label className="relative block">
          <span className="sr-only">Search markets</span>
          <Search size={17} aria-hidden className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-faint" />
          <input ref={field} type="search" value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => {
              if (e.key !== "Enter" || !query.trim()) return;
              if (shares) {
                if (hits?.[0]) {
                  onPick({ source: "alpaca", symbol: hits[0].symbol });
                  onClose();
                }
              } else if (shown[0]) pick(shown[0]);
            }} placeholder={shares ? "AAPL, Apple, SPY" : "BTC, SOL, NVDA"} className={`${inputCls} pl-10`} />
        </label>
        {source === "hyperliquid" && (
          <p className="text-[13px] leading-snug text-muted">
            Perps are contracts that follow a price; you do not own the coin or the share. Those on shares trade day and night and can differ from the stock exchange price.
          </p>
        )}
        {shares ? (
          <>
            <p className="text-[13px] leading-snug text-muted">{ONE_EXCHANGE}</p>
            {hitsError ? (
              <Notice tone="warning">{hitsError}</Notice>
            ) : !query.trim() ? (
              <p className="py-6 text-center text-sm text-muted">Type a symbol or a company name.</p>
            ) : hits == null ? (
              <LoadingRows rows={4} label="Searching" />
            ) : hits.length === 0 ? (
              <p className="py-6 text-center text-sm text-muted">Nothing matches.</p>
            ) : (
              <List>
                {hits.map((h) => (
                  <ListRow
                    key={h.symbol}
                    ticker={h.symbol}
                    title={h.symbol}
                    subtitle={h.name}
                    selected={value.source === "alpaca" && value.symbol === h.symbol}
                    chevron={false}
                    onClick={() => {
                      onPick({ source: "alpaca", symbol: h.symbol });
                      onClose();
                    }}
                    right={h.exchange}
                  />
                ))}
              </List>
            )}
          </>
        ) : error ? (
          <Notice tone="warning" action={<Button variant="secondary" size="sm" onClick={() => setAttempt((n) => n + 1)}>Try again</Button>}>
            The list could not be read. Check your connection.
          </Notice>
        ) : rows == null ? (
          <LoadingRows rows={6} label="Loading markets" />
        ) : shown.length === 0 ? (
          <p className="py-6 text-center text-sm text-muted">Nothing matches.</p>
        ) : (
          <List>
            {shown.map((r) => (
              <ListRow
                key={r.symbol}
                ticker={baseOf(r)}
                title={marketLabel(r)}
                subtitle={`${compactMoney(r.volume)} traded in 24 h`}
                selected={r.source === value.source && r.symbol === value.symbol}
                chevron={false}
                onClick={() => pick(r)}
                right={price(r.price)}
                rightSub={r.change != null ? <Change pct={r.change * 100} tone={changeTone(r.change * 100)} size="sm" /> : undefined}
              />
            ))}
          </List>
        )}
      </div>
    </Sheet>
  );
}
