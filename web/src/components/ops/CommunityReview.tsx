// The desk's community section: residents' latest reports, newest first, for MCG staff to check.
// "Mark as verified" after checking a report (the public site then shows it as verified);
// "Leave it" keeps it public as an unverified report and takes it off the to-review list;
// "Undo" puts it back. Accounts with 'community:review' can act (officers, admins and the public
// demo account), and it is saved for everyone. Only accounts with 'field:read' see the reporter's
// name and phone for follow-up; the server leaves them out for the demo.
import { useEffect, useMemo, useState } from "react";
import { can, useStaff } from "../../auth";
import { fmtIst } from "../../engine";
import { type Post, fetchRecentPosts, fetchStaffPosts, moderatePost, photoSrc } from "../../live/api";
import { setPlace } from "../../live/store";
import { McgTag, TextTabs } from "../ui";

const KIND: Record<Post["kind"], string> = { waterlogging: "Waterlogging", drain_blocked: "Blocked drain", road_blocked: "Road blocked", other: "Resident report" };
const DEPTH: Record<NonNullable<Post["depth"]>, string> = { ankle: "Ankle deep", knee: "Knee deep", waist: "Waist deep", vehicles_stuck: "Vehicles stuck" };
type Tab = "new" | "verified" | "left" | "all";

