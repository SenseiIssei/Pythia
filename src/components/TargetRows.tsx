// Several targets, each with a price and the share it sells. In the order
// window and where a holding's stop and target are changed.

import { Plus, X } from "lucide-react";
import { MAX_TARGETS, addTarget, type TargetText } from "../ticket";

export function TargetRows({ rows, onChange, bad }: { rows: readonly TargetText[]; onChange: (rows: TargetText[]) => void; bad?: { at: number; why: string } | null }) {
  const put = (i: number, patch: Partial<TargetText>) => onChange(rows.map((t, k) => (k === i ? { ...t, ...patch } : t)));
  const input = "tabular min-w-0 bg-transparent text-right text-[15px] font-semibold text-ink !outline-none placeholder:font-normal placeholder:text-faint sm:text-[14px]";
  return (
    <>
      {rows.map((t, i) => (
        <div key={i}>
          <div className={`flex h-11 items-center gap-2 rounded-control border bg-surface pl-3 pr-1 focus-within:border-accent sm:h-9 ${bad?.at === i ? "border-down" : "border-line-strong"}`}>
            <label className="flex min-w-0 flex-1 items-center gap-2">
              <span className="shrink-0 text-[13px] text-muted">Target {i + 1}</span>
              <input className={`${input} flex-1`} inputMode="decimal" autoComplete="off" placeholder="Price" value={t.price} aria-invalid={bad?.at === i} onChange={(e) => put(i, { price: e.target.value })} />
            </label>
            <label className="flex shrink-0 items-center gap-1 border-l border-line pl-2">
              <input className={`${input} w-12`} inputMode="decimal" autoComplete="off" aria-label={`Share target ${i + 1} sells, in percent`} value={t.pct} onChange={(e) => put(i, { pct: e.target.value })} />
              <span className="text-[13px] text-muted">%</span>
            </label>
            <button type="button" aria-label={`Remove target ${i + 1}`} onClick={() => onChange(rows.filter((_, k) => k !== i))} className="grid h-9 w-8 shrink-0 place-items-center rounded-control text-muted hover:text-ink sm:h-7 sm:w-7">
              <X size={14} aria-hidden />
            </button>
          </div>
          {bad?.at === i && (
            <p role="alert" className="mt-1 text-[12px] text-down">
              {bad.why}
            </p>
          )}
        </div>
      ))}
    </>
  );
}

/** `single`: the one target there is so far. It becomes the first of several. */
export function AddTarget({ rows, single, onChange }: { rows: readonly TargetText[]; single: string; onChange: (rows: TargetText[]) => void }) {
  if (rows.length >= MAX_TARGETS) return null;
  return (
    <button type="button" onClick={() => onChange(addTarget(rows, single))} className="flex h-9 items-center gap-1 text-[13px] text-muted hover:text-ink sm:h-7">
      <Plus size={14} aria-hidden /> {rows.length ? "Add target" : "Sell in parts"}
    </button>
  );
}
