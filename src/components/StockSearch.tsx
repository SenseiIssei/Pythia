// Find a US share for the order window. The search runs in the program's core,
// which keeps the Alpaca key; picking one adds it to the markets and selects it.

import { useEffect, useState } from "react";
import { inputCls } from "../design";
import { addStockMarket, searchStocks, type StockHit } from "../trading/stocks";
import { alarmMarkets } from "../trading/shareMarket";

/** Hits shown at once; the core finds up to twenty. */
const SHOWN = 6;

export function StockSearch({ onPick }: { onPick: (marketId: string) => void }) {
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<StockHit[]>([]);
  const [note, setNote] = useState<string | null>(null);
  const [adding, setAdding] = useState<string | null>(null);

  useEffect(() => {
    if (!query.trim()) {
      setHits([]);
      setNote(null);
      return;
    }
    let live = true;
    const id = setTimeout(() => {
      searchStocks(query).then(
        (h) => {
          if (!live) return;
          setHits(h.slice(0, SHOWN));
          setNote(h.length === 0 ? "Nothing matches." : null);
        },
        (e) => live && setNote(String(e instanceof Error ? e.message : e)),
      );
    }, 200);
    return () => {
      live = false;
      clearTimeout(id);
    };
  }, [query]);

  const pick = (symbol: string) => {
    setAdding(symbol);
    setNote(null);
    addStockMarket(symbol, alarmMarkets()).then(
      (id) => {
        setAdding(null);
        setQuery("");
        onPick(id);
      },
      (e) => {
        setAdding(null);
        setNote(String(e instanceof Error ? e.message : e));
      },
    );
  };

  return (
    <div className="space-y-1.5">
      <input type="search" aria-label="Find a US share" value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === "Enter" && hits[0] && (e.preventDefault(), pick(hits[0].symbol))} placeholder="Find a US share: AAPL, Apple" className={inputCls} />
      {hits.length > 0 && (
        <ul className="divide-y divide-line overflow-hidden rounded-card bg-surface-2">
          {hits.map((h) => (
            <li key={h.symbol}>
              <button type="button" disabled={adding != null} onClick={() => pick(h.symbol)} className="flex w-full items-baseline gap-2 px-3 py-2 text-start text-[13px] hover:bg-surface-3 disabled:opacity-60">
                <span className="font-medium text-ink">{h.symbol}</span>
                <span className="min-w-0 flex-1 truncate text-muted">{adding === h.symbol ? "Adding" : h.name}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {note && <p className="text-[13px] text-muted">{note}</p>}
    </div>
  );
}
