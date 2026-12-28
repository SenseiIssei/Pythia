// The person's own scanner rules: up to five conditions that must all hold
// when a candle closes (trading/scanRules.ts).

import { useState } from "react";
import { Plus, X } from "lucide-react";
import { Button, Field, IconButton, Sheet, inputCls } from "../design";
import { MAX_CONDITIONS, MAX_NAME, MAX_RULES, EXAMPLES, RULE_LINES, cleanCondition, conditionText, newRuleId, saveScanRules, useScanRules, type Condition, type RuleLine, type ScanRule } from "../trading/scanRules";

/** What a condition can be, in both directions, and what it starts with. */
const CHOICES: { id: string; label: string; start: Condition }[] = [
  { id: "break+", label: "New high, candles", start: { kind: "break", up: true, n: 50 } },
  { id: "break-", label: "New low, candles", start: { kind: "break", up: false, n: 50 } },
  { id: "line+", label: "Closes above", start: { kind: "line", up: true, line: "vwap" } },
  { id: "line-", label: "Closes below", start: { kind: "line", up: false, line: "vwap" } },
  { id: "volume", label: "Volume, times", start: { kind: "volume", times: 2 } },
  { id: "rsi+", label: "RSI 14 above", start: { kind: "rsi", up: true, level: 70 } },
  { id: "rsi-", label: "RSI 14 below", start: { kind: "rsi", up: false, level: 30 } },
  { id: "move+", label: "Rises, candles", start: { kind: "move", up: true, times: 1.5 } },
  { id: "move-", label: "Falls, candles", start: { kind: "move", up: false, times: 1.5 } },
  { id: "day+", label: "Up in 24 h, %", start: { kind: "day", up: true, pct: 5 } },
  { id: "day-", label: "Down in 24 h, %", start: { kind: "day", up: false, pct: 5 } },
];
const choiceOf = (c: Condition) => c.kind + ("up" in c ? (c.up ? "+" : "-") : "");
const FIELD = { break: "n", volume: "times", move: "times", rsi: "level", day: "pct" } as const;

interface Row {
  c: Condition;
  /** The number as typed. */
  text: string;
}
const rowOf = (c: Condition): Row => ({ c, text: c.kind === "line" ? "" : String((c as unknown as Record<string, number>)[FIELD[c.kind]]) });
const read = ({ c, text }: Row): Condition | null => (c.kind === "line" ? c : cleanCondition({ ...c, [FIELD[c.kind]]: Number(text.trim().replace(",", ".") || NaN) }));

export function ScanRules() {
  const rules = useScanRules();
  const [edit, setEdit] = useState<ScanRule | null>(null);
  const start = (r: Omit<ScanRule, "id">) => setEdit({ ...r, id: newRuleId() });
  return (
    <div>
      <p className="text-[14px] leading-relaxed text-muted">Put conditions together. A market is listed when all of them hold at the close of a candle for the first time. A rule finds what you describe; it does not say whether that pays.</p>
      {rules.length > 0 && (
        <ul className="mt-2 divide-y divide-line">
          {rules.map((r) => (
            <li key={r.id} className="flex items-start justify-between gap-3 py-2.5">
              <span className="min-w-0">
                <span className="block break-words text-[15px] font-semibold text-ink">{r.name}</span>
                <span className="block text-[13px] leading-snug text-muted">{r.all.map(conditionText).join(". ")}</span>
              </span>
              <Button size="sm" variant="ghost" onClick={() => setEdit(r)} aria-label={`Change: ${r.name}`}>
                Change
              </Button>
            </li>
          ))}
        </ul>
      )}
      {rules.length < MAX_RULES && (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" icon={Plus} onClick={() => start({ name: "", all: [CHOICES[0].start] })}>
            New rule
          </Button>
          {rules.length === 0 &&
            EXAMPLES.map((x) => (
              <Button key={x.name} size="sm" variant="ghost" onClick={() => start(x)}>
                {x.name}
              </Button>
            ))}
        </div>
      )}
      {edit && <RuleSheet key={edit.id} rule={edit} known={rules.some((r) => r.id === edit.id)} onClose={() => setEdit(null)} />}
    </div>
  );
}

