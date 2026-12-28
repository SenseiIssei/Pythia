// Setting an alert for one market: a price, the RSI or an average.

import { useEffect, useState } from "react";
import { Button, Field, Segmented, Sheet, inputCls } from "../design";
import { FilterChips, SwitchRow } from "../pagekit";
import { openPage } from "../navigate";
import { isTauri } from "../engine";
import { addBoth, hasServer, readAway, whyNotAway, type AwayServer } from "../trading/alarmAway";
import { ALARM_LINES, addAlarm, type AlarmLine, type AlarmRule } from "../trading/alarmStore";
import { ruleText } from "../trading/alarms";
import { loadDrawings } from "../trading/drawings";
import { TIMEFRAMES, marketKey, marketLabel, type MarketRef, type Timeframe } from "../trading/feeds";
import { parseAmount, priceText, type LastPrice } from "../trading/planState";
import { fmtNumber } from "../lib/intl";

type Kind = "price" | "rsi" | "line";

/** Open while `last`, the price when it was opened, is set; `current` is the price since. */
export function AlarmSheet({ market, tf: chartTf, last, current, onClose }: { market: MarketRef; tf: Timeframe; last: LastPrice | null; current: () => number | undefined; onClose: () => void }) {
  const [kind, setKind] = useState<Kind>("price");
  const [level, setLevel] = useState("");
  const [rsi, setRsi] = useState("30");
  const [up, setUp] = useState(false);
  const [line, setLine] = useState<AlarmLine>("vwap");
  const [tf, setTf] = useState<Timeframe>(chartTf);
  const [repeat, setRepeat] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [own, setOwn] = useState<number[]>([]);
  const [wantAway, setWantAway] = useState(false);
  /** What the own server can watch, or why it does not say. */
  const [server, setServer] = useState<AwayServer | string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = marketKey(market);

  useEffect(() => {
    if (!last) return;
    setLevel(priceText(last.price, last.digits));
    setTf(chartTf);
    setProblem(null);
    setOwn([...new Set(loadDrawings(key).flatMap((d) => (d.kind === "hline" ? [Number(d.a.p.toFixed(last.digits))] : [])))].slice(0, 6));
  }, [last, key, chartTf]);

  const open = last != null;
  useEffect(() => {
    if (!open || !hasServer()) return;
    let ended = false;
    setServer(null);
    readAway().then(
      (s) => !ended && setServer(s),
      (e: Error) => !ended && setServer(e.message),
    );
    return () => {
      ended = true;
    };
  }, [open]);

  const now = last?.price ?? 0;
  const p = parseAmount(level);
  const r = parseAmount(rsi);
  let rule: AlarmRule | null = null;
  let wrong: string | undefined;
  if (kind === "price") {
    if (!(p > 0)) wrong = "A price above zero, please.";
    else if (p === now) wrong = undefined;
    else rule = { kind: "price", up: p > now, level: p };
  } else if (kind === "rsi") {
    if (!(r > 0 && r < 100)) wrong = "A number between 0 and 100, please.";
    else rule = { kind: "rsi", up, level: r, tf };
  } else if (line !== "vwap" || tf !== "1d") rule = { kind: "line", up, line, tf };

  const notAway = server == null ? "Asking your server." : typeof server === "string" ? server : whyNotAway(server, key, rule);
  const alsoAway = hasServer() && wantAway && notAway == null;

  const save = async () => {
    if (!rule || busy) return;
    // The price moved while this was open: the side it comes from is the one of now.
    const at = current();
    if (rule.kind === "price" && at != null && at !== rule.level) rule = { ...rule, up: rule.level > at };
    const alarm = { market: key, rule, repeat: kind !== "price" && repeat };
    setBusy(alsoAway);
    const why = alsoAway ? await addBoth(alarm) : addAlarm(alarm);
    setBusy(false);
    if (why) setProblem(why);
    else onClose();
  };

  const shown = (x: number) => fmtNumber(x, "en-US", { maximumFractionDigits: last?.digits ?? 8 });
  const away = p > 0 && now > 0 ? (p / now - 1) * 100 : 0;
  return (
    <Sheet
      open={open}
      onClose={onClose}
      title={`Alert for ${marketLabel(market)}`}
      footer={
        <Button full disabled={!rule || busy} onClick={() => void save()}>
          Set alert
        </Button>
      }
    >
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <Segmented<Kind>
          label="What to watch"
          value={kind}
          onChange={setKind}
          options={[
            { id: "price", label: "Price" },
            { id: "rsi", label: "RSI" },
            { id: "line", label: "Average" },
          ]}
        />
        {kind === "price" && (
          <>
            <Field
              label="Tell me when the price gets to"
              error={level !== "" ? wrong : undefined}
              hint={p === now ? `That is the price right now. Type the one you wait for.` : rule && `${ruleText(rule)}, ${Math.abs(away).toFixed(Math.abs(away) < 1 ? 2 : 1)} % ${away > 0 ? "above" : "below"} the price now (${shown(now)}).`}
            >
              <input className={inputCls} inputMode="decimal" autoComplete="off" value={level} onChange={(e) => setLevel(e.target.value)} onFocus={(e) => e.target.select()} />
            </Field>
            {own.length > 0 && (
              <div>
                <p className="mb-1.5 text-[13px] font-medium text-muted">Levels you drew</p>
                <FilterChips label="Levels you drew" value={String(p)} onChange={setLevel} options={own.map((x) => ({ id: String(x), label: shown(x) }))} />
              </div>
            )}
          </>
        )}
        {kind !== "price" && (
          <>
            {kind === "rsi" ? (
              <Field label="RSI (14 candles)" error={wrong} hint="It runs from 0 to 100. Many look at it below 30 and above 70; that alone is no tested signal.">
                <input className={inputCls} inputMode="decimal" autoComplete="off" value={rsi} onChange={(e) => setRsi(e.target.value)} />
              </Field>
            ) : (
              <FilterChips<AlarmLine> label="Which average" value={line} onChange={setLine} options={ALARM_LINES} />
            )}
            <Segmented<"up" | "down">
              label="Direction"
              value={up ? "up" : "down"}
              onChange={(v) => setUp(v === "up")}
              options={[
                { id: "up", label: kind === "rsi" ? "Goes above" : "Closes above" },
                { id: "down", label: kind === "rsi" ? "Goes below" : "Closes below" },
              ]}
            />
            <div>
              <p className="mb-1.5 text-[13px] font-medium text-muted">Candle length</p>
              <FilterChips<Timeframe> label="Candle length" value={tf} onChange={setTf} options={TIMEFRAMES.map((t) => ({ id: t, label: t }))} />
            </div>
            {!rule && kind === "line" && <p className="text-[13px] text-down">VWAP starts anew every day, so it needs candles shorter than a day.</p>}
            <SwitchRow label="Every time" hint="Off: it tells you once and then switches itself off. It looks when a candle closes." on={repeat} onChange={setRepeat} />
          </>
        )}
        {hasServer() && (
          <SwitchRow
            label="Also when this device is off"
            hint={notAway ?? `Your server looks after every ${(server as AwayServer).candleMin}-minute candle and writes to your chat. Its prices come from another source and can differ a little.`}
            on={alsoAway}
            onChange={setWantAway}
            disabled={notAway != null}
          />
        )}
        {problem && (
          <p role="alert" className="text-[13px] text-down">
            {problem}
          </p>
        )}
        <p className="text-[13px] leading-relaxed text-muted">
          {alsoAway
            ? "Told once, whether this device or your server sees it first."
            : isTauri()
              ? "Works only while Chartaurus runs on this computer, also in the tray. With the computer off nobody watches; the next time you open Chartaurus, it tells you what was reached meanwhile."
              : "Works while Chartaurus is open, also in the background; the next time you open it, it tells you what was reached meanwhile."}{" "}
          It only tells you, it never buys or sells.{" "}
          <button
            type="button"
            className="underline hover:text-ink"
            onClick={() => {
              onClose();
              openPage("alarms");
            }}
          >
            All price alerts
          </button>
        </p>
      </form>
    </Sheet>
  );
}
