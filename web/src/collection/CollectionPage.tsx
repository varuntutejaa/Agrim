import { useEffect, useMemo, useState } from "react";
import { TextTabs } from "../components/ui";
import { download, istDisplay, istInput, load, statusName, uploadSheet, type Hotspot, type Metrics, type Observation, type Register } from "./api";
import InspectionForm from "./InspectionForm";

type Tab = "inspection" | "register" | "readiness";
const tabs: { key: Tab; label: string }[] = [
  { key: "inspection", label: "Record inspection" }, { key: "register", label: "Daily Register" }, { key: "readiness", label: "Model readiness" },
];
const card = "min-w-0 rounded-card border border-rule bg-paper p-3 sm:p-4";
const section = "rounded-card border border-rule bg-paper p-4 shadow-sm sm:p-6";
const today = () => istInput(new Date().toISOString()).slice(0, 10);

function Readiness({ demo }: { demo: boolean }) {
  const [data, setData] = useState<Metrics | null>(null);
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    setError("");
    load<Metrics>("/readiness", ctrl.signal).then(setData).catch(e => { if (!ctrl.signal.aborted) setError(e.message); });
    return () => ctrl.abort();
  }, [refresh]);
  const exportTraining = async () => {
    setWorking(true);
    setError("");
    try { await download("/training", demo ? "agrim-demo-labelled-inspections.csv" : "agrim-labelled-inspections.csv"); }
    catch (e) { setError((e as Error).message); }
    finally { setWorking(false); }
  };
  return <section className={section}>
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 className="text-xl font-bold">Model readiness</h2>
        <p className="mt-1 text-sm text-muted">Verified observations and coverage for future supervised training.</p>
      </div>
      <button type="button" className="btn" onClick={exportTraining} disabled={working}>{working ? "Preparing export…" : "Export labelled dataset"}</button>
    </div>
    {error && <p role="alert" className="mt-3 text-sm text-risk-red">{error} <button type="button" className="btn btn--sm" onClick={() => setRefresh(n => n + 1)}>Retry</button></p>}
    {!data && !error && <p role="status" className="mt-3 text-sm text-muted">Loading readiness…</p>}
    {data && <>
      <div className="my-4 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
        {[
          ["Verified observations", data.verified], ["Positive flood labels", data.positive], ["Negative flood labels", data.negative],
          ["Rainfall events covered", data.events], ["Hotspots covered", `${data.hotspots} / ${data.hotspots_total}`],
          ["Complete location data", `${data.static_complete} / ${data.verified}`],
          ["Complete rainfall histories", `${data.weather_complete} / ${data.verified}`],
          ["Matched advance predictions", `${data.advance_complete} / ${data.verified}`],
        ].map(([label, value]) => <div className={card} key={label}>
          <p className="text-xs font-semibold text-muted">{label}</p><p className="mt-1 text-2xl font-bold">{value}</p>
        </div>)}
      </div>
      <p className="text-sm font-semibold text-accent">{data.readiness}</p>
      <p className="mt-2 max-w-3xl text-xs leading-relaxed text-muted">Rainfall events are estimated from wet inspection hours separated by at least 24 hours. The export identifies advance inputs, retrospective weather and inspection outcomes in separate columns.</p>
    </>}
  </section>;
}

