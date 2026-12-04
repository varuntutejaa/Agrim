// The national flag of India (3:2; saffron, white, India green, navy Ashoka Chakra
// with 24 spokes), drawn as SVG. Shown saffron-side up, beside the Agrim name only.
const SAFFRON = "#FF9933";
const GREEN = "#138808";
const NAVY = "#000080";

export default function IndiaFlag({ className = "", title }: { className?: string; title: string }) {
  const spokes = Array.from({ length: 24 }, (_, i) => {
    const a = (i * 15 * Math.PI) / 180;
    return <line key={i} x1={450} y1={300} x2={450 + 88 * Math.cos(a)} y2={300 + 88 * Math.sin(a)} stroke={NAVY} strokeWidth={5} />;
  });
  return (
    <svg viewBox="0 0 900 600" className={className} role="img" aria-label={title}>
      <title>{title}</title>
      <rect width="900" height="200" fill={SAFFRON} />
      <rect y="200" width="900" height="200" fill="#FFFFFF" />
      <rect y="400" width="900" height="200" fill={GREEN} />
      <circle cx="450" cy="300" r="88" fill="none" stroke={NAVY} strokeWidth={10} />
      {spokes}
      <circle cx="450" cy="300" r="16" fill={NAVY} />
    </svg>
  );
}
