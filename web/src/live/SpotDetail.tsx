import { useEffect, useState, type ReactNode } from "react";
import { type Level, type WindowKey, LEVELS, WINDOWS, fmtIst, label, rainText, windowName } from "../engine";
import type { Lang } from "../i18n";
import { pointHref } from "../route";
import { FLAG_TEXT, Status } from "./RiskCard";
import { fetchSpotEvidence, type HourRow, type Reading, type SpotEvidence } from "./spotEvidence";

const TEXT = {
  en: {
    back: "Back to this spot on the map", map: "Open the map", title: "How this spot’s risk is calculated",
    loading: "Loading this spot’s data…", error: "Couldn’t load this spot’s data.", retry: "Try again",
    missing: "Waterlogging point not found.", export: "Download inputs and results", replay: "Storm replay", live: "Live forecast",
    time: "Time window", issued: "Forecast issued", fetched: "Weather data fetched", peak: "Hour used for this level",
    hazard: "Rain hazard", vulnerability: "Vulnerability", score: "Risk ranking score", no: "Unavailable", yes: "Yes",
    location: "Location and sources", mapPin: "Mapped coordinates", modelPin: "Coordinates used by the engine", gpsStatus: "Map pin quality",
    list: "MCG monsoon waterlogging list", ward: "Ward", zone: "Zone", source: "Weather source", cell: "Rain grid cell",
    soil: "Soil moisture grid cell", gridCenter: "Grid centre", linked: "Linked engine record", archived: "Full data sources",
    noLink: "This map point has no linked engine record. Its risk is unassessed.",
    locationHold: "The engine needs vetted coordinates to attach weather and terrain inputs to this point.",
    noScoring: "This spot has no assessment for the selected window.",
    calc: "Terrain and drainage inputs", cause: "MCG’s recorded cause", measurements: "Site measurements",
    drainage: "Drainage causes and points", weight: "Base weight", applied: "Applied weight", component: "Component",
    measured: "Value", points: "Index points", terrainSource: "Terrain and land-cover sources", unknownCause: "Cause missing",
    unknownDetail: "When the cause is missing, the available components are reweighted. The lower and upper bounds use the lowest and highest possible cause scores.",
    vulnerabilityRule: "Built-up share is scaled from 0 to 1. Elevation, relative elevation and slope are scored by their rank among assessed spots. The weighted components give the vulnerability index.",
    causeRule: "The recorded causes are added together and capped at 1.",
    range: "Vulnerability bounds", profile: "Vulnerability profile", rank: "Vulnerability rank", weather: "Weather inputs and results",
    model: "Weather model", assessedHours: "Hours assessed", normalWeather: "The forecast runs separately for each model. A level is shown when more than half of the usable models reach it.",
    replayWeather: "This replay uses recorded satellite rain and ERA5-Land soil moisture. The engine scores each hour of the selected window.",
    noHours: "Hourly inputs are unavailable for this selection.", atPeak: "Inputs at the model’s selected hour", hourly: "All 24 scoring hours",
    inputs: "Source weather inputs and seven-day lookback", lookback: "The first scored hour uses up to 168 hourly inputs. The table includes the lookback and every source hour used in this window.",
    calibration: "Live rain and soil moisture are mapped to the ERA5-Land reference before features are calculated. Source and scoring values are shown below.",
    noCalibration: "The live model used the weather values directly for this run.",
    peakLegend: "Rolling features end at the prediction hour. Empty values are missing inputs.",
    engine: "Severity rules", rainWeights: "Rain hazard weights and thresholds", warning: "Hazard and vulnerability matrix",
    tiers: "Vulnerability tier cutoffs", wetFloor: "Dry-ground factor", riskFloor: "Vulnerability floor for ranking",
    training: "Isolation Forest training years", logged: "Inputs processed with log(1 + value)", hazardNote: "Each row shows the lower and upper input values used to scale the component from 0 to 1. The anomaly contribution is also gated by 24-hour rain and uses the 90th to 100th percentiles.",
    band: "Hazard band", interval: "Hazard range", severity: "Severity", matrixNote: "The hazard band and vulnerability tier set the severity. The ranking score orders spots within a severity level.",
    reasons: "What explains this assessment", flags: "Data quality flags", missingValue: "—", decision: "Prediction time", sourceTime: "Source hour begins",
  },
  hi: {
    back: "इस जगह के नक्शे पर लौटें", map: "नक्शा खोलें", title: "इस जगह का जोखिम कैसे निकाला गया",
    loading: "इस जगह का डेटा लोड हो रहा है…", error: "इस जगह का डेटा लोड नहीं हो सका।", retry: "फिर कोशिश करें",
    missing: "जलभराव की जगह नहीं मिली।", export: "इनपुट और नतीजे डाउनलोड करें", replay: "तूफ़ान का रीप्ले", live: "लाइव पूर्वानुमान",
    time: "समय अवधि", issued: "पूर्वानुमान जारी", fetched: "मौसम डेटा लिया गया", peak: "इस स्तर के लिए चुना गया घंटा",
    hazard: "बारिश का ख़तरा", vulnerability: "संवेदनशीलता", score: "जोखिम क्रम स्कोर", no: "उपलब्ध नहीं", yes: "हाँ",
    location: "जगह और डेटा स्रोत", mapPin: "नक्शे के निर्देशांक", modelPin: "इंजन में इस्तेमाल के निर्देशांक", gpsStatus: "नक्शे के पिन की गुणवत्ता",
    list: "MCG की मानसून जलभराव सूची", ward: "वार्ड", zone: "ज़ोन", source: "मौसम का स्रोत", cell: "बारिश का ग्रिड सेल",
    soil: "मिट्टी की नमी का ग्रिड सेल", gridCenter: "ग्रिड का केंद्र", linked: "इंजन का जुड़ा रिकॉर्ड", archived: "सभी डेटा स्रोत",
    noLink: "इस पिन से कोई इंजन रिकॉर्ड जुड़ा नहीं है। इसका जोखिम आकलन उपलब्ध नहीं है।",
    locationHold: "मौसम और भूभाग के डेटा के लिए इस जगह के सत्यापित निर्देशांक चाहिए।",
    noScoring: "चुनी गई समय अवधि में इस जगह का आकलन उपलब्ध नहीं है।",
    calc: "भूभाग और जल निकासी के इनपुट", cause: "MCG का दर्ज कारण", measurements: "जगह की माप",
    drainage: "जल निकासी के कारण और अंक", weight: "मूल भार", applied: "लागू भार", component: "घटक",
    measured: "मान", points: "सूचकांक के अंक", terrainSource: "भूभाग और भूमि आवरण के स्रोत", unknownCause: "कारण दर्ज नहीं",
    unknownDetail: "कारण उपलब्ध न होने पर बाकी घटकों का भार फिर बाँटा जाता है। निचली और ऊपरी सीमा में कारण के सबसे कम और सबसे अधिक अंक लिए जाते हैं।",
    vulnerabilityRule: "निर्मित क्षेत्र का अनुपात 0 से 1 में बदला जाता है। ऊँचाई, सापेक्ष ऊँचाई और ढलान को आकलित जगहों में उनके क्रम से अंक मिलते हैं। भारित घटकों से संवेदनशीलता सूचकांक बनता है।",
    causeRule: "दर्ज कारणों के अंक जोड़े जाते हैं और अधिकतम मान 1 है।",
    range: "संवेदनशीलता की सीमा", profile: "संवेदनशीलता प्रोफ़ाइल", rank: "संवेदनशीलता क्रम", weather: "मौसम के इनपुट और नतीजे",
    model: "मौसम मॉडल", assessedHours: "आकलित घंटे", normalWeather: "हर मॉडल का पूर्वानुमान अलग चलाया जाता है। आधे से ज़्यादा उपलब्ध मॉडल जिस स्तर तक पहुँचते हैं, वही दिखता है।",
    replayWeather: "रीप्ले में दर्ज सैटेलाइट बारिश और ERA5-Land की मिट्टी की नमी इस्तेमाल होती है। चुनी अवधि के हर घंटे का आकलन होता है।",
    noHours: "इस चयन के लिए हर घंटे के इनपुट उपलब्ध नहीं हैं।", atPeak: "मॉडल के चुने हुए घंटे के इनपुट", hourly: "आकलन के सभी 24 घंटे",
    inputs: "मौसम के स्रोत इनपुट और पिछले सात दिन", lookback: "पहले आकलित घंटे के लिए 168 घंटे तक का डेटा इस्तेमाल होता है। तालिका में पिछले घंटे और इस अवधि के सभी इस्तेमाल हुए स्रोत घंटे हैं।",
    calibration: "लाइव बारिश और मिट्टी की नमी को पहले ERA5-Land के संदर्भ से मिलाया जाता है। स्रोत और आकलन के मान नीचे हैं।",
    noCalibration: "इस बार लाइव मॉडल ने मौसम के मान सीधे इस्तेमाल किए।",
    peakLegend: "चलती गणना की अवधि आकलन समय पर समाप्त होती है। खाली मान के लिए इनपुट उपलब्ध नहीं है।",
    engine: "गंभीरता के नियम", rainWeights: "बारिश के घटकों के भार और सीमाएँ", warning: "ख़तरे और संवेदनशीलता की तालिका",
    tiers: "संवेदनशीलता श्रेणियों की सीमाएँ", wetFloor: "सूखी ज़मीन का गुणक", riskFloor: "क्रम के लिए न्यूनतम संवेदनशीलता गुणक",
    training: "Isolation Forest के प्रशिक्षण वर्ष", logged: "log(1 + value) से बदले गए इनपुट", hazardNote: "हर पंक्ति में घटक को 0 से 1 तक मापने के लिए इस्तेमाल हुई निचली और ऊपरी सीमा है। असामान्य बारिश का योगदान 24 घंटे की बारिश और 90वें से 100वें परसेंटाइल पर निर्भर है।",
    band: "ख़तरे की श्रेणी", interval: "ख़तरे की सीमा", severity: "गंभीरता", matrixNote: "ख़तरे और संवेदनशीलता की श्रेणियाँ गंभीरता तय करती हैं। क्रम स्कोर एक ही स्तर की जगहों का क्रम तय करता है।",
    reasons: "आकलन के कारण", flags: "डेटा की गुणवत्ता", missingValue: "—", decision: "आकलन समय", sourceTime: "स्रोत घंटे की शुरुआत",
  },
};

