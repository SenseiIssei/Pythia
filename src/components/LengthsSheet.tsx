// How many candles each indicator looks at, for every chart of the page.

import { _t, lower } from "../i18n/t";
import { useState } from "react";
import { Button, Field, Segmented, Sheet, inputCls } from "../design";
import { MAX_LEN, USUAL, cleanLengths, type AverageKind, type Lengths } from "../trading/lengths";

/** Name of the field, and where its number is. */
const FIELDS: { group: string; fields: [label: string, path: string][] }[] = [
  { group: "Bollinger Bands", fields: [[_t("Candles"), "bands.n"], ["Width, deviations", "bands.k"]] },
  { group: _t("Stochastic"), fields: [[_t("Candles"), "stoch.n"], [_t("Smoothing"), "stoch.smooth"], ["Second line", "stoch.d"]] },
  { group: "MACD", fields: [["Quick average", "macd.fast"], ["Slow average", "macd.slow"], [_t("Signal"), "macd.signal"]] },
  { group: "RSI and ATR", fields: [["RSI", "rsi"], ["ATR", "atr"]] },
];
const AVERAGES = [
  ["ma1", "Average 1"],
  ["ma2", "Average 2"],
] as const;
const PATHS = [...AVERAGES.map(([id]) => `${id}.n`), ...FIELDS.flatMap((g) => g.fields.map((f) => f[1]))];

const at = (l: Lengths, path: string) => path.split(".").reduce<unknown>((o, k) => (o as Record<string, unknown>)[k], l) as number;
const texts = (l: Lengths) => Object.fromEntries(PATHS.map((p) => [p, String(at(l, p))]));

/** What the fields say, or the first one that cannot be drawn. */
export function readLengths(text: Record<string, string>, kinds: Record<"ma1" | "ma2", AverageKind>): Lengths | { bad: string } {
  const raw: Record<string, unknown> = { ma1: { kind: kinds.ma1 }, ma2: { kind: kinds.ma2 } };
  for (const path of PATHS) {
    const n = Number(text[path].trim().replace(",", ".") || NaN);
    const [a, b] = path.split(".");
    if (b) raw[a] = { ...(raw[a] as object), [b]: n };
    else raw[a] = n;
  }
  const l = cleanLengths(raw);
  // Cleaning puts the usual number where one does not fit; here the person hears about it.
  const bad = PATHS.find((p) => at(l, p) !== Number(text[p].trim().replace(",", ".") || NaN));
  return bad ? { bad } : l;
}

export function LengthsSheet({ value, onSave, onClose }: { value: Lengths; onSave: (l: Lengths) => void; onClose: () => void }) {
  const [text, setText] = useState(() => texts(value));
  const [kinds, setKinds] = useState({ ma1: value.ma1.kind, ma2: value.ma2.kind });
  const [bad, setBad] = useState("");
  const input = (path: string) => <input className={inputCls} inputMode="decimal" aria-invalid={bad === path} value={text[path]} onChange={(e) => (setBad(""), setText({ ...text, [path]: e.target.value }))} />;
  const save = () => {
    const l = readLengths(text, kinds);
    if ("bad" in l) return setBad(l.bad);
    onSave(l);
    onClose();
  };
  return (
    <Sheet
      open
      onClose={onClose}
      title="Indicator lengths"
      footer={
        <div className="grid grid-cols-2 gap-2">
          <Button
            full
            variant="secondary"
            onClick={() => {
              setText(texts(USUAL));
              setKinds({ ma1: USUAL.ma1.kind, ma2: USUAL.ma2.kind });
              setBad("");
            }}
          >
            Usual lengths
          </Button>
          <Button full onClick={save}>
            Save
          </Button>
        </div>
      }
    >
      <div className="space-y-5">
        {AVERAGES.map(([id, label]) => (
          <div key={id} className="grid grid-cols-2 items-end gap-3">
            <Field label={`${label}, candles`}>{input(`${id}.n`)}</Field>
            <Segmented<AverageKind>
              label={`Kind of ${lower(label)}`}
              value={kinds[id]}
              onChange={(k) => setKinds({ ...kinds, [id]: k })}
              options={[
                { id: "ema", label: "EMA" },
                { id: "sma", label: "SMA" },
              ]}
            />
          </div>
        ))}
        {FIELDS.map((g) => (
          <fieldset key={g.group}>
            <legend className="mb-2 text-[15px] font-semibold text-ink">{g.group}</legend>
            <div className="grid grid-cols-3 gap-3">
              {g.fields.map(([label, path]) => (
                <Field key={path} label={label}>
                  {input(path)}
                </Field>
              ))}
            </div>
          </fieldset>
        ))}
        {bad && (
          <p role="alert" className="text-sm text-down">
            One number does not fit. Whole candles from 2 to {MAX_LEN}, the stochastic up to 200, and the quick average of the MACD shorter than the slow one.
          </p>
        )}
        <p className="text-[13px] leading-relaxed text-faint">EMA counts recent candles more, SMA counts all the same. Alerts and the scanner keep the usual lengths.</p>
      </div>
    </Sheet>
  );
}
