// MCG desk, "Field reports" tab: newest first; approve with one tap, reject with a reason.
// Only approved, non-demo reports ever reach the training data (pipeline/export_field_reports.py).
import { useCallback, useEffect, useState } from "react";
import { ROLE_LABEL, can, useStaff } from "../auth";
import { LEVEL_BG } from "../risk";
import { TextTabs } from "../components/ui";
import { type FieldReport, fetchFieldLocations, fetchFieldReports, photoSrc, reviewFieldReport } from "./api";

type StatusTab = "pending" | "approved" | "rejected" | "all";

const DEPTH = { ankle: "ankle-deep", knee: "knee-deep", waist: "waist-deep", vehicles_stuck: "vehicles stuck" } as Record<string, string>;
const DUR = { lt1h: "under 1 h", "1to3h": "1 to 3 h", gt3h: "over 3 h", unknown: "don't know" } as Record<string, string>;
const fmt = (iso: string) => new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });

function Card({ r, names, allowed, onDone }: { r: FieldReport; names: Record<string, string>; allowed: boolean; onDone: (msg: string) => void }) {
  const [reason, setReason] = useState("");
  const [rejecting, setRejecting] = useState(false);
  const [addPlace, setAddPlace] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const decide = async (decision: "approve" | "reject") => {
    if (!allowed) { setError("Your role can read reports; approving or rejecting real ones needs an officer account."); return; }
    if (decision === "reject" && reason.trim().length < 3) { setError("A reason is needed to reject."); return; }
    setBusy(true);
    setError("");
    try {
      // The server records the signed-in username as the reviewer.
      const out = await reviewFieldReport(r.id, { decision, reviewer: "", note: reason.trim() || undefined,
        add_location: decision === "approve" && !!r.new_place_name && addPlace });
      onDone(decision === "approve" ? `Approved${out.added_location ? `; ${r.new_place_name} added to the places list` : ""}.` : "Rejected.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't save.");
    } finally {
      setBusy(false);
    }
  };
  const place = r.location_id ? names[r.location_id] ?? r.location_id : `New place: ${r.new_place_name}`;
  const src = photoSrc(r.photo_url);
  return (
    <li className={`grid grid-cols-[minmax(0,1fr)] gap-4 rounded-card border p-4 md:grid-cols-[180px_minmax(0,1fr)] ${r.is_demo ? "border-accent-2 bg-saffron-soft/40" : "border-rule bg-paper"}`}>
      <div>
        {src ? (
          <a href={src} target="_blank" rel="noreferrer"><img src={src} alt={`Photo from ${place}`} loading="lazy" className="h-[135px] w-full rounded-inner border border-rule object-cover md:w-[180px]" /></a>
        ) : <div className="flex h-[135px] items-center justify-center rounded-inner border border-dashed border-rule text-[13px] text-muted">No photo</div>}
      </div>
      <div className="min-w-0 space-y-2 text-[14px]">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[17px] font-bold text-ink">{place}</span>
          {r.is_demo && <span className="tag">Demo</span>}
          <span className={`status status--${r.status === "approved" ? "green" : r.status === "rejected" ? "red" : "amber"}`}>{r.status}</span>
          <span className="text-muted">{fmt(r.observed_at)} · crew {r.reporter_id}{r.zone ? ` · zone ${r.zone}` : ""}</span>
        </div>
        <p className="text-[15px] font-semibold text-accent">{r.forecast_vs_reality}</p>
        <p className="text-ink-2">
          <b>{r.water ? `Water: ${DEPTH[r.depth_class ?? ""] ?? "yes"}${r.duration_class ? `, ${DUR[r.duration_class]}` : ""}` : "No water"}</b>
          {" · "}drains blocked: {r.drains_blocked.replace("_", " ")} · cars: {r.passable}
        </p>
        <p className="text-muted">
          {r.distance_to_spot_m !== null ? `GPS ${Math.round(r.distance_to_spot_m)} m from the spot` : r.lat !== null ? "GPS position given" : "no GPS"}
          {r.distance_reason ? ` (reason: ${r.distance_reason})` : ""}
          {" · "}model rain {r.model_rain_1h_mm ?? "–"} mm in 1 h, {r.model_rain_3h_mm ?? "–"} mm in 3 h
          {r.alert_level && <> · Agrim level then: <span className={`ml-1 inline-block h-2 w-2 rounded-full ${LEVEL_BG[r.alert_level as "red" | "amber" | "green"]}`} /> {r.alert_level}</>}
        </p>
        {r.pin_lat !== null && r.pin_lon !== null && (
          <p className="text-ink-2">
            📍 Pinned spot: <span className="font-mono">{r.pin_lat.toFixed(6)}, {r.pin_lon.toFixed(6)}</span>{" "}
            <a className="link" target="_blank" rel="noreferrer"
              href={`https://www.openstreetmap.org/?mlat=${r.pin_lat}&mlon=${r.pin_lon}#map=18/${r.pin_lat}/${r.pin_lon}`}>check on a map</a>
          </p>
        )}
        {r.note && <p className="rounded-inner bg-paper-2 px-3 py-2 text-ink">“{r.note}”</p>}
        {r.status !== "pending" && (
          <p className="text-muted">{r.status} by {r.reviewed_by}{r.review_note ? `: ${r.review_note}` : ""}</p>
        )}
        {r.status === "pending" && (
          <div className="flex flex-wrap items-center gap-2 pt-1">
            {r.new_place_name && (
              <label className="flex items-center gap-2 text-[13px]">
                <input type="checkbox" className="check" checked={addPlace} onChange={(e) => setAddPlace(e.target.checked)} />
                Also add “{r.new_place_name}” to the places list (at the {r.pin_lat !== null ? "pinned spot" : "reported GPS"})
              </label>
            )}
            <button type="button" className="btn btn--primary btn--sm" disabled={busy} onClick={() => decide("approve")}>Approve</button>
            {!rejecting ? (
              <button type="button" className="btn btn--sm" disabled={busy} onClick={() => setRejecting(true)}>Reject…</button>
            ) : (
              <>
                <input className="field min-w-[16rem] flex-1" placeholder="Reason (required)" value={reason} maxLength={300}
                  onChange={(e) => setReason(e.target.value)} autoFocus />
                <button type="button" className="btn btn--sm" disabled={busy} onClick={() => decide("reject")}>Reject</button>
              </>
            )}
          </div>
        )}
        {error && <p className="font-semibold text-risk-red" role="alert">{error}</p>}
      </div>
    </li>
  );
}

