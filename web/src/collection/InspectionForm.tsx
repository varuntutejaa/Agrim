import { lazy, Suspense, useEffect, useState, type FormEvent } from "react";
import { preparePhoto } from "../field/photo";
import { metres } from "../live/places";
import { download, istDisplay, istInput, istValue, load, photoUrl, saveObservation, statusName,
  type Evidence, type Hotspot, type Observation, type Revision, type Status } from "./api";

const HotspotMap = lazy(() => import("./HotspotMap"));
const section = "rounded-card border border-rule bg-paper p-4 shadow-sm sm:p-6";
const input = "field mt-1 w-full";
const coord = (spot: Hotspot) => spot.lat == null || spot.lon == null ? "Coordinates unavailable" : `${spot.lat.toFixed(6)}, ${spot.lon.toFixed(6)}`;
const describe = (spot: Hotspot) => `#${spot.hotspot_id} · Ward ${spot.ward ?? "—"} · Zone ${spot.zone ?? "—"}`;
const metrics: Record<string, string> = {
  elevation_m: "Elevation (m)", slope_deg: "Terrain slope (°)", relative_elev_m: "Relative elevation (m)",
  builtup_pct_250m: "Built-up area (%)", vegetation_pct_250m: "Vegetation (%)",
  waterlogging_cause_clean: "Documented waterlogging causes", static_vulnerability_index: "Static vulnerability",
  relative_vulnerability_tier: "Vulnerability tier", cluster_id: "K-means cluster",
  rain_1h_mm: "Last completed hour (mm)", rain_3h_mm: "Previous 3 hours (mm)", rain_6h_mm: "Previous 6 hours (mm)",
  rain_24h_mm: "Previous 24 hours (mm)", rain_48h_mm: "Previous 48 hours (mm)", rain_168h_mm: "Previous 7 days (mm)",
  soil_moisture: "Soil moisture (m³/m³)", peak_30min_rate_mm_h: "Peak 30-minute rate (mm/h)",
  forecast_rain_1h_mm: "Forecast rain (mm)", forecast_soil_moisture: "Forecast soil moisture (m³/m³)",
  anomaly_pct_vs_2023_25: "Isolation Forest anomaly percentile", hazard_index: "Dynamic hazard score",
  risk_score: "Combined ML risk score", warning_level: "Hourly warning", calculated_band: "Replayed warning band",
};

function Reading({ value }: { value: string | number | null | undefined }) {
  return value == null ? <span className="text-muted">Awaiting data</span>
    : <>{typeof value === "number" ? new Intl.NumberFormat("en-IN", { maximumFractionDigits: 5 }).format(value) : value}</>;
}

