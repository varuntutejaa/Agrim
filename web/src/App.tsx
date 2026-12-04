// Agrim: one map, several views, each with its own address (#/forecast ...).
//   Home       what Agrim is, and where to go
//   Forecast   live Red/Amber/Green risk per hotspot (English / Hindi)
//   Simulator  design a storm, replay a past day, block a drain (always an exercise)
//   Drainage   how water moves, critical points, proposed sensors
//   MCG desk   orders, SOP checklist, overrides, alerts, scorecard
//   About      team, backtest, public overrides, data & assumptions, sources
// Phone: map on top, panel below. Desktop: panel on the left, map on the right.
import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  fetchCritical, fetchDrainage, fetchHotspots, fetchProposedSensors, fetchRain, fetchReplayDates, fetchReplayEvents,
  fetchRisk, fetchStored, liveOrStored, simulate,
} from "./api";
import AboutSection from "./components/about/AboutSection";
import DrainagePanel, { type DrainageMode } from "./components/DrainagePanel";
import PlacePanel, { type XFactorEntry } from "./components/PlacePanel";
import LayerBox from "./components/LayerBox";
import { type MapExtras, NO_EXTRAS } from "./components/HotspotMap";
import { BASEMAP, type Basemap } from "./mapColors";
import GovFooter from "./components/GovFooter";
import type { Storm } from "./components/HotspotMap";
import LandingPage from "./components/LandingPage";
import MapKey from "./components/MapKey";
import MapStamp from "./components/MapStamp";
import Masthead from "./components/Masthead";
import OpsDesk from "./components/OpsDesk";
import ServerBanner from "./components/ServerBanner";
import SimulatorPanel, { type SimMode } from "./components/SimulatorPanel";
import { ExerciseBand } from "./components/ui";
import { type Lang, savedLang, saveLang, t } from "./i18n";
import { useRoute } from "./route";
import { useServerState } from "./server";
import SIM_DEFAULTS from "./simDefaults.json";
import type {
  CriticalNodes, DrainageLayers, HotspotCollection, OpsSource, ProposedSensors, RainCollection, RainWindow, ReplayEvent,
  AboutTab, RiskResult, RiskWindowKey, SimRequest, SimResult, StormParams, View,
} from "./types";

// The map (MapLibre) is most of the code, so it loads as its own file: Home, About and
// the desk open without it, and it is fetched in the background a moment later.
const loadMap = () => import("./components/HotspotMap");
const HotspotMap = lazy(loadMap);

// ?pin=1 turns on the "click to read coordinates" helper for the team.
const pinMode = new URLSearchParams(window.location.search).has("pin");
const SIM_DEBOUNCE_MS = 120;
const STALE_HOURS = 12;
const NO_BLOCKS: string[] = [];   // blocked drains only show in the simulator
// The simulator's opening storm; scripts/web_snapshot.py stores a run of it for when the server is asleep.
const DEFAULT_STORM = SIM_DEFAULTS.storm as StormParams;
const isDefaultRequest = (r: SimRequest) =>
  JSON.stringify(r) === JSON.stringify({ mode: "storm", ...DEFAULT_STORM, blocked: [] });