function DailyRegister({ locations, active, demo, onOpen }: {
  locations: Hotspot[]; active: boolean; demo: boolean; onOpen: (spot: Hotspot, observation?: Observation) => void;
}) {
  const [day, setDay] = useState(today);
  const [ward, setWard] = useState("");
  const [zone, setZone] = useState("");
  const [completion, setCompletion] = useState("");
  const [data, setData] = useState<Register | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [action, setAction] = useState("");
  const [notice, setNotice] = useState("");
  const [refresh, setRefresh] = useState(0);

  const locationsById = useMemo(() => new Map(locations.map(spot => [spot.hotspot_id, spot])), [locations]);
  const values = (key: "ward" | "zone") => [...new Set(locations.map(spot => spot[key]).filter((v): v is number => v != null))].sort((a, b) => a - b);
  useEffect(() => {
    if (!active) return;
    if (!day) { setData(null); setLoading(false); return; }
    const ctrl = new AbortController();
    const params = new URLSearchParams({ day });
    if (ward) params.set("ward", ward);
    if (zone) params.set("zone", zone);
    if (completion) params.set("completion", completion);
    setLoading(true);
    setError("");
    setData(null);
    load<Register>(`/register?${params}`, ctrl.signal).then(setData).catch(e => { if (!ctrl.signal.aborted) setError(e.message); })
      .finally(() => { if (!ctrl.signal.aborted) setLoading(false); });
    return () => ctrl.abort();
  }, [active, day, ward, zone, completion, refresh]);

  async function getSheet(format: "xlsx" | "csv") {
    setAction(format);
    setError("");
    try { await download(`/sheet?day=${day}&format=${format}`, `agrim-${demo ? "demo-" : ""}monitoring-${day}.${format}`); }
    catch (e) { setError((e as Error).message); }
    finally { setAction(""); }
  }

  async function upload(file: File) {
    const format = file.name.split(".").pop()?.toLowerCase();
    setError("");
    setNotice("");
    if (format !== "csv" && format !== "xlsx") { setError("Select an Excel (.xlsx) or CSV monitoring sheet."); return; }
    setAction("upload");
    try {
      const item = await uploadSheet(file, format);
      setNotice(`Imported ${item.imported} ${item.imported === 1 ? "observation" : "observations"}.`);
      setRefresh(n => n + 1);
    } catch (e) { setError((e as Error).message); }
    finally { setAction(""); }
  }

  return <section className={section}>
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 className="text-xl font-bold">Daily Register</h2>
        <p className="mt-1 text-sm text-muted">Each visit is recorded separately. A hotspot can have both flooded and non-flooded observations on the same day.</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="btn min-h-10" disabled={!day || !!action} onClick={() => getSheet("xlsx")}>{action === "xlsx" ? "Preparing…" : "Download Excel"}</button>
        <button type="button" className="btn min-h-10" disabled={!day || !!action} onClick={() => getSheet("csv")}>{action === "csv" ? "Preparing…" : "Download CSV"}</button>
        <label className={`btn min-h-10 ${action ? "cursor-default opacity-60" : "cursor-pointer"} focus-within:outline-2 focus-within:outline-offset-2`}>
          {action === "upload" ? "Importing…" : "Upload completed sheet"}
          <input className="sr-only" type="file" disabled={!!action} accept=".csv,.xlsx" onChange={e => {
            const file = e.currentTarget.files?.[0];
            e.currentTarget.value = "";
            if (file) void upload(file);
          }} />
        </label>
      </div>
    </div>
    <div className="mt-4 grid grid-cols-2 gap-2 xl:grid-cols-4">
      <label className="label">Date (IST)<input className="field mt-1 w-full" type="date" value={day} max={today()} onChange={e => setDay(e.target.value)} /></label>
      <label className="label">Ward<select className="field mt-1 w-full" value={ward} onChange={e => setWard(e.target.value)}>
        <option value="">All wards</option>{values("ward").map(n => <option key={n} value={n}>Ward {n}</option>)}
      </select></label>
      <label className="label">Zone<select className="field mt-1 w-full" value={zone} onChange={e => setZone(e.target.value)}>
        <option value="">All zones</option>{values("zone").map(n => <option key={n} value={n}>Zone {n}</option>)}
      </select></label>
      <label className="label">Inspection<select className="field mt-1 w-full" value={completion} onChange={e => setCompletion(e.target.value)}>
        <option value="">All statuses</option><option value="inspected">Inspected</option><option value="pending">Pending inspection</option>
      </select></label>
    </div>
    {notice && <p role="status" className="mt-3 text-sm text-accent">{notice}</p>}
    {error && <p role="alert" className="mt-3 max-h-56 overflow-auto whitespace-pre-line rounded-inner border border-rule bg-paper-2 p-3 text-sm text-risk-red">{error}</p>}
    {loading && <p role="status" className="mt-4 text-sm text-muted">Loading daily register…</p>}
    {!data && !loading && error && <button type="button" className="btn btn--sm mt-3" onClick={() => setRefresh(n => n + 1)}>Retry</button>}
    {data && <>
      <div className="my-4 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
        {([
          ["total", "Total hotspots"], ["inspected", "Inspected hotspots"], ["flooded", "Flooded hotspots"],
          ["verified_non_flooded", "Verified non-flooded hotspots"], ["pending", "Pending inspections"],
        ] as const).map(([key, label]) => <div className={card} key={key}>
          <p className="text-xs font-semibold text-muted">{label}</p><p className="mt-1 text-xl font-bold">{data.summary[key]}</p>
        </div>)}
      </div>
      <div className="max-h-[630px] overflow-auto rounded-inner border border-rule" tabIndex={0} role="region" aria-label="Daily Register table">
        <table className="w-full min-w-[840px] border-separate border-spacing-0 text-left text-sm">
          <thead className="sticky top-0 z-10 bg-paper-2">
            <tr>{["Hotspot", "Ward / zone", "Recorded rainfall", "Actual waterlogging", "Last inspection (IST)", "Verification", "Actions"].map(name =>
              <th scope="col" className="border-b border-rule px-3 py-2 text-xs font-bold" key={name}>{name}</th>)}</tr>
          </thead>
          <tbody>
            {data.rows.map(row => {
              const spot = locationsById.get(row.hotspot_id);
              if (!spot) return null;
              return <tr key={row.hotspot_id} className="align-top [&>td]:border-b [&>td]:border-rule [&>td]:px-3 [&>td]:py-2.5">
                  <td><strong className="font-semibold">{spot.name}</strong><p className="text-xs text-muted">#{spot.hotspot_id}</p></td>
                  <td className="whitespace-nowrap">{spot.ward ?? "—"} / {spot.zone ?? "—"}</td>
                  <td>{row.rainfall ? <><strong>{row.rainfall.mm} mm</strong><p className="text-xs text-muted">{row.rainfall.source}</p>
                    <p className="text-xs text-muted">24 h to {istDisplay(row.rainfall.valid_at)} IST</p></> : "Awaiting data"}</td>
                  <td>{row.reports.length ? row.reports.slice().reverse().map(r => <p key={r.id} className="mb-1 whitespace-nowrap">{statusName[r.status]}</p>) : "Pending"}</td>
                  <td className="whitespace-nowrap">{istDisplay(row.last_inspection_at)}</td>
                  <td>{row.reports.length ? row.reports.slice().reverse().map(r => <p key={r.id} className="mb-1 whitespace-nowrap">{r.physically_inspected ? "Physically verified" : "Not inspected"}<span className="block text-xs text-muted">{istDisplay(r.observed_at)}</span></p>) : "Pending"}</td>
                  <td>
                    {row.reports.slice().reverse().map(r => <button type="button" className="btn btn--sm mb-1 block whitespace-nowrap" key={r.id}
                      title={`Edit ${istDisplay(r.observed_at)}`} onClick={() => onOpen(spot, r)}>Edit observation</button>)}
                    <button type="button" className="btn btn--sm whitespace-nowrap" onClick={() => onOpen(spot)}>Add observation</button>
                  </td>
              </tr>;
            })}
            {data.rows.length === 0 && <tr><td className="px-4 py-5 text-muted" colSpan={7}>No hotspots match these filters.</td></tr>}
          </tbody>
        </table>
      </div>
    </>}
  </section>;
}