function RuleSheet({ rule, known, onClose }: { rule: ScanRule; known: boolean; onClose: () => void }) {
  const [name, setName] = useState(rule.name);
  const [rows, setRows] = useState<Row[]>(() => rule.all.map(rowOf));
  const [bad, setBad] = useState<number | null>(null);
  const rules = useScanRules();
  const put = (i: number, r: Row) => {
    setBad(null);
    setRows((old) => old.map((x, k) => (k === i ? r : x)));
  };
  const save = () => {
    const all = rows.map(read);
    const wrong = all.indexOf(null);
    if (wrong >= 0) return setBad(wrong);
    const next: ScanRule = { id: rule.id, name: name.trim() || conditionText(all[0]!).slice(0, MAX_NAME), all: all as Condition[] };
    saveScanRules(known ? rules.map((r) => (r.id === rule.id ? next : r)) : [...rules, next]);
    onClose();
  };
  return (
    <Sheet
      open
      onClose={onClose}
      title={known ? "Change the rule" : "New rule"}
      footer={
        <div className={known ? "grid grid-cols-2 gap-2" : ""}>
          {known && (
            <Button
              full
              variant="secondary"
              onClick={() => {
                saveScanRules(rules.filter((r) => r.id !== rule.id));
                onClose();
              }}
            >
              Remove the rule
            </Button>
          )}
          <Button full onClick={save}>
            Save
          </Button>
        </div>
      }
    >
      <Field label="Name">
        <input className={inputCls} value={name} maxLength={MAX_NAME} placeholder="Breakout with volume" onChange={(e) => setName(e.target.value)} />
      </Field>
      <fieldset className="mt-4 space-y-3">
        <legend className="mb-2 text-[13px] font-medium text-muted">All of these at the close of a candle</legend>
        {rows.map((r, i) => (
          <div key={i}>
            <div className="grid grid-cols-[minmax(0,1fr)_108px_auto] items-center gap-2">
              <select
                aria-label={`Condition ${i + 1}`}
                className={inputCls}
                value={choiceOf(r.c)}
                onChange={(e) => put(i, rowOf(CHOICES.find((c) => c.id === e.target.value)!.start))}
              >
                {CHOICES.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.label}
                  </option>
                ))}
              </select>
              {r.c.kind === "line" ? (
                <select aria-label={`Line of condition ${i + 1}`} className={inputCls} value={r.c.line} onChange={(e) => put(i, { c: { ...r.c, line: e.target.value as RuleLine } as Condition, text: "" })}>
                  {RULE_LINES.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.label}
                    </option>
                  ))}
                </select>
              ) : (
                <input aria-label={`Number of condition ${i + 1}`} aria-invalid={bad === i} className={inputCls} inputMode="decimal" value={r.text} onChange={(e) => put(i, { ...r, text: e.target.value })} />
              )}
              {rows.length > 1 && <IconButton icon={X} label={`Remove condition ${i + 1}`} onClick={() => (setBad(null), setRows(rows.filter((_, k) => k !== i)))} />}
            </div>
            {bad === i && (
              <p role="alert" className="mt-1 text-[13px] text-down">
                This number does not fit. Candles go from 2 to 200, RSI from 1 to 99.
              </p>
            )}
          </div>
        ))}
        {rows.length < MAX_CONDITIONS && (
          <Button size="sm" variant="secondary" icon={Plus} onClick={() => setRows([...rows, rowOf(CHOICES[4].start)])}>
            And
          </Button>
        )}
      </fieldset>
      <p className="mt-4 text-[13px] leading-relaxed text-faint">New high: closes above the high of that many candles before. Volume: against the middle one of the 50 candles before. Rises and falls: by that many usual candles, the average range of the 14 before. Kept on this device only.</p>
    </Sheet>
  );
}
