// MCG operations desk: which spots need what, by when, from the MCG risk engine's levels (engine.ts):
// live on forecast rain, or in simulator mode a drill on the historical storm replay.
// Everything here is read from the server and works for every desk account, the demo included:
// the engine's levels, the orders (deadlines and crew SMS per spot), the citizen alert text for
// Severe spots, and residents' community reports (which staff can verify or leave).
// Officers copy orders and messages into their usual channels; the desk does not change levels.
import { useEffect, useMemo, useState } from "react";
import { fetchAlertDrafts, fetchOrders } from "../api";
import type { AlertDraft, OrderItem, Orders } from "../types";
import { type EngineState, type Level, type Row, type WindowKey, RANK, STATUS, WINDOWS, fmtIst, fmtTime, label, windowName } from "../engine";
import { ROLE_LABEL, useStaff } from "../auth";
import { pointHref } from "../route";
import { SIM_DATE, SIM_LABEL } from "../sim";
import CommunityReview from "./ops/CommunityReview";
import { TextTabs } from "./ui";

const zoneOf = (r: { zone: number | string | null }) => (r.zone === null || r.zone === "" ? "Unassigned" : String(r.zone));
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const fmtDeadline = (iso: string) =>
  new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short", hour: "numeric", hour12: true }).replace(",", "");
const ACT: Level[] = ["RED", "ORANGE", "YELLOW"];
const FIRST = 12;
type Filter = "all" | Level;

/** What each level asks of the zone, from the SOP the orders follow. */
const DO: Partial<Record<Level, string>> = {
  RED: "Pumps and crew on site and running before the rain; send the citizen alert.",
  ORANGE: "Pumps and crew pre-positioned; road inlets cleared.",
  YELLOW: "Confirm a pump and crew are available; check the inlets.",
};

function CopyButton({ text, label: name = "Copy", className = "btn btn--sm" }: { text: string; label?: string; className?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button type="button" className={className} onClick={() => navigator.clipboard?.writeText(text).then(() => {
      setCopied(true); setTimeout(() => setCopied(false), 1500);
    })}>{copied ? "Copied ✓" : name}</button>
  );
}

