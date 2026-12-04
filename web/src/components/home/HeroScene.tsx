// The home page's hero picture: an original drawing, animated with CSS.
// Rain over the city, water rising and falling in an underpass, risk pins
// pulsing, and a pump squad driving in. Decorative only (aria-hidden); it stops
// moving for visitors who ask for reduced motion.

// Fixed pseudo-random positions, so the picture is the same on every visit.
const rand = (i: number) => {
  const x = Math.sin(i * 12.9898) * 43758.5453;
  return x - Math.floor(x);
};
const DROPS = Array.from({ length: 70 }, (_, i) => ({
  x: Math.round(rand(i + 1) * 1200), y: Math.round(rand(i + 101) * 200) - 60,
  delay: -(rand(i + 201) * 1.2).toFixed(2), len: 10 + Math.round(rand(i + 301) * 10),
}));
// Skyline: [x, width, height] of each building, left to right.
const BUILDINGS: [number, number, number][] = [
  [0, 70, 70], [62, 46, 110], [104, 60, 82], [160, 38, 140], [196, 72, 96], [266, 50, 124], [314, 84, 74],
  [396, 40, 156], [434, 66, 104], [498, 54, 88], [690, 58, 96], [746, 42, 150], [786, 76, 112],
  [860, 48, 84], [906, 64, 132], [968, 40, 98], [1006, 82, 120], [1086, 52, 90], [1136, 64, 108],
];
const PINS: { x: number; y: number; c: string; d: string }[] = [
  { x: 610, y: 168, c: "var(--color-dot-red)", d: "0s" },
  { x: 236, y: 118, c: "var(--color-dot-amber)", d: "0.8s" },
  { x: 958, y: 108, c: "var(--color-dot-amber)", d: "1.6s" },
  { x: 1110, y: 150, c: "var(--color-dot-green)", d: "0.4s" },
];

export default function HeroScene({ className = "" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 1200 260" preserveAspectRatio="xMidYMax slice" aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id="hs-water" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="#4f97d1" stopOpacity="0.75" />
          <stop offset="1" stopColor="#1d5fa6" stopOpacity="0.9" />
        </linearGradient>
      </defs>
      {/* rain */}
      <g stroke="#4f97d1" strokeOpacity="0.38" strokeWidth="1.6" strokeLinecap="round">
        {DROPS.map((d, i) => (
          <line key={i} className="scene-rain" x1={d.x} x2={d.x - 3} y1={d.y} y2={d.y + d.len}
            style={{ animationDelay: `${d.delay}s` }} />
        ))}
      </g>
      {/* skyline */}
      <g fill="var(--color-accent)">
        {BUILDINGS.map(([x, w, h], i) => (
          <rect key={i} x={x} y={232 - h} width={w} height={h} opacity={0.07 + (i % 3) * 0.03} />
        ))}
      </g>
      {/* road, with an underpass dipping under it in the middle */}
      <path d="M0 232 H520 C548 232 552 254 580 254 H640 C668 254 672 232 700 232 H1200 V260 H0 Z" fill="#c9d3e1" />
      <rect className="scene-water" x="548" y="238" width="124" height="16" rx="4" fill="url(#hs-water)" />
      <path d="M0 240 H520 M700 240 H1200" stroke="#ffffff" strokeWidth="2" strokeDasharray="14 12" opacity="0.8" />
      {/* risk pins */}
      {PINS.map((p, i) => (
        <g key={i}>
          <circle className="scene-ping" cx={p.x} cy={p.y} r="9" fill={p.c} style={{ animationDelay: p.d }} />
          <circle cx={p.x} cy={p.y} r="7" fill={p.c} stroke="#ffffff" strokeWidth="2.5" />
        </g>
      ))}
      {/* a pump squad on its way */}
      <g className="scene-truck">
        <rect x="0" y="214" width="46" height="18" rx="3" fill="var(--color-accent)" />
        <rect x="46" y="219" width="16" height="13" rx="2" fill="var(--color-accent-deep)" />
        <rect x="50" y="221" width="8" height="5" rx="1" fill="#cfe3f5" />
        <rect x="6" y="209" width="22" height="5" rx="1" fill="var(--color-accent-2)" />
        <circle cx="12" cy="233" r="4.5" fill="#1a1f29" />
        <circle cx="50" cy="233" r="4.5" fill="#1a1f29" />
      </g>
    </svg>
  );
}
