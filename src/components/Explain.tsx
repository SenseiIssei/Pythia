import { HelpCircle } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";

/**
 * A small "?" that explains something in one plain sentence, on hover, on
 * keyboard focus and on tap. The bubble is portalled to the page body and kept
 * inside the viewport, so it never causes sideways scrolling on a phone and is
 * never clipped by a card. `term` looks its sentence up in the glossary when it
 * is opened, so that a page can explain a word without loading all of them.
 */
export function Explain({ text, term, label }: { text?: string; term?: string; label?: string }) {
  const ref = useRef<HTMLButtonElement>(null);
  const id = useId();
  const [pos, setPos] = useState<{ left: number; top: number; width: number; above: boolean } | null>(null);

  function place() {
    const r = ref.current?.getBoundingClientRect();
    // Gone (a hidden page has a zero-size box) or scrolled off screen: no bubble.
    if (!r || (r.width === 0 && r.height === 0) || r.bottom < 0 || r.top > window.innerHeight) return null;
    const width = Math.min(260, window.innerWidth - 16);
    const left = Math.max(8, Math.min(r.left + r.width / 2 - width / 2, window.innerWidth - width - 8));
    const above = r.bottom + 140 > window.innerHeight;
    return { left, top: above ? r.top - 6 : r.bottom + 6, width, above };
  }
  const [found, setFound] = useState<string>();
  const says = text ?? found;
  const show = () => {
    setPos(place());
    if (term && !says) void import("../glossary").then((g) => setFound(g.explain(term)));
  };
  const hide = () => setPos(null);
  const open = pos !== null;

  // Follow the "?" when the page scrolls or resizes (focusing it can scroll
  // it into view), and let go once it leaves the screen.
  useEffect(() => {
    if (!open) return;
    // Only ever moves an open bubble; a scroll that lands after a close must
    // not bring it back.
    const follow = () => setPos((p) => (p ? place() : null));
    // Some phones never focus a tapped button, so a tap elsewhere closes it too.
    const outside = (e: PointerEvent) => {
      if (!ref.current?.contains(e.target as Node)) setPos(null);
    };
    window.addEventListener("scroll", follow, true);
    window.addEventListener("resize", follow);
    document.addEventListener("pointerdown", outside);
    return () => {
      window.removeEventListener("scroll", follow, true);
      window.removeEventListener("resize", follow);
      document.removeEventListener("pointerdown", outside);
    };
  }, [open]);

  return (
    <>
      <button
        ref={ref}
        type="button"
        aria-label={label ? `What does "${label}" mean?` : "What does this mean?"}
        aria-describedby={pos && says ? id : undefined}
        onMouseEnter={show}
        onMouseLeave={hide}
        onFocus={show}
        onBlur={hide}
        onClick={(e) => {
          // A tap focuses and then clicks; both must open, never toggle shut.
          // Tapping anywhere else blurs the button and closes the bubble.
          e.stopPropagation();
          e.preventDefault();
          show();
        }}
        onKeyDown={(e) => e.key === "Escape" && hide()}
        className="inline-flex shrink-0 cursor-help items-center rounded-full align-middle text-faint normal-case transition-colors hover:text-ink focus-visible:text-ink"
      >
        <HelpCircle size={13} aria-hidden />
      </button>
      {pos &&
        says &&
        createPortal(
          <span
            role="tooltip"
            id={id}
            style={{
              position: "fixed",
              left: pos.left,
              top: pos.top,
              width: pos.width,
              transform: pos.above ? "translateY(-100%)" : undefined,
            }}
            className="pointer-events-none z-[100] rounded-card bg-primary px-3 py-2 font-sans text-[13px] font-normal normal-case leading-relaxed tracking-normal text-on-primary shadow-pop"
          >
            {says}
          </span>,
          document.body,
        )}
    </>
  );
}