const NAMES: Record<string, [string, string]> = {
  elevation_m: ["Elevation (m)", "ऊँचाई (मी)"],
  mean_elev_250m: ["Mean elevation within 250 m (m)", "250 मी में औसत ऊँचाई (मी)"],
  relative_elev_m: ["Elevation relative to surroundings (m)", "आसपास से सापेक्ष ऊँचाई (मी)"],
  slope_deg: ["Slope (°)", "ढलान (°)"],
  builtup_pct_250m: ["Built-up land within 250 m (%)", "250 मी में निर्मित क्षेत्र (%)"],
  c_drainage_cause: ["Drainage deficit", "जल निकासी की कमी"], c_imperviousness: ["Built-up land", "निर्मित क्षेत्र"],
  c_low_position: ["Low elevation", "कम ऊँचाई"], c_local_depression: ["Local depression", "स्थानीय निचला भाग"], c_flatness: ["Flat terrain", "समतल भूभाग"],
  cause_no_drainage: ["No drainage", "नाला नहीं"], cause_gmda_drain_overflow: ["GMDA drain overflow", "GMDA नाला उफान"],
  cause_low_lying: ["Low-lying area", "निचला इलाका"], cause_drain_blockage: ["Blocked drain", "बंद नाला"],
  cause_external_runoff: ["Runoff from elsewhere", "बाहर से बहकर आया पानी"], cause_silted_drain: ["Silted drain", "गाद भरा नाला"],
  rainfall_mm: ["1 h rain (mm)", "1 घंटे की बारिश (मिमी)"], rain_1h_mm: ["1 h rain (mm)", "1 घंटे की बारिश (मिमी)"],
  rain_3h_mm: ["3 h rain (mm)", "3 घंटे की बारिश (मिमी)"], rain_6h_mm: ["6 h rain (mm)", "6 घंटे की बारिश (मिमी)"],
  rain_24h_mm: ["24 h rain (mm)", "24 घंटे की बारिश (मिमी)"], rain_48h_mm: ["48 h rain (mm)", "48 घंटे की बारिश (मिमी)"],
  rain_7d_mm: ["7-day rain (mm)", "7 दिन की बारिश (मिमी)"], rain_max_1h_24h_mm: ["Wettest hour in 24 h (mm)", "24 घंटों में सबसे तेज़ बारिश वाला घंटा (मिमी)"],
  peak_30min_rate_3h_mm_h: ["Peak 30 min rate in 3 h (mm/h)", "3 घंटों में 30 मिनट की सबसे तेज़ दर (मिमी/घंटा)"],
  max_30min_rate_mm_h: ["Peak 30 min rate (mm/h)", "30 मिनट की सबसे तेज़ दर (मिमी/घंटा)"],
  soil_moisture: ["Soil moisture, 0–7 cm (m³/m³)", "मिट्टी की नमी, 0–7 सेमी (m³/m³)"],
  raw_rain_1h_mm: ["Source rain (mm)", "स्रोत की बारिश (मिमी)"], used_rain_1h_mm: ["Rain used (mm)", "इस्तेमाल की बारिश (मिमी)"],
  raw_soil_moisture: ["Source soil moisture (m³/m³)", "स्रोत की मिट्टी की नमी (m³/m³)"],
  used_soil_moisture: ["Soil moisture used (m³/m³)", "इस्तेमाल की मिट्टी की नमी (m³/m³)"],
  c_intensity: ["Rain intensity component", "बारिश की तीव्रता"], c_accumulation: ["Accumulation component", "कुल बारिश"],
  c_wetness: ["Soil wetness component", "मिट्टी का गीलापन"], c_anomaly_wet: ["Unusual rain component", "असामान्य बारिश"],
  anomaly_pct_vs_2023_25: ["Anomaly percentile (0–1)", "असामान्यता परसेंटाइल (0–1)"],
  hazard_index: ["Rain hazard", "बारिश का ख़तरा"], hazard_band: ["Hazard band", "ख़तरे की श्रेणी"],
  warning_level: ["Severity", "गंभीरता"], warning_level_upper: ["Upper-bound severity", "ऊपरी सीमा की गंभीरता"],
  risk_score: ["Risk ranking score", "जोखिम क्रम स्कोर"], risk_score_lo: ["Ranking score lower bound", "स्कोर की निचली सीमा"],
  risk_score_hi: ["Ranking score upper bound", "स्कोर की ऊपरी सीमा"], data_flag: ["Weather quality", "मौसम डेटा की गुणवत्ता"],
  uncertainty_flags: ["Data quality flags", "डेटा की गुणवत्ता"], missing_hours_168h: ["Missing hours in 7 days", "7 दिनों में गायब घंटे"],
  provisional_in_168h: ["Provisional rain within 7 days", "7 दिनों में अस्थायी बारिश डेटा"],
  intensity: ["Intensity", "तीव्रता"], accumulation: ["Accumulation", "कुल बारिश"],
  anomaly: ["Unusual rain", "असामान्य बारिश"], wetness: ["Soil wetness", "मिट्टी का गीलापन"], gate: ["Unusual rain gate (24 h rain)", "असामान्य बारिश की शर्त (24 घंटे की बारिश)"],
  none: ["None", "कोई नहीं"], low: ["Low", "कम"], moderate: ["Moderate", "मध्यम"], high: ["High", "उच्च"], severe: ["Severe", "गंभीर"],
  "as printed": ["From the MCG list", "MCG सूची से"], corrected: ["Corrected", "सुधारा गया"], approximate: ["Approximate", "अनुमानित"],
};

