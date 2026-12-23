import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, FileUp, Target } from "lucide-react";
import { Button, Card, ConfirmSheet, Notice } from "../design";
import { More } from "../pagekit";
import { CandleChart } from "../components/CandleChart";
import { ChartToolbar, TimeframeChips, keysBlocked, shownIndicators, timeframesFor, toolsFor, useChartPrefs } from "../components/ChartToolbar";
import { HonestNote } from "../components/HonestNote";
import { MarketPicker } from "../components/MarketPicker";
import { PositionCalc } from "../components/PositionCalc";
import type { IndicatorId, PlanField } from "../trading/chartEngine";
import { feeNoteFor, presetFor } from "../trading/costs";
import { saveDrawings, type Tool } from "../trading/drawings";
import { SOURCE_NAME, SOURCE_URL, baseOf, marketKey, marketLabel, parseMarketKey, type MarketRef } from "../trading/feeds";
import { parsePatterns, type PatternMark } from "../trading/patterns";
import { dragDraft, draftLines, firstDraft, type LastPrice, type PlanDraft } from "../trading/planState";
import { useAdvanced } from "../uiMode";

const MAX_PATTERN_FILE = 1_000_000;

export function Chart() {
  const advanced = useAdvanced();
  const [prefs, save] = useChartPrefs("pythia.chart");
  const market = useMemo<MarketRef>(() => parseMarketKey(prefs.market) ?? { source: "binance", symbol: "BTCUSDT" }, [prefs.market]);
  const [tool, setTool] = useState<Tool>("cursor");
  const [picking, setPicking] = useState(false);
  const [draft, setDraft] = useState<PlanDraft | null>(null);
  const [patterns, setPatterns] = useState<PatternMark[]>([]);
  const [patternNote, setPatternNote] = useState<string | null>(null);
  const [rev, setRev] = useState(0);
  const [clearing, setClearing] = useState(false);
  const last = useRef<LastPrice | null>(null);
  const file = useRef<HTMLInputElement>(null);

  const pick = useCallback(
    (m: MarketRef) => {
      save({ market: marketKey(m) });
      // Prices of another market mean nothing here.
      setDraft(null);
      setPatterns([]);
      setPatternNote(null);
      last.current = null;
    },
    [save],
  );

  const startPlan = useCallback(() => {
    if (last.current) setDraft(firstDraft(last.current));
  }, []);

  const lines = useMemo(() => draftLines(draft), [draft]);
  const onPlan = useCallback((f: PlanField, p: number) => setDraft((d) => d && dragDraft(d, f, p, last.current?.digits)), []);

  const tfs = timeframesFor(advanced);
  const tools = toolsFor(advanced);
  const on = useMemo(() => shownIndicators(prefs.on, advanced), [prefs.on, advanced]);
  const toggle = (id: IndicatorId) => save((old) => ({ on: old.on.includes(id) ? old.on.filter((x) => x !== id) : [...old.on, id] }));

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (keysBlocked(e)) return;
      const k = e.key.toUpperCase();
      const n = Number(e.key);
      const t = tools.find((x) => x.key === k);
      if (t) setTool(t.id);
      else if (n >= 1 && n <= tfs.length) save({ tf: tfs[n - 1] });
      else if (k === "S") setPicking(true);
      else if (k === "P") startPlan();
      else if (k === "ESCAPE") setTool("cursor");
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [tools, tfs, save, startPlan]);

  const readPatterns = async (f: File | undefined) => {
    if (!f) return;
    try {
      if (f.size > MAX_PATTERN_FILE) throw new Error();
      const got = parsePatterns(JSON.parse(await f.text()));
      setPatterns(got);
      setPatternNote(got.length ? `${got.length} from ${f.name}` : "No readable pattern in that file.");
    } catch {
      setPatternNote("That file could not be read as patterns.");
    }
  };

  return (
    <div className="mx-auto w-full max-w-[1500px] space-y-4 pb-8">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h1 className="sr-only">Chart</h1>
        <button type="button" onClick={() => setPicking(true)} title="Choose a market (S)" className="flex min-w-0 items-center gap-1.5 rounded-control text-left text-[22px] font-bold tracking-tight text-ink hover:text-accent">
          <span className="truncate">{marketLabel(market)}</span>
          <ChevronDown size={18} aria-hidden className="shrink-0 text-muted" />
        </button>
        <TimeframeChips advanced={advanced} value={prefs.tf} onChange={(tf) => save({ tf })} />
        <div className="ml-auto">
          <Button variant={draft ? "secondary" : "primary"} size="sm" icon={Target} onClick={startPlan} title="Puts entry, stop and target on the chart (P)">
            {draft ? "Reset plan" : "Plan a trade"}
          </Button>
        </div>
      </header>

      <div className={`grid gap-4 ${draft ? "xl:grid-cols-[minmax(0,1fr)_360px]" : ""}`}>
        <div className="min-w-0 space-y-3">
          <Card padded={false} label="Chart" className="p-2 sm:p-3">
            <ChartToolbar advanced={advanced} tool={tool} onTool={setTool} on={on} onToggle={toggle} onClear={() => setClearing(true)} />
            <div className="h-[clamp(340px,62vh,760px)]">
              <CandleChart
                market={market}
                tf={prefs.tf}
                indicators={on}
                tool={tool}
                onToolDone={() => setTool("cursor")}
                plan={lines}
                onPlan={onPlan}
                patterns={patterns}
                onLast={(l) => {
                  last.current = l;
                }}
                drawingsRev={rev}
              />
            </div>
          </Card>
          <p className="px-1 text-[12px] leading-relaxed text-faint">
            Prices:{" "}
            <a href={SOURCE_URL[market.source]} target="_blank" rel="noreferrer noopener" className="underline hover:text-ink">
              {SOURCE_NAME[market.source]}
            </a>
            , read straight from the exchange to this device, for your personal use. Times are your local time. Drag to move, wheel or two fingers to zoom.
          </p>
        </div>

        {draft && (
          <PositionCalc key={market.source} draft={draft} onChange={setDraft} base={baseOf(market)} venue={presetFor(market.source)} feeNote={feeNoteFor(market)} action={{ label: "Remove", run: () => setDraft(null) }} />
        )}
      </div>

      <HonestNote />
      {advanced && (
        <Card>
          <More title="Patterns from a file">
            <p className="text-[14px] leading-relaxed text-muted">Shows chart patterns found by another program, for example Pythia&apos;s lab. The chart draws them; it does not search for them.</p>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <Button variant="secondary" size="sm" icon={FileUp} onClick={() => file.current?.click()}>
                Open file
              </Button>
              {patterns.length > 0 && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setPatterns([]);
                    setPatternNote(null);
                  }}
                >
                  Hide them
                </Button>
              )}
              {patternNote && <span className="text-[13px] text-muted">{patternNote}</span>}
              <input
                ref={file}
                type="file"
                accept=".json,application/json"
                className="hidden"
                onChange={(e) => {
                  void readPatterns(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
            </div>
            {patterns.some((p) => p.tested) && (
              <Notice tone="info" className="mt-3">
                {patterns
                  .filter((p) => p.tested)
                  .slice(0, 5)
                  .map((p) => (
                    <span key={p.id} className="block">
                      {p.name}: {p.tested!.cases} cases tested{p.tested!.hitRate != null ? `, right ${(p.tested!.hitRate * 100).toFixed(0)} % of the time` : ""}
                      {p.tested!.note ? `. ${p.tested!.note}` : ""}
                    </span>
                  ))}
              </Notice>
            )}
          </More>
          <More title="Keyboard">
            <p className="text-[14px] leading-relaxed text-muted">
              {tfs.map((t, i) => `${i + 1} ${t}`).join(", ")}. {tools.map((t) => `${t.key} ${t.label.toLowerCase()}`).join(", ")}. S choose a market, P plan a trade, Escape stop drawing. With
              the chart selected: arrow keys go from candle to candle (with Shift ten at a time), + and - zoom, Home and End jump to the oldest and newest, Delete removes the selected drawing.
            </p>
          </More>
        </Card>
      )}
      <ConfirmSheet
        open={clearing}
        danger
        title="Remove all drawings?"
        body={`Every line and level you drew on ${marketLabel(market)} goes away. This cannot be undone.`}
        confirm="Remove"
        onConfirm={() => {
          saveDrawings(marketKey(market), []);
          setRev((n) => n + 1);
          setClearing(false);
        }}
        onClose={() => setClearing(false)}
      />
      <MarketPicker open={picking} onClose={() => setPicking(false)} value={market} onPick={pick} />
    </div>
  );
}
