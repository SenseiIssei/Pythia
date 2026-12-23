import { useState } from "react";
import { Field, inputCls } from "../design";

/** A number that is only taken over once it is complete, so typing 25 does not test 2 first. */
export function NumField({ label, hint, value, onChange, min, max, whole }: { label: string; hint?: string; value: number; onChange: (v: number) => void; min: number; max: number; whole?: boolean }) {
  const [text, setText] = useState(String(value));
  const take = () => {
    const n = Number(text.replace(",", "."));
    const v = text.trim() && Number.isFinite(n) ? Math.max(min, Math.min(max, whole ? Math.round(n) : n)) : value;
    setText(String(v));
    if (v !== value) onChange(v);
  };
  return (
    <Field label={label} hint={hint ?? `${min} to ${max}`}>
      <input
        type="text"
        inputMode="decimal"
        value={text}
        onChange={(e) => setText(e.target.value)}
        onBlur={take}
        onKeyDown={(e) => e.key === "Enter" && take()}
        className={`${inputCls} tabular`}
      />
    </Field>
  );
}
