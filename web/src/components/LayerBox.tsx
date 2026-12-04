// The Map's one control: which layers to draw, and satellite or street map.
// Each row's swatch matches how the layer looks on the map, so no extra key is needed.
import type { MapExtras } from "./HotspotMap";
import { MapLine } from "./MapKey";
import { type Basemap, LAYER_COLORS, linesFor } from "../mapColors";
import { type Lang, t } from "../i18n";

type Props = {
  lang: Lang;
  drainage: boolean;
  onDrainage: (v: boolean) => void;
  extras: MapExtras;
  onExtras: (e: MapExtras) => void;
  basemap: Basemap;
  onBasemap: (b: Basemap) => void;
  sim: boolean;                       // simulator mode: a designed storm, and pump squads routed to the riskiest spots
  onSim: (v: boolean) => void;
  className?: string;
};

const ramp = `linear-gradient(90deg, ${LAYER_COLORS.xFactor.join(", ")})`;

export default function LayerBox(p: Props) {
  const s = t(p.lang);
  const dark = p.basemap === "satellite";
  const L = linesFor(p.basemap);
  const set = (k: keyof MapExtras) => (v: boolean) => p.onExtras({ ...p.extras, [k]: v });
  const rows: { key: string; label: string; on: boolean; set: (v: boolean) => void; swatch: React.ReactNode; note?: string }[] = [
    { key: "drainage", label: s.showDrainage, on: p.drainage, set: p.onDrainage,
      swatch: <MapLine dark={dark} color={L.water} w={3} /> },
    { key: "xFactor", label: s.layer.xFactor, on: p.extras.xFactor, set: set("xFactor"), note: s.layer.xFactorNote,
      swatch: <span className="inline-block h-2.5 w-7 rounded-sm" style={{ background: ramp }} /> },
    { key: "drains", label: s.layer.drains, on: p.extras.drains, set: set("drains"),
      swatch: <MapLine dark={dark} color={LAYER_COLORS.osmDrain} w={2} /> },
    { key: "lostWater", label: s.layer.lostWater, on: p.extras.lostWater, set: set("lostWater"),
      swatch: <span className="inline-block h-2.5 w-7 rounded-sm opacity-70" style={{ background: LAYER_COLORS.lostWater }} /> },
    { key: "underpasses", label: s.layer.underpasses, on: p.extras.underpasses, set: set("underpasses"),
      swatch: <span className="flex w-7 justify-center"><span className="inline-block h-3 w-3 rounded-full border-2 border-ink bg-paper" /></span> },
  ];
  return (
    <div className={`plate w-[17.5rem] px-3.5 py-3 text-[14px] text-ink ${p.className ?? ""}`}>
      <div className="mb-3 flex gap-1 border-b border-rule pb-3" role="group" aria-label={s.layer.mode}>
        {[false, true].map((v) => (
          <button key={String(v)} type="button" aria-pressed={p.sim === v} onClick={() => p.onSim(v)}
            className={`btn btn--sm flex-1 ${p.sim === v ? "btn--primary" : ""}`}>
            {v ? s.layer.simulator : s.layer.live}
          </button>
        ))}
      </div>
      <div className="label mb-1.5">{s.layer.title}</div>
      <ul className="m-0 list-none space-y-1.5 p-0">
        {rows.map((r) => (
          <li key={r.key}>
            <label className="flex cursor-pointer items-center gap-2.5 font-semibold">
              <input type="checkbox" className="check" checked={r.on} onChange={(e) => r.set(e.target.checked)} />
              <span className="flex w-7 shrink-0 justify-center">{r.swatch}</span>
              <span className="leading-tight">{r.label}</span>
            </label>
            {r.note && r.on && <p className="ml-[4.1rem] mt-0.5 text-[12px] leading-snug text-muted">{r.note}</p>}
          </li>
        ))}
      </ul>
      <div className="mt-2.5 flex gap-1 border-t border-rule pt-2.5" role="group" aria-label={s.layer.basemap}>
        {(["satellite", "light"] as Basemap[]).map((b) => (
          <button key={b} type="button" aria-pressed={p.basemap === b} onClick={() => p.onBasemap(b)}
            className={`btn btn--sm flex-1 ${p.basemap === b ? "btn--primary" : ""}`}>
            {b === "satellite" ? s.layer.satellite : s.layer.street}
          </button>
        ))}
      </div>
    </div>
  );
}