export default function CollectionPage({ staff, demo }: { staff: string; demo: boolean }) {
  const [spots, setSpots] = useState<Hotspot[]>([]);
  const [tab, setTab] = useState<Tab>("inspection");
  const [edit, setEdit] = useState<{ spot?: Hotspot; observation?: Observation; key: number }>({ key: 0 });
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    setError("");
    load<{ hotspots: Hotspot[] }>("/hotspots", ctrl.signal).then(data => setSpots(data.hotspots))
      .catch(e => { if (!ctrl.signal.aborted) setError(e.message); });
    return () => ctrl.abort();
  }, [refresh]);
  const open = (spot: Hotspot, observation?: Observation) => {
    setEdit(e => ({ spot, observation, key: e.key + 1 }));
    setTab("inspection");
  };
  return <div className="mx-auto max-w-[1280px] space-y-4 px-4 py-6 sm:px-7 sm:py-9">
    <header>
      <h1 className="text-[clamp(1.8rem,3vw,2.5rem)] font-bold text-ink">Field Data Collection</h1>
      <p className="mt-1 text-sm text-muted">Record physical inspections of municipal waterlogging hotspots.</p>
    </header>
    {demo && <p className="rounded-inner border border-rule bg-paper-2 px-4 py-3 text-sm text-ink-2">
      <strong>Demo workspace</strong> · Use sample inspection data and photos. Records are private to this sign-in session.
    </p>}
    <div className="max-sm:[&_.cells]:grid max-sm:[&_.cells]:grid-cols-3 max-sm:[&_.cells]:gap-1 max-sm:[&_.cell]:min-h-11 max-sm:[&_.cell]:justify-center max-sm:[&_.cell]:px-1 max-sm:[&_.cell]:text-center max-sm:[&_.cell]:text-[12.5px] max-sm:[&_.cell]:whitespace-normal">
      <TextTabs options={tabs} value={tab} onChange={setTab} label="Field Data Collection views" size="md" />
    </div>
    {error && <p role="alert" className="rounded-inner border border-rule p-3 text-sm text-risk-red">{error} <button type="button" className="btn btn--sm" onClick={() => setRefresh(n => n + 1)}>Retry</button></p>}
    {!spots.length && !error && <p role="status" className="text-sm text-muted">Loading municipal hotspots…</p>}
    {!!spots.length && <div hidden={tab !== "inspection"}><InspectionForm key={edit.key} spots={spots} initial={edit.spot}
      edit={edit.observation} staff={staff} onReset={() => setEdit(e => ({ key: e.key + 1 }))} /></div>}
    {!!spots.length && <div hidden={tab !== "register"}><DailyRegister locations={spots} active={tab === "register"} demo={demo} onOpen={open} /></div>}
    {tab === "readiness" && <Readiness demo={demo} />}
  </div>;
}
