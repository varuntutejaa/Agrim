// Agrim's mark: a water drop with a wave line. Original artwork for this
// project (no government emblem or official logo).
export function LogoMark({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <rect width="32" height="32" rx="9" fill="#1b5c7a" />
      <path d="M16 6.2c-4.4 5.4-7.2 9.3-7.2 12.9a7.2 7.2 0 0 0 14.4 0c0-3.6-2.8-7.5-7.2-12.9Z" fill="#fff" />
      <path d="M10.3 19.4c1.9 1.3 3.8 1.3 5.7 0s3.8-1.3 5.7 0" fill="none" stroke="#1b5c7a" strokeWidth="1.9" strokeLinecap="round" />
    </svg>
  );
}

/** The mark with the word "Agrim" and, optionally, a short line under it. */
export default function Logo({ tagline, className = "" }: { tagline?: string; className?: string }) {
  return (
    <span className={`flex min-w-0 items-center gap-2.5 ${className}`}>
      <LogoMark className="h-8 w-8 shrink-0" />
      <span className="min-w-0 leading-none">
        <span className="block text-[19px] font-bold tracking-[-0.02em] text-ink">Agrim</span>
        {tagline && <span className="mt-0.5 block truncate pb-px text-[11.5px] font-medium leading-[1.3] text-muted">{tagline}</span>}
      </span>
    </span>
  );
}