function HotspotPicker({ spots, proposed, onChoose, onConfirm }: {
  spots: Hotspot[]; proposed: Hotspot | null; onChoose: (spot: Hotspot | null) => void; onConfirm: () => void;
}) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [locating, setLocating] = useState(false);
  const [notice, setNotice] = useState("");
  const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const hits = spots.filter(s => {
    const record = `${s.name} ${describe(s)} MCG-${String(s.hotspot_id).padStart(3, "0")}`.toLowerCase();
    return terms.every(term => record.includes(term));
  });
  const choose = (spot: Hotspot) => { onChoose(spot); setQuery(""); setOpen(false); setActive(0); };
  const locate = () => {
    if (!navigator.geolocation) { setNotice("Location access is unavailable on this device."); return; }
    setLocating(true);
    setNotice("");
    navigator.geolocation.getCurrentPosition(({ coords }) => {
      const nearby = spots.filter(s => s.coordinate_status === "usable" && s.lat != null && s.lon != null)
        .map(s => ({ spot: s, distance: metres(coords.latitude, coords.longitude, s.lat!, s.lon!) }))
        .sort((a, b) => a.distance - b.distance)[0];
      if (nearby) {
        choose(nearby.spot);
        setNotice(`Nearest verified hotspot is approximately ${Math.round(nearby.distance).toLocaleString("en-IN")} m away. Confirm the location below.`);
      } else setNotice("No hotspot with verified coordinates was found.");
      setLocating(false);
    }, () => { setLocating(false); setNotice("Location access was unavailable. Search or choose a hotspot on the map."); },
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 30000 });
  };
  useEffect(() => {
    if (open) document.getElementById(`inspect-option-${active}`)?.scrollIntoView({ block: "nearest" });
  }, [open, active]);

  return <section className={section}>
    <h2 className="text-xl font-bold text-ink">Which location are you inspecting?</h2>
    <div className="mt-4 grid gap-4 lg:grid-cols-[5fr_6fr]">
      <div className="min-w-0 space-y-3">
        <div className="relative" onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false); }}>
          <label className="label" htmlFor="inspect-hotspot">Find a municipal hotspot</label>
          <input id="inspect-hotspot" type="search" role="combobox" autoComplete="off" aria-expanded={open}
            aria-controls="inspect-results" aria-autocomplete="list" aria-activedescendant={open && hits[active] ? `inspect-option-${active}` : undefined}
            className={input} placeholder="Search name, hotspot ID, ward or zone" value={query}
            onFocus={() => setOpen(true)} onChange={e => { setQuery(e.target.value); setActive(0); setOpen(true); }}
            onKeyDown={e => {
              if (e.key === "Escape") setOpen(false);
              if (e.key === "ArrowDown") { e.preventDefault(); setOpen(true); setActive(open && hits.length ? Math.min(active + 1, hits.length - 1) : 0); }
              if (e.key === "ArrowUp") { e.preventDefault(); setActive(Math.max(active - 1, 0)); }
              if (e.key === "Enter" && open && hits[active]) { e.preventDefault(); choose(hits[active]); }
            }} />
          {open && <div className="absolute inset-x-0 top-full z-20 mt-1 max-h-[235px] overflow-auto rounded-inner border border-rule bg-paper shadow-[var(--shadow-pop)]">
            <div id="inspect-results" role="listbox" aria-label="Municipal hotspots">
              {hits.map((hit, i) => <button key={hit.hotspot_id} id={`inspect-option-${i}`} type="button" role="option" tabIndex={-1}
                aria-selected={i === active} onMouseDown={e => e.preventDefault()} onClick={() => choose(hit)}
                className="block w-full border-b border-rule px-3 py-2 text-left hover:bg-paper-2 aria-selected:bg-accent-soft">
                <span className="block text-sm font-semibold">{hit.name}</span><span className="text-xs text-muted">{describe(hit)}</span>
              </button>)}
            </div>
            {!hits.length && <p className="p-3 text-sm text-muted">No matching hotspots.</p>}
          </div>}
        </div>
        <button type="button" className="btn min-h-11" disabled={locating} onClick={locate}>{locating ? "Finding your location…" : "Use my current location"}</button>
        {notice && <p role="status" className="text-sm text-muted">{notice}</p>}
        {proposed && <div className="rounded-inner border border-rule bg-paper-2 p-3">
          <h3 className="font-bold">{proposed.name}</h3>
          <p className="mt-1 text-sm text-muted">{describe(proposed)} · {coord(proposed)}</p>
          {proposed.coordinate_status !== "usable" && <p className="mt-1 text-xs text-muted">{proposed.coordinate_status}</p>}
          <button type="button" className="btn btn--primary mt-3 min-h-11" onClick={onConfirm}>Confirm hotspot</button>
        </div>}
      </div>
      <Suspense fallback={<p role="status" className="rounded-inner bg-paper-2 p-5">Loading hotspot map…</p>}>
        <HotspotMap spots={spots} selected={proposed} onSelect={choose} />
      </Suspense>
    </div>
  </section>;
}

