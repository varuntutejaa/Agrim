// Agrim: several views, each with its own address (#/map ...). Flood risk everywhere comes from one
// source, the MCG risk engine (engine.ts): live on forecast rain, or in simulator mode a historical
// storm replay on the rain recorded then.
//   Home       what Agrim is, today's risk summary, and where to go
//   Map        MCG's waterlogging points coloured by the engine, residents' reports, your location,
//              place search with live weather, and routes with the engine's levels on them
//   Community  residents report waterlogging (photo, place, note) and see each other's reports
//   About      team, how risk is worked out, data & assumptions, sensors, sources
// MCG staff only ("Staff sign in" at the top right; api/auth.py decides what each role may do):
//   MCG desk   orders from the engine's levels, SOP checklist, citizen alerts, field reports
//   Field      the crew's field flood report
//   Login      sign in with municipal credentials or open a public demo workspace
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { fmtIst, useEngine } from "./engine";
import { SIM_LABEL, setSim } from "./sim";
import { ROLE_LABEL, can, refreshStaff, signOut, useStaff } from "./auth";
import AboutSection from "./components/about/AboutSection";
import FieldReportPage from "./field/FieldReportPage";
import FieldReviewTab from "./field/FieldReviewTab";
import { type RainStatus, fetchRainStatus } from "./field/api";
import type { Trigger } from "./field/logic";
import { fieldText } from "./field/strings";
import type { MapOpen } from "./components/LandingPage";
import SiteFooter from "./components/SiteFooter";
import LandingPage from "./components/LandingPage";
import Masthead, { staffViews } from "./components/Masthead";
import StaffLogin from "./components/StaffLogin";
import SathiChat from "./components/SathiChat";
import CommunityPage from "./community/CommunityPage";
import OpsDesk from "./components/OpsDesk";
import ServerBanner from "./components/ServerBanner";
import { TextTabs } from "./components/ui";
import { type Lang, savedLang, saveLang } from "./i18n";
import { pointHref, useRoute } from "./route";
import { useServerState } from "./server";
import { useTextZoom } from "./textZoom";
import { setPlace } from "./live/store";
import type { AboutTab, View } from "./types";

// The map (MapLibre) is most of the code, so it loads as its own file: Home, About and
// the desk open without it, and it is fetched in the background a moment later.
const loadMap = () => import("./live/LiveMap");
const LiveMap = lazy(loadMap);
const SpotDetail = lazy(() => import("./live/SpotDetail"));
const CollectionPage = lazy(() => import("./collection/CollectionPage"));