export default function App() {
  const [route, go] = useRoute();
  const view = route.view;

  // Hindi applies to the public views (home, forecast) and the masthead; officer tools stay in English.
  const [langChoice, setLangChoice] = useState<Lang>(savedLang);
  const lang: Lang = view === "forecast" ? langChoice : "en";
  const onLang = (l: Lang) => {
    setLangChoice(l);
    saveLang(l);
  };
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // The Map page ("forecast" view): the map alone, full width. A click on a hotspot opens
  // its details on the left; "Show drainage" adds the drainage layers and their lists.
  const isMap = view === "forecast";
  const [showDrainage, setShowDrainage] = useState(() => /^#\/drainage/.test(window.location.hash));
  const [extras, setExtras] = useState<MapExtras>(NO_EXTRAS);
  const [basemap, setBasemap] = useState<Basemap>(BASEMAP);
  // X-factor per hotspot (static file from model/x_factor.py), fetched the first time the Map opens.
  const [xFactors, setXFactors] = useState<Record<string, XFactorEntry> | null>(null);
  useEffect(() => {
    if (!isMap || xFactors) return;
    fetch(`${import.meta.env.BASE_URL}layers/x_factor_hotspots.json`)
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => j && setXFactors(j.hotspots))
      .catch(() => { /* optional: the panel simply leaves the section out */ });
  }, [isMap, xFactors]);
  const drainageOn = isMap && showDrainage;
  const mapView: View = drainageOn ? "drainage" : view;   // what the map and its key draw
  useEffect(() => {
    // Old #/drainage links: drainage on, address tidied to #/map.
    if (/^#\/drainage/.test(window.location.hash)) {
      setShowDrainage(true);
      window.history.replaceState(null, "", "#/map");
    }
  }, [route]);

  // Live data
  const [hotspots, setHotspots] = useState<HotspotCollection | null>(null);
  const [rain, setRain] = useState<RainCollection | null>(null);
  const [risk, setRisk] = useState<RiskResult | null>(null);
  const [riskStored, setRiskStored] = useState(false);   // showing the stored copy, not live data
  const riskLive = useRef(false);
  const server = useServerState();
  useEffect(() => {
    const timer = setTimeout(() => { loadMap().catch(() => {}); }, 1500);
    return () => clearTimeout(timer);
  }, []);
  const [riskWindow, setRiskWindow] = useState<RiskWindowKey>("next_24h");
  // The rain layer had its control in the old Forecast panel; the Map has none for now, so it stays off.
  const [showRain] = useState(false);
  const [rainWindow] = useState<RainWindow>("next_24h");

  // Live data where the server answers; the stored copy meanwhile (never over live data).
  // Connection problems are shown by the ServerBanner, not as errors.
  const refreshRisk = useCallback(() => {
    liveOrStored(fetchRisk, "forecast", (r, stored) => {
      if (stored && riskLive.current) return;
      if (!stored) riskLive.current = true;
      setRisk(r);
      setRiskStored(stored);
    }).catch((e) => { if (/503/.test(String(e))) setError("The forecast is being refreshed. Try again in a minute."); });
  }, []);
  useEffect(() => {
    liveOrStored(fetchHotspots, "hotspots", setHotspots).catch(() => {});
    liveOrStored(fetchRain, "rain", setRain).catch(() => {});
    refreshRisk();
  }, [refreshRisk]);

  const ageHours = risk ? (Date.now() - new Date(risk.meta.generated_at).getTime()) / 3.6e6 : null;
  const stale = ageHours !== null && ageHours > STALE_HOURS;

  // Drainage layers, critical points and sensors: fetched the first time a map view needs them.
  const [drainage, setDrainage] = useState<DrainageLayers | null>(null);
  const [drainageLoading, setDrainageLoading] = useState(false);
  const [critical, setCritical] = useState<CriticalNodes | null>(null);
  const [sensors, setSensors] = useState<ProposedSensors | null>(null);
  const [drainageMode, setDrainageMode] = useState<DrainageMode>("links");
  const [showSensors, setShowSensors] = useState(false);
  const drainageRequested = useRef(false);
  useEffect(() => {
    if ((!drainageOn && view !== "simulator") || drainageRequested.current) return;
    drainageRequested.current = true;
    setDrainageLoading(true);
    liveOrStored(fetchDrainage, "drainage", (d) => { setDrainage(d); setDrainageLoading(false); })
      .catch(() => {}).finally(() => setDrainageLoading(false));
    liveOrStored(fetchCritical, "critical", setCritical).catch(() => {});
  }, [view, drainageOn]);
  useEffect(() => {
    if (showSensors && !sensors) liveOrStored(fetchProposedSensors, "sensors", setSensors).catch(() => {});
  }, [showSensors, sensors]);

  // Simulator
  const [simMode, setSimMode] = useState<SimMode>("storm");
  const [storm, setStorm] = useState<StormParams>(DEFAULT_STORM);
  const [replayDate, setReplayDate] = useState<string | null>(null);
  const [blocked, setBlocked] = useState<string[]>([]);
  const [events, setEvents] = useState<ReplayEvent[]>([]);
  const [dates, setDates] = useState<string[]>([]);
  const [simResult, setSimResult] = useState<SimResult | null>(null);
  const [simBusy, setSimBusy] = useState(false);
  const [simStored, setSimStored] = useState(false);   // the stored run of the default storm
  const simLive = useRef(false);
  const [simNonce, setSimNonce] = useState(0); // bump to re-run after an exercise override
  const simListsRequested = useRef(false);
  const [opsSource, setOpsSource] = useState<OpsSource>("live");
  const simActive = view === "simulator" || (view === "ops" && opsSource === "exercise");
  const simRequest: SimRequest = useMemo(
    () => ({ ...(simMode === "replay" && replayDate ? { mode: "replay" as const, date: replayDate } : { mode: "storm" as const, ...storm }), blocked }),
    [simMode, replayDate, storm, blocked],
  );
  const toggleBlock = useCallback((id: string) => setBlocked((b) => (b.includes(id) ? b.filter((x) => x !== id) : [...b, id])), []);

  useEffect(() => {
    if (view !== "simulator" || simListsRequested.current) return;
    simListsRequested.current = true;
    liveOrStored(fetchReplayEvents, "simulate_events", (r) => setEvents(r.events)).catch(() => {});
    liveOrStored(fetchReplayDates, "simulate_dates", (r) => setDates(r.dates)).catch(() => {});
  }, [view]);

  // Re-run the simulation whenever its inputs change (debounced; older requests cancelled).
  useEffect(() => {
    if (!simActive) return;
    if (simMode === "replay" && !replayDate) return;
    const ctrl = new AbortController();
    const timer = setTimeout(() => {
      setSimBusy(true);
      simulate(simRequest, ctrl.signal)
        .then((r) => {
          simLive.current = true;
          setSimResult(r);
          setSimStored(false);
          setSimBusy(false);
        })
        .catch((e) => {
          if (e.name !== "AbortError") {
            if (!(e instanceof TypeError)) setError("The simulator couldn't run that storm. Try again.");
            setSimBusy(false);
          }
        });
    }, SIM_DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [simActive, simRequest, simNonce]); // eslint-disable-line react-hooks/exhaustive-deps

  // While the server wakes, show the stored run of the opening storm (only for that storm).
  useEffect(() => {
    if (!simActive || simResult || !isDefaultRequest(simRequest)) return;
    const timer = setTimeout(() => {
      fetchStored<SimResult>("simulate_default")
        .then((r) => { if (!simLive.current) { setSimResult(r); setSimStored(true); } })
        .catch(() => {});
    }, 1500);
    return () => clearTimeout(timer);
  }, [simActive, simResult, simRequest]);
  useEffect(() => {
    if (simStored && !isDefaultRequest(simRequest)) { setSimResult(null); setSimStored(false); }
  }, [simStored, simRequest]);

  const onSimMode = (m: SimMode) => {
    setSimMode(m);
    if (m === "replay" && !replayDate && events.length) {
      setReplayDate((events.find((e) => e.id === "record-1") ?? events[0]).date);   // the wettest day on record
    }
  };
  const onStorm = useCallback((patch: Partial<StormParams>) => setStorm((s) => ({ ...s, ...patch })), []);

  // What the map and list show: the simulation in the simulator, the live forecast elsewhere.
  const shown = view === "simulator" ? simResult : risk;
  const windowKey: RiskWindowKey = view === "simulator" ? "next_24h" : riskWindow;

  const levels = useMemo(() => {
    const m = new Map<string, string>();
    shown?.hotspots.forEach((h) => m.set(h.id, h.scored ? h.windows[windowKey].level : "none"));
    return m;
  }, [shown, windowKey]);

  const mapHotspots = useMemo<HotspotCollection | null>(() => {
    if (!hotspots) return null;
    return {
      ...hotspots,
      features: hotspots.features.map((f) => ({ ...f, properties: { ...f.properties, level: levels.get(f.properties.id) ?? "none" } })),
    };
  }, [hotspots, levels]);

  // Flow paths take the level of the hotspot they start from.
  const edges = useMemo<GeoJSON.FeatureCollection | null>(() => {
    if (!drainage) return null;
    return {
      ...drainage.network.edges,
      features: drainage.network.edges.features.map((f) => ({
        ...f, properties: { ...f.properties, level: levels.get(f.properties.from) ?? "none" },
      })),
    };
  }, [drainage, levels]);

  const localStorm = view === "simulator" && simMode === "storm" && storm.centre !== null;
  const mapStorm: Storm | null = localStorm ? { centre: storm.centre!, radius_km: storm.radius_km } : null;
  const onMapClick = useMemo(
    () => (localStorm ? (lonLat: [number, number]) => setStorm((s) => ({ ...s, centre: lonLat })) : undefined),
    [localStorm],
  );

  const updated = risk
    ? new Date(risk.meta.generated_at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false }) + " IST"
    : undefined;
  const closePlace = useCallback(() => setSelectedId(null), []);
  // Links that still ask for "drainage" open the Map with drainage on, at the critical points.
  const goTo = (v: View, tab?: AboutTab) => {
    if (v === "drainage") {
      setShowDrainage(true);
      setDrainageMode("critical");
      setSelectedId(null);
    }
    go(v, tab);
  };
  const masthead = <Masthead view={view} onView={(v) => goTo(v)} updated={updated} lang={langChoice} onLang={onLang} stale={stale} stored={riskStored} />;
  const storedNote = view === "simulator"
    ? (simStored ? "Showing a stored run of the opening storm." : null)
    : (riskStored && ageHours !== null && (view === "home" || view === "forecast") ? t(lang).storedNote(t(lang).ago(ageHours)) : null);
  const banner = <ServerBanner state={server} lang={lang} note={storedNote} />;
  const errorBar = error && (
    <div role="alert" className="flex items-center gap-3 border-b border-accent-2 bg-paper-2 px-4 py-2 text-[14px] font-medium text-ink md:px-6">
      <span className="h-2 w-2 shrink-0 rounded-full bg-accent-2" aria-hidden />
      {error}
      <button type="button" className="btn btn--sm ml-auto" onClick={() => { setError(null); refreshRisk(); }}>Retry</button>
    </div>
  );

  // Full-page views (no map).
  if (view === "home" || view === "about" || view === "ops") {
    return (
      <div className="flex h-full flex-col">
        {masthead}
        {banner}
        {errorBar}
        <div className="min-h-0 flex-1 overflow-y-auto overflow-x-clip bg-paper">
          <main id="main" className="text-scale">
          {view === "home" && <LandingPage risk={risk} ageHours={ageHours} stored={riskStored} go={goTo} />}
          {view === "about" && <AboutSection tab={route.tab} onTab={(t) => go("about", t)} />}
          {view === "ops" && (
            <OpsDesk
              source={opsSource}
              onSource={setOpsSource}
              risk={risk}
              riskWindow={riskWindow}
              onRiskWindow={setRiskWindow}
              simResult={simResult}
              simRequest={simRequest}
              onChanged={() => (opsSource === "exercise" ? setSimNonce((n) => n + 1) : refreshRisk())}
              onOpenSimulator={() => go("simulator")}
            />
          )}
          </main>
          <GovFooter go={goTo} updated={updated} />
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col">
      {masthead}
      {banner}
      {errorBar}
      {pinMode && (
        <div className="border-b border-rule bg-paper-2 px-4 py-2 text-[13px] text-ink md:px-6">
          Pin mode: click the map to read a location's coordinates.
        </div>
      )}

      <main id="main" className="flex min-h-0 flex-1 flex-col md:flex-row">
        <div className={`relative md:order-2 md:flex-1 ${isMap ? "min-h-0 flex-1" : "h-[46dvh] shrink-0 md:h-auto"}`}>
          <Suspense fallback={<div className="h-full w-full bg-paper-2" aria-label="Loading map" />}>
          <HotspotMap
            hotspots={mapHotspots}
            riskList={shown?.hotspots ?? null}
            windowKey={windowKey}
            rain={rain}
            showRain={showRain}
            rainWindow={rainWindow}
            view={mapView}
            drainage={drainage}
            edges={edges}
            storm={mapStorm}
            onMapClick={onMapClick}
            selectedId={selectedId}
            onSelect={setSelectedId}
            pinMode={pinMode}
            lang={lang}
            critical={critical}
            criticalVisible={(drainageOn && drainageMode === "critical") || view === "simulator"}
            blockedIds={view === "simulator" ? blocked : NO_BLOCKS}
            onNodeClick={view === "simulator" ? toggleBlock : undefined}
            sensors={sensors}
            showSensors={drainageOn && showSensors}
            noPopup={isMap}
            basemap={basemap}
            extras={isMap ? extras : NO_EXTRAS}
          />
          </Suspense>
          {view === "simulator" && (
            <>
              <div className="pointer-events-none absolute left-0 right-0 top-0">
                <ExerciseBand compact label={simResult?.meta.exercise_label ?? "EXERCISE / अभ्यास"} note="Simulated rain" />
              </div>
              <MapStamp result={simResult} storm={storm} />
            </>
          )}
          {drainageOn && showSensors && (
            <div className="pointer-events-none absolute left-0 right-0 top-0">
              <ExerciseBand compact label="Proposed, illustrative" note="Sensor sites are proposals, not installed sensors" />
            </div>
          )}
          {isMap && (
            // The one control on the Map: which layers, and satellite or street map.
            <LayerBox className={`absolute left-4 ${drainageOn && showSensors ? "top-14" : "top-4"}`} lang={lang}
              drainage={showDrainage} onDrainage={setShowDrainage} extras={extras} onExtras={setExtras}
              basemap={basemap} onBasemap={setBasemap} />
          )}
          {(!isMap || drainageOn) && <MapKey view={mapView} lang={lang} critical={drainageMode === "critical"} sensors={showSensors} basemap={basemap} />}
        </div>

        {isMap && selectedId && (
          <PlacePanel risk={risk} id={selectedId} windowKey={riskWindow} onWindow={setRiskWindow} onClose={closePlace} lang={lang}
            drainage={drainage} xFactor={xFactors?.[selectedId] ?? null} />
        )}

        {/* Map with drainage on and no place open: the drainage lists (hotspot links, critical points). */}
        {isMap && !selectedId && drainageOn && (
          <aside aria-label={t(lang).tabs.drainage} className="text-scale order-1 w-[30rem] flex-none overflow-y-auto overflow-x-clip border-r border-rule bg-paper">
            <DrainagePanel
              drainage={drainage}
              loading={drainageLoading}
              selectedId={selectedId}
              onSelect={setSelectedId}
              mode={drainageMode}
              onMode={setDrainageMode}
              critical={critical}
              showSensors={showSensors}
              onShowSensors={setShowSensors}
              sensorCounts={sensors?.meta.counts ?? null}
            />
          </aside>
        )}

        {view === "simulator" && <aside className="text-scale min-h-0 flex-1 overflow-y-auto overflow-x-clip border-t border-rule bg-paper md:order-1 md:w-[30rem] md:flex-none md:border-r md:border-t-0">
          {view === "simulator" && (
            <SimulatorPanel
              mode={simMode}
              onMode={onSimMode}
              storm={storm}
              onStorm={onStorm}
              events={events}
              dates={dates}
              replayDate={replayDate}
              onReplay={setReplayDate}
              result={simResult}
              busy={simBusy}
              selectedId={selectedId}
              onSelect={setSelectedId}
              critical={critical}
              blocked={blocked}
              onToggleBlock={toggleBlock}
            />
          )}
        </aside>}
      </main>
    </div>
  );
}