function AutomaticData({ spot, evidence, busy, error, refresh, revealed }: {
  spot: Hotspot; evidence: Evidence | null; busy: boolean; error: string | null; refresh: () => void; revealed: boolean;
}) {
  const readings = evidence?.weather;
  const advance = evidence?.advance_forecast;
  const gauge = evidence?.gauge;

  return <details className={section} open={revealed || undefined}>
    <summary className="cursor-pointer text-lg font-bold">Automatically collected by Agrim</summary>
    <div className="mt-4 space-y-4">
      <section>
        <h3 className="font-semibold">Location and terrain</h3>
        <dl className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-3">
          {Object.entries(spot.static).map(([key, value]) => <div key={key} className="rounded-inner bg-paper-2 p-2.5 text-sm">
            <dt className="text-xs text-muted">{metrics[key] ?? key}</dt><dd className="mt-1"><Reading value={value} /></dd>
          </div>)}
        </dl>
        <p className="mt-2 text-xs leading-relaxed text-muted">{spot.terrain_source ?? "Terrain source awaiting data"} · {spot.cause_source} · {spot.model_source}</p>
      </section>
      {busy && <p role="status" className="text-sm text-muted">Loading weather at the observation time…</p>}
      {error && <p role="alert" className="text-sm text-risk-red">{error} <button className="btn btn--sm" type="button" onClick={refresh}>Retry</button></p>}
      {gauge && <section className="rounded-inner border border-rule p-3">
        <h3 className="font-semibold">Observed gauge rainfall</h3>
        <p className="my-1 text-xs text-muted">{gauge.source} · {istDisplay(gauge.start)} – {istDisplay(gauge.end)} IST {gauge.quality && `· ${gauge.quality}`}</p>
        <p className="text-sm"><Reading value={gauge.mm} />{gauge.mm != null && " mm"}</p>
      </section>}
      {readings && <div className="grid gap-3 md:grid-cols-3">
        {(["imerg", "era5", "era5_atmosphere"] as const).map(kind => {
          const weather = readings[kind];
          return <section key={kind} className="rounded-inner border border-rule p-3">
            <h3 className="font-semibold">{kind === "imerg" ? "Satellite rainfall" : kind === "era5" ? "Land reanalysis and soil moisture" : "Atmospheric reanalysis rainfall"}</h3>
            <p className="my-1 text-xs text-muted">{weather.source} · Hour ending {istDisplay(weather.valid_at)} IST</p>
            <p className="text-xs text-muted">{weather.cell ?? "No mapped weather cell"}{weather.quality.length > 0 && ` · ${weather.quality.join(", ").replaceAll("_", " ")}`}{weather.fetched_at && ` · Retrieved ${istDisplay(weather.fetched_at)} IST`}</p>
            {weather.status === "partial" && <p className="mt-1 text-xs text-muted">Partial hourly coverage</p>}
            <dl className="mt-2 grid grid-cols-2 gap-2 text-sm">
              {Object.entries({ ...weather.rain, ...(kind === "era5" ? { soil_moisture: weather.soil_moisture }
                : kind === "imerg" ? { peak_30min_rate_mm_h: weather.peak_30min_rate_mm_h } : {}) }).map(([key, value]) => <div key={key}>
                  <dt className="text-xs text-muted">{metrics[key]}</dt><dd><Reading value={value} /></dd>
                </div>)}
            </dl>
          </section>;
        })}
      </div>}
      {evidence && <section className="rounded-inner border border-rule p-3">
        <h3 className="font-semibold">Archived advance forecast</h3>
        {advance ? <>
          <p className="my-1 text-xs text-muted">{advance.source} · Retrieved {istDisplay(advance.issued_at)} IST · Valid {istDisplay(advance.valid_at)} IST</p>
          {revealed && <p className="mt-2 text-sm">Previously issued warning <strong><Reading value={advance.previous_warning} /></strong></p>}
          <div className="mt-2 grid gap-2 sm:grid-cols-3">
            {Object.entries(advance.models).map(([key, model]) => <div key={key} className="rounded-inner bg-paper-2 p-3">
              <h4 className="text-sm font-bold">{model.name}</h4>
              <dl className="mt-1 space-y-1 text-xs">
                {["forecast_rain_1h_mm", "forecast_soil_moisture", ...(revealed ? ["anomaly_pct_vs_2023_25", "hazard_index", "risk_score", "warning_level"] : [])].map(item =>
                  <div key={item}><dt className="text-muted">{metrics[item]}</dt><dd><Reading value={model[item]} /></dd></div>)}
              </dl>
            </div>)}
          </div>
        </> : <p className="mt-1 text-sm text-muted">Awaiting data. No eligible advance forecast is archived for this hour.</p>}
      </section>}
      {revealed && evidence?.retrospective_score && <section className="rounded-inner border border-rule p-3">
        <h3 className="font-semibold">Historical replay calculation</h3>
        <p className="my-1 text-xs text-muted">{evidence.retrospective_score.source} · {istDisplay(String(evidence.retrospective_score.valid_at))} IST</p>
        <dl className="grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
          {["anomaly_pct_vs_2023_25", "hazard_index", "risk_score", "calculated_band"].map(key => <div key={key}>
            <dt className="text-xs text-muted">{metrics[key]}</dt><dd><Reading value={evidence.retrospective_score?.[key]} /></dd>
          </div>)}
        </dl>
      </section>}
    </div>
  </details>;
}

