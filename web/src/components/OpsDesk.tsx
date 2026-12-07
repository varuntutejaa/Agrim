// MCG operations desk: who needs a pump, by when, and what's done. Everything follows the MCG risk
// engine's levels (engine.ts): live on forecast rain, or in simulator mode a drill on the historical
// storm replay. Officers record what was done; they do not change the engine's levels.
import { useEffect, useMemo, useState } from "react";
import { fetchAlertLog, fetchChecklist, fetchOrders, postCheck } from "../api";
import type { AlertRecord, CheckItem, CheckTick, Orders } from "../types";
import { type EngineState, type Row, type WindowKey, WINDOWS, fmtIst, windowName } from "../engine";
import { ROLE_LABEL, can, useStaff } from "../auth";
import { SIM_DATE, SIM_LABEL } from "../sim";
import ActionTable from "./ops/ActionTable";
import AlertsPanel from "./ops/AlertsPanel";
import CommunityReview from "./ops/CommunityReview";
import { AlertLog, OrdersCard } from "./ops/Sidebar";
import SopTimeline from "./ops/SopTimeline";
import { TextTabs } from "./ui";

export const zoneOf = (r: { zone: number | string | null }) => (r.zone === null || r.zone === "" ? "Unassigned" : String(r.zone));
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const fmtDeadline = (iso: string) =>
  new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short", hour: "numeric", hour12: true }).replace(",", "");

