// Field Flood Report: a two-minute check a crew files from the spot, on a phone.
// Autofilled parts are marked "auto"; "no water" answers count as much as "yes".
// Works offline: reports wait on the phone and send later with their original time.
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Lang } from "../i18n";
import { ExerciseBand } from "../components/ui";
import { LEVEL_BG } from "../risk";
import { type FieldContext, type FieldSpot, type RainStatus, fetchFieldContext, fetchFieldLocations, sendFieldReport } from "./api";
import {
  type Depth, type Duration, type FieldForm, type Gps, type Trigger, DEPTH_CM, buildPayload, emptyForm,
  haversineM, newClientId, riskyFirst, validate,
} from "./logic";
import { preparePhoto } from "./photo";
import { type QueueStore, enqueue, flush, idbStore, memoryStore } from "./queue";
import { fieldText } from "./strings";

const PinMap = lazy(() => import("./PinMap"));
const CREW_KEY = "agrim.crew";
type Crew = { id: string; zone: string; demo: boolean; code: string };
const ZONES = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII"];

function loadCrew(): Crew {
  try { return { id: "", zone: "", demo: true, code: "", ...JSON.parse(localStorage.getItem(CREW_KEY) ?? "{}") }; }
  catch { return { id: "", zone: "", demo: true, code: "" }; }
}

