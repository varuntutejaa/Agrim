// Small shared pieces of the Agrim look: choice cells and the
// exercise band. Signage rules: square 2px borders, one face, words over colour.
import { type ReactNode, useEffect, useRef } from "react";

/** In a row that scrolls sideways, bring the chosen cell into view (sideways only, never the page). */
export function useActiveInView<T extends HTMLElement>(dep: unknown) {
  const ref = useRef<T>(null);
  useEffect(() => {
    const row = ref.current;
    const active = row?.querySelector<HTMLElement>('[aria-selected="true"], [aria-current="page"]');
    let box: HTMLElement | null = row;
    while (box && box.scrollWidth <= box.clientWidth) box = box.parentElement;
    if (!active || !box || box === document.body || box === document.documentElement) return;
    const a = active.getBoundingClientRect(), b = box.getBoundingClientRect();
    if (a.left < b.left) box.scrollLeft -= b.left - a.left + 16;
    else if (a.right > b.right) box.scrollLeft += a.right - b.right + 16;
  }, [dep]);
  return ref;
}

/** A choice between a few: square cells sharing 2px borders; the chosen one fills ink. */
export function TextTabs<K extends string>({
  options, value, onChange, size = "sm", label, onInk = false,
}: {
  options: { key: K; label: ReactNode }[];
  value: K;
  onChange: (k: K) => void;
  size?: "sm" | "md";
  label: string;
  onInk?: boolean;
}) {
  const ref = useActiveInView<HTMLDivElement>(value);
  return (
    <div ref={ref} role="tablist" aria-label={label} className="cells">
      {options.map((o) => {
        const active = o.key === value;
        return (
          <button
            key={o.key}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(o.key)}
            className={`cell ${onInk ? "cell--on-ink" : ""} ${size === "md" ? "min-h-10 px-4 text-[15px]" : ""}`}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

/** "EXERCISE / अभ्यास" from the server, shown in sentence case on its exercise plate. */
const sentence = (s: string) => s.charAt(0) + s.slice(1).toLowerCase();

export function ExerciseBand({ label, note, compact = false, className = "" }: {
  label: string; note?: string; compact?: boolean; className?: string;
}) {
  return (
    <div className={`exercise-band flex items-center gap-3 ${compact ? "px-3 py-2" : "px-4 py-3"} ${className}`}>
      <span className="tag shrink-0">
        {sentence(label)}
      </span>
      {note && <span className="text-[13px] text-paper-dim">{note}</span>}
    </div>
  );
}

/** The tag on reports posted by signed-in MCG staff (they are verified when posted). */
export function McgTag({ lang = "en", className = "" }: { lang?: "en" | "hi"; className?: string }) {
  return (
    <span className={`inline-flex items-center rounded-full border-2 border-accent-2 bg-saffron-soft px-2 text-[12px] font-bold text-saffron-ink ${className}`}>
      {lang === "hi" ? "MCG द्वारा पोस्ट" : "Posted by MCG"}
    </span>
  );
}
