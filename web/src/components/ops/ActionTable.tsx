// The desk's main table: what each spot at Moderate risk or worse needs, by when, and what's done.
// Low-risk spots and spots without an assessment are folded away underneath.
import { useState } from "react";
import type { CheckItem, CheckTick, OrderItem } from "../../types";
import { type Row, RANK, STATUS, fmtTime, label } from "../../engine";
import { zoneOf } from "../OpsDesk";
import { done } from "./SopTimeline";

const COLS = "md:grid-cols-[minmax(0,1.5fr)_150px_110px_minmax(0,1.6fr)]";

type Props = {
  rows: Row[];
  items: OrderItem[];
  ticks: CheckTick[];
  canAct: boolean;
  onTick: (r: Row, item: CheckItem, value: boolean) => void;
  actions: Record<string, string>;
};

function Check({ label: text, checked, disabled, onChange }: { label: string; checked: boolean; disabled: boolean; onChange: (v: boolean) => void }) {
  return (
    <button
      type="button"
      role="checkbox"
      aria-checked={checked}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className="flex min-h-8 items-center gap-2 whitespace-nowrap text-[13px] text-ink-2 hover:text-ink disabled:cursor-not-allowed disabled:opacity-55"
    >
      <span className={`flex h-4 w-4 items-center justify-center rounded-[4px] border ${checked ? "border-accent bg-accent text-accent-ink" : "border-muted bg-paper-3"}`}>
        {checked && <svg viewBox="0 0 10 10" className="h-2.5 w-2.5" aria-hidden="true"><path d="M1.5 5.2 4 7.6 8.6 2.4" fill="none" stroke="currentColor" strokeWidth="1.8" /></svg>}
      </span>
      {text}
    </button>
  );
}

export default function ActionTable(p: Props) {
  const [showLow, setShowLow] = useState(false);
  const [showNa, setShowNa] = useState(false);
  const atRisk = p.rows.filter((r) => RANK[r.level] >= RANK.YELLOW);
  const low = p.rows.filter((r) => r.level === "GREEN");
  const na = p.rows.filter((r) => r.level === "UNAVAILABLE");
  const itemFor = (id: number) => p.items.find((i) => i.hotspot_id === String(id));

  const row = (r: Row) => {
    const item = itemFor(r.hotspot_id);
    const zone = zoneOf(r);
    const id = String(r.hotspot_id);
    const severe = r.level === "RED";
    const acting = RANK[r.level] >= RANK.YELLOW;
    const why = r.reasons[0]?.en;
    return (
      <li key={r.hotspot_id} className="border-b border-rule">
        <div className={`grid grid-cols-1 gap-y-2 py-3 md:items-center md:gap-x-4 ${COLS}`}>
          <div className="min-w-0">
            <div className="truncate text-[15px] font-semibold">{r.name}</div>
            <div className="truncate text-[13px] text-muted" title={why}>
              {zone === "Unassigned" ? "Zone not set" : `Zone ${zone}`}{r.ward ? `, ward ${r.ward}` : ""}. {why}
            </div>
          </div>
          <div>
            <span className={`status ${STATUS[r.level]}`}>{label(r.level)}</span>
            {r.peak_at && <div className="mt-1 text-[13px] text-muted">Highest {fmtTime(r.peak_at)}</div>}
          </div>
          <div className="text-[14px]">
            {item && acting ? (
              <>
                <span className="label block">Ready by</span>
                {new Date(item.t12) <= new Date() ? <span className="font-semibold text-risk-red">Now</span> : <span className="font-semibold">{fmtTime(item.t12)}</span>}
              </>
            ) : <span className="text-muted">None</span>}
          </div>
          <div className="flex flex-wrap gap-x-4 gap-y-1">
            {acting && (
              <>
                <Check label="Inlets cleared" checked={done(p.ticks, zone, id, "gullies_cleared")} disabled={!p.canAct}
                  onChange={(v) => p.onTick(r, "gullies_cleared", v)} />
                <Check label={r.level === "YELLOW" ? "Pump and crew confirmed" : "Pump and crew in place"} checked={done(p.ticks, zone, id, "pump_moved")} disabled={!p.canAct}
                  onChange={(v) => p.onTick(r, "pump_moved", v)} />
                {severe && <Check label="Pumps running" checked={done(p.ticks, zone, id, "pump_tested")} disabled={!p.canAct}
                  onChange={(v) => p.onTick(r, "pump_tested", v)} />}
              </>
            )}
            {r.level === "UNAVAILABLE" && <span className="text-[13px] text-muted">No assessment: check as usual. {r.reasons[0]?.en}</span>}
          </div>
        </div>
        {acting && p.actions[r.level] && <p className="-mt-1 mb-3 text-[12.5px] text-ink-2">MCG action: {p.actions[r.level]}</p>}
      </li>
    );
  };

  return (
    <div>
      <div className={`hidden border-b border-rule pb-2 md:grid md:gap-x-4 ${COLS}`} role="presentation">
        <span className="label">Spot</span>
        <span className="label">Risk</span>
        <span className="label">Deadline</span>
        <span className="label">Done</span>
      </div>
      {atRisk.length === 0 && (
        <p className="border-b border-rule py-4 text-[15px] text-ink-2">No spot at Moderate risk or worse in this view.</p>
      )}
      <ol className="m-0 list-none p-0">{atRisk.map(row)}</ol>
      <div className="mt-4 flex flex-wrap gap-2">
        {low.length > 0 && (
          <button type="button" onClick={() => setShowLow((s) => !s)} className="btn btn--sm" aria-expanded={showLow}>
            {showLow ? "Hide" : "Show"} {low.length} low-risk spots
          </button>
        )}
        {na.length > 0 && (
          <button type="button" onClick={() => setShowNa((s) => !s)} className="btn btn--sm" aria-expanded={showNa}>
            {showNa ? "Hide" : "Show"} {na.length} spots without an assessment
          </button>
        )}
      </div>
      {showLow && <ol className="m-0 mt-3 list-none border-t border-rule p-0">{low.map(row)}</ol>}
      {showNa && <ol className="m-0 mt-3 list-none border-t border-rule p-0">{na.map(row)}</ol>}
    </div>
  );
}
