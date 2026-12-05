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
import FieldReportPage from "./field/FieldReportPage";
import FieldReviewTab from "./field/FieldReviewTab";
import { type RainStatus, fetchRainStatus } from "./field/api";
import type { Trigger } from "./field/logic";
import { fieldText } from "./field/strings";
import LayerBox from "./components/LayerBox";
import type { MapOpen } from "./components/LandingPage";
import SquadPanel from "./components/SquadPanel";
import { type SquadData, assignSquads, squadGeoJSON } from "./squads";
import { type MapExtras, NO_EXTRAS } from "./components/HotspotMap";
import { BASEMAP, type Basemap } from "./mapColors";
import GovFooter from "./components/GovFooter";
import type { Storm } from "./components/HotspotMap";
import LandingPage from "./components/LandingPage";
import MapKey from "./components/MapKey";
import MapStamp from "./components/MapStamp";
import Masthead, { type MapMode } from "./components/Masthead";
import OpsDesk from "./components/OpsDesk";
import ServerBanner from "./components/ServerBanner";
import SimulatorPanel, { type SimMode } from "./components/SimulatorPanel";
import { ExerciseBand, TextTabs } from "./components/ui";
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
  const lang: Lang = view === "forecast" || view === "field" ? langChoice : "en";
  const onLang = (l: Lang) => {
    setLangChoice(l);
    saveLang(l);
  };
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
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
  // Simulator mode on the Map: a designed storm or a replayed day, and pump squads
  // routed to the hotspots most likely to flood. (Replaces the old Simulator page.)
  const [mapSim, setMapSim] = useState(() => /^#\/simulator/.test(window.location.hash));
  const simOn = isMap && mapSim;
  const drainageOn = isMap && showDrainage;
  // What the map and its key draw.
  const mapView: View = simOn ? "simulator" : drainageOn ? "drainage" : view;
  useEffect(() => {
    // Old #/drainage and #/simulator links: open the Map in that mode, address tidied to #/map.
    if (/^#\/drainage/.test(window.location.hash)) {
      setShowDrainage(true);
      window.history.replaceState(null, "", "#/map");
    }
    if (/^#\/simulator/.test(window.location.hash)) {
      setMapSim(true);
      window.history.replaceState(null, "", "#/map");
    }
  }, [route]);
  const [squadCount, setSquadCount] = useState(4);
  const [squadData, setSquadData] = useState<SquadData | null>(null);
  useEffect(() => {
    if (!simOn || squadData) return;
    fetch(`${import.meta.env.BASE_URL}layers/squad_routes.json`)
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => j && setSquadData(j))
      .catch(() => { /* the squad section says it is loading; the simulation still works */ });
  }, [simOn, squadData]);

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
    if ((!drainageOn && !simOn) || drainageRequested.current) return;
    drainageRequested.current = true;
    setDrainageLoading(true);
    liveOrStored(fetchDrainage, "drainage", (d) => { setDrainage(d); setDrainageLoading(false); })
      .catch(() => {}).finally(() => setDrainageLoading(false));
    liveOrStored(fetchCritical, "critical", setCritical).catch(() => {});
  }, [simOn, drainageOn]);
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
  const simActive = simOn || (view === "ops" && opsSource === "exercise");
  const simRequest: SimRequest = useMemo(
    () => ({ ...(simMode === "replay" && replayDate ? { mode: "replay" as const, date: replayDate } : { mode: "storm" as const, ...storm }), blocked }),
    [simMode, replayDate, storm, blocked],
  );
  const toggleBlock = useCallback((id: string) => setBlocked((b) => (b.includes(id) ? b.filter((x) => x !== id) : [...b, id])), []);

  useEffect(() => {
    if (!simOn || simListsRequested.current) return;
    simListsRequested.current = true;
    liveOrStored(fetchReplayEvents, "simulate_events", (r) => setEvents(r.events)).catch(() => {});
    liveOrStored(fetchReplayDates, "simulate_dates", (r) => setDates(r.dates)).catch(() => {});
  }, [simOn]);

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

  // What the map and list show: the simulation in simulator mode, the live forecast elsewhere.
  const shown = simOn ? simResult : risk;
  const windowKey: RiskWindowKey = simOn ? "next_24h" : riskWindow;
  // Pump squads for the simulated storm: the riskiest hotspots, each from the nearest base by road.
  const squadAssignments = useMemo(
    () => (simOn && simResult && squadData ? assignSquads(simResult.hotspots, squadData, squadCount) : []),
    [simOn, simResult, squadData, squadCount],
  );
  const squadLayer = useMemo(() => (simOn ? squadGeoJSON(squadAssignments, squadData) : null),
    [simOn, squadAssignments, squadData]);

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

  const localStorm = simOn && simMode === "storm" && storm.centre !== null;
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
    if (v === "simulator") {       // the simulator is a mode of the Map now
      setMapSim(true);
      setSelectedId(null);
    }
    go(v, tab);
  };
  // From the home page: open the Map in a given state (a hotspot, simulator, drainage, X-factor).
  const openMap = (o: MapOpen) => {
    setMapSim(!!o.sim);
    if (o.drainage !== undefined) setShowDrainage(o.drainage);
    if (o.xFactor !== undefined) setExtras((e) => ({ ...e, xFactor: o.xFactor! }));
    setSelectedId(o.hotspot ?? null);
    go("forecast");
  };
  // From the navigation band's Map menu: each view turns on (or, if already on, off).
  const onMapMode = (m: MapMode) => {
    const here = isMap;
    if (m === "live") openMap({ sim: false });
    else if (m === "drainage") openMap({ sim: false, drainage: !(here && showDrainage && !mapSim) });
    else if (m === "sim") openMap({ sim: !(here && mapSim) });
    else openMap({ sim: here && mapSim, xFactor: !(here && extras.xFactor) });
  };
  const masthead = (
    <Masthead view={view} onView={(v) => goTo(v)} updated={updated} lang={langChoice} onLang={onLang} stale={stale} stored={riskStored}
      mapState={{ sim: mapSim, drainage: showDrainage, xFactor: extras.xFactor }} onMapMode={onMapMode}
      aboutTab={route.tab} onAbout={(tab) => goTo("about", tab)} />
  );
  const storedNote = simOn
    ? (simStored ? "Showing a stored run of the opening storm." : null)
    : (riskStored && ageHours !== null && (view === "home" || view === "forecast") ? t(lang).storedNote(t(lang).ago(ageHours)) : null);
  const banner = <ServerBanner state={server} lang={lang} note={storedNote} />;
  // Rain trigger: while it rains in Gurugram, ask crews for field checks (not on the form itself).
  const rainBanner = rainStatus?.rain_active && view !== "field" && (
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
  if (view === "home" || view === "about" || view === "ops" || view === "field") {
    return (
      <div className="flex h-full flex-col">
        {masthead}
        {banner}
        {rainBanner}
        {errorBar}
        <div className="min-h-0 flex-1 overflow-y-auto overflow-x-clip bg-paper">
          <main id="main" className={view === "field" ? "text-scale lg:h-full" : "text-scale"}>
          {view === "home" && <LandingPage risk={risk} ageHours={ageHours} stored={riskStored} go={goTo} openMap={openMap} />}
          {view === "about" && <AboutSection tab={route.tab} onTab={(t) => go("about", t)} />}
          {view === "field" && <FieldReportPage lang={lang} rain={rainStatus} trigger={fieldTrigger} />}
          {view === "ops" && (
            <div className="mx-auto max-w-[1360px] px-4 pt-6 md:px-10">
              <TextTabs label="Desk" size="md" value={deskTab} onChange={setDeskTab}
                options={[{ key: "ops" as const, label: "Operations" }, { key: "field" as const, label: "Field reports" }]} />
            </div>
          )}
          {view === "ops" && deskTab === "field" && <FieldReviewTab />}
          {view === "ops" && deskTab === "ops" && (
            <OpsDesk
              source={opsSource}
              onSource={setOpsSource}
              risk={risk}
              riskWindow={riskWindow}
              onRiskWindow={setRiskWindow}
              simResult={simResult}
              simRequest={simRequest}
              onChanged={() => (opsSource === "exercise" ? setSimNonce((n) => n + 1) : refreshRisk())}
              onOpenSimulator={() => goTo("simulator")}
            />
          )}
          </main>
          {/* The field form fits one screen on a computer, so no footer under it there. */}
          {view === "field" ? <div className="lg:hidden"><GovFooter go={goTo} updated={updated} /></div> : <GovFooter go={goTo} updated={updated} />}
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col">
      {masthead}
      {banner}
      {rainBanner}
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
            criticalVisible={(drainageOn && drainageMode === "critical") || simOn}
            blockedIds={simOn ? blocked : NO_BLOCKS}
            onNodeClick={simOn ? toggleBlock : undefined}
            sensors={sensors}
            showSensors={drainageOn && showSensors}
            noPopup={isMap}
            basemap={basemap}
            extras={isMap ? extras : NO_EXTRAS}
            squads={squadLayer}
          />
          </Suspense>
          {simOn && (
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
            <LayerBox className={`absolute left-4 ${simOn || (drainageOn && showSensors) ? "top-14" : "top-4"}`} lang={lang}
              drainage={showDrainage} onDrainage={setShowDrainage} extras={extras} onExtras={setExtras}
              basemap={basemap} onBasemap={setBasemap}
              sim={mapSim} onSim={(v) => { setMapSim(v); setSelectedId(null); }} />
          )}
          {(!isMap || drainageOn || simOn) && <MapKey view={mapView} lang={lang} critical={drainageMode === "critical"} sensors={showSensors} basemap={basemap} />}
        </div>

        {isMap && selectedId && (
          <PlacePanel risk={shown} id={selectedId} windowKey={windowKey} onWindow={setRiskWindow} onClose={closePlace} lang={lang}
            drainage={drainage} xFactor={xFactors?.[selectedId] ?? null} simulation={simOn} />
        )}

        {/* Map with drainage on and no place open: the drainage lists (hotspot links, critical points). */}
        {isMap && !selectedId && drainageOn && !simOn && (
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

        {/* Simulator mode and no place open: where to send the pump squads, then the storm controls. */}
        {isMap && !selectedId && simOn && <aside aria-label="Simulator" className="text-scale order-1 w-[30rem] flex-none overflow-y-auto overflow-x-clip border-r border-rule bg-paper">
          <div className="border-b border-rule px-4 pb-5 pt-4 md:px-6">
            <SquadPanel assignments={squadAssignments} data={squadData} squads={squadCount} onSquads={setSquadCount}
              onSelect={setSelectedId} hasResult={!!simResult} />
          </div>
          {simOn && (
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
