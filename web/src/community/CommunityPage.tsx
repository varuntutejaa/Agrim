// Community: residents report waterlogging (photo, place, what's happening) and see each
// other's reports. Posts appear at once, marked "unverified resident report"; MCG staff can
// hide wrong or abusive ones. Phone numbers are never shown; names only if the person agrees.
import { lazy, Suspense, useCallback, useEffect, useState } from "react";
import { can, useStaff } from "../auth";
import PlaceSearch from "../components/PlaceSearch";
import { preparePhoto } from "../field/photo";
import type { Lang } from "../i18n";
import { McgTag } from "../components/ui";
import { type NewPost, type Post, fetchMcgContact, fetchPosts, fetchStaffPosts, moderatePost, photoSrc, sendPost } from "../live/api";
import { nameOf } from "../live/places";
import { type Place, setPlace } from "../live/store";
import { SIM_LABEL, setSim, simNow, useSim } from "../sim";

const PinMap = lazy(() => import("../field/PinMap"));

type Kind = Post["kind"];
type Depth = NonNullable<Post["depth"]>;
type Loc = { lat: number; lon: number; acc: number | null; source: Post["location_source"]; name: string | null };

const T = {
  en: {
    title: "Community reports", lead: "Share waterlogging near you or see what other residents have reported.",
    form: "Report waterlogging", you: "Your details", name: "Your name", phone: "Phone (optional)", phoneNote: "Kept private: only MCG staff see it, to follow up.",
    showName: "Show my first name with the post (otherwise it says \"Resident\")", photo: "Photo of the spot", photoNeed: "Add a clear photo of the waterlogging.",
    take: "Take a photo", upload: "Upload a photo", remove: "Remove photo", where: "Where is it?", gps: "Use my location", gpsBusy: "Finding you…",
    gpsDenied: "Location permission was refused. Search or pick on the map instead.", search: "Search a place", pick: "Pick on the map", photoGps: "Use the photo's location",
    chosen: "Location", accuracy: (m: number) => `±${Math.round(m)} m`, what: "What's happening?",
    kinds: { waterlogging: "Waterlogging", drain_blocked: "Blocked drain", road_blocked: "Road blocked", other: "Something else" } as Record<Kind, string>,
    depth: "How deep?", depths: { ankle: "Ankle", knee: "Knee", waist: "Waist", vehicles_stuck: "Vehicles stuck" } as Record<Depth, string>,
    note: "Note: what's happening and the exact spot", notePh: "e.g. Knee-deep water in the left lane under the flyover, near the petrol pump. Cars are turning back.",
    noNumbers: "No phone numbers in the note.", consent: "I agree that my photo, note and the place are posted publicly.",
    send: "Post report", sending: "Posting…", sent: "Thank you. Your report is posted below.",
    asMcg: "Posting as MCG", sentMcg: "Posted as MCG and marked verified. It is shown below.",
    asMcgNote: (u: string) => `Signed in as ${u}. This report is tagged “Posted by MCG”, filed under MCG's name and phone, and shows as verified at once.`,
    phoneUnset: "Not set on the server yet", mcgPhone: "Phone",
    missing: { name: "Enter your name.", photo: "Add a photo.", loc: "Set the location.", note: "Write a short note (at least 5 letters).", consent: "Tick the agreement." } as Record<string, string>,
    feed: "Latest reports", feedNote: "Reports from residents. Unverified unless marked as verified by MCG staff.", verified: "✓ Verified by MCG", loading: "Loading reports…", feedError: "Couldn't load reports.", retry: "Try again", empty: "No recent reports.",
    showMap: "Show on map", hide: "Hide", unhide: "Show again", hidden: "Hidden by MCG staff", staffView: "Staff view: contact details are visible to you only.",
    privacy: "Photos are posted without hidden location data. Don't photograph faces or number plates up close.",
    simEmpty: (d: string) => `No reports on or before ${d} (simulator on).`,
    simNoPost: (d: string) => `The simulator is on (${d}). A real report is posted with today's date, so switch the simulator off first.`,
    simBack: "Back to today",
  },
  hi: {
    title: "निवासियों की रिपोर्ट", lead: "अपने पास के जलभराव की रिपोर्ट करें या दूसरे निवासियों की रिपोर्ट देखें।",
    form: "जलभराव की रिपोर्ट करें", you: "आपकी जानकारी", name: "आपका नाम", phone: "फ़ोन (वैकल्पिक)", phoneNote: "निजी रहेगा: सिर्फ़ MCG स्टाफ़ देखेगा, संपर्क के लिए।",
    showName: "पोस्ट के साथ मेरा पहला नाम दिखाएँ (वरना \"निवासी\" लिखा होगा)", photo: "जगह की फ़ोटो", photoNeed: "फ़ोटो ज़रूरी है: इससे पता चलता है क्या हो रहा है।",
    take: "फ़ोटो लें", upload: "फ़ोटो अपलोड करें", remove: "फ़ोटो हटाएँ", where: "यह कहाँ है?", gps: "मेरी लाइव लोकेशन", gpsBusy: "आपको ढूँढ रहे हैं…",
    gpsDenied: "लोकेशन की अनुमति नहीं मिली। खोजें या नक्शे पर चुनें।", search: "जगह खोजें", pick: "नक्शे पर चुनें", photoGps: "फ़ोटो की लोकेशन लें",
    chosen: "लोकेशन", accuracy: (m: number) => `±${Math.round(m)} मी.`, what: "क्या हो रहा है?",
    kinds: { waterlogging: "जलभराव", drain_blocked: "नाला बंद", road_blocked: "सड़क बंद", other: "कुछ और" } as Record<Kind, string>,
    depth: "कितना गहरा?", depths: { ankle: "टखने तक", knee: "घुटने तक", waist: "कमर तक", vehicles_stuck: "गाड़ियाँ फँसीं" } as Record<Depth, string>,
    note: "नोट: क्या हो रहा है और सटीक जगह", notePh: "जैसे: फ़्लाईओवर के नीचे बाईं लेन में घुटने तक पानी, पेट्रोल पंप के पास। गाड़ियाँ वापस मुड़ रही हैं।",
    noNumbers: "नोट में फ़ोन नंबर न लिखें।", consent: "मैं सहमत हूँ कि मेरी फ़ोटो, नोट और जगह सार्वजनिक रूप से दिखेंगे।",
    send: "रिपोर्ट पोस्ट करें", sending: "पोस्ट हो रही है…", sent: "धन्यवाद। आपकी रिपोर्ट नीचे दिख रही है।",
    asMcg: "MCG के नाम से पोस्ट", sentMcg: "MCG के नाम से पोस्ट हुई और जाँची गई चिह्नित हुई। नीचे दिख रही है।",
    asMcgNote: (u: string) => `${u} के रूप में साइन इन। यह रिपोर्ट “MCG द्वारा पोस्ट” टैग के साथ, MCG के नाम और फ़ोन पर दर्ज होगी और तुरंत जाँची गई दिखेगी।`,
    phoneUnset: "सर्वर पर अभी सेट नहीं", mcgPhone: "फ़ोन",
    missing: { name: "अपना नाम लिखें।", photo: "फ़ोटो जोड़ें।", loc: "लोकेशन चुनें।", note: "छोटा नोट लिखें (कम से कम 5 अक्षर)।", consent: "सहमति पर टिक करें।" } as Record<string, string>,
    feed: "ताज़ा रिपोर्ट", feedNote: "निवासियों की रिपोर्ट। जब तक MCG स्टाफ़ जाँच कर चिह्नित न करे, बिना जाँची।", verified: "✓ MCG द्वारा जाँची गई", loading: "रिपोर्ट लोड हो रही हैं…", feedError: "रिपोर्ट लोड नहीं हो सकीं।", retry: "फिर कोशिश करें", empty: "हाल की कोई रिपोर्ट नहीं।",
    showMap: "नक्शे पर देखें", hide: "छिपाएँ", unhide: "फिर दिखाएँ", hidden: "MCG स्टाफ़ ने छिपाया", staffView: "स्टाफ़ दृश्य: संपर्क जानकारी सिर्फ़ आपको दिखती है।",
    privacy: "फ़ोटो बिना छिपी लोकेशन जानकारी के पोस्ट होती हैं। चेहरे या नंबर प्लेट की नज़दीकी फ़ोटो न लें।",
    simEmpty: (d: string) => `${d} या उससे पहले की कोई रिपोर्ट नहीं (सिम्युलेटर चालू)।`,
    simNoPost: (d: string) => `सिम्युलेटर चालू है (${d})। असली रिपोर्ट आज की तारीख़ से पोस्ट होती है, इसलिए पहले सिम्युलेटर बंद करें।`,
    simBack: "आज पर लौटें",
  },
};