const HAZARD_FIELDS = ["c_intensity", "c_accumulation", "c_anomaly_wet", "c_wetness", "anomaly_pct_vs_2023_25", "hazard_index", "hazard_band"];
const RISK_FIELDS = ["warning_level", "warning_level_upper", "risk_score", "risk_score_lo", "risk_score_hi", "data_flag", "uncertainty_flags"];
const labelFor = (key: string, lang: Lang) => NAMES[key]?.[lang === "hi" ? 1 : 0] ?? key.replaceAll("_", " ");
const fmt = (value: number, digits = 3) => value.toLocaleString("en-IN", { maximumFractionDigits: digits });
const pct = (value: number | null) => value == null ? null : `${fmt(value * 100, 2)}%`;
const coord = (pair: [number | null, number | null] | undefined) =>
  pair && pair[0] !== null && pair[1] !== null ? pair.join(", ") : null;

function reading(value: Reading, lang: Lang): string {
  if (value == null || value === "") return TEXT[lang].missingValue;
  if (typeof value === "number") return fmt(value, 5);
  if (typeof value === "boolean") return value ? TEXT[lang].yes : lang === "hi" ? "नहीं" : "No";
  if (LEVELS.includes(value as Level)) return label(value as Level, lang);
  if (value.includes(";")) return value.split(";").map((flag) => FLAG_TEXT[flag]?.[lang] ?? flag).join(" · ");
  return FLAG_TEXT[value]?.[lang] ?? value;
}

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return <section className="min-w-0 rounded-[18px] border border-rule bg-paper p-4 shadow-sm sm:p-6">
    <h2 className="mb-4 max-w-none text-[20px] font-bold tracking-tight sm:text-[23px]">{title}</h2>
    {children}
  </section>;
}

