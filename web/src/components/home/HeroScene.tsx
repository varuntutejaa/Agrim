// The home page's hero picture: an original drawing of Gurugram in the monsoon, animated
// with CSS. Glass towers in the style of Cyber City (one with a pointed crown), the Rapid
// Metro viaduct with a train, a lit low-rise front like Cyber Hub, trees and streetlights,
// traffic (cars, an auto-rickshaw, a bus, a pump truck), rain, and an underpass filling with
// water. Decoration only: no logos, no data (aria-hidden), and it stops moving for visitors
// who ask for reduced motion.

// Fixed pseudo-random numbers, so the picture is the same on every visit.
const rand = (i: number) => {
  const x = Math.sin(i * 12.9898) * 43758.5453;
  return x - Math.floor(x);
};
const W = 1440;
const DROPS = Array.from({ length: 110 }, (_, i) => ({
  x: Math.round(rand(i + 1) * W), y: Math.round(rand(i + 101) * 260) - 60,
  delay: -(rand(i + 201) * 1.1).toFixed(2), len: 12 + Math.round(rand(i + 301) * 12),
}));

// Distant towers (haze): [x, width, height].
const FAR: [number, number, number][] = [
  [10, 60, 92], [80, 44, 128], [150, 70, 104], [260, 52, 150], [330, 64, 118], [470, 48, 138], [600, 72, 112],
  [760, 56, 146], [880, 66, 108], [1000, 50, 136], [1090, 74, 120], [1210, 54, 154], [1300, 70, 110], [1380, 50, 130],
];
// Main glass towers: [x, width, height, glass colour (top), glass colour (bottom), roof style].
type Roof = "flat" | "crown" | "slant" | "step";
const TOWERS: [number, number, number, string, string, Roof][] = [
  [30, 78, 150, "#3b8fd0", "#1a4f86", "flat"],
  [118, 58, 196, "#2fb3b1", "#0f5e63", "slant"],
  [186, 92, 132, "#7aa7d8", "#34557f", "step"],
  [300, 66, 214, "#3f7fe0", "#1b3f8f", "crown"],      // a pointed crown, in the style of Gateway Tower
  [378, 84, 168, "#4fb6d6", "#1d5d7a", "flat"],
  [900, 70, 182, "#43a3e0", "#1a5285", "slant"],
  [982, 96, 140, "#5fc2b8", "#1f6b66", "step"],
  [1092, 62, 206, "#3a86d8", "#173f80", "crown"],
  [1166, 88, 160, "#7cb3e2", "#2e5b8c", "flat"],
  [1268, 70, 190, "#35b0c9", "#145a6c", "slant"],
  [1350, 86, 146, "#5c97d6", "#264f86", "flat"],
];
const BASE = 240;          // where the towers meet the ground
const ROAD = 250;          // top of the road
const TREES = [470, 520, 582, 878, 940, 1010, 64, 130, 236, 1222, 1300, 1404];
const LIGHTS = [210, 430, 650, 870, 1090, 1310];

function Tower({ x, w, h, top, bottom, roof, i }: { x: number; w: number; h: number; top: string; bottom: string; roof: Roof; i: number }) {
  const y = BASE - h;
  const id = `tw${i}`;
  const lit = Array.from({ length: 7 }, (_, k) => ({
    x: x + 6 + Math.floor(rand(i * 13 + k) * Math.max(1, (w - 16) / 8)) * 8, y: y + 14 + Math.floor(rand(i * 17 + k + 3) * ((h - 24) / 10)) * 10,
  }));
  return (
    <g>
      <defs>
        <linearGradient id={id} x1="0" x2="0.4" y1="0" y2="1">
          <stop offset="0" stopColor={top} />
          <stop offset="1" stopColor={bottom} />
        </linearGradient>
      </defs>
      {roof === "crown" && <path d={`M${x + 6} ${y} L${x + w / 2} ${y - 46} L${x + w - 6} ${y} Z`} fill={`url(#${id})`} />}
      {roof === "crown" && <line x1={x + w / 2} x2={x + w / 2} y1={y - 46} y2={y - 64} stroke="#cbd5e1" strokeWidth="2" />}
      {roof === "slant" && <path d={`M${x} ${y + 14} L${x + w} ${y - 10} L${x + w} ${y + 14} Z`} fill={`url(#${id})`} />}
      {roof === "step" && <rect x={x + w * 0.2} y={y - 18} width={w * 0.6} height={18} fill={`url(#${id})`} />}
      <rect x={x} y={y} width={w} height={h} fill={`url(#${id})`} />
      {/* glass: window grid, a sky reflection, and a few lit windows */}
      <rect x={x} y={y} width={w} height={h} fill="url(#hs-grid)" />
      <path d={`M${x} ${y} L${x + w * 0.45} ${y} L${x} ${y + h * 0.55} Z`} fill="#ffffff" opacity="0.13" />
      {lit.map((l, k) => <rect key={k} x={l.x} y={l.y} width="5" height="5" fill="#fde68a" opacity="0.85" />)}
      <rect x={x} y={y} width={w} height={h} fill="none" stroke="#0b1f3a" strokeOpacity="0.25" />
      {/* red aviation light on the top */}
      <circle className="scene-blink" cx={roof === "crown" ? x + w / 2 : x + w - 8} cy={roof === "crown" ? y - 64 : roof === "slant" ? y - 8 : roof === "step" ? y - 20 : y - 2}
        r="2.6" fill="#ef4444" style={{ animationDelay: `${-rand(i + 7) * 1.6}s` }} />
    </g>
  );
}