const fmtIst = (iso: string) => new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
const newId = () => `c-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;

export default function CommunityPage({ lang, openMap }: { lang: Lang; openMap: () => void }) {
  const s = T[lang];
  const staff = useStaff();
  const isStaff = can(staff, "field:read");
  const [posts, setPosts] = useState<Post[]>([]);
  const [feedErr, setFeedErr] = useState<string | null>(null);
  const [feedLoading, setFeedLoading] = useState(true);

  const sim = useSim();
  const load = useCallback(() => {
    return (isStaff ? fetchStaffPosts() : fetchPosts(168))
      // Simulator: only reports from on or before the simulator's day.
      .then((p) => { setPosts(sim ? p.filter((x) => new Date(x.created_at).getTime() <= simNow().getTime()) : p); setFeedErr(null); })
      .catch(() => setFeedErr(s.feedError))
      .finally(() => setFeedLoading(false));
  }, [isStaff, sim, s.feedError]);
  useEffect(() => { load(); const t = setInterval(load, 60_000); return () => clearInterval(t); }, [load]);

  return (
    <div className="mx-auto max-w-[1280px] px-5 pt-8 sm:px-8 md:pt-12">
      <h1 className="text-[clamp(1.8rem,3vw,2.5rem)] font-bold text-ink">{s.title}</h1>
      <p className="mt-1 max-w-[70ch] text-[15px] text-ink-2">{s.lead}</p>
      <div className="mt-6 grid grid-cols-[minmax(0,1fr)] gap-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <ReportForm lang={lang} onPosted={(p) => setPosts((all) => [p, ...all.filter((x) => x.id !== p.id)])} />
        <section aria-labelledby="feed-title" className="min-w-0 self-start rounded-card border border-rule bg-paper p-5 shadow-sm">
          <h2 id="feed-title" className="text-[20px] font-bold">{s.feed}</h2>
          <p className="text-[13px] text-muted">{s.feedNote}</p>
          {isStaff && <p className="mt-1 text-[12.5px] font-semibold text-saffron-ink">{s.staffView}</p>}
          {feedErr && <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <p role="alert" className="text-sm text-risk-red">{feedErr}</p>
            <button type="button" className="btn btn--sm" onClick={load}>{s.retry}</button>
          </div>}
          {feedLoading && <p role="status" className="mt-4 text-sm text-muted">{s.loading}</p>}
          {!feedLoading && !feedErr && posts.length === 0 && <p className="mt-4 rounded-card border border-dashed border-rule p-6 text-center text-[15px] text-muted">{sim ? s.simEmpty(SIM_LABEL[lang]) : s.empty}</p>}
          <ul className="mt-4 space-y-4">
            {posts.map((p) => (
              <li key={p.id} className={`grid grid-cols-[80px_minmax(0,1fr)] gap-3 sm:grid-cols-[120px_minmax(0,1fr)] rounded-card border p-3 ${p.status === "hidden" ? "border-dashed border-rule opacity-60" : "border-rule bg-paper"}`}>
                <a href={photoSrc(p.photo_url)} target="_blank" rel="noreferrer">
                  <img src={photoSrc(p.photo_url)} alt={`${s.kinds[p.kind]}, ${p.place_name ?? ""}`} loading="lazy" className="h-[84px] w-full rounded-inner object-cover sm:h-[110px]" />
                </a>
                <div className="min-w-0 text-[14px]">
                  <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                    <b>{s.kinds[p.kind]}</b>{p.depth && <span className="rounded-full bg-accent-soft px-2 text-[12px] font-semibold text-accent">{s.depths[p.depth]}</span>}
                    {p.source === "mcg" && <McgTag lang={lang} />}
                    {p.verified && <span className="rounded-full bg-accent px-2 text-[12px] font-semibold text-accent-ink">{s.verified}</span>}
                    <span className="text-[12px] text-muted">· {fmtIst(p.created_at)} · {p.display_name}</span>
                  </p>
                  <p className="mt-1">{p.note}</p>
                  {p.place_name && <p className="mt-0.5 text-[12.5px] text-ink-2">📍 {p.place_name}</p>}
                  {p.status === "hidden" && <p className="text-[12px] font-semibold text-risk-red">{s.hidden}</p>}
                  {isStaff && (p.contact_name || p.contact_phone) && (
                    <p className="mt-1 text-[12px] text-saffron-ink">{p.contact_name}{p.contact_phone ? ` · ${p.contact_phone}` : ""}</p>
                  )}
                  <div className="mt-2 flex flex-wrap gap-2">
                    <button type="button" className="btn btn--sm" onClick={() => {
                      const place: Place = { name: p.place_name || s.kinds[p.kind], label: p.place_name || "", lat: p.lat, lon: p.lon, kind: "community", ref: p.id };
                      setPlace(place); openMap();
                    }}>{s.showMap}</button>
                    {can(staff, "field:review") && (
                      <button type="button" className="btn btn--sm" onClick={() => moderatePost(p.id, p.status === "hidden" ? "unhide" : "hide").then(load).catch((e) => setFeedErr(String(e.message ?? e)))}>
                        {p.status === "hidden" ? s.unhide : s.hide}
                      </button>
                    )}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}

function ReportForm({ lang, onPosted }: { lang: Lang; onPosted: (p: Post) => void }) {
  const s = T[lang];
  const sim = useSim();
  const staff = useStaff();
  // Staff who may verify reports post as MCG: preset name and phone, tagged, verified at once.
  const asMcg = can(staff, "community:review");
  const [mcg, setMcg] = useState<{ name: string; phone: string | null } | null>(null);
  useEffect(() => {
    if (!asMcg) { setMcg(null); return; }
    fetchMcgContact().then(setMcg).catch(() => setMcg(null));
  }, [asMcg]);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [showName, setShowName] = useState(false);
  const [photo, setPhoto] = useState<{ b64: string; lat: number | null; lon: number | null } | null>(null);
  const [loc, setLoc] = useState<Loc | null>(null);
  const [mode, setMode] = useState<"none" | "search" | "map">("none");
  const [gpsState, setGpsState] = useState<"idle" | "busy" | "denied">("idle");
  const [kind, setKind] = useState<Kind>("waterlogging");
  const [depth, setDepth] = useState<Depth | null>(null);
  const [note, setNote] = useState("");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [clientId, setClientId] = useState(newId);

  const named = async (lat: number, lon: number, acc: number | null, source: Loc["source"]) => {
    setLoc({ lat, lon, acc, source, name: null });
    const n = await nameOf(lat, lon);
    setLoc((l) => (l && l.lat === lat && l.lon === lon ? { ...l, name: n } : l));
  };
  const useGps = () => {
    if (!navigator.geolocation) { setGpsState("denied"); return; }
    setGpsState("busy");
    navigator.geolocation.getCurrentPosition(
      (p) => { setGpsState("idle"); setMode("none"); named(p.coords.latitude, p.coords.longitude, p.coords.accuracy, "gps"); },
      () => setGpsState("denied"), { enableHighAccuracy: true, timeout: 15_000 });
  };

  const missing = [!asMcg && !name.trim() && "name", !photo && "photo", !loc && "loc", note.trim().length < 5 && "note", !consent && "consent"].filter(Boolean) as string[];
  const submit = async () => {
    if (missing.length) { setMsg({ ok: false, text: missing.map((k) => s.missing[k]).join(" ") }); return; }
    setBusy(true); setMsg(null);
    const body: NewPost = {
      client_id: clientId, consent,
      // For MCG the server files it under MCG's preset contact whatever is sent here.
      contact_name: asMcg ? (mcg?.name ?? "MCG Gurugram") : name.trim(), contact_phone: asMcg ? null : phone.trim() || null,
      show_name: asMcg ? false : showName,
      lat: loc!.lat, lon: loc!.lon, accuracy_m: loc!.acc, location_source: loc!.source, place_name: loc!.name,
      kind, depth: kind === "waterlogging" ? depth : null, note: note.trim(), photo_b64: photo!.b64,
    };
    try {
      const p = await sendPost(body);
      onPosted(p);
      setMsg({ ok: true, text: p.source === "mcg" ? s.sentMcg : s.sent });
      setPhoto(null); setNote(""); setDepth(null); setConsent(false); setLoc(null); setClientId(newId());
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  };

  const chip = (on: boolean) => `rounded-full border-2 px-3 py-1.5 text-[13.5px] font-semibold ${on ? "border-accent bg-accent text-accent-ink" : "border-rule bg-paper hover:border-accent"}`;
  return (
    <section aria-labelledby="report-title" className="rounded-card border border-rule bg-paper p-5 shadow-sm">
      <h2 id="report-title" className="text-[20px] font-bold text-accent">{s.form}</h2>

      <fieldset className="mt-5">
        <legend className="text-[14px] font-bold">{s.photo}</legend>
        {photo ? (
          <div className="mt-2 flex items-start gap-3">
            <img src={`data:image/jpeg;base64,${photo.b64}`} alt="" className="h-24 w-32 rounded-inner object-cover" />
            <button type="button" className="btn btn--sm" onClick={() => setPhoto(null)}>{s.remove}</button>
          </div>
        ) : (
          <>
            <p className="mt-1 text-[12.5px] text-ink-2">{s.photoNeed}</p>
            <div className="mt-2 grid grid-cols-2 gap-2">
              {[{ cam: true, label: s.take }, { cam: false, label: s.upload }].map((o) => (
                <label key={String(o.cam)} className="relative flex min-h-[48px] cursor-pointer items-center justify-center rounded-card border-2 border-dashed border-accent px-3 text-[14px] font-semibold text-accent hover:bg-accent-soft">
                  {o.cam ? "📷 " : "⬆ "}{o.label}
                  <input type="file" accept="image/*" {...(o.cam ? { capture: "environment" } : {})} className="sr-only"
                    onChange={async (e) => { const f = e.target.files?.[0]; if (f) { const p = await preparePhoto(f, o.cam); setPhoto({ b64: p.b64, lat: p.lat, lon: p.lon }); } e.target.value = ""; }} />
                </label>
              ))}
            </div>
          </>
        )}
        <p className="mt-1.5 text-[11.5px] text-muted">{s.privacy}</p>
      </fieldset>

      <fieldset className="mt-5">
        <legend className="text-[14px] font-bold">{s.where}</legend>
        <div className="mt-2 flex flex-wrap gap-2">
          <button type="button" className={chip(loc?.source === "gps")} onClick={useGps}>{gpsState === "busy" ? s.gpsBusy : `📍 ${s.gps}`}</button>
          <button type="button" className={chip(mode === "search")} onClick={() => setMode(mode === "search" ? "none" : "search")}>🔎 {s.search}</button>
          <button type="button" className={chip(mode === "map")} onClick={() => setMode(mode === "map" ? "none" : "map")}>🗺 {s.pick}</button>
          {photo?.lat != null && photo?.lon != null && (
            <button type="button" className={chip(loc?.source === "photo")} onClick={() => named(photo.lat!, photo.lon!, null, "photo")}>🖼 {s.photoGps}</button>
          )}
        </div>
        {gpsState === "denied" && <p className="mt-1.5 text-[12.5px] text-risk-red">{s.gpsDenied}</p>}
        {mode === "search" && (
          <div className="mt-2">
            <PlaceSearch lang={lang} approximate={false} autoFocus onPicked={(place) => {
              setLoc({ lat: place.lat, lon: place.lon, acc: null, source: "search", name: place.name });
              setMode("none");
            }} />
          </div>
        )}
        {mode === "map" && (
          <div className="mt-2">
            <Suspense fallback={<div className="h-64 rounded-card bg-paper-2" />}>
              <PinMap label={s.pick} satelliteLabel="Satellite" streetLabel="Street" gpsLabel={s.gps}
                center={loc ? { lat: loc.lat, lon: loc.lon } : { lat: 28.4595, lon: 77.0266 }} gps={null}
                pin={loc ? { lat: loc.lat, lon: loc.lon } : null} onPin={(p) => named(p.lat, p.lon, null, "map")} />
            </Suspense>
          </div>
        )}
        {loc && (
          <p className="mt-2 rounded-inner bg-paper-2 px-3 py-2 text-[13px]">
            <b>{s.chosen}:</b> {loc.name ?? "…"} <span className="font-mono text-[12px] text-muted">({loc.lat.toFixed(5)}, {loc.lon.toFixed(5)}{loc.acc ? ` ${s.accuracy(loc.acc)}` : ""})</span>
          </p>
        )}
      </fieldset>

      <fieldset className="mt-5">
        <legend className="text-[14px] font-bold">{s.what}</legend>
        <div className="mt-2 flex flex-wrap gap-2">
          {(Object.keys(s.kinds) as Kind[]).map((k) => <button key={k} type="button" className={chip(kind === k)} onClick={() => setKind(k)}>{s.kinds[k]}</button>)}
        </div>
        {kind === "waterlogging" && (
          <div className="mt-3">
            <span className="label">{s.depth}</span>
            <div className="mt-1 flex flex-wrap gap-2">
              {(Object.keys(s.depths) as Depth[]).map((d) => <button key={d} type="button" className={chip(depth === d)} onClick={() => setDepth(depth === d ? null : d)}>{s.depths[d]}</button>)}
            </div>
          </div>
        )}
        <label className="mt-3 block"><span className="label">{s.note}</span>
          <textarea className="field mt-1 min-h-[88px] w-full py-2 text-[14px]" value={note} maxLength={500} placeholder={s.notePh} onChange={(e) => setNote(e.target.value)} />
        </label>
        <p className="text-[11.5px] text-muted">{s.noNumbers} {note.length}/500</p>
      </fieldset>

      {asMcg ? (
      <fieldset className="mt-5 rounded-inner border-2 border-accent-2 bg-saffron-soft p-3">
        <legend className="flex items-center gap-2 px-1 text-[14px] font-bold">{s.asMcg} <McgTag lang={lang} /></legend>
        <div className="grid gap-3 sm:grid-cols-2">
          <label><span className="label">{s.name}</span>
            <input className="field mt-1 w-full bg-paper-2" value={mcg?.name ?? "MCG Gurugram"} readOnly /></label>
          <label><span className="label">{s.mcgPhone}</span>
            <input className="field mt-1 w-full bg-paper-2" value={mcg ? mcg.phone ?? s.phoneUnset : "…"} readOnly /></label>
        </div>
        <p className="mt-2 text-[12.5px] text-ink-2">{s.asMcgNote(staff!.username)}</p>
      </fieldset>
      ) : (
      <fieldset className="mt-5">
        <legend className="text-[14px] font-bold">{s.you}</legend>
        <div className="mt-2 grid gap-3 sm:grid-cols-2">
          <label><span className="label">{s.name}</span>
            <input className="field mt-1 w-full" value={name} onChange={(e) => setName(e.target.value)} maxLength={60} autoComplete="name" /></label>
          <label><span className="label">{s.phone}</span>
            <input className="field mt-1 w-full" value={phone} onChange={(e) => setPhone(e.target.value)} maxLength={16} inputMode="tel" autoComplete="tel" /></label>
        </div>
        <p className="mt-1 text-[12px] text-muted">{s.phoneNote}</p>
        <label className="mt-2 flex items-center gap-2 text-[13.5px]"><input type="checkbox" className="check" checked={showName} onChange={(e) => setShowName(e.target.checked)} />{s.showName}</label>
      </fieldset>
      )}

      <label className="mt-4 flex items-start gap-2 text-[13.5px] font-semibold">
        <input type="checkbox" className="check mt-0.5" checked={consent} onChange={(e) => setConsent(e.target.checked)} />{s.consent}
      </label>
      {msg && <p role={msg.ok ? "status" : "alert"} className={`mt-3 rounded-inner border-2 px-3 py-2 text-[14px] font-semibold ${msg.ok ? "border-risk-green text-risk-green" : "border-risk-red text-risk-red"}`}>{msg.text}</p>}
      {sim && (
        <p className="mt-3 rounded-inner border-2 border-accent-2 bg-saffron-soft px-3 py-2 text-[13.5px] font-semibold text-saffron-ink">
          {s.simNoPost(SIM_LABEL[lang])}{" "}
          <button type="button" className="underline" onClick={() => setSim(false)}>{s.simBack}</button>
        </p>
      )}
      <button type="button" className="btn btn--primary btn--lg mt-4 w-full" disabled={busy || sim} onClick={submit}>{busy ? s.sending : s.send}</button>
    </section>
  );
}
