// A dropdown in the header: a list of choices under a button (About pages, the staff menu).
// Opens on click, Enter, Space or Down; Up/Down move between items; Escape or a
// click elsewhere closes it. Items can show a tick for the current choice.
import { useEffect, useRef, useState } from "react";

export type MenuItem = { key: string; label: string; note?: string; checked?: boolean; onSelect: () => void };

export default function NavMenu({ label, items, align = "left", trigger, triggerClass = "", footer }: {
  label: string; items: MenuItem[]; align?: "left" | "right"; trigger: React.ReactNode; triggerClass?: string; footer?: React.ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const btn = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => { if (!wrap.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", away);
    // Focus the ticked item, else the first.
    const els = list.current?.querySelectorAll<HTMLButtonElement>('[role="menuitemcheckbox"],[role="menuitem"]');
    const ticked = list.current?.querySelector<HTMLButtonElement>('[aria-checked="true"]');
    (ticked ?? els?.[0])?.focus();
    return () => document.removeEventListener("mousedown", away);
  }, [open]);

  const onKey = (e: React.KeyboardEvent) => {
    const els = [...(list.current?.querySelectorAll<HTMLButtonElement>("button") ?? [])];
    const i = els.indexOf(document.activeElement as HTMLButtonElement);
    if (e.key === "Escape") { setOpen(false); btn.current?.focus(); }
    else if (e.key === "ArrowDown") { e.preventDefault(); els[(i + 1) % els.length]?.focus(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); els[(i - 1 + els.length) % els.length]?.focus(); }
    else if (e.key === "Tab") setOpen(false);
  };

  const hasChecks = items.some((it) => it.checked !== undefined);
  return (
    <div ref={wrap} className="relative flex">
      <button ref={btn} type="button" aria-haspopup="menu" aria-expanded={open} aria-label={label}
        onClick={() => setOpen((o) => !o)}
        onKeyDown={(e) => { if (e.key === "ArrowDown") { e.preventDefault(); setOpen(true); } }}
        className={triggerClass}>
        {trigger}
        <svg viewBox="0 0 12 12" className={`h-3 w-3 shrink-0 opacity-70 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden>
          <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
      {open && (
        <div ref={list} role="menu" aria-label={label} onKeyDown={onKey}
          className={`nav-menu absolute top-full z-[80] mt-2 w-[18rem] rounded-card border border-rule bg-paper p-1.5 text-ink shadow-[var(--shadow-pop)] ${align === "right" ? "right-0" : "left-0"}`}>
          {items.map((it) => (
            <button key={it.key} type="button" role={hasChecks ? "menuitemcheckbox" : "menuitem"}
              aria-checked={hasChecks ? !!it.checked : undefined}
              onClick={() => { setOpen(false); it.onSelect(); }}
              className="flex w-full items-start gap-2.5 rounded-inner px-3 py-2.5 text-left hover:bg-accent-soft focus-visible:bg-accent-soft focus-visible:outline-none">
              {hasChecks && (
                <span className={`mt-0.5 inline-flex h-4 w-4 shrink-0 items-center justify-center ${it.checked ? "text-accent" : "text-transparent"}`} aria-hidden>
                  <svg viewBox="0 0 16 16" className="h-4 w-4"><path d="m3 8.5 3 3 7-7" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
                </span>
              )}
              <span className="min-w-0">
                <span className={`block text-[14px] font-semibold ${it.checked ? "text-accent" : "text-ink"}`}>{it.label}</span>
                {it.note && <span className="mt-0.5 block text-[12.5px] leading-snug text-muted">{it.note}</span>}
              </span>
            </button>
          ))}
          {footer}
        </div>
      )}
    </div>
  );
}
