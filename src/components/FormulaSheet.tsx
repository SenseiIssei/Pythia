// Writing an indicator of one's own as a short formula.

import { useMemo, useState } from "react";
import { Button, Chip, Field, Segmented, Sheet, inputCls } from "../design";
import { More } from "../pagekit";
import { MAX_CANDLES, MAX_TEXT, fitsPrice, readFormula, type FormulaError } from "../trading/formula";
import { MAX_FORMULAS, MAX_NAME, withFormula, type OwnFormula } from "../trading/formulaStore";

const EXAMPLES: { name: string; text: string }[] = [
  { name: "Distance to average", text: "(close / sma(close, 50) - 1) * 100" },
  { name: "2 ATR under the high", text: "highest(high, 20) - 2 * atr(14)" },
  { name: "Busy candle", text: "volume > 2 * sma(volume, 20)" },
];
const WORDS: [string, string][] = [
  ["open, high, low, close, volume", "the numbers of each candle"],
  ["sma(close, 20)", "the average of the last 20 candles"],
  ["ema(close, 20)", "the same, recent candles count more"],
  ["rsi(close, 14)", "how one-sided the moves were, 0 to 100"],
  ["atr(14)", "how far a candle usually moves"],
  ["highest(high, 20), lowest(low, 20)", "the highest and lowest of 20 candles"],
  ["+ - * / ( )", "as usual, with a point in numbers: 1.5"],
  ["< > <= >= = !=", "gives 1 when it is true, 0 when not"],
];

/** The text again with the wrong part marked. */
export function Marked({ text, error }: { text: string; error: FormulaError }) {
  return (
    <>
      <span className="mt-1.5 block whitespace-pre-wrap break-all font-code text-[13px] text-muted" aria-hidden>
        {text.slice(0, error.from)}
        <mark className="rounded-sm bg-transparent text-down underline decoration-wavy underline-offset-4">{text.slice(error.from, error.to) || "\u00a0\u00a0"}</mark>
        {text.slice(error.to)}
      </span>
      <span role="status" className="mt-1.5 block text-[13px] leading-snug text-ink">
        {error.message}
      </span>
    </>
  );
}

export default function FormulaSheet({ list, onChange, onClose }: { list: readonly OwnFormula[]; onChange: (list: OwnFormula[]) => void; onClose: () => void }) {
  const [id, setId] = useState<number | null>(null);
  const [name, setName] = useState("");
  const [text, setText] = useState("");
  /** Null until the person chose: then the formula decides. */
  const [place, setPlace] = useState<boolean | null>(null);
  const read = useMemo(() => readFormula(text), [text]);
  const guess = useMemo(() => (read.formula ? !fitsPrice(read.formula) : false), [read]);
  const pane = place ?? guess;
  const full = id === null && list.length >= MAX_FORMULAS;

  const fill = (f: { name: string; text: string; pane?: boolean }, at: number | null) => {
    setId(at);
    setName(f.name);
    setText(f.text);
    setPlace(f.pane ?? null);
  };
  const save = () => {
    if (!read.formula || full) return;
    onChange(withFormula(list, { name, text, pane }, id));
    onClose();
  };
  return (
    <Sheet
      open
      onClose={onClose}
      title="Your own indicator"
      footer={
        <Button full disabled={!read.formula || full} onClick={save}>
          {id === null ? "Put it on the chart" : "Save"}
        </Button>
      }
    >
      <div className="space-y-5">
        {list.length > 0 && (
          <ul className="space-y-1">
            {list.map((f) => (
              <li key={f.id} className={`flex items-center gap-2 rounded-control py-1.5 ps-3 pe-1.5 ${f.id === id ? "bg-surface-2" : ""}`}>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[14px] font-semibold text-ink">{f.name}</span>
                  <span className="block truncate font-code text-[12px] text-muted">{f.text}</span>
                </span>
                <Button size="sm" variant="secondary" ariaLabel={`Change ${f.name}`} onClick={() => fill(f, f.id)}>
                  Change
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  ariaLabel={`Remove ${f.name}`}
                  title="Its formula stays in the fields below until you close this"
                  onClick={() => {
                    onChange(list.filter((x) => x.id !== f.id));
                    // Pressed by mistake: one more press puts it back.
                    fill(f, null);
                  }}
                >
                  Remove
                </Button>
              </li>
            ))}
          </ul>
        )}
        {full ? (
          <p className="text-[14px] leading-relaxed text-muted">{MAX_FORMULAS} is the most. Change or remove one.</p>
        ) : (
          <>
            <div>
              <Field label="Formula">
                <textarea className={`${inputCls} font-code`} rows={2} maxLength={MAX_TEXT} spellCheck={false} autoCapitalize="none" autoCorrect="off" placeholder="sma(close, 20)" aria-invalid={!!text.trim() && !!read.error} value={text} onChange={(e) => setText(e.target.value.replace(/\n/g, " "))} />
              </Field>
              {text.trim() && read.error && <Marked text={text} error={read.error} />}
              <div className="mt-2 flex flex-wrap gap-1.5" role="group" aria-label="Examples">
                {EXAMPLES.map((x) => (
                  <Chip key={x.name} onClick={() => fill(x, id)} title={x.text}>
                    {x.name}
                  </Chip>
                ))}
              </div>
            </div>
            <Field label="Name">
              <input className={inputCls} maxLength={MAX_NAME} placeholder="My line" value={name} onChange={(e) => setName(e.target.value)} />
            </Field>
            <Segmented<"price" | "pane">
              label="Where the line goes"
              value={pane ? "pane" : "price"}
              onChange={(v) => setPlace(v === "pane")}
              options={[
                { id: "price", label: "On the candles" },
                { id: "pane", label: "Below them" },
              ]}
            />
            <More title="What you can use">
              <dl className="space-y-2 text-[13px] leading-snug">
                {WORDS.map(([w, what]) => (
                  <div key={w}>
                    <dt className="font-code text-ink">{w}</dt>
                    <dd className="text-muted">{what}</dd>
                  </div>
                ))}
              </dl>
              <p className="mt-3 text-[13px] leading-snug text-muted">At most {MAX_CANDLES} candles back. A line shows what was, it does not say what comes next.</p>
            </More>
          </>
        )}
      </div>
    </Sheet>
  );
}