function Facts({ rows, lang }: { rows: [string, Reading][]; lang: Lang }) {
  return <dl className="grid min-w-0 gap-x-6 gap-y-3 sm:grid-cols-2">
    {rows.map(([title, value]) => <div key={title} className="min-w-0 border-b border-rule pb-2.5">
      <dt className="text-xs font-semibold text-muted">{title}</dt>
      <dd className="mt-0.5 break-words text-sm font-medium text-ink">{reading(value, lang)}</dd>
    </div>)}
  </dl>;
}

function Table({ columns, rows, name, scroll = false }: {
  columns: string[]; rows: ReactNode[][]; name: string; scroll?: boolean;
}) {
  return <div className={`overflow-auto rounded-inner border border-rule ${scroll ? "max-h-[360px]" : ""}`}
    tabIndex={0} role="region" aria-label={name}>
    <table aria-label={name} className="w-full border-separate border-spacing-0 text-left text-sm">
      <thead className="sticky top-0 z-10 bg-paper-3 text-ink">
        <tr>{columns.map((column, i) => <th key={i} scope="col" className="border-b border-rule px-3 py-2.5 text-xs font-bold">{column}</th>)}</tr>
      </thead>
      <tbody>
        {rows.map((row, i) => <tr key={i} className={i % 2 ? "bg-paper-2" : "bg-paper"}>
          {row.map((value, j) => <td key={j} className={`border-b border-rule px-3 py-2 align-top last:min-w-0 ${scroll ? "min-w-[115px]" : ""}`}>{value}</td>)}
        </tr>)}
      </tbody>
    </table>
  </div>;
}