export default function App() {
  const [route, go] = useRoute();
  const view = route.view;

  // Hindi applies to the public views (home, map) and the masthead; officer tools stay in English.
  const [langChoice, setLangChoice] = useState<Lang>(savedLang);
  const lang: Lang = view === "about" || view === "ops" || view === "field-collection" ? "en" : langChoice;
  const onLang = (l: Lang) => {
    setLangChoice(l);
    saveLang(l);
  };
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  // MCG staff: who is signed in (null for the public). Re-checked with the server on load.
  const staff = useStaff();
  const [zoom, setZoom] = useTextZoom();
  useEffect(() => { refreshStaff(); }, []);
  // Officers start at the desk. The public demo opens its practice workspace.
  useEffect(() => {
    if (view === "login" && staff) go(staff.demo && can(staff, "collection:demo") ? "field-collection" : staffViews(staff)[0] ?? "home");
  }, [view, staff]); // eslint-disable-line react-hooks/exhaustive-deps
  // Field Flood Reports: rain trigger (checked every 10 minutes), which form trigger, which desk tab.
  const [rainStatus, setRainStatus] = useState<RainStatus | null>(null);
  const [fieldTrigger, setFieldTrigger] = useState<Trigger>("manual");
  const [deskTab, setDeskTab] = useState<"ops" | "field">("ops");
  const pageScroll = useRef<HTMLDivElement>(null);
  useEffect(() => { pageScroll.current?.scrollTo(0, 0); }, [view, route.tab, route.pointId]);
  useEffect(() => {
    const check = () => fetchRainStatus().then(setRainStatus).catch(() => {});
    check();
    const t = setInterval(check, 10 * 60_000);
    return () => clearInterval(t);
  }, []);

  // The Map page: an MCG point picked on the home page opens selected.
  const [mapFocus, setMapFocus] = useState<MapOpen>({});

  // The MCG risk engine's view: live, or in simulator mode the replay of SIM_DATE (sim.ts).
  const engine = useEngine();
  const { view: riskView, sim } = engine;
  const shownSim = view === "spot" ? route.replay ?? sim : sim;
  useEffect(() => {
    if (view === "forecast" && route.pointId && route.replay !== undefined) setSim(route.replay);
  }, [view, route.pointId, route.replay]);
  const server = useServerState();
  useEffect(() => {
    const timer = setTimeout(() => { loadMap().catch(() => {}); }, 1500);
    return () => clearTimeout(timer);
  }, []);

  // Live risk that can't be used (no forecast, or too old) shows as "Risk unavailable", never as current.
  const unavailable = !shownSim && (!!engine.error || (riskView !== null && !riskView.available));
  const updated = shownSim ? SIM_LABEL[langChoice] : riskView?.available && riskView.issued_at
    ? fmtIst(riskView.issued_at).replace(/^\w+, /, "") + " IST" : undefined;
  const goTo = (v: View, tab?: AboutTab) => {
    if (v === "forecast") setMapFocus({});
    go(v, tab);
  };
  // From the home page: open the Map, with an MCG point selected if one was picked.
  const openMap = (o: MapOpen) => {
    if (o.trip) setPlace(null);
    setMapFocus(o);
    go("forecast");
  };
  const changeMode = (replay: boolean) => {
    if ((view === "spot" || view === "forecast") && route.pointId) {
      window.location.hash = pointHref(view === "spot" ? "spot" : "map", route.pointId, route.window ?? "next_24h", replay);
    }
    setSim(replay);
  };
  const masthead = (
    <Masthead view={view === "spot" ? "forecast" : view} onView={(v) => goTo(v)} updated={updated} lang={langChoice} onLang={onLang} unavailable={unavailable}
      aboutTab={route.tab} onAbout={(tab) => goTo("about", tab)}
      staff={staff} onSignIn={() => go("login")} onSignOut={() => { signOut(); go("home"); }}
      onSearch={() => { setMapFocus({}); if (view !== "forecast" || route.pointId) go("forecast"); }}
      sim={shownSim} onSim={changeMode} />
  );
  // Storm replay on: every page says so, with the way back to today.
  const simBanner = shownSim && (
    <div role="status" className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-accent-2 bg-saffron-soft px-4 py-2 text-[13.5px] lg:px-6">
      <span className="rounded-full bg-accent-2 px-2 py-0.5 text-[11px] font-bold uppercase tracking-wide text-white">
        {langChoice === "hi" ? "रीप्ले" : "Replay"}
      </span>
      <span className="text-saffron-ink">
        <b>{langChoice === "hi" ? `तूफ़ान का ऐतिहासिक रीप्ले, ${SIM_LABEL.hi}।` : `Historical storm replay, ${SIM_LABEL.en}.`}</b>{" "}
        {langChoice === "hi"
          ? "उस समय सैटेलाइट में दर्ज बारिश पर चलाया गया: यह पूर्वानुमान नहीं है।"
          : "Run on the rain a satellite recorded then: not a forecast."}
      </span>
      <button type="button" className="ml-auto text-[13px] font-semibold text-saffron-ink underline underline-offset-2 hover:no-underline" onClick={() => changeMode(false)}>
        {langChoice === "hi" ? "लाइव पर लौटें" : "Back to live"}
      </button>
    </div>
  );
  const banner = <ServerBanner state={server} lang={lang} />;
  const footer = <SiteFooter go={goTo} lang={langChoice} zoom={zoom} onZoom={setZoom} onSignIn={staff ? undefined : () => go("login")} />;
  // Rain trigger: while it rains in Gurugram, ask crews for field checks (not on the form itself).
  const rainBanner = can(staff, "field:submit") && !sim && rainStatus?.rain_active && view === "ops" && (
    <div role="status" className="flex flex-wrap items-center gap-3 border-b border-accent bg-accent-soft px-4 py-2.5 text-[14px] md:px-6">
      <span className="font-semibold text-accent">🌧 {fieldText(lang).rainBanner}</span>
      <button type="button" className="btn btn--sm btn--primary ml-auto" onClick={() => { setFieldTrigger("rain_banner"); go("field"); }}>
        {fieldText(lang).openForm}
      </button>
    </div>
  );

  // Full-page views (no map).
  // Agrim Sathi, the chat helper, sits at the bottom right of the public pages.
  const sathi = (view === "home" || view === "about" || view === "forecast" || view === "community") &&
    <SathiChat lang={langChoice} onShowRoutes={() => { if (view !== "forecast") go("forecast"); }} />;

  // Staff pages: the sign-in page for the public, a plain refusal for a role that may not open them.
  const staffGate = (page: "ops" | "field" | "field-collection") => {
    const allowed = staffViews(staff).includes(page);
    if (!staff) {
      return <StaffLogin lang={langChoice} />;
    }
    if (!allowed) {
      return (
        <div className="mx-auto my-14 max-w-xl rounded-card border border-rule bg-paper p-8 shadow-[var(--shadow-card)]">
          <h1 className="text-[22px] font-bold text-ink">Not open to your role</h1>
          <p className="mt-2 text-[15px] text-ink-2">
            Signed in as <b>{staff.username}</b> ({ROLE_LABEL[staff.role]}), which can't open {page === "ops" ? "the MCG desk" : page === "field" ? "field reports" : "Field Data Collection"}.
            Ask MCG if you need it.
          </p>
        </div>
      );
    }
    return null;
  };

  if (view !== "forecast") {
    const gate = view === "ops" || view === "field" || view === "field-collection" ? staffGate(view) : null;
    const showDesk = view === "ops" && !gate;
    const showFieldReview = showDesk && can(staff, "field:read");
    return (
      <div className="flex h-full flex-col">
        {masthead}
        {view !== "field-collection" && simBanner}
        {banner}
        {rainBanner}
        <div ref={pageScroll} className={`min-h-0 flex-1 overflow-y-auto overflow-x-clip ${view === "login" || gate ? "bg-paper-2" : "bg-paper"}`}>
          <main id="main" tabIndex={-1} className={view === "field" ? "text-scale lg:h-full" : "text-scale"}>
          {view === "home" && <LandingPage engine={engine} lang={lang} go={goTo} openMap={openMap} />}
          {view === "spot" && (
            <Suspense fallback={<div className="min-h-80 bg-paper-2" />}>
              <SpotDetail pointId={route.pointId} window={route.window ?? "next_24h"} replay={shownSim} lang={lang} />
            </Suspense>
          )}
          {view === "about" && <AboutSection tab={route.tab} onTab={(t) => go("about", t)} />}
          {view === "login" && !staff && <StaffLogin lang={lang} />}
          {view === "community" && <CommunityPage lang={lang} openMap={() => go("forecast")} />}
          {gate}
          {view === "field" && !gate && <FieldReportPage lang={lang} rain={rainStatus} trigger={fieldTrigger} />}
          {view === "field-collection" && !gate && (
            <Suspense fallback={<p role="status" className="p-6">Loading Field Data Collection…</p>}>
              <CollectionPage staff={staff!.username} demo={staff!.demo === true} />
            </Suspense>
          )}
          {showFieldReview && (
            <div className="mx-auto max-w-[1360px] px-4 pt-6 md:px-10">
              <TextTabs label="Desk" size="md" value={deskTab} onChange={setDeskTab}
                options={[{ key: "ops" as const, label: "Operations" }, { key: "field" as const, label: "Field reports" }]} />
            </div>
          )}
          {showFieldReview && deskTab === "field" && <FieldReviewTab />}
          {showDesk && (deskTab === "ops" || !showFieldReview) && (
            <OpsDesk engine={engine} />
          )}
          </main>
          {/* The field form fits one screen on a computer, so no footer under it there. */}
          {!gate && view !== "login" && (view === "field" ? <div className="lg:hidden">{footer}</div> : footer)}
        </div>
        {sathi}
      </div>
    );
  }

  // The Map: live data on the satellite map, full width.
  return (
    <div className="agrim-map-view flex h-full flex-col">
      {masthead}
      {simBanner}
      {banner}
      {rainBanner}
      <main id="main" tabIndex={-1} className="relative min-h-0 flex-1">
        <Suspense fallback={<div className="h-full w-full bg-paper-2" aria-label="Loading map" />}>
          <LiveMap lang={lang} focus={route.pointId ?? mapFocus.point} initialWindow={route.window} openTrip={!route.pointId && mapFocus.trip} />
        </Suspense>
      </main>
      {sathi}
    </div>
  );
}
