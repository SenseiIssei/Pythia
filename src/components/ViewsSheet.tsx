// Giving what the chart shows a name, and removing names.

import { useState } from "react";
import { Button, Field, Sheet, inputCls } from "../design";
import { marketLabel, parseMarketKey } from "../trading/feeds";
import { MAX_VIEWS, MAX_VIEW_NAME, findView, type View } from "../trading/views";

export function viewText(v: View): string {
  const m = parseMarketKey(v.prefs.market);
  const n = v.prefs.on.length + v.formulas.length;
  return [m ? marketLabel(m) : "", v.prefs.tf, v.split.count > 1 ? `${v.split.count} charts` : "", n ? `${n} ${n === 1 ? "indicator" : "indicators"}` : ""].filter(Boolean).join(", ");
}

export default function ViewsSheet({ list, onSave, onChange, onClose }: { list: readonly View[]; onSave: (name: string) => void; onChange: (list: View[]) => void; onClose: () => void }) {
  const [name, setName] = useState("");
  // What was there when this opened: something removed by mistake can be put back in its place.
  const [all] = useState(list);
  const there = findView(list, name);
  const full = !there && list.length >= MAX_VIEWS;
  const ok = !!name.trim() && !full;
  return (
    <Sheet
      open
      onClose={onClose}
      title="Chart views"
      footer={
        <Button full disabled={!ok} onClick={() => onSave(name)}>
          {there ? `Replace ${there.name}` : "Save what the chart shows now"}
        </Button>
      }
    >
      <form
        className="space-y-5"
        onSubmit={(e) => {
          e.preventDefault();
          if (ok) onSave(name);
        }}
      >
        <Field label="Name" hint="Keeps the market, the candle length, the indicators and the number of charts. Drawings belong to their market and stay as they are.">
          <input className={inputCls} maxLength={MAX_VIEW_NAME} placeholder="Morning" value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        {full && <p className="text-[14px] leading-relaxed text-muted">{MAX_VIEWS} is the most. Remove one, or use its name.</p>}
        {all.length > 0 && (
          <ul className="space-y-1">
            {all.map((v) => {
              const gone = !list.includes(v);
              return (
                <li key={v.name} className="flex items-center gap-2 py-1.5">
                  <span className={`min-w-0 flex-1 ${gone ? "opacity-50" : ""}`}>
                    <span className="block truncate text-[14px] font-semibold text-ink">{v.name}</span>
                    <span className="block truncate text-[12px] text-muted">{gone ? "Removed" : viewText(v)}</span>
                  </span>
                  <Button size="sm" variant="ghost" ariaLabel={`${gone ? "Put back" : "Remove"} ${v.name}`} onClick={() => onChange(all.filter((x) => (x === v ? gone : list.includes(x))))}>
                    {gone ? "Put back" : "Remove"}
                  </Button>
                </li>
              );
            })}
          </ul>
        )}
      </form>
    </Sheet>
  );
}