function HourTable({ data, time, fields, lang }: { data: HourRow[]; time: "prediction_time" | "hour_start"; fields: string[]; lang: Lang }) {
  const s = TEXT[lang];
  const name = time === "prediction_time" ? s.hourly : s.inputs;
  return <Table name={name} scroll columns={[time === "prediction_time" ? s.decision : s.sourceTime, ...fields.map((key) => labelFor(key, lang))]}
    rows={data.map((row) => [typeof row[time] === "string" ? fmtIst(row[time], lang) : s.missingValue,
      ...fields.map((key) => reading(row[key], lang))])} />;
}

function WeatherInputs({ evidence, lang }: { evidence: SpotEvidence; lang: Lang }) {
  const s = TEXT[lang];
  const [model, setModel] = useState("");
  const { assessment, models, series } = evidence;
  const preferred = Object.keys(series).find((key) => models[key] === assessment?.details.set_by) ?? Object.keys(series)[0] ?? "";
  const selected = model in series ? model : preferred;
  const trace = series[selected];
  const modelPeak = assessment?.details.models?.[selected]?.peak_at ?? assessment?.details.peak_hour;
  const peak = modelPeak && trace?.hourly.find((row) => typeof row.prediction_time === "string"
    && Date.parse(row.prediction_time) === Date.parse(modelPeak));
  const features = evidence.model.features;
  const fields = [...features, ...HAZARD_FIELDS, ...RISK_FIELDS,
    ...(evidence.mode === "replay" ? ["missing_hours_168h", "provisional_in_168h"] : [])];
  const rawFields = evidence.mode === "replay"
    ? ["rain_1h_mm", "soil_moisture", "max_30min_rate_mm_h", "data_flag"]
    : ["raw_rain_1h_mm", "used_rain_1h_mm", "raw_soil_moisture", "used_soil_moisture"];
  return (
    <Panel title={s.weather}>
      <p className="mb-3 max-w-[80ch] text-sm leading-relaxed text-muted">{evidence.mode === "replay" ? s.replayWeather : s.normalWeather}</p>
      {assessment?.details.models && (
        <div className="mb-4">
          <Table name={s.model} columns={[s.model, s.assessedHours, s.hazard, s.score, s.peak, s.severity]}
            rows={Object.entries(models).map(([key, title]) => {
              const run = assessment.details.models?.[key];
              return [title, reading(run?.hours, lang), reading(run?.hazard, lang), reading(run?.risk, lang),
                run?.peak_at ? fmtIst(run.peak_at, lang) : s.missingValue, <Status level={run?.level ?? "UNAVAILABLE"} lang={lang} />];
            })} />
        </div>
      )}
      {!trace ? <p className="rounded-inner bg-paper-2 p-4 text-sm text-muted">{s.noHours}</p> : (
        <div className="space-y-4">
          {Object.keys(series).length > 1 && (
            <label className="inline-flex flex-wrap items-center gap-2 text-sm font-semibold text-ink-2">
              {s.model}
              <select value={selected} onChange={(e) => setModel(e.target.value)} className="field text-sm">
                {Object.keys(series).map((key) => <option key={key} value={key}>{models[key] ?? key}</option>)}
              </select>
            </label>
          )}
          {peak && (
            <div className="rounded-inner border border-rule bg-paper-2 p-3 sm:p-4">
              <h3 className="mb-2 text-[15px] font-bold">{s.atPeak} · {fmtIst(modelPeak, lang)}</h3>
              <Facts lang={lang} rows={features.map((key) => [labelFor(key, lang), peak[key]])} />
            </div>
          )}
          <div>
            <h3 className="text-[16px] font-bold">{s.hourly}</h3>
            <p className="mb-2 mt-1 text-[13px] text-muted">{s.peakLegend}</p>
            <HourTable data={trace.hourly} time="prediction_time" fields={fields} lang={lang} />
          </div>
          <details className="rounded-inner border border-rule bg-paper-2 p-3 sm:p-4">
            <summary className="cursor-pointer text-sm font-bold text-accent">{s.inputs}</summary>
            <p className="my-2 max-w-[85ch] text-[13px] leading-relaxed text-muted">{s.lookback}{" "}
              {evidence.mode === "forecast" && (evidence.calibration ? s.calibration : s.noCalibration)}</p>
            <HourTable data={trace.source_hours} time="hour_start" fields={rawFields} lang={lang} />
          </details>
        </div>
      )}
    </Panel>
  );
}