const Car = ({ body, y }: { body: string; y: number }) => (
  <g transform={`translate(0 ${y})`}>
    <path d="M2 10 Q4 4 14 3 L22 -4 Q26 -7 34 -6 L44 -5 Q48 -4 50 3 L54 4 Q57 5 57 10 Z" fill={body} />
    <path d="M23 -3 Q27 -5 33 -4.5 L33 2 L18 2 Z M35 -4.5 L43 -4 Q46 -3 47 2 L35 2 Z" fill="#cfe5f7" />
    <rect x="52" y="5" width="4" height="2.5" fill="#fde68a" />
    <circle cx="14" cy="11" r="4.6" fill="#1f2937" /><circle cx="14" cy="11" r="1.8" fill="#9ca3af" />
    <circle cx="45" cy="11" r="4.6" fill="#1f2937" /><circle cx="45" cy="11" r="1.8" fill="#9ca3af" />
  </g>
);

const Auto = ({ y }: { y: number }) => (
  <g transform={`translate(0 ${y})`}>
    {/* a CNG auto-rickshaw: green body, yellow canopy */}
    <path d="M4 10 L6 -2 Q8 -12 20 -12 L36 -12 Q40 -12 40 -6 L40 10 Z" fill="#facc15" />
    <path d="M4 10 L6 0 L40 0 L40 10 Z" fill="#16a34a" />
    <path d="M10 -9 L20 -9 L20 -1 L8 -1 Z" fill="#cfe5f7" />
    <circle cx="10" cy="11" r="4" fill="#1f2937" /><circle cx="35" cy="11" r="4" fill="#1f2937" />
  </g>
);

const Bus = ({ y }: { y: number }) => (
  <g transform={`translate(0 ${y})`}>
    <rect x="0" y="-22" width="120" height="32" rx="5" fill="#ea580c" />
    <rect x="0" y="2" width="120" height="5" fill="#ffffff" opacity="0.85" />
    {Array.from({ length: 7 }, (_, k) => <rect key={k} x={8 + k * 15} y="-17" width="11" height="11" rx="1.5" fill="#cfe5f7" />)}
    <rect x="110" y="-17" width="8" height="15" rx="1.5" fill="#cfe5f7" />
    <circle cx="22" cy="11" r="5" fill="#1f2937" /><circle cx="96" cy="11" r="5" fill="#1f2937" />
  </g>
);

const PumpTruck = ({ y }: { y: number }) => (
  <g transform={`translate(0 ${y})`}>
    {/* a dewatering pump truck: orange body, hose reel, amber beacon */}
    <rect x="0" y="-18" width="62" height="26" rx="2" fill="#f97316" />
    <rect x="0" y="-4" width="62" height="4" fill="#ffffff" opacity="0.9" />
    <circle cx="22" cy="-6" r="8" fill="#334155" /><circle cx="22" cy="-6" r="4" fill="#94a3b8" />
    <path d="M62 8 L62 -12 L76 -12 Q82 -12 84 -4 L86 2 L86 8 Z" fill="#f8fafc" />
    <path d="M66 -9 L76 -9 Q80 -9 81 -3 L66 -3 Z" fill="#cfe5f7" />
    <rect className="scene-blink" x="70" y="-17" width="7" height="4" rx="1" fill="#f59e0b" />
    <circle cx="16" cy="10" r="5" fill="#1f2937" /><circle cx="44" cy="10" r="5" fill="#1f2937" /><circle cx="76" cy="10" r="5" fill="#1f2937" />
  </g>
);

