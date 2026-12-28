// All markets of a group at a glance: the area of a tile is what was traded in
// 24 hours, its colour the change. Uses the list the market search reads.

import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Button, Card, Change, List, ListRow, Notice, PALETTES, Page, Segmented, changeTone, compactMoney, price, signedPct, useTheme } from "../design";
import { LoadingRows } from "../pagekit";
import { setChartMarket } from "../components/ChartToolbar";
import { fmtClock } from "../lib/intl";
import { openPage } from "../navigate";
import { SOURCE_NAME, SOURCE_URL, baseOf, listMarkets, marketKey, marketLabel, type MarketRow } from "../trading/feeds";
import { FULL_COLOUR, breadth, mapRows, squarify, tileColour } from "../trading/marketMap";
import type { Group } from "../trading/scanner";

const GROUPS: { id: Group; label: string }[] = [
  { id: "coins", label: "Coins" },
  { id: "perps", label: "Coin perps" },
  { id: "shares", label: "Shares, more" },
];
const KEY = "pythia.map";
/** The list is about 170 kB for coins, and a change over 24 hours moves slowly. */
const EVERY = 120_000;
const TOP = 5;

function loadGroup(): Group {
  try {
    return GROUPS.find((g) => g.id === localStorage.getItem(KEY))?.id ?? "coins";
  } catch {
    return "coins";
  }
}

const open = (r: MarketRow) => {
  setChartMarket(marketKey(r), "1h");
  openPage("chart");
};

const told = (r: MarketRow) => `${marketLabel(r)}, ${signedPct((r.change ?? 0) * 100)} in 24 hours, ${compactMoney(r.volume)} traded, ${price(r.price)}`;