function SeverityRules({ evidence, lang }: { evidence: SpotEvidence; lang: Lang }) {
  const s = TEXT[lang];
  const { model } = evidence;
  const { thresholds: th, weights } = model;
  const tier = evidence.vulnerability?.score;
  const i = tier == null ? -1 : model.tier_thresholds.findIndex((n) => tier < n);
  const at = tier == null ? -1 : i === -1 ? 3 : i;
  return (
    <Panel title={s.engine}>
      <div className="grid min-w-0 gap-5 lg:grid-cols-2">
        <div className="min-w-0">
          <h3 className="mb-2 text-[16px] font-bold">{s.rainWeights}</h3>
          <Table name={s.rainWeights} columns={[s.component, s.interval, s.weight]} rows={[
            [labelFor("intensity", lang), `${fmt(th.int_lo)}–${fmt(th.int_hi)} mm`, pct(weights.intensity)],
            [labelFor("accumulation", lang), `${fmt(th.acc_lo)}–${fmt(th.acc_hi)} mm`, pct(weights.accumulation)],
            [labelFor("wetness", lang), `${fmt(th.wet_lo, 6)}–${fmt(th.wet_hi, 6)} m³/m³`, s.missingValue],
            [labelFor("gate", lang), `${fmt(th.gate_lo)}–${fmt(th.gate_hi)} mm`, pct(weights.anomaly)],
          ]} />
          <p className="mt-2 text-xs leading-relaxed text-muted">{s.hazardNote}</p>
          <p className="my-3 overflow-wrap-anywhere rounded-inner bg-paper-2 p-2.5 font-mono text-xs">
            H = 100 × ({weights.intensity} × I + {weights.accumulation} × A + {weights.anomaly} × P) × ({model.wetness_floor} + {fmt(1 - model.wetness_floor)} × W)
          </p>
          <Facts lang={lang} rows={[[s.training, model.training_years.join(" · ")], [s.logged, model.log1p.map((key) => labelFor(key, lang)).join(" · ")]]} />
        </div>
        <div className="min-w-0">
          <h3 className="mb-2 text-[16px] font-bold">{s.warning}</h3>
          <Table name={s.warning} columns={[s.band, s.interval, "Q1", "Q2", "Q3", "Q4"]}
            rows={model.bands.map(([min, max, band]) => [labelFor(band, lang), `${min} ≤ H ${max > 100 ? "≤ 100" : `< ${max}`}`,
              ...["Q1", "Q2", "Q3", "Q4"].map((q, index) => <span className={at === index ? "font-bold text-accent" : undefined}>{label(model.warning_matrix[band][q], lang)}</span>)])} />
          <p className="mt-2 text-xs leading-relaxed text-muted">{s.matrixNote}</p>
          <Facts lang={lang} rows={[[s.tiers, model.tier_thresholds.join(" · ")], [s.riskFloor, model.vulnerability_floor]]} />
          <p className="mt-3 rounded-inner bg-paper-2 p-2.5 font-mono text-xs">
            R = H × ({model.vulnerability_floor} + {fmt(1 - model.vulnerability_floor)} × V / 100)
          </p>
        </div>
      </div>
    </Panel>
  );
}

