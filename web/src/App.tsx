// Agrim: several views, each with its own address (#/map ...).
//   Home       what Agrim is, and where to go
//   Map        live: Agrim's forecast, MCG's waterlogging points, residents' reports, your location,
//              place search with live weather, and routes with their risks
//   Community  residents report waterlogging (photo, place, note) and see each other's reports
//   About      team, backtest, public overrides, data & assumptions, sources
// MCG staff only (sign in at the top right; api/auth.py decides what each role may do):
//   MCG desk   orders, SOP checklist, overrides, alerts, scorecard, field reports
//   Field      the crew's field flood report
//   Login      the preset sign-in page (credentials are issued by MCG)
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { fetchRisk, fetchRiskAt, liveOrStored } from "./api";
import { SIM_DATE, SIM_LABEL, setSim, simOn, useSim } from "./sim";
import { ROLE_LABEL, can, refreshStaff, signOut, useStaff } from "./auth";
import AboutSection from "./components/about/AboutSection";
import FieldReportPage from "./field/FieldReportPage";
import FieldReviewTab from "./field/FieldReviewTab";
import { type RainStatus, fetchRainStatus } from "./field/api";
import type { Trigger } from "./field/logic";
import { fieldText } from "./field/strings";
import type { MapOpen } from "./components/LandingPage";
import GovFooter from "./components/GovFooter";
import LandingPage from "./components/LandingPage";
import Masthead, { staffViews } from "./components/Masthead";
import StaffLogin from "./components/StaffLogin";
import SathiChat from "./components/SathiChat";
import CommunityPage from "./community/CommunityPage";
import OpsDesk from "./components/OpsDesk";
import ServerBanner from "./components/ServerBanner";
import { TextTabs } from "./components/ui";
import { type Lang, savedLang, saveLang, t } from "./i18n";
import { useRoute } from "./route";
import { useServerState } from "./server";
import SIM_DEFAULTS from "./simDefaults.json";
import type { AboutTab, RiskResult, RiskWindowKey, SimRequest, SimResult, StormParams, View } from "./types";

// The map (MapLibre) is most of the code, so it loads as its own file: Home, About and
// the desk open without it, and it is fetched in the background a moment later.
const loadMap = () => import("./live/LiveMap");
const LiveMap = lazy(loadMap);

const STALE_HOURS = 12;
// The simulator is off for now; the desk's alerts panel still takes a (never used) storm request.
const DEFAULT_STORM = SIM_DEFAULTS.storm as StormParams;

