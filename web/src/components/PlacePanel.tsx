// Forecast (map only): the left panel for the place clicked on the map.
// Opens on a click, closes with the button, Escape, or a click on empty map.
import { useEffect } from "react";
import type { DrainageLayers, NetworkNodeProps, RiskResult, RiskWindowKey, SimResult } from "../types";
import { ExerciseBand } from "./ui";
import { Details } from "./RiskLedger";
import { TextTabs } from "./ui";
import { type Lang, locale, t } from "../i18n";

type Props = {
  risk: RiskResult | SimResult | null;   // the live forecast, or the simulation in simulator mode
  id: string;
  windowKey: RiskWindowKey;
  onWindow: (w: RiskWindowKey) => void;
  onClose: () => void;
  lang: Lang;
  drainage: DrainageLayers | null;   // loaded once drainage has been shown; adds the drainage facts
  xFactor?: XFactorEntry | null;     // ground-based proneness (model/x_factor.py), if computed
  simulation?: boolean;              // simulator mode: one 24 h window, marked as an exercise
};

export type XFactorEntry = { x: number; pct: number | null; top3: string[] };

export default function PlacePanel({ risk, id, windowKey, onWindow, onClose, lang, drainage, xFactor, simulation = false }: Props) {
  const s = t(lang);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const h = risk?.hotspots.find((x) => x.id === id);
  if (!h) return null;
  const win = risk && "windows" in risk.meta ? risk.meta.windows[windowKey] : undefined;
  const fmt = (iso: string) => new Date(iso).toLocaleString(locale(lang), { weekday: "short", hour: "numeric", hour12: true });
  const nameOf = (hid: string) => risk?.hotspots.find((x) => x.id === hid)?.name ?? hid;
  const node = drainage?.network.nodes.features.find((f) => f.properties.id === id)?.properties as NetworkNodeProps | undefined;
  const downstream = node?.downstream ?? (h.scored ? h.downstream : []);

  return (
    <aside aria-label={h.name} className="text-scale order-1 flex w-[26rem] flex-none flex-col overflow-hidden border-r border-rule bg-paper">
      <div className="flex items-start justify-between gap-3 border-b border-rule px-5 pb-4 pt-5">
        <div className="min-w-0">
          {h.zone && <div className="label">{lang === "hi" ? "ज़ोन" : "Zone"} {h.zone}</div>}
          <h2 className="h-panel">{h.name}</h2>
        </div>
        <button type="button" className="btn shrink-0" onClick={onClose} aria-label={lang === "hi" ? "बंद करें" : "Close"}>
          {lang === "hi" ? "बंद करें" : "Close"} <span aria-hidden="true">×</span>
        </button>
      </div>

      <div className="min-h-0 flex-1 space-y-5 overflow-y-auto px-5 py-5">
        {h.scored ? (
          <>
            {simulation ? (
              <ExerciseBand compact label="EXERCISE / अभ्यास" note="Simulated storm, not a forecast" />
            ) : (
              <div className="space-y-2">
                <TextTabs
                  label="Forecast window"
                  options={[{ key: "next_24h" as const, label: s.next24 }, { key: "day_2" as const, label: s.day2 }]}
                  value={windowKey}
                  onChange={onWindow}
                />
                {win && <p className="text-[13px] text-muted">{fmt(win.start)} {lang === "hi" ? "से" : "to"} {fmt(win.end)}</p>}
              </div>
            )}

            <div className="space-y-2">
              <span className={`status status--${h.windows[windowKey].level}`}>{s.levelLong[h.windows[windowKey].level]}</span>
              <p className="text-[15px] text-ink-2">
                {s.popupRain(h.windows[windowKey].rain.rain_24h, h.windows[windowKey].rain.peak1h)}
                <span className="text-muted"> · {s.past72}: {h.windows[windowKey].rain.rain_past_72h} mm</span>
              </p>
            </div>

            <Details h={h} windowKey={windowKey} lang={lang} publicView flush />
          </>
        ) : (
          <p className="text-[15px] text-muted">{s.needsPin}</p>
        )}

        {xFactor && (
          <section className="space-y-1.5 border-t border-rule pt-4 text-[14px] text-ink-2">
            <h3 className="label">{s.xTitle}</h3>
            <p className="text-[15px] font-semibold text-ink">{s.xLine(xFactor.x, xFactor.pct)}</p>
            {/* The reasons are generated in English by the model; shown as they come. */}
            <ul className="m-0 list-none space-y-1 p-0">
              {xFactor.top3.map((r) => <li key={r}>{r}</li>)}
            </ul>
            <p className="text-[12px] leading-snug text-muted">{s.xNote}</p>
          </section>
        )}

        {(node || downstream.length > 0) && (
          <section className="space-y-1.5 border-t border-rule pt-4 text-[14px] text-ink-2">
            <h3 className="label">{s.tabs.drainage}</h3>
            {node && <p>{s.drainsArea(Number(node.max_drained_km2_150m.toFixed(1)))}</p>}
            {node && node.upstream.length > 0 && <p>{s.receivesFrom(node.upstream.map(nameOf).join(", "))}</p>}
            {downstream.length > 0 && <p>{s.flowsTo(downstream.map(nameOf).join(", "))}</p>}
          </section>
        )}
      </div>
    </aside>
  );
}