const details = [
  ["depth_cm", "Measured depth (cm)", "number"],
  ["flooded_area_m2", "Estimated flooded area (m²)", "number"],
  ["waterlogging_start", "Waterlogging started (IST)", "datetime-local"],
  ["waterlogging_end", "Waterlogging ended (IST)", "datetime-local"],
] as const;
const interventions = [
  ["pumps_deployed", "Pumps deployed", "number"],
  ["pumping_start", "Pumping started (IST)", "datetime-local"],
  ["pumping_end", "Pumping ended (IST)", "datetime-local"],
] as const;

function optionalInput([key, label, type]: readonly [string, string, string], edit?: Observation) {
  const value = edit?.[key as keyof Observation];
  const defaultValue = value == null ? "" : type === "datetime-local" ? istInput(String(value)) : String(value);
  return <label key={key} className="label">{label}
    <input className={input} name={key} type={type} min={type === "number" ? 0 : undefined}
      step={type === "number" ? key === "pumps_deployed" ? 1 : "any" : undefined} defaultValue={defaultValue} />
  </label>;
}

function privatePhoto(id: string, controller: AbortController, set: (url: string) => void) {
  return photoUrl(id, controller.signal).then(url => {
    if (controller.signal.aborted) URL.revokeObjectURL(url);
    else set(url);
  }).catch(() => {});
}