export function MarketMap() {
  const [group, setGroup] = useState(loadGroup);
  const [got, setGot] = useState<{ group: Group; rows: MarketRow[]; at: number } | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const source = group === "coins" ? "binance" : "hyperliquid";

  useEffect(() => {
    const ctrl = new AbortController();
    let timer = 0;
    const read = async () => {
      window.clearTimeout(timer);
      if (document.visibilityState === "hidden") return;
      try {
        const rows = await listMarkets(source, ctrl.signal);
        if (ctrl.signal.aborted) return;
        setGot({ group, rows, at: Date.now() });
        setFailed(false);
      } catch {
        if (ctrl.signal.aborted) return;
        setFailed(true);
      }
      timer = window.setTimeout(() => void read(), EVERY);
    };
    const onVisible = () => void read();
    void read();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      ctrl.abort();
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [group, source, attempt]);

  const all = got?.group === group ? got : null;
  const rows = useMemo(() => (all ? mapRows(all.rows, group, 70) : []), [all, group]);
  const sum = useMemo(() => breadth(rows), [rows]);
  const [rose, fell] = useMemo(() => {
    const by = [...rows].sort((a, b) => (b.change ?? 0) - (a.change ?? 0));
    return [by.filter((r) => (r.change ?? 0) > 0).slice(0, TOP), by.filter((r) => (r.change ?? 0) < 0).slice(-TOP).reverse()];
  }, [rows]);

  const choose = (g: Group) => {
    setGroup(g);
    setFailed(false);
    try {
      localStorage.setItem(KEY, g);
    } catch {
      // Not remembered next time.
    }
  };

  return (
    <Page wide title="Market map" subtitle="What moved in the last 24 hours. The bigger the tile, the more was traded.">
      <Segmented<Group> label="Markets" value={group} onChange={choose} options={GROUPS} />
      {failed && (
        <Notice tone="warning" action={<Button variant="secondary" size="sm" onClick={() => setAttempt((n) => n + 1)}>Try again</Button>}>
          The list could not be read. {all ? "The map shows the last one." : "Check your connection."}
        </Notice>
      )}
      {!all ? (
        !failed && <LoadingRows rows={6} label="Loading markets" />
      ) : rows.length === 0 ? (
        <p className="text-sm text-muted">No markets right now.</p>
      ) : (
        <>
          <Card>
            <p role="status" className="tabular text-[14px] leading-relaxed text-ink">
              {sum.up} of the {rows.length} most traded rose, {sum.down} fell. The one in the middle: {signedPct(sum.middle * 100)}.
            </p>
            <Tiles rows={rows} group={group} />
          </Card>
          <div className="grid gap-5 md:grid-cols-2">
            <Movers title="Rose most" rows={rose} />
            <Movers title="Fell most" rows={fell} />
          </div>
          <p className="px-1 text-[13px] leading-relaxed text-muted">
            Prices:{" "}
            <a href={SOURCE_URL[source]} target="_blank" rel="noreferrer noopener" className="underline hover:text-ink">
              {SOURCE_NAME[source]}
            </a>
            , read at {fmtClock(all.at, undefined, { hour: "2-digit", minute: "2-digit" })}, again every two minutes while this page is open. The size is what was traded, not what a coin or a company is worth. What rose yesterday does not have to rise today.
          </p>
        </>
      )}
    </Page>
  );
}

function Tiles({ rows, group }: { rows: MarketRow[]; group: Group }) {
  const pal = PALETTES[useTheme()];
  const box = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [at, setAt] = useState<string | null>(null);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const fit = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    const ro = new ResizeObserver(fit);
    ro.observe(el);
    fit();
    return () => ro.disconnect();
  }, []);
  // A narrow screen has room for fewer tiles that can be read and hit.
  const shown = useMemo(() => (size.w < 640 ? rows.slice(0, 30) : rows), [rows, size.w]);
  const rects = useMemo(() => squarify(shown.map((r) => r.volume), size.w, size.h), [shown, size]);
  const full = FULL_COLOUR[group];
  const picked = shown.find((r) => r.symbol === at);
  const pct = `${full * 100} %`;
  return (
    <>
      <div ref={box} onPointerLeave={() => setAt(null)} className="relative mt-3 h-[clamp(320px,56vh,620px)] overflow-hidden rounded-control">
        {rects.map((q, i) => {
          const r = shown[i];
          const name = baseOf(r);
          const font = Math.max(11, Math.min(26, Math.sqrt(q.w * q.h) / 6));
          const fits = q.w > name.length * font * 0.72 + 8 && q.h > font + 8;
          return (
            <button
              key={r.symbol}
              type="button"
              aria-label={`${told(r)}. Open the chart.`}
              onClick={() => open(r)}
              onPointerEnter={() => setAt(r.symbol)}
              onFocus={() => setAt(r.symbol)}
              className="absolute flex flex-col items-center justify-center overflow-hidden rounded-[4px] text-ink hover:brightness-110 focus-visible:z-10"
              style={{ left: q.x + 1, top: q.y + 1, width: Math.max(1, q.w - 2), height: Math.max(1, q.h - 2), background: tileColour(r.change ?? 0, full, pal), fontSize: font }}
            >
              {fits && <span className="font-bold leading-tight">{name}</span>}
              {fits && q.h > font * 2.4 + 8 && q.w > font * 4 && <span className="tabular leading-tight" style={{ fontSize: Math.max(11, font * 0.65) }}>{signedPct((r.change ?? 0) * 100, 1)}</span>}
            </button>
          );
        })}
      </div>
      <div className="mt-2 flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <p className="tabular min-h-5 text-[13px] text-muted">{picked ? told(picked) : "Point at a tile for its numbers, press it for its chart."}</p>
        <span className="tabular flex items-center gap-2 text-[12px] text-muted">
          -{pct} or less
          <span aria-hidden className="h-3 w-28 rounded-full" style={{ background: `linear-gradient(to right, ${tileColour(-full, full, pal)}, ${tileColour(0, full, pal)}, ${tileColour(full, full, pal)})` }} />
          +{pct} or more
        </span>
      </div>
    </>
  );
}

function Movers({ title, rows }: { title: string; rows: MarketRow[] }) {
  return (
    <Card title={title}>
      {rows.length === 0 ? (
        <p className="text-sm text-muted">None.</p>
      ) : (
        <List>
          {rows.map((r) => (
            <ListRow key={r.symbol} ticker={baseOf(r)} title={marketLabel(r)} subtitle={`${compactMoney(r.volume)} traded in 24 h`} chevron={false} onClick={() => open(r)} right={price(r.price)} rightSub={<Change pct={(r.change ?? 0) * 100} tone={changeTone((r.change ?? 0) * 100)} size="sm" />} />
          ))}
        </List>
      )}
    </Card>
  );
}