function Terrain({ evidence, lang }: { evidence: SpotEvidence; lang: Lang }) {
  const s = TEXT[lang];
  const v = evidence.vulnerability;
  if (!v) return null;
  return (
    <Panel title={s.calc}>
      <p className="mb-3 text-sm leading-relaxed text-ink-2"><strong>{s.cause}</strong> · {v.cause_text || s.unknownCause}</p>
      {v.score == null ? <p className="mb-3 text-sm text-muted">{s.locationHold}</p> : null}
      <Facts lang={lang} rows={[
        ...Object.entries(v.inputs).map(([key, value]): [string, Reading] => [labelFor(key, lang), value]),
        [s.terrainSource, v.metadata.geo_feature_source],
      ]} />
      <p className="my-3 max-w-[82ch] text-sm leading-relaxed text-muted">{s.vulnerabilityRule}</p>
      <Table name={s.calc} columns={[s.component, s.measured, s.weight, s.applied, s.points]}
        rows={v.components.map((c) => [labelFor(c.key, lang), reading(c.value, lang), pct(c.weight), pct(c.applied_weight) ?? s.missingValue, reading(c.points, lang)])} />
      <details className="mt-3 rounded-inner border border-rule bg-paper-2 p-3">
        <summary className="cursor-pointer text-sm font-bold text-accent">{s.drainage}</summary>
        <p className="my-2 text-xs text-muted">{s.causeRule}</p>
        <Table name={s.drainage} columns={[s.component, s.measured, s.points]} rows={v.causes.map((cause) => [
          labelFor(cause.key, lang), reading(v.metadata.cause_component_status === "unknown_not_zero" ? null : cause.present === 1, lang), fmt(cause.points),
        ])} />
      </details>
      {v.metadata.index_lower_if_cause_unknown != null && (
        <p className="mt-3 rounded-inner bg-saffron-soft p-3 text-sm text-saffron-ink">
          <b>{s.range}</b> · {reading(v.metadata.index_lower_if_cause_unknown, lang)}–{reading(v.metadata.index_upper_if_cause_unknown, lang)}. {s.unknownDetail}
        </p>
      )}
    </Panel>
  );
}