export default function OpsDesk({ engine }: { engine: EngineState }) {
  const { view, error, sim } = engine;
  const [win, setWin] = useState<WindowKey>("next_24h");
  const [zone, setZone] = useState("all");
  const [filter, setFilter] = useState<Filter>("all");
  const [open, setOpen] = useState<string | null>(null);
  const [showLow, setShowLow] = useState(false);
  const [all, setAll] = useState(false);              // the spot list shows FIRST spots until asked
  useEffect(() => { setAll(false); setOpen(null); }, [win, zone, filter]);
  const staff = useStaff();
  const demo = !!staff?.demo;
  const [orders, setOrders] = useState<Orders | null>(null);
  const [drafts, setDrafts] = useState<AlertDraft[]>([]);
  const [failed, setFailed] = useState<string | null>(null);
  const [toReview, setToReview] = useState<number | null>(null);   // residents' reports not yet checked

  // Open on the first window that has something to do (the replay's storm is in "the 24 h after").
  useEffect(() => {
    if (!view) return;
    const busy = WINDOWS.find((k) => ACT.some((l) => (view.windows[k]?.counts[l] ?? 0) > 0));
    setWin(busy ?? "next_24h");
  }, [view?.mode, view?.date]); // eslint-disable-line react-hooks/exhaustive-deps

  // Orders for the chosen zone and window, and the citizen alert text for Severe spots.
  useEffect(() => {
    if (!view) return;
    let stale = false;
    setOrders(null); setFailed(null);
    fetchOrders(zone, win, sim ? SIM_DATE : null)
      .then((o) => !stale && setOrders(o)).catch((e) => !stale && setFailed(String(e.message ?? e)));
    fetchAlertDrafts({ window: win, sim_date: sim ? SIM_DATE : null })
      .then((d) => !stale && setDrafts(d.alerts)).catch(() => !stale && setDrafts([]));
    return () => { stale = true; };
  }, [view, sim, zone, win]);

  const rows = useMemo(() => (view?.windows[win].hotspots ?? []).filter((r) => zone === "all" || zoneOf(r) === zone), [view, win, zone]);
  const count = (l: Level) => rows.filter((r) => r.level === l).length;
  const acting = rows.filter((r) => RANK[r.level] >= RANK.YELLOW)
    .sort((a, b) => RANK[b.level] - RANK[a.level] || (a.onset_at ?? "").localeCompare(b.onset_at ?? ""));
  const shown = filter === "all" ? acting : acting.filter((r) => r.level === filter);
  const quiet = rows.filter((r) => r.level === "GREEN" || r.level === "UNAVAILABLE");
  const item = (r: Row) => orders?.items.find((i) => i.hotspot_id === String(r.hotspot_id));
  const sms = (r: Row) => orders?.sms.find((s) => s.hotspot_id === String(r.hotspot_id))?.text;
  const draft = (r: Row) => drafts.find((d) => d.hotspot_id === String(r.hotspot_id));
  const zones = orders?.zones ?? [];
  const allSms = (orders?.sms ?? []).map((s) => s.text).join("\n\n");

  const firstDeadline = orders?.items.map((i) => i.t12).sort()[0];
  const headline = !view ? (error ? "The risk engine's results couldn't be loaded." : "Loading…")
    : !view.available ? "No usable forecast: every spot is unassessed. Check spots as usual."
    : acting.length === 0 ? `No rain-driven action. Every assessed spot here is low risk (${windowName(win, sim)}).`
    : `${plural(acting.length, "spot")} to prepare${firstDeadline ? new Date(firstDeadline) <= new Date() ? ", starting now." : ` by ${fmtDeadline(firstDeadline)}.` : "."}`;

  return (
    <div className="min-h-full">
      <div className="mx-auto max-w-[1240px] px-4 pb-20 pt-8 md:px-10">
        {/* The one line an officer needs, then the controls. */}
        {sim && <p className="tag mb-3 inline-block">Exercise: historical storm replay of {SIM_LABEL.en}</p>}
        <h1 className="h-page">{headline}</h1>
        {view && (
          <p className="mt-2 text-[13px] text-muted">
            MCG risk engine · {view.mode === "forecast"
              ? `forecast issued ${view.issued_at ? fmtIst(view.issued_at) : "–"} IST (experimental; levels are relative severity, not chances)`
              : "replay on recorded satellite rain, run as a drill as if the rain began 24 h after the orders"}
            {staff && <> · {demo ? "Demo account" : <>Signed in as <b className="text-ink">{staff.username}</b> · {ROLE_LABEL[staff.role]}</>}</>}
          </p>
        )}

        {toReview !== null && toReview > 0 && (
          <a href="#community-review" onClick={(e) => { e.preventDefault(); document.getElementById("community-review")?.scrollIntoView({ behavior: "smooth" }); }}
            className="mt-3 inline-flex items-center gap-2 text-[13.5px] font-semibold text-accent hover:underline">
            <span className="grid h-5 min-w-5 place-items-center rounded-full bg-accent-2 px-1 text-[11px] font-bold text-white">{toReview}</span>
            {toReview === 1 ? "community report" : "community reports"} to review ↓
          </a>
        )}

        <div className="mt-6 flex flex-wrap items-end gap-x-8 gap-y-3">
          <div>
            <span className="label mb-1 block">When</span>
            <TextTabs label="Window" value={win} onChange={setWin} options={WINDOWS.map((k) => ({ key: k, label: windowName(k, sim) }))} />
          </div>
          <div className="max-w-full">
            <span className="label mb-1 block">Zone</span>
            <div className="max-w-full overflow-x-auto">
              <TextTabs label="Zone" value={zone} onChange={setZone}
                options={[{ key: "all", label: "All zones" }, ...zones.map((z) => ({ key: z, label: z === "Unassigned" ? "No zone" : `Zone ${z}` }))]} />
            </div>
          </div>
        </div>

        {/* Counts: click one to list only that level. */}
        <div className="mt-6 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {(["RED", "ORANGE", "YELLOW"] as Level[]).map((l) => (
            <button key={l} type="button" aria-pressed={filter === l} onClick={() => setFilter(filter === l ? "all" : l)}
              className={`rounded-card border bg-paper px-4 py-3 text-left transition-colors hover:bg-paper-2 ${filter === l ? "border-accent ring-2 ring-accent/30" : "border-rule"}`}>
              <span className={`status ${STATUS[l]}`}>{label(l)}</span>
              <span className="mt-1.5 block text-[28px] font-bold leading-none tabular-nums">{view ? count(l) : "–"}</span>
              <span className="mt-1 block text-[12.5px] text-muted">{DO[l]?.split(";")[0]}</span>
            </button>
          ))}
          <button type="button" aria-expanded={showLow} onClick={() => setShowLow((s) => !s)}
            className="rounded-card border border-rule bg-paper px-4 py-3 text-left hover:bg-paper-2">
            <span className="status status--low">Low or no assessment</span>
            <span className="mt-1.5 block text-[28px] font-bold leading-none tabular-nums">{view ? quiet.length : "–"}</span>
            <span className="mt-1 block text-[12.5px] text-muted">{showLow ? "Hide the list" : "No action from the engine; show the list"}</span>
          </button>
        </div>

        {/* Spots to manage, Severe first. */}
        <section className="mt-10">
          <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
            <div>
              <h2 className="h-sub">{filter === "all" ? "Spots to manage" : `${label(filter)} spots`}</h2>
              <p className="mt-1 text-[13.5px] text-muted">Severe first, then by when the risk starts. Open a spot for its orders, crew SMS and citizen alert.</p>
            </div>
            {orders && orders.items.length > 0 && (
              <div className="flex flex-wrap gap-2">
                <CopyButton text={orders.text} label="Copy order sheet" />
                {allSms && <CopyButton text={allSms} label={`Copy all crew SMS (${orders.sms.length})`} />}
              </div>
            )}
          </div>
          {failed && <p className="mb-3 text-[13.5px] font-semibold text-risk-red">Orders couldn't be loaded: {failed}</p>}
          {!view ? <div className="h-48 rounded-card bg-paper-2" aria-label="Loading" /> : shown.length === 0 ? (
            <p className="rounded-card border border-rule bg-paper-2 px-4 py-4 text-[15px] text-ink-2">
              {filter === "all" ? `No spot at Moderate risk or worse ${zone === "all" ? "" : "in this zone "}for ${windowName(win, sim)}.`
                : `No ${label(filter)} spots in this view.`}
              {filter === "all" && WINDOWS.some((k) => k !== win && ACT.some((l) => (view.windows[k]?.counts[l] ?? 0) > 0)) && (
                <> <button type="button" className="font-semibold text-accent underline" onClick={() => setWin(WINDOWS.find((k) => k !== win)!)}>See {windowName(WINDOWS.find((k) => k !== win)!, sim)}</button></>
              )}
            </p>
          ) : (
            <ul className="overflow-hidden rounded-card border border-rule bg-paper">
              {(all ? shown : shown.slice(0, FIRST)).map((r) => (
                <SpotRow key={r.hotspot_id} r={r} item={item(r)} sms={sms(r)} draft={draft(r)} actions={view.actions}
                  open={open === String(r.hotspot_id)} onToggle={() => setOpen(open === String(r.hotspot_id) ? null : String(r.hotspot_id))}
                  mapHref={r.mcg_ids[0] ? pointHref("map", r.mcg_ids[0], win, sim) : null} drill={sim} />
              ))}
            </ul>
          )}
          {!all && shown.length > FIRST && (
            <button type="button" className="btn btn--sm mt-3" onClick={() => setAll(true)}>Show all {shown.length} spots</button>
          )}
          {showLow && quiet.length > 0 && (
            <ul className="mt-4 grid gap-x-6 rounded-card border border-rule bg-paper px-4 py-2 sm:grid-cols-2 lg:grid-cols-3">
              {quiet.map((r) => (
                <li key={r.hotspot_id} className="flex items-center justify-between gap-2 border-b border-rule py-2 text-[13.5px] last:border-b-0">
                  <span className="min-w-0 truncate" title={r.reasons[0]?.en}>{r.name}</span>
                  <span className={`status shrink-0 ${STATUS[r.level]}`}>{label(r.level)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Residents' reports: verify or leave each one. */}
        <div className="mt-14">
          <CommunityReview onCount={setToReview} />
        </div>
      </div>
    </div>
  );
}

function SpotRow({ r, item, sms, draft, actions, open, onToggle, mapHref, drill }: {
  r: Row; item?: OrderItem; sms?: string; draft?: AlertDraft; actions: Record<string, string>;
  open: boolean; onToggle: () => void; mapHref: string | null;
  drill: boolean;   // replay drill: deadlines are shifted, so the storm's recorded peak time would mislead
}) {
  const zone = zoneOf(r);
  const late = (iso?: string) => !!iso && new Date(iso) <= new Date();
  const when = (iso?: string) => (iso ? (late(iso) ? "Now" : fmtTime(iso)) : "–");
  const id = `spot-${r.hotspot_id}`;
  return (
    <li className={`border-b border-rule last:border-b-0 ${r.level === "RED" ? "border-l-4 border-l-[#b91c1c]" : ""}`}>
      <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-2 px-4 py-3 md:grid-cols-[minmax(0,1fr)_130px_130px_auto]">
        <button type="button" onClick={onToggle} aria-expanded={open} aria-controls={id} className="min-w-0 text-left">
          <span className="flex items-center gap-2">
            <span className={`status shrink-0 ${STATUS[r.level]}`}>{label(r.level)}</span>
            <span className="truncate text-[15px] font-semibold hover:text-accent">{r.name}</span>
          </span>
          <span className="mt-0.5 block truncate text-[13px] text-muted" title={r.reasons[0]?.en}>
            {zone === "Unassigned" ? "Zone not set" : `Zone ${zone}`}{r.ward ? `, ward ${r.ward}` : ""}{r.reasons[0]?.en ? ` · ${r.reasons[0].en}` : ""}
          </span>
        </button>
        <div className="hidden text-[13.5px] md:block">
          <span className="label block">Ready by</span>
          <span className={`font-semibold ${late(item?.t12) ? "text-risk-red" : ""}`}>{when(item?.t12)}</span>
        </div>
        <div className="hidden text-[13.5px] md:block">
          <span className="label block">{r.level === "RED" ? "Pumps on by" : "Risk from"}</span>
          <span className={`font-semibold ${r.level === "RED" && late(item?.t3) ? "text-risk-red" : ""}`}>
            {r.level === "RED" ? when(item?.t3) : when(item?.onset ?? r.onset_at ?? undefined)}
          </span>
        </div>
        <div className="flex items-center gap-2">
          {mapHref && <a href={mapHref} className="btn btn--sm">Map</a>}
          <button type="button" onClick={onToggle} aria-expanded={open} aria-controls={id} className="btn btn--sm" aria-label={`${open ? "Hide" : "Show"} orders for ${r.name}`}>
            {open ? "Hide" : "Orders"}
          </button>
        </div>
      </div>
      {open && (
        <div id={id} className="grid gap-4 border-t border-rule bg-paper-2 px-4 py-4 md:grid-cols-2">
          <div className="space-y-2 text-[13.5px]">
            <p><span className="label block">What to do</span>{item?.action ?? actions[r.level] ?? DO[r.level]}</p>
            <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1">
              <dt className="text-muted">Ready by (T-12 h)</dt><dd className="m-0 font-semibold">{when(item?.t12)}</dd>
              {r.level === "RED" && <><dt className="text-muted">Pumps running (T-3 h)</dt><dd className="m-0 font-semibold">{when(item?.t3)}</dd></>}
              <dt className="text-muted">Risk from</dt><dd className="m-0">{when(item?.onset ?? r.onset_at ?? undefined)}</dd>
              {r.peak_at && !drill && <><dt className="text-muted">Highest</dt><dd className="m-0">{fmtTime(r.peak_at)}</dd></>}
              <dt className="text-muted">Report back (T+24 h)</dt><dd className="m-0">{when(item?.t24)}</dd>
            </dl>
          </div>
          <div className="space-y-3">
            {sms && (
              <div>
                <div className="flex items-center justify-between"><span className="label">Crew SMS</span><CopyButton text={sms} className="link text-[13px]" /></div>
                <p className="mt-1 rounded-inner bg-well px-3 py-2.5 text-[13px] leading-relaxed text-well-ink">{sms}</p>
              </div>
            )}
            {draft && (
              <div>
                <div className="flex items-center justify-between"><span className="label">Citizen alert (English and Hindi)</span>
                  <CopyButton text={`${draft.sms_hi}\n${draft.sms_en}`} className="link text-[13px]" /></div>
                <p className="mt-1 rounded-inner border border-rule bg-paper px-3 py-2.5 text-[13px] leading-relaxed">{draft.sms_en}<br /><span className="text-ink-2">{draft.sms_hi}</span></p>
              </div>
            )}
          </div>
        </div>
      )}
    </li>
  );
}
