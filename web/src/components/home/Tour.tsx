// "How Agrim works": five steps, each with a real screenshot of the app.
// It moves on by itself every few seconds, pauses on hover or keyboard focus,
// and stops for good once the visitor picks a step.
import { useEffect, useState } from "react";

export type TourStep = { key: string; title: string; text: string; img: string; alt: string; cta: string; open: () => void };

const STEP_MS = 7000;

export default function Tour({ steps }: { steps: TourStep[] }) {
  const [i, setI] = useState(0);
  const [paused, setPaused] = useState(false);
  const [manual, setManual] = useState(false);
  useEffect(() => {
    if (paused || manual) return;
    const t = setTimeout(() => setI((n) => (n + 1) % steps.length), STEP_MS);
    return () => clearTimeout(t);
  }, [i, paused, manual, steps.length]);
  const s = steps[i];
  const base = import.meta.env.BASE_URL;
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[minmax(0,4fr)_minmax(0,8fr)] lg:gap-10"
      onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)} onBlur={() => setPaused(false)}>
      <div role="tablist" aria-label="How Agrim works" aria-orientation="vertical" className="flex flex-col gap-2">
        {steps.map((st, k) => {
          const on = k === i;
          return (
            <button key={st.key} type="button" role="tab" aria-selected={on} aria-controls="tour-panel"
              onClick={() => { setI(k); setManual(true); }}
              className={`relative overflow-hidden rounded-card border px-4 py-3.5 text-left transition-colors ${
                on ? "border-accent bg-accent-soft" : "border-rule bg-paper hover:border-accent hover:bg-paper-2"}`}>
              <span className="flex items-baseline gap-3">
                <span className={`text-[13px] font-bold ${on ? "text-accent" : "text-muted"}`}>{String(k + 1).padStart(2, "0")}</span>
                <span className={`text-[17px] font-semibold leading-snug ${on ? "text-accent" : "text-ink"}`}>{st.title}</span>
              </span>
              {on && <span className="mt-1.5 block pl-8 text-[14px] leading-relaxed text-ink-2">{st.text}</span>}
              {on && !manual && (
                <span key={`${st.key}-${i}`} className={`tour-progress absolute bottom-0 left-0 h-[3px] w-full bg-accent-2 ${paused ? "is-paused" : ""}`}
                  style={{ ["--tour-ms" as string]: `${STEP_MS}ms` }} aria-hidden />
              )}
            </button>
          );
        })}
      </div>
      <div id="tour-panel" role="tabpanel" aria-label={s.title}>
        <figure className="m-0 overflow-hidden rounded-card border border-rule bg-paper shadow-[var(--shadow-card)]">
          <div className="flex items-center gap-2 border-b border-rule bg-paper-2 px-3 py-2" aria-hidden>
            <span className="h-2.5 w-2.5 rounded-full bg-[#ff5f57]" /><span className="h-2.5 w-2.5 rounded-full bg-[#febc2e]" />
            <span className="h-2.5 w-2.5 rounded-full bg-[#28c840]" />
            <span className="ml-3 truncate text-[12px] text-muted">agrim · {s.title}</span>
          </div>
          {/* All five screenshots stacked; the current one fades in, so a step change never shows a gap. */}
          <div className="relative w-full" style={{ aspectRatio: "1440 / 723" }}>
            {steps.map((st, k) => (
              <img key={st.key} src={`${base}img/${st.img}`} alt={k === i ? st.alt : ""} aria-hidden={k !== i}
                width={1440} height={723} loading="lazy" decoding="async"
                className={`absolute inset-0 h-full w-full object-cover transition-opacity duration-500 ${k === i ? "opacity-100" : "opacity-0"}`} />
            ))}
          </div>
          <figcaption className="flex flex-wrap items-center justify-between gap-3 border-t border-rule px-4 py-3">
            <span className="text-[13px] text-muted">Screenshot of Agrim. Exercise screens are marked as such in the app.</span>
            <button type="button" className="btn btn--sm btn--primary" onClick={s.open}>{s.cta}</button>
          </figcaption>
        </figure>
      </div>
    </div>
  );
}
