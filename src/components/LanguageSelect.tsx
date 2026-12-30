import { LANGUAGES, getLanguage, setLanguage, type Language } from "../i18n/t";
import { inputCls } from "../design";

/** Every language by its own name. The window starts again in the chosen one. */
export function LanguageSelect({ className = "" }: { className?: string }) {
  return (
    <select aria-label="Language" value={getLanguage()} onChange={(e) => setLanguage(e.target.value as Language)} className={`${inputCls} ${className}`}>
      {LANGUAGES.map((l) => (
        <option key={l.id} value={l.id} lang={l.id}>
          {l.label}
        </option>
      ))}
    </select>
  );
}