export default function HeroScene({ className = "" }: { className?: string }) {
  return (
    <svg className={className} viewBox={`0 0 ${W} 320`} preserveAspectRatio="xMidYMax slice" aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id="hs-sky" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="#c7dcf3" stopOpacity="0" />
          <stop offset="0.55" stopColor="#bcd3ee" stopOpacity="0.55" />
          <stop offset="1" stopColor="#f5d9b8" stopOpacity="0.9" />
        </linearGradient>
        <pattern id="hs-grid" width="8" height="10" patternUnits="userSpaceOnUse">
          <path d="M0 0.5 H8 M0.5 0 V10" stroke="#ffffff" strokeOpacity="0.22" strokeWidth="1" />
        </pattern>
        <linearGradient id="hs-water" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="#60a5fa" stopOpacity="0.85" />
          <stop offset="1" stopColor="#1d4ed8" stopOpacity="0.95" />
        </linearGradient>
        <linearGradient id="hs-road" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="#4b5563" />
          <stop offset="1" stopColor="#374151" />
        </linearGradient>
        <radialGradient id="hs-glow">
          <stop offset="0" stopColor="#fde68a" stopOpacity="0.75" />
          <stop offset="1" stopColor="#fde68a" stopOpacity="0" />
        </radialGradient>
      </defs>

      {/* monsoon sky, and rain clouds drifting */}
      <rect x="0" y="0" width={W} height="250" fill="url(#hs-sky)" />
      <g className="scene-cloud" fill="#94a3b8" opacity="0.45">
        <ellipse cx="220" cy="46" rx="120" ry="22" /><ellipse cx="300" cy="34" rx="70" ry="22" />
        <ellipse cx="1010" cy="40" rx="140" ry="24" /><ellipse cx="1100" cy="28" rx="80" ry="22" />
      </g>
      <g className="scene-cloud scene-cloud--slow" fill="#cbd5e1" opacity="0.55">
        <ellipse cx="640" cy="60" rx="110" ry="18" /><ellipse cx="1330" cy="64" rx="100" ry="17" />
      </g>

      {/* distant towers in the haze */}
      <g fill="#8aa4c8" opacity="0.45">
        {FAR.map(([x, w, h], i) => <rect key={i} x={x} y={BASE - h} width={w} height={h} />)}
      </g>

      {/* Cyber City glass towers */}
      {TOWERS.map(([x, w, h, top, bottom, roof], i) => <Tower key={i} x={x} w={w} h={h} top={top} bottom={bottom} roof={roof} i={i} />)}

      {/* Rapid Metro viaduct, with a train */}
      <g>
        {Array.from({ length: 13 }, (_, k) => <rect key={k} x={40 + k * 118} y="200" width="12" height={BASE - 200} fill="#94a3b8" />)}
        <rect x="0" y="190" width={W} height="12" fill="#cbd5e1" />
        <rect x="0" y="200" width={W} height="3" fill="#64748b" />
        <g className="scene-train">
          {[0, 1, 2].map((k) => (
            <g key={k} transform={`translate(${k * 74} 0)`}>
              <rect x="0" y="171" width="70" height="20" rx={k === 2 ? 9 : 3} fill="#f8fafc" />
              <rect x="0" y="183" width="70" height="3.5" fill="#2563eb" />
              {Array.from({ length: 5 }, (_, j) => <rect key={j} x={6 + j * 13} y="175" width="9" height="6" rx="1" fill="#1e3a5f" />)}
            </g>
          ))}
        </g>
      </g>

      {/* a lit low-rise glass front, like Cyber Hub, under the metro */}
      <g>
        <rect x="560" y="206" width="300" height={BASE - 206} fill="#1e293b" />
        <rect x="566" y="211" width="288" height={BASE - 214} fill="#fbbf24" opacity="0.22" />
        {Array.from({ length: 12 }, (_, k) => <rect key={k} x={570 + k * 24} y="213" width="18" height="22" fill="#fde68a" opacity={0.55 + (k % 3) * 0.12} />)}
        <path d="M552 206 L868 206 L860 200 L560 200 Z" fill="#e2e8f0" />
        <rect x="690" y="226" width="40" height="14" fill="#f8fafc" opacity="0.9" />
      </g>

      {/* footpath, trees and streetlights */}
      <rect x="0" y={BASE} width={W} height={ROAD - BASE} fill="#cbd5e1" />
      {TREES.map((x, i) => (
        <g key={i}>
          <rect x={x - 2} y={BASE - 10} width="4" height="14" fill="#7c5a3a" />
          <circle cx={x} cy={BASE - 18} r={12 + (i % 3) * 3} fill={["#2f855a", "#38a169", "#276749"][i % 3]} />
          <circle cx={x - 6} cy={BASE - 24} r="6" fill="#68d391" opacity="0.5" />
        </g>
      ))}
      {LIGHTS.map((x, i) => (
        <g key={i}>
          <circle cx={x + 10} cy={BASE - 40} r="22" fill="url(#hs-glow)" />
          <rect x={x} y={BASE - 44} width="3" height="48" fill="#475569" />
          <path d={`M${x + 1.5} ${BASE - 44} Q${x + 8} ${BASE - 50} ${x + 16} ${BASE - 42}`} stroke="#475569" strokeWidth="3" fill="none" />
          <rect x={x + 12} y={BASE - 43} width="8" height="3" rx="1" fill="#fde68a" />
        </g>
      ))}

      {/* the road: two lanes, traffic both ways */}
      <rect x="0" y={ROAD} width={W} height="40" fill="url(#hs-road)" />
      <path d={`M0 ${ROAD + 20} H${W}`} stroke="#f8fafc" strokeWidth="2" strokeDasharray="22 16" opacity="0.85" />
      <rect x="0" y={ROAD + 38} width={W} height="4" fill="#9ca3af" />
      <g className="scene-drive" style={{ animationDuration: "15s", animationDelay: "-2s" }}><Car body="#dc2626" y={ROAD + 4} /></g>
      <g className="scene-drive" style={{ animationDuration: "19s", animationDelay: "-9s" }}><Auto y={ROAD + 6} /></g>
      <g className="scene-drive" style={{ animationDuration: "22s", animationDelay: "-15s" }}><PumpTruck y={ROAD + 7} /></g>
      <g className="scene-drive" style={{ animationDuration: "13s", animationDelay: "-6s" }}><Car body="#f8fafc" y={ROAD + 4} /></g>
      <g className="scene-drive-back" style={{ animationDuration: "18s", animationDelay: "-4s" }}>
        <g transform={`translate(0 0) scale(-1 1)`}><Bus y={ROAD + 25} /></g>
      </g>
      <g className="scene-drive-back" style={{ animationDuration: "14s", animationDelay: "-11s" }}>
        <g transform="scale(-1 1)"><Car body="#facc15" y={ROAD + 25} /></g>
      </g>
      <g className="scene-drive-back" style={{ animationDuration: "16s", animationDelay: "-1s" }}>
        <g transform="scale(-1 1)"><Car body="#0ea5e9" y={ROAD + 25} /></g>
      </g>

      {/* an underpass in front, filling with water */}
      <path d={`M0 ${ROAD + 42} H560 C600 ${ROAD + 42} 610 318 650 318 H790 C830 318 840 ${ROAD + 42} 880 ${ROAD + 42} H${W} V320 H0 Z`} fill="#94a3b8" />
      <path d={`M580 ${ROAD + 42} C612 ${ROAD + 42} 618 316 652 316 H788 C822 316 828 ${ROAD + 42} 860 ${ROAD + 42} Z`} fill="#475569" />
      <rect className="scene-water" x="600" y="298" width="240" height="20" rx="5" fill="url(#hs-water)" />

      {/* rain over everything */}
      <g stroke="#3b82f6" strokeOpacity="0.45" strokeWidth="1.6" strokeLinecap="round">
        {DROPS.map((d, i) => (
          <line key={i} className="scene-rain" x1={d.x} x2={d.x - 4} y1={d.y} y2={d.y + d.len} style={{ animationDelay: `${d.delay}s` }} />
        ))}
      </g>
    </svg>
  );
}