/** A row of big answer buttons. */
function Choice<K extends string>({ value, options, onChange, label, cols = 2 }:
  { value: K | null; options: { key: K; label: React.ReactNode }[]; onChange: (k: K) => void; label: string; cols?: number }) {
  return (
    <div role="group" aria-label={label} className={`grid gap-2 ${cols === 4 ? "grid-cols-2 sm:grid-cols-4" : cols === 3 ? "grid-cols-3" : "grid-cols-2"}`}>
      {options.map((o) => (
        <button key={o.key} type="button" aria-pressed={value === o.key} onClick={() => onChange(o.key)}
          className={`min-h-[56px] rounded-card border-2 px-3 py-2 text-[17px] font-semibold transition-colors ${
            value === o.key ? "border-accent bg-accent text-accent-ink" : "border-rule bg-paper text-ink hover:border-accent"}`}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Water level on a standing figure (ankle, knee, waist) or a car (vehicles stuck). */
function DepthIcon({ d }: { d: Depth }) {
  if (d === "vehicles_stuck") {
    return (
      <svg viewBox="0 0 40 28" className="mx-auto mb-1 h-7 w-10" aria-hidden>
        <rect x="0" y="16" width="40" height="12" fill="#4f97d1" opacity="0.6" />
        <path d="M6 18h28l-3-8H11l-5 8Z" fill="currentColor" /><circle cx="12" cy="20" r="3" fill="currentColor" /><circle cx="28" cy="20" r="3" fill="currentColor" />
      </svg>
    );
  }
  const level = { ankle: 25, knee: 18, waist: 11 }[d];
  return (
    <svg viewBox="0 0 24 30" className="mx-auto mb-1 h-7 w-6" aria-hidden>
      <rect x="0" y={level} width="24" height={30 - level} fill="#4f97d1" opacity="0.6" />
      <circle cx="12" cy="4" r="3" fill="currentColor" />
      <path d="M12 8v11m0 0-4 10m4-10 4 10M6 12h12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

const fmtTime = (d: Date) => d.toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
const toLocalInput = (d: Date) => new Date(d.getTime() + 5.5 * 3600_000).toISOString().slice(0, 16);

export default function FieldReportPage({ lang, rain, trigger: startTrigger }: { lang: Lang; rain: RainStatus | null; trigger: Trigger }) {
  const s = fieldText(lang);
  const [crew, setCrewState] = useState<Crew>(loadCrew);
  const setCrew = (patch: Partial<Crew>) => setCrewState((c) => {
    const next = { ...c, ...patch };
    try { localStorage.setItem(CREW_KEY, JSON.stringify(next)); } catch { /* private mode */ }
    return next;
  });
  const [spots, setSpots] = useState<FieldSpot[]>([]);
  const [gps, setGps] = useState<Gps | null>(null);
  const [gpsState, setGpsState] = useState<"idle" | "waiting" | "denied">("idle");
  const [ctx, setCtx] = useState<FieldContext | null>(null);
  const [form, setFormState] = useState<FieldForm>(emptyForm);
  const setForm = (patch: Partial<FieldForm>) => setFormState((f) => ({ ...f, ...patch }));
  const [observedAt, setObservedAt] = useState(() => new Date());
  const [trigger, setTrigger] = useState<Trigger>(startTrigger);
  const [status, setStatus] = useState<"idle" | "sending" | "sent" | "queued" | "error">("idle");
  const [serverMsg, setServerMsg] = useState("");
  const [shownErrors, setShownErrors] = useState(false);
  const [pinOpen, setPinOpen] = useState(false);
  const [queue, setQueue] = useState({ waiting: 0, failed: 0 });
  const store = useRef<QueueStore>(typeof indexedDB !== "undefined" ? idbStore() : memoryStore());

  useEffect(() => { fetchFieldLocations().then((r) => setSpots(r.locations)).catch(() => {}); }, []);

  const sync = useCallback(async () => {
    try {
      const r = await flush(store.current, (p) => sendFieldReport(p, crew.code));
      setQueue({ waiting: r.waiting, failed: r.failed });
    } catch { /* storage unavailable */ }
  }, [crew.code]);
  useEffect(() => {
    sync();
    window.addEventListener("online", sync);
    return () => window.removeEventListener("online", sync);
  }, [sync]);

  const locate = () => {
    if (!navigator.geolocation) { setGpsState("denied"); return; }
    setGpsState("waiting");
    navigator.geolocation.getCurrentPosition((p) => {
      const g = { lat: p.coords.latitude, lon: p.coords.longitude, accuracy: p.coords.accuracy };
      setGps(g);
      setGpsState("idle");
      fetchFieldContext(g.lat, g.lon).then((c) => {
        setCtx(c);
        setFormState((f) => (f.locationId || f.placeMode !== "suggested" ? f : { ...f, locationId: c.nearest?.location_id ?? null }));
      }).catch(() => {});
    }, () => setGpsState("denied"), { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 });
  };
  useEffect(locate, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Without GPS, the rain shown is at the chosen spot.
  const chosen = spots.find((x) => x.location_id === form.locationId) ?? null;
  const [spotCtx, setSpotCtx] = useState<FieldContext | null>(null);
  useEffect(() => {
    if (gps || !chosen) return;
    fetchFieldContext(chosen.lat, chosen.lon).then(setSpotCtx).catch(() => {});
  }, [gps, chosen?.location_id]); // eslint-disable-line react-hooks/exhaustive-deps
  const shownRain = (gps ? ctx : spotCtx)?.rain ?? null;

  const check = validate(form, { gps, spots, crewId: crew.id, now: observedAt });
  const risky = useMemo(() => riskyFirst(spots), [spots]);
  const redAmber = risky.filter((x) => x.alert_level === "red" || x.alert_level === "amber");

  const submit = async () => {
    setShownErrors(true);
    if (check.errors.length) return;
    const payload = buildPayload(form, { gps, crewId: crew.id, zone: crew.zone, demo: crew.demo, trigger, lang, observedAt, clientId: newClientId() });
    setStatus("sending");
    setServerMsg("");
    const queueIt = async () => {
      await enqueue(store.current, payload);
      setQueue((q) => ({ ...q, waiting: q.waiting + 1 }));
      setStatus("queued");
    };
    if (!navigator.onLine) return queueIt();
    try {
      await sendFieldReport(payload, crew.code);
      setStatus("sent");
    } catch (e) {
      const err = e as { retry?: boolean; message?: string };
      if (err.retry) return queueIt();
      setStatus("error");
      setServerMsg(err.message ?? "");
    }
  };
  const restart = () => {
    setFormState(emptyForm());
    setObservedAt(new Date());
    setStatus("idle");
    setShownErrors(false);
    setServerMsg("");
    setPinOpen(false);
    if (gps && ctx?.nearest) setForm({ locationId: ctx.nearest.location_id });
  };

  const level = (lv?: string | null) => lv ? (
    <span className="inline-flex items-center gap-1.5 font-semibold">
      <span className={`inline-block h-2.5 w-2.5 rounded-full ${LEVEL_BG[lv as "red" | "amber" | "green"]}`} aria-hidden />{s.level[lv]}
    </span>
  ) : <span className="text-muted">{s.notScored}</span>;
  const Auto = () => <span className="ml-2 rounded-full bg-accent-soft px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-accent">{s.auto}</span>;
  const err = (k: string) => shownErrors && check.errors.includes(k) ? <p className="mt-2 text-[14px] font-semibold text-risk-red">{s.err[k]}</p> : null;

  if (status === "sent" || status === "queued") {
    return (
      <div className="mx-auto max-w-xl px-4 pb-16 pt-8">
        <div role="status" className={`rounded-card border-2 p-6 text-center ${status === "sent" ? "border-dot-green bg-[#eef8f0]" : "border-accent-2 bg-saffron-soft"}`}>
          <p className="text-[20px] font-bold text-ink">{status === "sent" ? s.sent : s.queued}</p>
          {crew.demo && <p className="mt-2 text-[14px] text-ink-2">{s.demo}</p>}
        </div>
        <button type="button" className="btn btn--primary btn--lg mt-6 w-full" onClick={restart}>{s.another2}</button>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-xl px-4 pb-16 pt-6">
      {crew.demo && <ExerciseBand compact label="DEMO / अभ्यास" note={s.demo} />}
      <h1 className="mt-4 text-[26px] font-bold leading-tight text-accent">{s.title}</h1>
      <p className="mt-1 text-[15px] text-ink-2">{s.subtitle}</p>

      {rain?.rain_active && (
        <div role="status" className="mt-4 rounded-card border-2 border-accent bg-accent-soft p-4">
          <p className="text-[16px] font-bold text-accent">🌧 {s.rainBanner}</p>
          {redAmber.length > 0 && (
            <p className="mt-1 text-[14px] text-ink-2">{s.riskyFirst} {redAmber.slice(0, 6).map((x) => x.name).join(", ")}</p>
          )}
        </div>
      )}
      {(queue.waiting > 0 || queue.failed > 0) && (
        <div className="mt-3 flex items-center justify-between gap-3 rounded-card border border-accent-2 bg-saffron-soft px-4 py-3 text-[14px]">
          <span className="font-semibold text-saffron-ink">{queue.waiting > 0 ? s.waiting(queue.waiting) : s.failed(queue.failed)}</span>
          {queue.waiting > 0 && <button type="button" className="btn btn--sm" onClick={sync}>{s.sendNow}</button>}
        </div>
      )}

      {/* Crew */}
      <section className="mt-5 rounded-card border border-rule bg-paper p-4">
        <h2 className="text-[17px] font-bold">{s.crewTitle}</h2>
        <div className="mt-3 grid grid-cols-2 gap-3">
          <label className="col-span-2 sm:col-span-1">
            <span className="label">{s.crewId}</span>
            <input className="field mt-1 w-full text-[17px]" value={crew.id} onChange={(e) => setCrew({ id: e.target.value })}
              placeholder="Z3-JE-07" autoCapitalize="characters" autoComplete="off" maxLength={32} />
            <span className="mt-1 block text-[12px] text-muted">{s.crewIdHelp}</span>
            {err("crew")}
          </label>
          <label>
            <span className="label">{s.zone}</span>
            <select className="field mt-1 w-full text-[17px]" value={crew.zone} onChange={(e) => setCrew({ zone: e.target.value })}>
              <option value="">–</option>
              {ZONES.map((z) => <option key={z} value={z}>{z}</option>)}
            </select>
          </label>
          <label className="col-span-2">
            <span className="label">{s.crewCode}</span>
            <input className="field mt-1 w-full" type="password" value={crew.code} onChange={(e) => setCrew({ code: e.target.value })} autoComplete="off" />
          </label>
          <div className="col-span-2">
            <span className="label">{s.why}</span>
            <div className="mt-1">
              <Choice<Trigger> label={s.why} cols={3} value={trigger} onChange={setTrigger}
                options={(["rain_banner", "daily_check", "manual"] as Trigger[]).map((k) => ({ key: k, label: <span className="text-[15px]">{s.trig[k]}</span> }))} />
            </div>
          </div>
          <label className="col-span-2 flex items-center gap-3 rounded-inner bg-paper-2 px-3 py-2.5 text-[15px] font-semibold">
            <input type="checkbox" className="check" checked={crew.demo} onChange={(e) => setCrew({ demo: e.target.checked })} />
            {s.demo}
          </label>
        </div>
      </section>

      {/* Autofilled */}
      <section className="mt-4 rounded-card border border-rule bg-paper-2 p-4">
        <h2 className="text-[17px] font-bold">{s.autoTitle}</h2>
        <dl className="mt-3 space-y-3 text-[15px]">
          <div>
            <dt className="label flex items-center">{s.time}<Auto /></dt>
            <dd className="m-0 mt-1 flex items-center gap-3">
              <span className="font-semibold">{fmtTime(observedAt)}</span>
              <input type="datetime-local" aria-label={`${s.time}: ${s.edit}`} className="field text-[14px]"
                value={toLocalInput(observedAt)} max={toLocalInput(new Date())}
                onChange={(e) => { const v = e.target.value; if (v) setObservedAt(new Date(`${v}:00+05:30`)); }} />
            </dd>
          </div>
          <div>
            <dt className="label flex items-center">{s.gps}<Auto /></dt>
            <dd className="m-0 mt-1">
              {gps ? <span className="font-semibold">{gps.lat.toFixed(5)}, {gps.lon.toFixed(5)} <span className="font-normal text-muted">{s.accuracy(gps.accuracy)}</span></span>
                : gpsState === "waiting" ? s.gpsWaiting : gpsState === "denied" ? <span className="text-risk-red">{s.gpsDenied}</span> : null}
              <button type="button" className="btn btn--sm ml-3" onClick={locate}>{s.useGps}</button>
            </dd>
          </div>
          {ctx?.nearest && (
            <div>
              <dt className="label flex items-center">{s.nearest}<Auto /></dt>
              <dd className="m-0 mt-1"><span className="font-semibold">{ctx.nearest.name}</span> · {s.away(ctx.nearest.distance_m)}</dd>
            </div>
          )}
          <div>
            <dt className="label flex items-center">{s.rainHere}<Auto /></dt>
            <dd className="m-0 mt-1">{shownRain ? s.rainNums(shownRain.last_1h_mm, shownRain.last_3h_mm) : "–"}</dd>
          </div>
          <div>
            <dt className="label flex items-center">{s.alert}<Auto /></dt>
            <dd className="m-0 mt-1">{form.placeMode === "new" ? <span className="text-muted">{s.notScored}</span> : level(chosen?.alert_level)}</dd>
          </div>
        </dl>
      </section>

      {/* 1. Place */}
      <section className="mt-6">
        <h2 className="text-[19px] font-bold">{s.q1}</h2>
        <div className="mt-3">
          <Choice label={s.q1} cols={3} value={form.placeMode}
            onChange={(m) => setForm({ placeMode: m, ...(m === "suggested" ? { locationId: ctx?.nearest?.location_id ?? form.locationId } : {}) })}
            options={[{ key: "suggested", label: s.thisSpot }, { key: "choose", label: s.another }, { key: "new", label: s.newPlace }]} />
        </div>
        {form.placeMode !== "new" && (
          <label className="mt-3 block">
            <span className="label">{s.pickSpot}</span>
            <select className="field mt-1 w-full text-[17px]" value={form.locationId ?? ""}
              onChange={(e) => setForm({ locationId: e.target.value || null, placeMode: "choose" })}>
              <option value="">–</option>
              {risky.map((x) => (
                <option key={x.location_id} value={x.location_id}>
                  {x.alert_level === "red" ? "● " : x.alert_level === "amber" ? "◐ " : ""}{x.name}
                </option>
              ))}
            </select>
          </label>
        )}
        {form.placeMode === "new" && (
          <div className="mt-3 space-y-3">
            <label className="block">
              <span className="label">{s.placeName}</span>
              <input className="field mt-1 w-full text-[17px]" value={form.newPlaceName} maxLength={120}
                onChange={(e) => setForm({ newPlaceName: e.target.value })} />
            </label>
            <p className="text-[13px] text-muted">{s.newPlaceNote}</p>
          </div>
        )}
        {err("place")}

        {/* The exact spot, pinned on the satellite map: for any report (a new place opens it by itself). */}
        <div className="mt-4 rounded-card border border-rule bg-paper p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[15px] font-semibold">📍 {s.pinTitle}</span>
            {!(pinOpen || form.placeMode === "new") && (
              <button type="button" className="btn btn--sm btn--primary" onClick={() => setPinOpen(true)}>{s.openPin}</button>
            )}
          </div>
          {(pinOpen || form.placeMode === "new") && (
            <div className="mt-3 space-y-2">
              <p className="text-[13px] text-muted">{s.pinHelp}</p>
              <Suspense fallback={<div className="h-72 rounded-card bg-paper-2" />}>
                <PinMap label={s.pinTitle} satelliteLabel={s.satellite} streetLabel={s.street} gpsLabel={s.toMe}
                  center={form.pin ?? (gps ? { lat: gps.lat, lon: gps.lon } : chosen ? { lat: chosen.lat, lon: chosen.lon } : { lat: 28.4595, lon: 77.0266 })}
                  gps={gps ? { lat: gps.lat, lon: gps.lon } : null} pin={form.pin} onPin={(p) => setForm({ pin: p })} />
              </Suspense>
            </div>
          )}
          {form.pin && (
            <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[14px]">
              <span><b>{s.pinned}:</b> <span className="font-mono">{form.pin.lat.toFixed(6)}, {form.pin.lon.toFixed(6)}</span></span>
              {gps && <span className="text-muted">{s.pinFromYou(haversineM(gps.lat, gps.lon, form.pin.lat, form.pin.lon))}</span>}
              <button type="button" className="btn btn--sm" onClick={() => setForm({ pin: null })}>{s.clearPin}</button>
              {pinOpen && form.placeMode !== "new" && <button type="button" className="btn btn--sm" onClick={() => setPinOpen(false)}>{s.closePin}</button>}
            </div>
          )}
          {form.placeMode === "new" && err("pin")}
        </div>
        {check.distance !== null && check.distance > 300 && chosen && (
          <div className="mt-3 rounded-card border-2 border-accent-2 bg-saffron-soft p-3">
            <p className="text-[15px] font-semibold text-saffron-ink">{s.far(check.distance, chosen.name)}</p>
            <input className="field mt-2 w-full" placeholder={s.reason} value={form.distanceReason} maxLength={200}
              onChange={(e) => setForm({ distanceReason: e.target.value })} />
            {err("reason")}
          </div>
        )}
      </section>

      {/* 3. Water (asked before the photo, since it decides whether a photo is needed) */}
      <section className="mt-6">
        <h2 className="text-[19px] font-bold">{s.q3}</h2>
        <p className="mt-1 text-[14px] text-ink-2">{s.noMatters}</p>
        <div className="mt-3">
          <Choice label={s.q3} value={form.water === null ? null : form.water ? "yes" : "no"}
            onChange={(v) => setForm({ water: v === "yes", ...(v === "no" ? { depth: null, duration: null } : {}) })}
            options={[{ key: "yes", label: s.yes }, { key: "no", label: s.no }]} />
        </div>
        {err("water")}
      </section>

      {form.water && (
        <>
          <section className="mt-6">
            <h2 className="text-[19px] font-bold">{s.q4}</h2>
            <div className="mt-3">
              <Choice<Depth> label={s.q4} cols={4} value={form.depth} onChange={(d) => setForm({ depth: d })}
                options={(Object.keys(DEPTH_CM) as Depth[]).map((d) => ({ key: d, label: <><DepthIcon d={d} />{s.depth[d]}</> }))} />
            </div>
            {err("depth")}
          </section>
          <section className="mt-6">
            <h2 className="text-[19px] font-bold">{s.q5}</h2>
            <div className="mt-3">
              <Choice<Duration> label={s.q5} cols={4} value={form.duration} onChange={(d) => setForm({ duration: d })}
                options={(["lt1h", "1to3h", "gt3h", "unknown"] as Duration[]).map((d) => ({ key: d, label: s.dur[d] }))} />
            </div>
            {err("duration")}
          </section>
        </>
      )}

      {/* 2. Photo */}
      <section className="mt-6">
        <h2 className="text-[19px] font-bold">{s.q2} <span className="text-[14px] font-medium text-muted">({form.water ? s.photoNeeded : s.photoOptional})</span></h2>
        {form.photo ? (
          <div className="mt-3 flex items-start gap-3">
            <img src={`data:image/jpeg;base64,${form.photo.b64}`} alt="" className="h-28 w-28 rounded-card border border-rule object-cover" />
            <div className="text-[13px] text-ink-2">
              <p>{form.photo.width} × {form.photo.height}{form.photo.takenAt ? ` · ${fmtTime(new Date(form.photo.takenAt))}` : ""}</p>
              {check.warnings.includes("photo_old") && <p className="mt-1 font-semibold text-saffron-ink">{s.photoOld}</p>}
              <button type="button" className="btn btn--sm mt-2" onClick={() => setForm({ photo: null })}>{s.removePhoto}</button>
            </div>
          </div>
        ) : (
          <div className="mt-3 grid grid-cols-2 gap-2">
            {[{ cam: true, label: s.takePhoto }, { cam: false, label: s.upload }].map((o) => (
              <label key={String(o.cam)} className="flex min-h-[56px] cursor-pointer items-center justify-center rounded-card border-2 border-dashed border-accent px-3 text-[16px] font-semibold text-accent hover:bg-accent-soft">
                {o.cam ? "📷 " : "⬆ "}{o.label}
                <input type="file" accept="image/*" {...(o.cam ? { capture: "environment" } : {})} className="sr-only"
                  onChange={async (e) => {
                    const f = e.target.files?.[0];
                    if (f) setForm({ photo: await preparePhoto(f, o.cam) });
                    e.target.value = "";
                  }} />
              </label>
            ))}
          </div>
        )}
        <p className="mt-2 text-[12px] leading-snug text-muted">{s.privacy}</p>
        {err("photo")}
      </section>

      {/* 6, 7, 8 */}
      <section className="mt-6">
        <h2 className="text-[19px] font-bold">{s.q6}</h2>
        <div className="mt-3">
          <Choice label={s.q6} cols={3} value={form.drains} onChange={(v) => setForm({ drains: v })}
            options={[{ key: "yes", label: s.yes }, { key: "no", label: s.no }, { key: "cant_see", label: s.cantSee }]} />
        </div>
        {err("drains")}
      </section>
      <section className="mt-6">
        <h2 className="text-[19px] font-bold">{s.q7}</h2>
        <div className="mt-3">
          <Choice label={s.q7} cols={3} value={form.passable} onChange={(v) => setForm({ passable: v })}
            options={[{ key: "yes", label: s.yes }, { key: "slow", label: s.slow }, { key: "no", label: s.no }]} />
        </div>
        {err("passable")}
      </section>
      <section className="mt-6">
        <h2 className="text-[19px] font-bold">{s.q8}</h2>
        <textarea className="field mt-3 min-h-[88px] w-full text-[16px]" maxLength={500} placeholder={s.notePh}
          value={form.note} onChange={(e) => setForm({ note: e.target.value })} />
      </section>

      {status === "error" && serverMsg && <p role="alert" className="mt-4 rounded-card border-2 border-risk-red p-3 text-[15px] font-semibold text-risk-red">{serverMsg}</p>}
      <div className="mt-6">
        <button type="button" className="btn btn--primary btn--lg min-h-[60px] w-full text-[18px]" disabled={status === "sending"} onClick={submit}>
          {status === "sending" ? s.sending : s.send}
        </button>
        {shownErrors && check.errors.length > 0 && (
          <p className="mt-2 text-center text-[14px] font-semibold text-risk-red">{check.errors.map((k) => s.err[k]).join(" ")}</p>
        )}
      </div>
    </div>
  );
}