export default function App() {
  const [route, go] = useRoute();
  const view = route.view;

  // Hindi applies to the public views (home, map) and the masthead; officer tools stay in English.
  const [langChoice, setLangChoice] = useState<Lang>(savedLang);
  const lang: Lang = view === "forecast" || view === "field" || view === "login" || view === "community" ? langChoice : "en";
  const onLang = (l: Lang) => {
    setLangChoice(l);
    saveLang(l);
  };
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  const [error, setError] = useState<string | null>(null);
  // MCG staff: who is signed in (null for the public). Re-checked with the server on load.
  const staff = useStaff();
  useEffect(() => { refreshStaff(); }, []);
  // Signed in while on the sign-in page: go to the first page this role may open.
  useEffect(() => {
    if (view === "login" && staff) go(staffViews(staff)[0] ?? "home");
  }, [view, staff]); // eslint-disable-line react-hooks/exhaustive-deps
  // Field Flood Reports: rain trigger (checked every 10 minutes), which form trigger, which desk tab.
  const [rainStatus, setRainStatus] = useState<RainStatus | null>(null);
  const [fieldTrigger, setFieldTrigger] = useState<Trigger>("manual");
  const [deskTab, setDeskTab] = useState<"ops" | "field">("ops");
  useEffect(() => {
    const check = () => fetchRainStatus().then(setRainStatus).catch(() => {});
    check();
    const t = setInterval(check, 10 * 60_000);
    return () => clearInterval(t);
  }, []);

  // The Map page: the training table only. A hotspot picked on the home page opens selected.
  const [mapFocus, setMapFocus] = useState<string | null>(null);

  // Live data
  const [risk, setRisk] = useState<RiskResult | null>(null);
  const [riskStored, setRiskStored] = useState(false);   // showing the stored copy, not live data
  const riskLive = useRef(false);
  const riskGen = useRef(0);          // answers from before a simulator switch are ignored
  // Simulator mode: the whole site as it was on SIM_DATE (sim.ts).
  const sim = useSim();
  const server = useServerState();
  useEffect(() => {
    const timer = setTimeout(() => { loadMap().catch(() => {}); }, 1500);
    return () => clearTimeout(timer);
  }, []);
  const [riskWindow, setRiskWindow] = useState<RiskWindowKey>("next_24h");

  // Live data where the server answers; the stored copy meanwhile (never over live data).
  // Connection problems are shown by the ServerBanner, not as errors.
  const refreshRisk = useCallback(() => {
    const gen = riskGen.current;
    const at = simOn() ? SIM_DATE : null;
    liveOrStored(at ? () => fetchRiskAt(at) : fetchRisk, at ? "forecast_sim" : "forecast", (r, stored) => {
      if (gen !== riskGen.current) return;
      if (stored && riskLive.current) return;
      if (!stored) riskLive.current = true;
      setRisk(r);
      setRiskStored(stored);
    }).catch((e) => { if (/503/.test(String(e))) setError("The forecast is being refreshed. Try again in a minute."); });
  }, []);
  useEffect(() => {
    riskGen.current += 1;
    riskLive.current = false;
    setRisk(null);
    refreshRisk();
  }, [refreshRisk, sim]);

  const ageHours = risk ? (Date.now() - new Date(risk.meta.generated_at).getTime()) / 3.6e6 : null;
  const stale = !sim && ageHours !== null && ageHours > STALE_HOURS;

  // The desk: the live forecast, or in simulator mode the simulator's day, run as a drill.
  const simRequest: SimRequest = useMemo(() => (sim ? { mode: "replay" as const, date: SIM_DATE, blocked: [] }
    : { mode: "storm" as const, ...DEFAULT_STORM, blocked: [] }), [sim]);

  const updated = sim ? SIM_LABEL[langChoice] : risk
    ? new Date(risk.meta.generated_at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false }) + " IST"
    : undefined;
  // Old links that ask for "drainage" or "simulator" open the Map.
  const goTo = (v: View, tab?: AboutTab) => {
    if (v === "drainage" || v === "simulator") v = "forecast";
    if (v === "forecast") setMapFocus(null);
    go(v, tab);
  };
  // From the home page: open the Map, with a hotspot selected if one was picked.
  const openMap = (o: MapOpen) => {
    setMapFocus(o.hotspot ?? null);
    go("forecast");
  };
  const masthead = (
    <Masthead view={view} onView={(v) => goTo(v)} updated={updated} lang={langChoice} onLang={onLang} stale={stale} stored={riskStored}
      aboutTab={route.tab} onAbout={(tab) => goTo("about", tab)}
      staff={staff} onSignIn={() => go("login")} onSignOut={() => { signOut(); go("home"); }}
      onSearch={() => { if (view !== "forecast") go("forecast"); }}
      sim={sim} onSim={setSim} />
  );
  // Simulator on: every page says so, with the way back to today.
  const simBanner = sim && (
    <div role="status" className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b-2 border-accent-2 bg-saffron-soft px-4 py-2 text-[14px] md:px-6">
      <span className="rounded-full bg-accent-2 px-2.5 py-0.5 text-[12px] font-bold uppercase tracking-wide text-white">
        {langChoice === "hi" ? "सिम्युलेटर चालू" : "Simulator on"}
      </span>
      <b className="text-saffron-ink">{SIM_LABEL[langChoice]}</b>
      <span className="text-ink-2">
        {langChoice === "hi"
          ? "ऐतिहासिक रीप्ले: उस दिन के बाद IMD के रेन गेज (और MCG इंजन के लिए NASA सैटेलाइट) में दर्ज बारिश, मॉडलों से चलाई गई। यह बारिश पहले से किसी के पास नहीं थी, इसलिए यह उस समय उपलब्ध पूर्वानुमान नहीं है, और आज का पूर्वानुमान भी नहीं।"
          : "Historical replay: the rain IMD's gauges (and, for the MCG engine, NASA's satellite) recorded that day and after, run through the models. Nobody had that rain in advance, so this is not a forecast that was available at the time, and not today's forecast."}
      </span>
      <button type="button" className="btn btn--sm ml-auto bg-paper" onClick={() => setSim(false)}>
        {langChoice === "hi" ? "आज पर लौटें" : "Back to today"}
      </button>
    </div>
  );
  const storedNote = riskStored && ageHours !== null && view === "home" ? t(lang).storedNote(t(lang).ago(ageHours)) : null;
  const banner = <ServerBanner state={server} lang={lang} note={storedNote} />;
  // Rain trigger: while it rains in Gurugram, ask crews for field checks (not on the form itself).
  const rainBanner = !sim && rainStatus?.rain_active && view !== "field" && (
    <div role="status" className="flex flex-wrap items-center gap-3 border-b border-accent bg-accent-soft px-4 py-2.5 text-[14px] md:px-6">
      <span className="font-semibold text-accent">🌧 {fieldText(lang).rainBanner}</span>
      <button type="button" className="btn btn--sm btn--primary ml-auto" onClick={() => { setFieldTrigger("rain_banner"); go("field"); }}>
        {fieldText(lang).openForm}
      </button>
    </div>
  );
  const errorBar = error && (
    <div role="alert" className="flex items-center gap-3 border-b border-accent-2 bg-paper-2 px-4 py-2 text-[14px] font-medium text-ink md:px-6">
      <span className="h-2 w-2 shrink-0 rounded-full bg-accent-2" aria-hidden />
      {error}
      <button type="button" className="btn btn--sm ml-auto" onClick={() => { setError(null); refreshRisk(); }}>Retry</button>
    </div>
  );

  // Full-page views (no map).
  // Agrim Sathi, the chat helper, sits at the bottom right of the public pages.
  const sathi = (view === "home" || view === "about" || view === "forecast" || view === "community") &&
    <SathiChat lang={langChoice} onShowRoutes={() => { if (view !== "forecast") go("forecast"); }} />;

  // Staff pages: the sign-in page for the public, a plain refusal for a role that may not open them.
  const staffGate = (page: "ops" | "field") => {
    const allowed = page === "ops" ? can(staff, "dashboard:view") : can(staff, "field:submit") || can(staff, "dashboard:view");
    if (!staff) {
      return <StaffLogin lang={lang} reason={page === "ops" ? "Sign in to open the MCG desk." : "Sign in to send a field report."} />;
    }
    if (!allowed) {
      return (
        <div className="mx-auto max-w-xl px-4 py-14">
          <h1 className="text-[22px] font-bold text-accent">Not open to your role</h1>
          <p className="mt-2 text-[15px] text-ink-2">
            Signed in as <b>{staff.username}</b> ({ROLE_LABEL[staff.role]}), which can't open {page === "ops" ? "the MCG desk" : "field reports"}.
            Ask MCG if you need it.
          </p>
        </div>
      );
    }
    return null;
  };

  if (view === "home" || view === "about" || view === "ops" || view === "field" || view === "login" || view === "community") {
    return (
      <div className="flex h-full flex-col">
        {masthead}
        {simBanner}
        {banner}
        {rainBanner}
        {errorBar}
        <div className="min-h-0 flex-1 overflow-y-auto overflow-x-clip bg-paper">
          <main id="main" className={view === "field" ? "text-scale lg:h-full" : "text-scale"}>
          {view === "home" && <LandingPage risk={risk} ageHours={ageHours} stored={riskStored} go={goTo} openMap={openMap} />}
          {view === "about" && <AboutSection tab={route.tab} onTab={(t) => go("about", t)} />}
          {view === "login" && !staff && <StaffLogin lang={lang} />}
          {view === "community" && <CommunityPage lang={lang} openMap={() => go("forecast")} />}
          {view === "field" && (staffGate("field") ?? <FieldReportPage lang={lang} rain={rainStatus} trigger={fieldTrigger} />)}
          {view === "ops" && staffGate("ops")}
          {view === "ops" && !staffGate("ops") && can(staff, "field:read") && (
            <div className="mx-auto max-w-[1360px] px-4 pt-6 md:px-10">
              <TextTabs label="Desk" size="md" value={deskTab} onChange={setDeskTab}
                options={[{ key: "ops" as const, label: "Operations" }, { key: "field" as const, label: "Field reports" }]} />
            </div>
          )}
          {view === "ops" && !staffGate("ops") && deskTab === "field" && can(staff, "field:read") && <FieldReviewTab />}
          {view === "ops" && !staffGate("ops") && (deskTab === "ops" || !can(staff, "field:read")) && (
            <OpsDesk
              source={sim ? "exercise" : "live"}
              onSource={() => {}}
              risk={risk}
              riskWindow={riskWindow}
              onRiskWindow={setRiskWindow}
              simResult={sim ? (risk as unknown as SimResult) : null}
              simRequest={simRequest}
              onChanged={refreshRisk}
            />
          )}
          </main>
          {/* The field form fits one screen on a computer, so no footer under it there. */}
          {view === "field" ? <div className="lg:hidden"><GovFooter go={goTo} updated={updated} /></div> : <GovFooter go={goTo} updated={updated} />}
        </div>
        {sathi}
      </div>
    );
  }

  // The Map: live data on the satellite map, full width.
  return (
    <div className="flex h-full flex-col">
      {masthead}
      {simBanner}
      {banner}
      {rainBanner}
      {errorBar}
      <main id="main" className="relative min-h-0 flex-1">
        <Suspense fallback={<div className="h-full w-full bg-paper-2" aria-label="Loading map" />}>
          <LiveMap lang={lang} focus={mapFocus} />
        </Suspense>
      </main>
      {sathi}
    </div>
  );
}