export default function FieldReviewTab() {
  const [names, setNames] = useState<Record<string, string>>({});
  useEffect(() => {
    fetchFieldLocations().then((r) => setNames(Object.fromEntries(r.locations.map((x) => [x.location_id, x.name])))).catch(() => {});
  }, []);
  const [tab, setTab] = useState<StatusTab>("pending");
  const [reports, setReports] = useState<FieldReport[] | null>(null);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const staff = useStaff();
  const canReview = can(staff, "field:review"), canDemo = can(staff, "dashboard:view");
  const load = useCallback(() => {
    fetchFieldReports(tab).then((r) => { setReports(r.reports); setCounts(r.counts); setError(""); })
      .catch((e) => { setReports([]); setError(e instanceof Error ? e.message : "Couldn't load field reports."); });
  }, [tab]);
  useEffect(load, [load]);
  const pending = (counts.pending ?? 0) + (counts.pending_demo ?? 0);
  return (
    <div className="mx-auto max-w-[1360px] px-4 pb-20 pt-6 md:px-10">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="h-page">Field reports</h1>
          <p className="mt-2 max-w-[72ch] text-[15px] text-ink-2">
            Checks filed by crews from the spot. Approving one makes it a training label; demo reports never are.
            {staff && <> Signed in as <b>{staff.username}</b> · {ROLE_LABEL[staff.role]}.</>}
            {!canReview && <> Your role can read reports and practise on demo ones; approving real reports needs an officer account.</>}
          </p>
        </div>
        <TextTabs label="Status" value={tab} onChange={setTab}
          options={[{ key: "pending" as const, label: `Pending${pending ? ` (${pending})` : ""}` }, { key: "approved" as const, label: "Approved" },
            { key: "rejected" as const, label: "Rejected" }, { key: "all" as const, label: "All" }]} />
      </div>
      {message && <p role="status" className="mt-4 font-semibold text-risk-green">{message}</p>}
      {error && <p role="alert" className="mt-4 font-semibold text-risk-red">{error}</p>}
      {reports === null ? <p className="mt-8 text-muted">Loading…</p> : reports.length === 0 && !error ? (
        <p className="mt-8 text-muted">No {tab === "all" ? "" : `${tab} `}field reports.</p>
      ) : (
        <ul className="m-0 mt-6 list-none space-y-3 p-0">
          {reports.map((r) => <Card key={r.id} r={r} names={names} allowed={r.is_demo ? canDemo : canReview} onDone={(m) => { setMessage(m); load(); }} />)}
        </ul>
      )}
    </div>
  );
}
