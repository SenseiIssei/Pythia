// Choosing the market for the chart: the ones of a source, busiest first, searchable.
// The list is read when this opens, not before, and let go when it closes.

import { useEffect, useMemo, useRef, useState } from "react";
import { Search } from "lucide-react";
import { Button, Change, List, ListRow, Notice, Segmented, Sheet, changeTone, compactMoney, inputCls } from "../design";
import { LoadingRows } from "../pagekit";
import { baseOf, listAll, marketLabel, type MarketRef, type MarketRow } from "../trading/feeds";
import { inDollars, priceIn, quoteOf } from "../trading/quote";
import { ONE_EXCHANGE, searchStocks } from "../trading/stocks";
import { KEY_PAGE, pairName, WorldError, isWorld, pairsFor, searchWorld, type World } from "../trading/world";

const SHOWN = 60;

type Kind = "binance" | "hyperliquid" | "shares" | "world";
const kindOf = (m: MarketRef): Kind => (m.source === "alpaca" || (isWorld(m.source) && quoteOf(m) === "USD" && !m.symbol.startsWith("FX:")) ? "shares" : isWorld(m.source) ? "world" : m.source === "hyperliquid" ? "hyperliquid" : "binance");

/** A market found by its name. */
interface Hit {
  market: MarketRef;
  name: string;
  place: string;
}

/** Shares at Alpaca, and at Tiingo for whoever has only that key. */
async function findShares(query: string): Promise<Hit[]> {
  try {
    return (await searchStocks(query)).map((h) => ({ market: { source: "alpaca", symbol: h.symbol }, name: h.name, place: h.exchange }));
  } catch (e) {
    return searchWorld("tiingo", query).then(
      (list) => list.map((h) => ({ market: { source: "tiingo", symbol: h.symbol }, name: h.name, place: h.place })),
      // Neither key is there: the first answer says what to do.
      (other) => Promise.reject(other instanceof WorldError && other.code !== "nokey" && other.code !== "none" ? other : e),
    );
  }
}

/**
 * `money`: "any" for the chart; "dollars" where results are counted in dollars;
 * "live" where prices must also keep coming without a limit.
 */
export function MarketPicker({ open, onClose, value, onPick, money = "dollars" }: { open: boolean; onClose: () => void; value: MarketRef; onPick: (m: MarketRef) => void; money?: "any" | "dollars" | "live" }) {
  const [source, setSource] = useState<Kind>(kindOf(value));
  /** The money of the coin pairs shown; "" for all. */
  const [quote, setQuote] = useState("USDT");
  const [query, setQuery] = useState("");
  const [rows, setRows] = useState<MarketRow[] | null>(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const field = useRef<HTMLInputElement>(null);
  // US shares are searched by name in the program's core, a moment after typing stops.
  const [hits, setHits] = useState<Hit[] | null>(null);
  const [hitsError, setHitsError] = useState<string | null>(null);
  const shares = source === "shares";
  const world = source === "world";
  useEffect(() => {
    if (!open || !shares) return;
    let live = true;
    const id = setTimeout(() => {
      setHitsError(null);
      (money === "live" ? searchStocks(query).then((l) => l.map((h): Hit => ({ market: { source: "alpaca", symbol: h.symbol }, name: h.name, place: h.exchange }))) : findShares(query)).then(
        (h) => live && setHits(h),
        (e) => live && setHitsError(String(e instanceof Error ? e.message : e)),
      );
    }, 350);
    return () => {
      live = false;
      clearTimeout(id);
    };
  }, [open, shares, query, money]);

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
    if (source !== "binance" && source !== "hyperliquid") return;
    const ctrl = new AbortController();
    setRows(null);
    setError(false);
    listAll(source, ctrl.signal).then(setRows, () => !ctrl.signal.aborted && setError(true));
    return () => ctrl.abort();
  }, [open, source, attempt]);

  const shown = useMemo(() => {
    const q = query.trim().toUpperCase().replace(/[/\s-]/g, "");
    const fit = (rows ?? []).filter((r) => (money === "any" || inDollars(r)) && (!q || r.symbol.toUpperCase().includes(q)));
    const mine = quote && source === "binance" ? fit.filter((r) => quoteOf(r) === quote) : fit;
    // Typed "BTCEUR" while USDT pairs are shown: the pair is meant.
    return (mine.length > 0 || !q ? mine : fit).slice(0, SHOWN);
  }, [rows, query, quote, source, money]);
  /** The moneys with the most trading first. */
  const quotes = useMemo(() => (source === "binance" ? [...new Set((rows ?? []).filter((r) => money === "any" || inDollars(r)).map((r) => quoteOf(r)!))] : []), [rows, source, money]);

  const pick = (r: MarketRef) => {
    onPick({ source: r.source, symbol: r.symbol });
    onClose();
  };

  return (
    <Sheet open={open} onClose={onClose} title="Choose a market">
      <div className="space-y-3">
        <Segmented<Kind>
          label="Source"
          value={source}
          onChange={setSource}
          options={[
            { id: "binance", label: "Coins (spot)" },
            { id: "hyperliquid", label: "Perps" },
            { id: "shares", label: "US shares" },
            ...(money === "live" ? [] : [{ id: "world" as const, label: "World" }]),
          ]}
        />
        <label className="relative block">
          <span className="sr-only">Search markets</span>
          <Search size={17} aria-hidden className="pointer-events-none absolute start-3.5 top-1/2 -translate-y-1/2 text-faint" />
          <input ref={field} type="search" value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => {
              if (e.key !== "Enter" || !query.trim()) return;
              if (shares) {
                if (hits?.[0]) pick(hits[0].market);
              } else if (world) {
                const p = pairsFor(query)[0];
                if (p) pick({ source: "tiingo", symbol: `FX:${p}` });
              } else if (shown[0]) pick(shown[0]);
            }} placeholder={shares ? "AAPL, Apple, SPY" : world ? "EUR/USD, gold, SAP" : "BTC, SOL, NVDA"} className={`${inputCls} ps-10`} />
        </label>
        {quotes.length > 1 && (
          <label className="flex items-center gap-2 text-[13px] text-muted">
            <span>Priced in</span>
            <select value={quote} onChange={(e) => setQuote(e.target.value)} className="h-8 rounded-control bg-surface-2 px-2 text-[13px] font-semibold text-ink">
              <option value="">Any</option>
              {quotes.map((q) => (
                <option key={q} value={q}>
                  {q}
                </option>
              ))}
            </select>
          </label>
        )}
        {source === "hyperliquid" && (
          <p className="text-[13px] leading-snug text-muted">
            Perps are contracts that follow a price; you do not own the coin or the share. Those on shares trade day and night and can differ from the stock exchange price. A name in brackets is a smaller group that offers the same market.
          </p>
        )}
        {world ? (
          <WorldMarkets query={query} value={value} dollars={money !== "any"} onPick={pick} />
        ) : shares ? (
          <>
            {hits?.[0]?.market.source !== "tiingo" && <p className="text-[13px] leading-snug text-muted">{ONE_EXCHANGE}</p>}
            {hitsError ? (
              <Notice tone="warning">{hitsError}</Notice>
            ) : !query.trim() ? (
              <p className="py-6 text-center text-sm text-muted">Type a symbol or a company name.</p>
            ) : hits == null ? (
              <LoadingRows rows={4} label="Searching" />
            ) : hits.length === 0 ? (
              <p className="py-6 text-center text-sm text-muted">Nothing matches.</p>
            ) : (
              <Hits hits={hits} value={value} onPick={pick} />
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
                right={priceIn(r, r.price)}
                rightSub={r.change != null ? <Change pct={r.change * 100} tone={changeTone(r.change * 100)} size="sm" /> : undefined}
              />
            ))}
          </List>
        )}
      </div>
    </Sheet>
  );
}