export default function CommunityReview({ onCount }: { onCount?: (n: number) => void }) {
  const staff = useStaff();
  const reviewer = can(staff, "community:review");
  const reader = can(staff, "field:read") || reviewer;      // the desk's feed, with review state
  const [posts, setPosts] = useState<Post[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("new");
  const [note, setNote] = useState<string | null>(null);

  const load = () => (reader ? fetchStaffPosts() : fetchRecentPosts(168))
    .then((p) => { setPosts(p); setErr(null); })
    .catch((e) => setErr(String(e.message ?? e)));
  useEffect(() => { load(); }, [reader]); // eslint-disable-line react-hooks/exhaustive-deps

  const fresh = (p: Post) => !p.review && p.status !== "hidden";
  const counts = useMemo(() => {
    const ps = posts ?? [];
    return { new: ps.filter(fresh).length, verified: ps.filter((p) => p.review === "verified").length,
      left: ps.filter((p) => p.review === "left").length, all: ps.length };
  }, [posts]);
  useEffect(() => { if (posts) onCount?.(counts.new); }, [posts, counts.new, onCount]);
  const shown = (posts ?? []).filter((p) => tab === "all" ? true : tab === "new" ? fresh(p) : p.review === tab);

  const act = async (p: Post, action: "verify" | "leave" | "reopen") => {
    const review = action === "verify" ? "verified" : action === "leave" ? "left" : null;
    const local = (q: Post): Post => ({ ...q, review, verified: review === "verified",
      reviewed_by: review ? staff?.username ?? null : null, reviewed_at: review ? new Date().toISOString() : null });
    setNote(null);
    setBusy(p.id);
    try {
      await moderatePost(p.id, action);
      setPosts((ps) => ps?.map((q) => (q.id === p.id ? local(q) : q)) ?? ps);
      setNote(action === "verify" ? "Marked as verified: the public site now shows it as verified."
        : action === "leave" ? "Left as an unverified report." : "Back on the to-review list.");
    } catch (e) {
      setNote(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  return (
    <section id="community-review" className="scroll-mt-24">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="h-sub">Community reports</h2>
          <p className="mt-1 text-[13.5px] text-muted">Residents' latest reports from the last 7 days, newest first. Check each one, then mark it as verified or leave it.</p>
        </div>
        <TextTabs label="Show" value={tab} onChange={setTab} options={[
          { key: "new", label: `To review (${counts.new})` }, { key: "verified", label: `Verified (${counts.verified})` },
          { key: "left", label: `Left (${counts.left})` }, { key: "all", label: `All (${counts.all})` }]} />
      </div>
      {!reviewer && staff && (
        <p className="mb-3 text-[13px] text-muted">Your role can read these reports; verifying needs an officer account.</p>
      )}
      {note && <p role="status" className="mb-3 text-[13px] font-semibold text-accent">{note}</p>}

      {err ? (
        <p className="rounded-card border border-rule bg-paper-2 px-4 py-4 text-sm text-ink">
          Couldn't load the reports: {err} <button type="button" className="btn btn--sm ml-2" onClick={load}>Try again</button>
        </p>
      ) : !posts ? (
        <div className="h-40 rounded-card bg-paper-2" aria-label="Loading" />
      ) : shown.length === 0 ? (
        <p className="rounded-card border border-rule bg-paper-2 px-4 py-4 text-sm text-muted">
          {tab === "new" ? "Nothing to review: every recent report has been checked." : "No reports here."}
        </p>
      ) : (
        <ul className="grid gap-3 xl:grid-cols-2">
          {shown.map((p) => (
            <li key={p.id} className={`grid grid-cols-[96px_minmax(0,1fr)] gap-3.5 rounded-card border bg-paper p-3 sm:grid-cols-[136px_minmax(0,1fr)] ${
              p.review === "verified" ? "border-accent/50" : p.status === "hidden" ? "border-dashed border-rule opacity-60" : "border-rule"}`}>
              <a href={photoSrc(p.photo_url)} target="_blank" rel="noreferrer" title="Open the full photo" className="block">
                <img src={photoSrc(p.photo_url)} alt={`${KIND[p.kind]}${p.place_name ? `, ${p.place_name}` : ""}`} loading="lazy"
                  className="aspect-square w-full rounded-inner bg-paper-3 object-cover" />
              </a>
              <div className="flex min-w-0 flex-col text-[14px]">
                <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <b>{KIND[p.kind]}</b>
                  {p.depth && <span className="rounded-full bg-accent-soft px-2 py-px text-[12px] font-semibold text-accent">{DEPTH[p.depth]}</span>}
                  {p.source === "mcg" && <McgTag />}
                  <ReviewPill p={p} />
                </p>
                {p.place_name && <p className="mt-1 font-semibold text-ink">{p.place_name}</p>}
                <p className="mt-1 whitespace-pre-line break-words text-ink-2">{p.note}</p>
                <p className="mt-1.5 text-[12.5px] text-muted">
                  {fmtIst(p.created_at)} IST · {p.contact_name || p.display_name}{p.posted_by ? ` (${p.posted_by})` : ""}
                  {p.contact_phone ? <> · <a className="underline" href={`tel:${p.contact_phone}`}>{p.contact_phone}</a></> : null}
                  {p.review && p.reviewed_at ? ` · ${p.review === "verified" ? "verified" : "left"}${p.reviewed_by ? ` by ${p.reviewed_by}` : ""}, ${fmtIst(p.reviewed_at)}` : ""}
                </p>
                <div className="mt-auto flex flex-wrap gap-2 pt-2.5">
                  {p.review ? (
                    <button type="button" className="btn btn--sm" disabled={busy === p.id || !reviewer} onClick={() => act(p, "reopen")}>Undo</button>
                  ) : (
                    <>
                      <button type="button" className="btn btn--sm btn--primary" disabled={busy === p.id || !reviewer || p.status === "hidden"}
                        onClick={() => act(p, "verify")}>Mark as verified</button>
                      <button type="button" className="btn btn--sm" disabled={busy === p.id || !reviewer} onClick={() => act(p, "leave")}>Leave it</button>
                    </>
                  )}
                  <button type="button" className="btn btn--sm ml-auto" onClick={() => {
                    setPlace({ name: p.place_name || KIND[p.kind], label: p.place_name || "", lat: p.lat, lon: p.lon, kind: "community", ref: p.id });
                    window.location.hash = "#/map";
                  }}>Show on map</button>
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function ReviewPill({ p }: { p: Post }) {
  if (p.status === "hidden") return <span className="ml-auto rounded-full bg-paper-3 px-2 py-px text-[12px] font-semibold text-muted">Hidden</span>;
  if (p.review === "verified") return <span className="ml-auto inline-flex items-center gap-1 rounded-full bg-accent px-2 py-px text-[12px] font-semibold text-accent-ink">✓ Verified</span>;
  if (p.review === "left") return <span className="ml-auto rounded-full bg-paper-3 px-2 py-px text-[12px] font-semibold text-ink-2">Left unverified</span>;
  return <span className="ml-auto rounded-full bg-saffron-soft px-2 py-px text-[12px] font-semibold text-saffron-ink">New</span>;
}