export default function SpotDetail({ pointId, window: key, replay, lang }: {
  pointId?: string; window: WindowKey; replay: boolean; lang: Lang;
}) {
  const s = TEXT[lang];
  const identity = pointId ? pointHref("spot", pointId, key, replay) : "";
  const [load, setLoad] = useState<{ identity: string; data?: SpotEvidence; error?: string } | null>(null);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    if (!pointId) return;
    const controller = new AbortController();
    fetchSpotEvidence(pointId, key, replay, controller.signal).then((data) => {
      if (!controller.signal.aborted) setLoad({ identity, data });
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setLoad({ identity, error: String(error instanceof Error ? error.message : error) });
    });
    return () => controller.abort();
  }, [identity, pointId, key, replay, retry]);
  const current = load?.identity === identity ? load : null;
  const evidence = current?.data;
  const assessment = evidence?.assessment;
  const windowRange = evidence
    ? `${fmtIst(evidence.window.start, lang)} – ${fmtIst(evidence.window.end, lang)} IST` : "";
  const exportData = () => {
    if (!evidence) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(evidence, null, 2)], { type: "application/json" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `${pointId}-${key}-${evidence.mode}-inputs.json`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  return (
    <article className="mx-auto max-w-[1280px] space-y-4 px-4 py-5 sm:px-7 sm:py-7">
      <a href={pointId ? pointHref("map", pointId, key, replay) : "#/map"} className="inline-flex min-h-10 items-center gap-2 rounded-inner text-sm font-bold text-accent hover:underline">
        <span aria-hidden>←</span> {pointId ? s.back : s.map}
      </a>
      <header className="rounded-[18px] border border-rule bg-paper-2 p-4 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-xs font-bold text-muted">{s.title}</p>
            <h1 className="mt-2 max-w-none text-[clamp(1.55rem,3.4vw,2.7rem)] font-bold text-ink">{evidence?.point.name ?? pointId ?? s.missing}</h1>
            {pointId && <p className="mt-2 text-sm text-muted">{pointId} · {replay ? s.replay : s.live}</p>}
          </div>
          {evidence && <button type="button" className="btn" onClick={exportData}>{s.export}</button>}
        </div>
        {pointId && <nav aria-label={s.time} className="mt-4 flex flex-wrap gap-2">
          {WINDOWS.map((win) => <a key={win} href={pointHref("spot", pointId, win, replay)} aria-current={win === key ? "page" : undefined}
            className={`btn ${win === key ? "btn--primary" : ""}`}>{windowName(win, replay, lang)}</a>)}
        </nav>}
        {evidence && <div className="mt-4 grid gap-4 border-t border-rule pt-4 md:grid-cols-[1fr_1fr]">
          <div>
            <Status level={assessment?.level ?? "UNAVAILABLE"} lang={lang} big />
            <p className="mt-2 text-sm text-muted">{windowRange}</p>
            {assessment?.details.peak_hour && <p className="mt-1 text-sm text-muted">{s.peak} · {fmtIst(assessment.details.peak_hour, lang)}</p>}
          </div>
          <div className="grid grid-cols-3 gap-2">
            {([[s.hazard, assessment?.details.hazard], [s.vulnerability, evidence.vulnerability?.score], [s.score, assessment?.details.risk]] as const).map(([title, value]) => (
              <div key={title} className="rounded-inner border border-rule bg-paper p-2.5">
                <p className="text-xs font-semibold text-muted">{title}</p>
                <p className="mt-1 text-lg font-bold">{reading(value, lang)}</p>
              </div>
            ))}
          </div>
        </div>}
      </header>
      {pointId && !current && <p role="status" className="p-4 text-sm text-muted">{s.loading}</p>}
      {current?.error && (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-inner border border-rule bg-paper-2 p-4 text-sm">
          <span>{current.error === "404" ? s.missing : s.error}</span>
          {current.error !== "404" && <button className="btn btn--sm" type="button" onClick={() => { setLoad(null); setRetry((n) => n + 1); }}>{s.retry}</button>}
        </div>
      )}
      {evidence && (
        <>
          {!assessment || assessment.level === "UNAVAILABLE" ? (
            <p role="status" className="rounded-inner bg-saffron-soft p-4 text-sm text-saffron-ink">
              {!assessment ? s.noLink : assessment.reasons[0]?.[lang] ?? evidence.unavailable_reason ?? s.noScoring}
            </p>
          ) : (
            <Panel title={s.reasons}>
              <ul className="list-disc space-y-1 pl-5 text-sm leading-relaxed text-ink-2">
                {assessment.reasons.map((reason) => <li key={reason.code}>{reason[lang]}</li>)}
              </ul>
              {assessment.rain && <p className="mt-3 text-sm text-muted">{rainText(assessment.rain, lang)}</p>}
              {!!assessment.details.flags.length && <p className="mt-2 text-xs text-muted">{s.flags} · {assessment.details.flags.map((flag) => FLAG_TEXT[flag]?.[lang] ?? flag).join(" · ")}</p>}
            </Panel>
          )}
          <Panel title={s.location}>
            <Facts lang={lang} rows={[
              [s.list, evidence.point.landmark || evidence.point.name],
              [s.mapPin, coord([evidence.point.lat, evidence.point.lon])],
              [s.modelPin, coord(evidence.vulnerability?.coordinates)],
              [s.gpsStatus, labelFor(evidence.point.gps_status, lang)],
              [s.linked, evidence.hotspot_id],
              [s.ward, evidence.point.ward], [s.zone, evidence.point.zone],
              [s.source, evidence.source],
              [s.model, evidence.engine_model],
              [s.cell, evidence.cell ? `${evidence.cell.rain_cell ?? evidence.cell.id} · ${coord(evidence.cell.rain_center)}` : null],
              [s.soil, evidence.cell ? `${evidence.cell.soil_cell ?? evidence.cell.id} · ${coord(evidence.cell.soil_center ?? evidence.cell.rain_center)}` : null],
              ...(evidence.issued_at ? [[s.issued, fmtIst(evidence.issued_at, lang)] as [string, string]] : []),
              ...(evidence.fetched_at ? [[s.fetched, fmtIst(evidence.fetched_at, lang)] as [string, string]] : []),
              ...(assessment?.details.profile_text ? [[s.profile, assessment.details.profile_text[lang]] as [string, string]] : []),
              ...(assessment?.details.rank ? [[s.rank, assessment.details.rank] as [string, number]] : []),
            ]} />
            <a className="mt-2 inline-flex min-h-9 items-center text-sm font-bold text-accent hover:underline" href="#/about/sources">{s.archived} →</a>
          </Panel>
          <Terrain evidence={evidence} lang={lang} />
          <WeatherInputs evidence={evidence} lang={lang} />
          <SeverityRules evidence={evidence} lang={lang} />
        </>
      )}
    </article>
  );
}
