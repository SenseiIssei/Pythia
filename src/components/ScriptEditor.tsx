// A plain text field that looks like an editor: line numbers, quiet colours
// and the line with the mistake marked. The colours lie in a copy behind the
// field, so typing, undo, screen readers and phones work as in any field.

import { useMemo, useRef, type KeyboardEvent, type ReactNode } from "react";

/** Beyond this the colours are left out; typing must never feel slow. */
const COLOR_MOST = 15_000;
const WORD = /(\/\/.*)|("(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?)|(#[0-9a-fA-F]{6,8}\b|\b\d+\.?\d*\b)|\b(if|else|for|to|by|while|switch|var|varip|and|or|not|true|false|na|break|continue)\b|\b(indicator|strategy|input|plot|plotshape|hline|bgcolor|ta|math|color|str)\b/g;
const TONE = ["", "text-faint", "text-up", "text-warn", "text-accent font-semibold", "text-accent"];

function paint(text: string) {
  const out: ReactNode[] = [];
  let at = 0;
  for (const m of text.matchAll(WORD)) {
    if (m.index > at) out.push(text.slice(at, m.index));
    out.push(
      <span key={m.index} className={TONE[m.slice(1).findIndex((x) => x !== undefined) + 1]}>
        {m[0]}
      </span>,
    );
    at = m.index + m[0].length;
  }
  out.push(text.slice(at));
  return out;
}

export function ScriptEditor({ value, onChange, wrong, label }: { value: string; onChange: (text: string) => void; wrong: number | null; label: string }) {
  const back = useRef<HTMLPreElement>(null);
  const side = useRef<HTMLPreElement>(null);
  const free = useRef(false);
  const lines = value.split("\n").length;
  const colored = useMemo(() => (value.length > COLOR_MOST ? value : paint(value)), [value]);
  const numbers = useMemo(
    () =>
      Array.from({ length: lines }, (_, i) => (
        <span key={i} className={`block pe-2 text-right ${i + 1 === wrong ? "bg-down-soft font-semibold text-down" : ""}`}>
          {i + 1}
        </span>
      )),
    [lines, wrong],
  );

  /** Through the browser's own way, so undo still knows it. */
  const insert = (text: string) => document.execCommand("insertText", false, text);
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    const t = e.currentTarget;
    if (e.key === "Escape") free.current = true;
    else if (e.key === "Tab" && !e.shiftKey && !e.ctrlKey && !e.altKey && !free.current) {
      e.preventDefault();
      insert("    ");
    } else if (e.key === "Enter" && !e.nativeEvent.isComposing) {
      const line = t.value.slice(t.value.lastIndexOf("\n", t.selectionStart - 1) + 1, t.selectionStart);
      const deep = /^[ \t]*/.exec(line)![0] + (/^\s*(if|else|for|while|switch)\b.*[^,]$|^\s*else$|=>\s*$/.test(line) ? "    " : "");
      if (deep) {
        e.preventDefault();
        insert(`\n${deep}`);
      }
    } else if (e.key !== "Shift") free.current = false;
  };

  // Code runs from the left in every language.
  const face = "m-0 whitespace-pre text-left font-code text-[13px] leading-5 [tab-size:4]";
  return (
    <div dir="ltr" data-code className="flex h-[440px] overflow-hidden rounded-control border border-line-strong bg-surface focus-within:border-accent">
      <div aria-hidden className="shrink-0 overflow-hidden border-e border-line bg-surface-2">
        <pre ref={side} className={`${face} min-w-10 py-3 text-faint`}>
          {numbers}
        </pre>
      </div>
      <div className="relative min-w-0 flex-1 overflow-hidden">
        <pre ref={back} aria-hidden className={`${face} pointer-events-none absolute inset-x-0 top-0 w-max px-3 py-3 text-ink`}>
          {colored}
          {"\n"}
        </pre>
        <textarea
          aria-label={label}
          aria-describedby="script-keys"
          aria-invalid={wrong != null}
          value={value}
          spellCheck={false}
          autoCapitalize="none"
          autoCorrect="off"
          wrap="off"
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKey}
          onScroll={(e) => {
            const { scrollLeft, scrollTop } = e.currentTarget;
            if (back.current) back.current.style.transform = `translate(${-scrollLeft}px, ${-scrollTop}px)`;
            if (side.current) side.current.style.transform = `translateY(${-scrollTop}px)`;
          }}
          className={`${face} absolute inset-0 h-full w-full resize-none overflow-auto border-0 bg-transparent px-3 py-3 text-transparent caret-ink outline-none`}
        />
        <span id="script-keys" className="sr-only">
          Tab indents. Press Escape first to leave the field with Tab.
        </span>
      </div>
    </div>
  );
}
