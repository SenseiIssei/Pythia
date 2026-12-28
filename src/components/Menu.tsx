// A button with a small panel under it: for what is used now and then, so
// that it does not fill a row of its own. Not a dialog: the page behind stays
// in use, and the chart's keys keep working.

import { useEffect, useRef, useState, type ReactNode } from "react";
import { ChevronDown } from "lucide-react";

/** How far left a panel has to move so that it stays in a window this wide, for a button that begins at `left`. */
export const panelShift = (left: number, wide: number) => Math.min(0, wide - 12 - Math.min(320, wide - 24) - left);

export function Menu({ label, title, on, right, children }: { label: ReactNode; title?: string; /** Something in it is in use. */ on?: boolean; /** Opens towards the left. */ right?: boolean; children: (close: () => void) => ReactNode }) {
  const [open, setOpen] = useState(false);
  const [shift, setShift] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: Event) => !box.current?.contains(e.target as Node) && setOpen(false);
    const onKey = (e: KeyboardEvent) => {
      // A dialog opened from here has its own Escape.
      if (e.key !== "Escape" || document.querySelector("[role=dialog]")) return;
      e.stopPropagation();
      setOpen(false);
      button.current?.focus();
    };
    document.addEventListener("pointerdown", away);
    document.addEventListener("focusin", away);
    window.addEventListener("keydown", onKey, true);
    return () => {
      document.removeEventListener("pointerdown", away);
      document.removeEventListener("focusin", away);
      window.removeEventListener("keydown", onKey, true);
    };
  }, [open]);
  return (
    <div ref={box} className="relative shrink-0">
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        title={title}
        onClick={(e) => {
          setShift(panelShift(e.currentTarget.getBoundingClientRect().left, document.documentElement.clientWidth));
          setOpen((x) => !x);
        }}
        className={`inline-flex h-9 items-center gap-1 whitespace-nowrap rounded-control px-2.5 text-[13px] font-semibold transition-colors sm:h-7 ${open ? "bg-surface-2 text-ink" : on ? "text-ink hover:bg-surface-2" : "text-muted hover:bg-surface-2 hover:text-ink"}`}
      >
        {label}
        <ChevronDown size={13} aria-hidden className="text-faint" />
      </button>
      {open && (
        <div style={right ? undefined : { left: shift }} className={`absolute top-full z-40 mt-1 max-h-[min(70vh,560px)] w-[min(320px,calc(100vw-24px))] overflow-y-auto rounded-card border border-line-strong bg-surface p-1.5 shadow-pop ${right ? "right-0" : ""}`}>
          {children(() => setOpen(false))}
        </div>
      )}
    </div>
  );
}

/** One switch or choice in a menu, with a line that says what it does. */
export function MenuRow({ on, onClick, label, help, hint, radio }: { on?: boolean; onClick: () => void; label: ReactNode; help?: string; /** A key, at the right. */ hint?: string; radio?: boolean }) {
  return (
    <button type="button" aria-pressed={on} onClick={onClick} className={`flex w-full items-start gap-2.5 rounded-control px-2 py-1.5 text-left hover:bg-surface-2 ${radio && on ? "bg-surface-2" : ""}`}>
      {!radio && (
        <span aria-hidden className={`mt-[3px] flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-[3px] border text-[10px] font-bold leading-none ${on ? "border-primary bg-primary text-on-primary" : "border-line-strong"}`}>
          {on ? "\u2713" : ""}
        </span>
      )}
      <span className="min-w-0 flex-1">
        <span className="flex items-center gap-2 text-[13px] font-semibold text-ink">{label}</span>
        {help && <span className="mt-0.5 block text-[12px] leading-snug text-muted">{help}</span>}
      </span>
      {hint && <span className="text-[12px] text-faint">{hint}</span>}
    </button>
  );
}