function Hits({ hits, value, onPick }: { hits: readonly Hit[]; value: MarketRef; onPick: (m: MarketRef) => void }) {
  return (
    <List>
      {hits.map(({ market, name, place }) => (
        <ListRow
          key={market.symbol}
          ticker={baseOf(market)}
          title={marketLabel(market)}
          subtitle={name}
          selected={value.source === market.source && value.symbol === market.symbol}
          chevron={false}
          onClick={() => onPick(market)}
          right={place}
        />
      ))}
    </List>
  );
}

const keyLink = (source: World, name: string) => (
  <a href={KEY_PAGE[source]} target="_blank" rel="noreferrer noopener" className="underline hover:text-ink">
    {name}
  </a>
);

/** Currencies and metals at once; shares of other countries when asked, because each search counts against the free 25 reads a day. */
function WorldMarkets({ query, value, dollars, onPick }: { query: string; value: MarketRef; dollars: boolean; onPick: (m: MarketRef) => void }) {
  const [found, setFound] = useState<{ q: string; hits: Hit[] | null; error: string | null } | null>(null);
  const q = query.trim();
  const pairs = pairsFor(query).filter((p) => !dollars || p.endsWith("USD"));
  const mine = found?.q === q ? found : null;
  const search = () => {
    setFound({ q, hits: null, error: null });
    searchWorld("alphavantage", q).then(
      (list) => setFound({ q, hits: list.map((h) => ({ market: { source: "alphavantage", symbol: h.symbol }, name: h.name, place: h.place })), error: null }),
      (e: Error) => setFound({ q, hits: null, error: e.message }),
    );
  };
  return (
    <div className="space-y-3">
      <p className="text-[13px] leading-snug text-muted">
        Currencies and metals from {keyLink("tiingo", "Tiingo")}
        {!dollars && <>, shares of other countries from {keyLink("alphavantage", "Alpha Vantage")}</>}. Each needs a free key of your own. Prices are not live.
      </p>
      {pairs.length > 0 && <Hits hits={pairs.map((p) => ({ market: { source: "tiingo", symbol: `FX:${p}` }, name: pairName(p), place: "" }))} value={value} onPick={onPick} />}
      {!dollars &&
        q !== "" &&
        (mine?.error ? (
          <Notice tone="warning">{mine.error}</Notice>
        ) : mine?.hits ? (
          mine.hits.length > 0 ? (
            <Hits hits={mine.hits} value={value} onPick={onPick} />
          ) : (
            <p className="py-6 text-center text-sm text-muted">Nothing matches.</p>
          )
        ) : mine ? (
          <LoadingRows rows={4} label="Searching" />
        ) : (
          <Button full variant="secondary" onClick={search}>
            {`Search shares of all countries for "${q}"`}
          </Button>
        ))}
      {dollars && pairs.length === 0 && <p className="py-6 text-center text-sm text-muted">Nothing matches.</p>}
    </div>
  );
}