export default function InspectionForm({ spots, initial, edit, staff, onReset }: {
  spots: Hotspot[]; initial?: Hotspot; edit?: Observation; staff: string; onReset: () => void;
}) {
  const [proposed, setProposed] = useState<Hotspot | null>(initial ?? null);
  const [spot, setSpot] = useState<Hotspot | null>(edit ? initial ?? null : null);
  const [status, setStatus] = useState<Status | "">(edit?.status ?? "");
  const [verified, setVerified] = useState<"yes" | "no" | "">(edit ? edit.physically_inspected ? "yes" : "no" : "");
  const [observed, setObserved] = useState(edit ? istInput(edit.observed_at) : "");
  const [evidence, setEvidence] = useState<Evidence | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [evidenceError, setEvidenceError] = useState<string | null>(null);
  const [waiting, setWaiting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState<Observation | null>(null);
  const [refresh, setRefresh] = useState(0);
  const [photo, setPhoto] = useState("");
  const [history, setHistory] = useState<Revision[]>([]);
  const when = edit && observed === istInput(edit.observed_at) ? edit.observed_at : istValue(observed);
  const location = spot?.hotspot_id;
  const savedId = saved?.id;
  useEffect(() => {
    setEvidence(null);
    setEvidenceError(null);
    if (!location || !when) return;
    const ctrl = new AbortController();
    setWaiting(true);
    load<Evidence>(savedId ? `/observations/${savedId}/evidence` : `/evidence/${location}?observed_at=${encodeURIComponent(when)}`, ctrl.signal)
      .then(data => { if (!ctrl.signal.aborted) setEvidence(data); }).catch(e => { if (!ctrl.signal.aborted) setEvidenceError(e.message); })
      .finally(() => { if (!ctrl.signal.aborted) setWaiting(false); });
    return () => ctrl.abort();
  }, [location, when, savedId, refresh]);

  const photoId = saved?.photo_id ?? edit?.photo_id;
  useEffect(() => {
    if (!photoId) return;
    const ctrl = new AbortController();
    let current = "";
    void privatePhoto(photoId, ctrl, url => { current = url; setPhoto(url); });
    return () => { ctrl.abort(); if (current) URL.revokeObjectURL(current); };
  }, [photoId]);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!spot || !when || !status || !verified) { setError("Complete the date, waterlogging status and inspection verification."); return; }
    if ((status !== "not_inspected") !== (verified === "yes")) {
      setError(status === "not_inspected" ? "Choose No for a location you did not physically inspect." : "Confirm that you physically inspected the location.");
      return;
    }
    setError(null);
    setSaving(true);
    const values = new FormData(e.currentTarget);
    const fields: Record<string, unknown> = { hotspot_id: spot.hotspot_id, observed_at: when, status, physically_inspected: verified === "yes" };
    for (const [key, , type] of [...details, ...interventions]) {
      const value = values.get(key);
      const previous = edit?.[key];
      if (typeof value === "string" && value) {
        fields[key] = type === "number" ? Number(value) : typeof previous === "string" && value === istInput(previous) ? previous : istValue(value);
      }
    }
    for (const key of ["road_access", "drainage_condition", "remarks"]) fields[key] = values.get(key) || null;
    try {
      const file = values.get("evidence");
      if (file instanceof File && file.size) fields.photo_b64 = (await preparePhoto(file, false)).b64;
      const item = await saveObservation(fields, edit);
      setSaved(item);
    } catch (e) { setError((e as Error).message); }
    finally { setSaving(false); }
  }

  if (!spot) return <HotspotPicker spots={spots} proposed={proposed} onChoose={setProposed} onConfirm={() => setSpot(proposed)} />;
  return <div className="grid min-w-0 gap-4">
    <section className={section}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold">{spot.name}</h2>
          <p className="mt-1 text-sm text-muted">{describe(spot)} · {coord(spot)}</p>
          {spot.coordinate_status !== "usable" && <p className="text-xs text-muted">{spot.coordinate_status}</p>}
        </div>
        {!edit && !saved && <button type="button" className="btn" onClick={() => { setSpot(null); setWaiting(false); }}>Change hotspot</button>}
      </div>
      {!saved && <label className="label mt-4 block max-w-xs" htmlFor="inspection-time">Actual observation date and time (IST)
        <input required id="inspection-time" type="datetime-local" className={input} value={observed}
          onChange={e => { setObserved(e.target.value); setWaiting(false); }} max={istInput(new Date().toISOString())} />
      </label>}
    </section>

    {saved ? <section className={section}>
      <h2 className="text-xl font-bold">Observation saved</h2>
      <p className="mt-1 text-sm">{statusName[saved.status]} · {istDisplay(saved.observed_at)} IST</p>
      <p className="mt-1 text-xs text-muted">Submitted by {saved.officer} · {istDisplay(saved.submitted_at)} IST</p>
      {photo && <img src={photo} alt="Inspection evidence" className="mt-3 max-h-44 rounded-inner object-contain" />}
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" className="btn btn--primary" onClick={onReset}>Record another inspection</button>
        <button type="button" className="btn" onClick={() => load<{ revisions: Revision[] }>(`/observations/${saved.id}/audit`).then(r => setHistory(r.revisions)).catch(e => setError(e.message))}>View audit trail</button>
        {saved.photo_id && <button type="button" className="btn" onClick={() => download(`/photos/${saved.photo_id}`, "agrim-inspection.jpg").catch(e => setError(e.message))}>Download photo</button>}
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-risk-red">{error}</p>}
      {!!history.length && <ol className="mt-3 grid gap-1 text-sm">{history.map(r => <li key={r.version}>Revision {r.version} · {r.actor} · {istDisplay(r.saved_at)} IST · {statusName[r.snapshot.status]}</li>)}</ol>}
    </section> : <form onSubmit={submit} className={section}>
      <h2 className="text-xl font-bold">Actual Ground Conditions</h2>
      <div className="mt-4 grid max-w-3xl gap-3 sm:grid-cols-2">
        <label className="label">Actual waterlogging status
          <select required className={input} value={status} onChange={e => { setStatus(e.target.value as Status | ""); setVerified(""); }}>
            <option value="">Choose a status</option>
            {Object.entries(statusName).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
        <label className="label">Did you physically inspect this location?
          <select required className={input} value={verified} onChange={e => setVerified(e.target.value as typeof verified)}>
            <option value="">Confirm physical inspection</option><option value="yes">Yes, I inspected it</option><option value="no">No</option>
          </select>
        </label>
        {status === "flooded" && details.map(field => optionalInput(field, edit))}
        <label className="label">Road accessibility
          <select name="road_access" className={input} defaultValue={edit?.road_access ?? ""}><option value="">Choose if observed</option>
            <option value="clear">Clear</option><option value="partially_blocked">Partially blocked</option><option value="completely_blocked">Completely blocked</option>
          </select>
        </label>
        <label className="label">Drainage condition
          <select name="drainage_condition" className={input} defaultValue={edit?.drainage_condition ?? ""}><option value="">Choose if observed</option>
            {["clear", "silted", "blocked", "overflowing", "no_drainage", "not_inspected"].map(v => <option key={v} value={v}>{v[0].toUpperCase() + v.slice(1).replaceAll("_", " ")}</option>)}
          </select>
        </label>
      </div>
      <details className="mt-4 rounded-inner border border-rule p-3" open={edit?.pumps_deployed != null || !!edit?.pumping_start || !!edit?.pumping_end || undefined}>
        <summary className="cursor-pointer text-sm font-semibold">Pumping and municipal interventions</summary>
        <div className="mt-3 grid gap-3 sm:grid-cols-3">{interventions.map(field => optionalInput(field, edit))}</div>
      </details>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <label className="label">Photographic evidence
          <input type="file" name="evidence" accept="image/*" className="mt-1 block w-full rounded-inner border border-rule p-2 text-sm" />
          {photo && <img src={photo} alt="Current inspection evidence" className="mt-2 max-h-28 rounded-inner object-contain" />}
        </label>
        <label className="label">Additional remarks
          <textarea name="remarks" className={input} rows={3} maxLength={3000} defaultValue={edit?.remarks ?? ""} />
        </label>
      </div>
      {error && <p role="alert" className="mt-3 whitespace-pre-line text-sm text-risk-red">{error}</p>}
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button type="submit" className="btn btn--primary min-h-11" disabled={saving}>{saving ? "Saving…" : edit ? "Save changes" : "Save observation"}</button>
        <span className="text-xs text-muted">Signed in as {staff}</span>
      </div>
    </form>}
    <AutomaticData spot={spot} evidence={evidence} busy={waiting} error={evidenceError} refresh={() => setRefresh(n => n + 1)} revealed={!!saved} />
  </div>;
}