export default function OpsDesk({ engine }: { engine: EngineState }) {
  const { view, error, sim } = engine;
  const exercise = sim;
  const [win, setWin] = useState<WindowKey>("next_24h");
  // Ticks belong to one day's cycle: the live forecast's IST date, or the drill.
  const runKey = exercise ? "exercise" : view ? `live:${view.date}` : "";

  const [zone, setZone] = useState("all");
  // The officer on every action is the signed-in MCG username (the server records it too).
  const staff = useStaff();
  const demo = !!staff?.demo;
  const officer = staff?.username ?? "";
  const [orders, setOrders] = useState<Orders | null>(null);
  const [ticks, setTicks] = useState<CheckTick[]>([]);
  const [alertLog, setAlertLog] = useState<AlertRecord[]>([]);
  const [dbAvailable, setDbAvailable] = useState(true);
  const [message, setMessage] = useState<{ kind: "error" | "ok"; text: string } | null>(null);
  const [toReview, setToReview] = useState<number | null>(null);   // residents' reports not yet checked

  // Orders for the chosen zone and window, from the engine's levels.
  useEffect(() => {
    if (!view) return;
    let stale = false;
    setOrders(null);
    fetchOrders(zone, win, exercise ? SIM_DATE : null)
      .then((o) => !stale && setOrders(o)).catch((e) => !stale && setMessage({ kind: "error", text: String(e.message ?? e) }));
    return () => { stale = true; };
  }, [view, exercise, zone, win]);

  const loadLog = () => fetchAlertLog().then((r) => { setDbAvailable(r.available); setAlertLog(r.alerts); }).catch(() => {});
  useEffect(() => { if (!demo) loadLog(); }, [demo]);
  useEffect(() => {
    if (demo || !runKey) return;
    fetchChecklist(runKey).then((r) => { setDbAvailable(r.available); setTicks(r.ticks); }).catch(() => {});
  }, [demo, runKey]);

  // Live actions need an officer (ops:write); drills need any dashboard role.
  const canAct = !demo && dbAvailable && can(staff, exercise ? "dashboard:view" : "ops:write");

  /** Run an officer action; show the server's message if it is refused. */
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    setMessage(null);
    try {
      await fn();
      setMessage({ kind: "ok", text: ok });
    } catch (e) {
      setMessage({ kind: "error", text: e instanceof Error ? e.message : String(e) });
      throw e;
    }
  };

  const rows = useMemo(() => (view?.windows[win].hotspots ?? []).filter((r) => zone === "all" || zoneOf(r) === zone), [view, win, zone]);
  const names = useMemo(() => Object.fromEntries((view?.windows.next_24h.hotspots ?? []).map((r) => [String(r.hotspot_id), r.name])), [view]);
  const zones = orders?.zones ?? [];
  const zoneKey = zone === "all" ? "all" : zone;
  const listIssued = ticks.some((t) => t.zone === zoneKey && t.item === "list_issued" && t.done);

  const onTick = (r: Row, item: CheckItem, value: boolean) => {
    const z = zoneOf(r), id = String(r.hotspot_id);
    const optimistic: CheckTick = { run_key: runKey, zone: z, hotspot_id: id, item, done: value, officer, updated_at: new Date().toISOString() };
    setTicks((t) => [...t.filter((x) => !(x.zone === z && x.hotspot_id === id && x.item === item)), optimistic]);
    act(() => postCheck({ run_key: runKey, zone: z, hotspot_id: id, item, done: value, officer }), "Saved.")
      .catch(() => fetchChecklist(runKey).then((r2) => setTicks(r2.ticks)));
  };

  const markIssued = (value: boolean) => {
    act(() => postCheck({ run_key: runKey, zone: zoneKey, hotspot_id: "", item: "list_issued", done: value, officer }),
      value ? "Orders marked as issued." : "Cleared.")
      .then(() => fetchChecklist(runKey).then((r) => setTicks(r.ticks)))
      .catch(() => {});
  };

  const c = orders?.counts;
  const acting = c ? c.RED + c.ORANGE + c.YELLOW : 0;
  const firstDeadline = orders?.items.map((i) => i.t12).sort()[0];
  const headline = !view ? (error ? "The risk engine's results couldn't be loaded." : "Loading…")
    : !view.available ? "No usable forecast: every spot is unassessed. Check spots as usual."
    : !c ? "Loading…"
    : acting === 0 ? `No rain-driven action. Every assessed spot here is low risk (${windowName(win, sim)}).`
    : `${plural(acting, "spot")} to prepare${firstDeadline ? new Date(firstDeadline) <= new Date() ? ", starting now." : ` by ${fmtDeadline(firstDeadline)}.` : "."}`;

  return (
    <div className="min-h-full">
      <div className="mx-auto max-w-[1360px] px-4 pb-20 pt-8 md:px-10">
        {/* Header: the one line an officer needs, then the controls. */}
        <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-end">
          <div className="min-w-0">
            {exercise && <p className="tag mb-3 inline-block">Exercise: historical storm replay of {SIM_LABEL.en}</p>}
            <h1 className="h-page">{headline}</h1>
            {c && acting > 0 && (
              <p className="mt-3 max-w-[72ch] text-[15px] leading-relaxed text-ink-2">
                {c.RED > 0 && <>{plural(c.RED, "Severe spot")}: pumps and crew on site, running before the rain. </>}
                {c.ORANGE > 0 && <>{plural(c.ORANGE, "High spot")}: pumps and crew pre-positioned, inlets cleared. </>}
                {c.YELLOW > 0 && <>{plural(c.YELLOW, "Moderate spot")}: confirm pump and crew, check inlets.</>}
              </p>
            )}
            {view && (
              <p className="mt-2 text-[13px] text-muted">
                MCG risk engine · {view.mode === "forecast"
                  ? `forecast issued ${view.issued_at ? fmtIst(view.issued_at) : "–"} IST (experimental; levels are relative severity, not chances)`
                  : `replay on recorded satellite rain, run as a drill as if the rain began 24 h after the orders`}
              </p>
            )}
          </div>
          <div className="flex flex-col items-start gap-3 lg:items-end">
            <div className="flex max-w-full flex-wrap items-center gap-3 lg:justify-end">
              <TextTabs label="Window" value={win} onChange={setWin}
                options={WINDOWS.map((k) => ({ key: k, label: windowName(k, sim) }))} />
              <div className="max-w-full overflow-x-auto">
                <TextTabs label="Zone" value={zone} onChange={setZone}
                  options={[{ key: "all", label: "All zones" }, ...zones.map((z) => ({ key: z, label: z === "Unassigned" ? "No zone" : `Zone ${z}` }))]} />
              </div>
            </div>
          </div>
        </div>

        {/* Officer and status line */}
        <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3 border-y border-rule py-3 text-[14px]">
          {demo ? <span className="font-semibold text-accent">Demo dashboard · Read-only, except verifying community reports</span> : staff && (
            <span>Signed in as <b>{staff.username}</b> · {ROLE_LABEL[staff.role]}{staff.zone ? ` · Zone ${staff.zone}` : ""}</span>
          )}
          {!demo && !dbAvailable && (
            <span className="font-medium text-ink">Checklist and alert history are temporarily unavailable.</span>
          )}
          {!demo && dbAvailable && !exercise && !can(staff, "ops:write") && (
            <span className="text-muted">Your role can see the live desk; live actions need an officer account.</span>
          )}
          {toReview !== null && toReview > 0 && (
            <a href="#community-review" onClick={(e) => { e.preventDefault(); document.getElementById("community-review")?.scrollIntoView({ behavior: "smooth" }); }}
              className="inline-flex items-center gap-2 font-semibold text-accent hover:underline">
              <span className="grid h-5 min-w-5 place-items-center rounded-full bg-accent-2 px-1 text-[11px] font-bold text-white">{toReview}</span>
              {toReview === 1 ? "community report" : "community reports"} to review ↓
            </a>
          )}
          {message && (
            <span className={`font-semibold ${message.kind === "error" ? "text-risk-red" : "text-risk-green"}`} role="status">{message.text}</span>
          )}
        </div>

        {/* SOP timeline */}
        <section className="mt-10">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h2 className="h-sub">Pre-event checklist (SOP)</h2>
            {orders && orders.items.length > 0 && (
              <button type="button" disabled={!canAct} onClick={() => markIssued(!listIssued)} className="btn btn--sm">
                {listIssued ? "Undo: orders issued" : "Mark orders as issued"}
              </button>
            )}
          </div>
          <SopTimeline orders={orders} ticks={ticks} zoneKey={zoneKey} />
        </section>

        {/* Table and sidebar */}
        <div className="mt-14 grid grid-cols-[minmax(0,1fr)] gap-14 lg:grid-cols-[minmax(0,1fr)_400px]">
          <section className="min-w-0">
            <h2 className="h-sub mb-4">Spots needing action</h2>
            {view ? (
              <ActionTable rows={rows} items={orders?.items ?? []} ticks={ticks} canAct={canAct} onTick={onTick} actions={view.actions} />
            ) : (
              <div className="h-72 bg-paper-2" aria-label="Loading" />
            )}
            <div className="mt-14">
              <AlertsPanel window={win} simDate={exercise ? SIM_DATE : null} refreshKey={view} canAct={canAct} officer={officer}
                onSent={(text) => { setMessage({ kind: "ok", text }); loadLog(); }}
                onError={(text) => setMessage({ kind: "error", text })} />
            </div>
          </section>
          <aside className="space-y-12">
            <OrdersCard orders={orders} />
            {!demo && <AlertLog items={alertLog} names={names} />}
          </aside>
        </div>

        {/* Residents' reports: verify or leave each one. */}
        <div className="mt-14">
          <CommunityReview onCount={setToReview} />
        </div>
      </div>
    </div>
  );
}
