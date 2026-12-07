// One MCG waterlogging point's flood risk, from the MCG risk engine, in plain words:
// the expected level, the rain expected, when it peaks, why, and what to do. The formula, the
// hazard and vulnerability scores and the model details are folded away under "Technical details".
import type { Lang } from "../i18n";
import {
  type EngineView, type Level, type Row, type WindowKey, COLOR, STATUS, WINDOWS, fmtIst, label, rainText, windowName,
} from "../engine";

const T = {
  en: {
    title: "Flood risk here", rain: "Expected rain", peak: "Highest risk", from: "from about", why: "Why", advice: "What to do",
    loading: "Loading the risk engine's results…", failed: "The risk engine's results couldn't be loaded, so there is no risk level right now. That does not mean it is safe.",
    tech: "Technical details (formula, scores, models)", formula: "How the level is set",
    riskLine: (r: number, h: number, v: number, f: number) => `risk ${r} = hazard ${h} × (${f} + ${+(1 - f).toFixed(2)} × vulnerability ${v}/100)`,
    range: (lo: number, hi: number) => `Range ${lo}–${hi}: MCG gives no cause for this spot, so its vulnerability is a range.`,
    band: "hazard band", hazardParts: "Hazard from the rain",
    hazardLine: (i: number, a: number, an: number, w: number) => `hazard = 100 × (0.45 × ${i} + 0.35 × ${a} + 0.20 × ${an}) × (0.6 + 0.4 × ${w})`,
    parts: { intensity: "short bursts (3 h rain)", accumulation: "rain over the day (24 h)", anomaly: "unusual pattern (Isolation Forest)", wetness: "wet ground (soil moisture)" },
    inputs: (r3: number | null, r24: number | null, sm: number | null) => `At the peak hour: ${r3 ?? "–"} mm in 3 h, ${r24 ?? "–"} mm in 24 h, soil moisture ${sm ?? "–"} m³/m³.`,
    pct: (p: number) => `The pattern is more unusual than ${Math.floor(p * 100)}% of monsoon hours in 2023–25.`,
    vuln: "Vulnerability of this spot", vLine: (v: number, tier: string, rank: number | null | undefined, n: number) =>
      `${v}/100 · ${tier}${rank ? ` · rank ${rank} of ${n} scored spots` : ""}`,
    stability: (s: string) => `rank stability: ${s}`, profile: "Profile (K-Means)", driver: "main driver",
    drivers: { imperviousness: "paved, built-up ground", drainage_cause: "MCG's recorded drainage cause" } as Record<string, string>,
    action: "MCG's action for this level", models: "Weather models (each scored separately)",
    modelNote: "The level shown is the one most of the models reach. Agreement between models is not a statistical confidence.",
    flags: "Notes", engine: "Engine", issued: "forecast issued", fetched: "weather data fetched", replay: "Historical storm replay of",
    notProb: "Risk levels are relative severity from rain and the spot's vulnerability, not probabilities of waterlogging.",
    expLive: "Experimental: live predictions have not yet been validated against enough real flooding.",
    replayNote: "Recorded satellite rain, run through the engine afterwards: not a forecast anyone had at the time.",
    hours: (n: number) => `${n} h scored`,
    model: "What the model used", modelAt: (t: string) => `At the hour that set this level: ${t} IST`,
    outputs: "Model results", anomalyPct: "Unusual-rain percentile (Isolation Forest)", hazard: "Rain hazard (0–100)",
    V: "Vulnerability of the spot (0–100)", risk: "Risk score", level: "Severity",
  },
  hi: {
    title: "यहाँ जलभराव का जोखिम", rain: "अनुमानित बारिश", peak: "सबसे ज़्यादा जोखिम", from: "लगभग शुरुआत", why: "क्यों", advice: "क्या करें",
    loading: "रिस्क इंजन के नतीजे लोड हो रहे हैं…", failed: "रिस्क इंजन के नतीजे लोड नहीं हुए, इसलिए अभी जोखिम का स्तर नहीं है। इसका मतलब यह नहीं कि यहाँ सुरक्षित है।",
    tech: "तकनीकी जानकारी (फ़ॉर्मूला, स्कोर, मॉडल)", formula: "स्तर कैसे तय होता है",
    riskLine: (r: number, h: number, v: number, f: number) => `जोखिम ${r} = ख़तरा ${h} × (${f} + ${+(1 - f).toFixed(2)} × संवेदनशीलता ${v}/100)`,
    range: (lo: number, hi: number) => `दायरा ${lo}–${hi}: MCG ने इस जगह का कारण नहीं बताया, इसलिए संवेदनशीलता एक दायरा है।`,
    band: "ख़तरे की श्रेणी", hazardParts: "बारिश से ख़तरा",
    hazardLine: (i: number, a: number, an: number, w: number) => `ख़तरा = 100 × (0.45 × ${i} + 0.35 × ${a} + 0.20 × ${an}) × (0.6 + 0.4 × ${w})`,
    parts: { intensity: "तेज़ बौछारें (3 घंटे)", accumulation: "दिन भर की बारिश (24 घंटे)", anomaly: "असामान्य पैटर्न (Isolation Forest)", wetness: "गीली ज़मीन (मिट्टी की नमी)" },
    inputs: (r3: number | null, r24: number | null, sm: number | null) => `सबसे ज़्यादा जोखिम के घंटे पर: 3 घंटे में ${r3 ?? "–"} मिमी, 24 घंटे में ${r24 ?? "–"} मिमी, मिट्टी की नमी ${sm ?? "–"} m³/m³।`,
    pct: (p: number) => `यह पैटर्न 2023–25 के मानसून के ${Math.floor(p * 100)}% घंटों से ज़्यादा असामान्य है।`,
    vuln: "इस जगह की संवेदनशीलता", vLine: (v: number, tier: string, rank: number | null | undefined, n: number) =>
      `${v}/100 · ${tier}${rank ? ` · ${n} में ${rank}वाँ` : ""}`,
    stability: (s: string) => `रैंक की स्थिरता: ${s}`, profile: "प्रोफ़ाइल (K-Means)", driver: "मुख्य कारण",
    drivers: { imperviousness: "पक्की, निर्मित ज़मीन", drainage_cause: "MCG का दर्ज नाली कारण" } as Record<string, string>,
    action: "इस स्तर पर MCG की कार्रवाई", models: "मौसम मॉडल (हर एक अलग से)",
    modelNote: "दिखाया गया स्तर वह है जिस तक ज़्यादातर मॉडल पहुँचते हैं। मॉडलों की सहमति कोई सांख्यिकीय भरोसा नहीं है।",
    flags: "टिप्पणियाँ", engine: "इंजन", issued: "पूर्वानुमान जारी", fetched: "मौसम डेटा लिया गया", replay: "तूफ़ान का ऐतिहासिक रीप्ले:",
    notProb: "जोखिम के स्तर बारिश और जगह की संवेदनशीलता से तुलनात्मक गंभीरता हैं, जलभराव की संभावना नहीं।",
    expLive: "प्रायोगिक: लाइव पूर्वानुमान अभी पर्याप्त असली जलभराव से जाँचे नहीं गए हैं।",
    replayNote: "दर्ज सैटेलाइट बारिश, बाद में इंजन से चलाई गई: उस समय किसी के पास यह पूर्वानुमान नहीं था।",
    hours: (n: number) => `${n} घंटे का आकलन`,
    model: "मॉडल ने क्या इस्तेमाल किया", modelAt: (t: string) => `उस घंटे पर जिसने यह स्तर तय किया: ${t} IST`,
    outputs: "मॉडल के नतीजे", anomalyPct: "असामान्य बारिश पर्सेंटाइल (Isolation Forest)", hazard: "बारिश का ख़तरा (0–100)",
    V: "जगह की संवेदनशीलता (0–100)", risk: "जोखिम स्कोर", level: "गंभीरता",
  },
};

export const FLAG_TEXT: Record<string, { en: string; hi: string }> = {
  "weather_qc:imerg_provisional": { en: "2026 satellite rain is NASA's provisional early run", hi: "2026 की सैटेलाइट बारिश NASA का अस्थायी आँकड़ा है" },
  near_weather_cell_edge: { en: "near the edge of a weather cell", hi: "मौसम ग्रिड के किनारे पर" },
  vulnerability_rank_unstable: { en: "vulnerability rank changes with the assumptions", hi: "संवेदनशीलता रैंक मान्यताओं के साथ बदलती है" },
  vulnerability_cause_unknown_range: { en: "MCG cause unknown, so risk is a range", hi: "MCG कारण अज्ञात, जोखिम एक दायरे में" },
  hazard_unavailable: { en: "weather data missing", hi: "मौसम डेटा नहीं" },
  "weather_qc:forecast": { en: "forecast rain, not measured rain", hi: "पूर्वानुमानित बारिश, मापी हुई नहीं" },
  models_disagree: { en: "the weather models disagree", hi: "मौसम मॉडल असहमत हैं" },
  some_models_unavailable: { en: "a weather model's data is missing", hi: "एक मौसम मॉडल का डेटा नहीं" },
  hours_missing: { en: "some hours couldn't be scored (data missing)", hi: "कुछ घंटों का आकलन नहीं हो सका (डेटा नहीं)" },
};

/** The level as words with its colour dot (index.css .status). */
export function Status({ level, lang = "en", big = false }: { level: Level; lang?: Lang; big?: boolean }) {
  return <span className={`status ${STATUS[level]} ${big ? "!min-h-8 !px-3 !text-[15px]" : ""}`}>{label(level, lang)}</span>;
}

const n = (x: number | null | undefined, d = 2) => (x === null || x === undefined ? "–" : +x.toFixed(d));

/** The engine's model inputs (flood_ml_engine/config/hazard_model_*_config.json "if_features"), in words with units. */
const INPUT: Record<string, { en: string; hi: string; unit: string }> = {
  rain_1h_mm: { en: "Rain in that hour", hi: "उस घंटे की बारिश", unit: "mm" },
  rainfall_mm: { en: "Rain in that hour", hi: "उस घंटे की बारिश", unit: "mm" },
  rain_3h_mm: { en: "Rain, last 3 h", hi: "बारिश, पिछले 3 घंटे", unit: "mm" },
  rain_6h_mm: { en: "Rain, last 6 h", hi: "बारिश, पिछले 6 घंटे", unit: "mm" },
  rain_24h_mm: { en: "Rain, last 24 h", hi: "बारिश, पिछले 24 घंटे", unit: "mm" },
  rain_48h_mm: { en: "Rain, last 48 h", hi: "बारिश, पिछले 48 घंटे", unit: "mm" },
  rain_7d_mm: { en: "Rain, last 7 days", hi: "बारिश, पिछले 7 दिन", unit: "mm" },
  rain_max_1h_24h_mm: { en: "Wettest hour in the last 24 h", hi: "पिछले 24 घंटे का सबसे गीला घंटा", unit: "mm" },
  peak_30min_rate_3h_mm_h: { en: "Peak 30-min rain rate, last 3 h", hi: "पिछले 3 घंटे में 30 मिनट की सबसे तेज़ दर", unit: "mm/h" },
  soil_moisture: { en: "Soil moisture", hi: "मिट्टी की नमी", unit: "m³/m³" },
};

/** The model's inputs and results for this spot, at the hour that set its level: only values the engine returned. */
function ModelInputs({ d, level, lang }: { d: NonNullable<Row["details"]>; level: Level; lang: Lang }) {
  const s = T[lang];
  const inputs = d.model_inputs ?? (d.inputs ? { rain_3h_mm: d.inputs.rain_3h_mm, rain_24h_mm: d.inputs.rain_24h_mm, soil_moisture: d.inputs.soil_moisture } : null);
  if (!inputs) return null;
  const line = (k: string, name: string, value: string) => (
    <div key={k} className="flex items-baseline justify-between gap-3 border-b border-rule py-1 last:border-b-0">
      <dt className="text-ink-2">{name}</dt><dd className="m-0 shrink-0 font-semibold tabular-nums">{value}</dd>
    </div>
  );
  return (
    <div className="mt-3 rounded-inner border border-rule bg-paper-2 px-2.5 py-2 text-[12.5px]">
      <h4 className="text-[12.5px] font-bold text-ink">{s.model}</h4>
      {d.peak_hour && <p className="text-[11.5px] text-muted">{s.modelAt(fmtIst(d.peak_hour, lang))}</p>}
      <dl className="mt-1">
        {Object.entries(inputs).map(([k, v]) => line(k, INPUT[k]?.[lang] ?? k.replace(/_/g, " "), v === null || v === undefined ? "–" : `${v} ${INPUT[k]?.unit ?? ""}`))}
      </dl>
      <h4 className="mt-2 text-[12.5px] font-bold text-ink">{s.outputs}</h4>
      <dl className="mt-1">
        {d.components?.anomaly_pct !== null && d.components?.anomaly_pct !== undefined && line("pct", s.anomalyPct, `${Math.floor(d.components.anomaly_pct * 100)}%`)}
        {d.hazard !== null && d.hazard !== undefined && line("hz", s.hazard, `${d.hazard}${d.hazard_band ? ` (${d.hazard_band})` : ""}`)}
        {d.V !== null && line("v", s.V, `${d.V}${d.tier ? ` (${d.tier})` : ""}`)}
        {d.risk !== null && d.risk !== undefined && line("r", s.risk, `${d.risk}`)}
        {line("lv", s.level, label(level, lang))}
      </dl>
    </div>
  );
}

export default function RiskCard({ rows, view, error, win, onWin, lang, sim }: {
  rows: Record<WindowKey, Row | undefined> | null; view: EngineView | null; error: string | null;
  win: WindowKey; onWin: (w: WindowKey) => void; lang: Lang; sim: boolean;
}) {
  const s = T[lang];
  const r = rows?.[win];
  const level: Level = r?.level ?? "UNAVAILABLE";
  const meta = view?.levels[level];
  const d = r?.details;
  const live = view?.mode === "forecast";
  return (
    <section aria-label={s.title} className="rounded-inner border border-rule bg-paper px-3 py-3">
      <h3 className="text-[12px] font-bold uppercase tracking-wide text-muted">{s.title}</h3>
      <div role="group" aria-label={s.title} className="mt-2 grid grid-cols-2 gap-1.5">
        {WINDOWS.map((k) => {
          const lv: Level = rows?.[k]?.level ?? "UNAVAILABLE";
          return (
            <button key={k} type="button" aria-pressed={win === k} onClick={() => onWin(k)}
              className={`flex items-center gap-2 rounded-inner border px-2 py-1.5 text-left text-[12.5px] ${win === k ? "border-accent bg-accent-soft" : "border-rule bg-paper"}`}>
              <i className="inline-block h-3 w-3 shrink-0 rounded-full border border-[#15232c]" style={{ background: COLOR[lv] }} aria-hidden />
              <span className="min-w-0"><span className="block font-semibold">{windowName(k, sim, lang)}</span>
                <span className="block text-ink-2">{label(lv, lang)}</span></span>
            </button>
          );
        })}
      </div>

      <div className="mt-3"><Status level={level} lang={lang} big /></div>
      {!view && <p className="mt-2 text-[13px] text-ink-2">{error ? s.failed : s.loading}</p>}

      {r && (
        <dl className="mt-3 space-y-1.5 text-[13.5px]">
          {rainText(r.rain, lang) && (
            <div><dt className="inline font-semibold">{s.rain}: </dt><dd className="inline">{rainText(r.rain, lang)}</dd></div>
          )}
          {r.peak_at && (
            <div><dt className="inline font-semibold">{s.peak}: </dt>
              <dd className="inline">{fmtIst(r.peak_at, lang)}{r.onset_at && r.onset_at !== r.peak_at ? ` (${s.from} ${fmtIst(r.onset_at, lang)})` : ""}</dd></div>
          )}
        </dl>
      )}
      {r && r.reasons.length > 0 && (
        <>
          <h4 className="mt-3 text-[12.5px] font-bold text-ink-2">{s.why}</h4>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-[13.5px]">
            {r.reasons.map((x) => <li key={x.code}>{x[lang]}</li>)}
          </ul>
        </>
      )}
      {r && d && level !== "UNAVAILABLE" && <ModelInputs d={d} level={level} lang={lang} />}
      {meta && (
        <>
          <h4 className="mt-3 text-[12.5px] font-bold text-ink-2">{s.advice}</h4>
          <p className="mt-1 text-[13.5px] font-medium">{meta.advice[lang]}</p>
        </>
      )}

      {r && d && view && (
        <details className="mt-3 rounded-inner bg-paper-2 px-2.5 py-2 text-[12.5px]">
          <summary className="cursor-pointer font-semibold text-accent">{s.tech}</summary>
          <div className="mt-2 space-y-2.5 text-ink-2">
            {d.risk !== undefined && d.risk !== null && d.hazard !== null && d.hazard !== undefined && d.V !== null && (
              <div>
                <p className="font-semibold text-ink">{s.formula}</p>
                <p className="font-mono text-[11.5px]">{s.riskLine(d.risk, d.hazard, d.V, view.vuln_floor)}</p>
                <p>{s.band}: {d.hazard_band}</p>
                {d.risk_lo !== null && d.risk_hi !== null && d.risk_lo !== undefined && d.risk_hi !== undefined && d.risk_lo !== d.risk_hi && (
                  <p>{s.range(d.risk_lo, d.risk_hi)}</p>
                )}
              </div>
            )}
            {d.components && (
              <div>
                <p className="font-semibold text-ink">{s.hazardParts}</p>
                <p className="font-mono text-[11.5px]">{s.hazardLine(n(d.components.intensity) as number, n(d.components.accumulation) as number,
                  n(d.components.anomaly) as number, n(d.components.wetness) as number)}</p>
                <ul className="mt-0.5 list-disc pl-4">
                  {(["intensity", "accumulation", "anomaly", "wetness"] as const).map((k) => (
                    <li key={k}>{s.parts[k]}: {n(d.components![k])}</li>
                  ))}
                </ul>
                {d.inputs && <p className="mt-0.5">{s.inputs(d.inputs.rain_3h_mm, d.inputs.rain_24h_mm, d.inputs.soil_moisture)}</p>}
                {d.components.anomaly_pct !== null && <p>{s.pct(d.components.anomaly_pct)}</p>}
              </div>
            )}
            {d.V !== null && d.tier && (
              <div>
                <p className="font-semibold text-ink">{s.vuln}</p>
                <p>{s.vLine(d.V, d.tier, d.rank, view.assessable)}{d.rank_stability ? ` · ${s.stability(d.rank_stability)}` : ""}</p>
                {d.profile_text && <p>{s.profile}: {d.profile_text[lang]}</p>}
                {d.top_driver && <p>{s.driver}: {s.drivers[d.top_driver] ?? d.top_driver.replace(/_/g, " ")}</p>}
              </div>
            )}
            {meta?.action && <p><b className="text-ink">{s.action}:</b> {meta.action}</p>}
            {d.models && view.models && (
              <div>
                <p className="font-semibold text-ink">{s.models}</p>
                <ul className="mt-0.5 space-y-0.5">
                  {Object.entries(d.models).map(([m, run]) => (
                    <li key={m} className="flex items-center gap-1.5">
                      <i className="inline-block h-2.5 w-2.5 rounded-full border border-[#15232c]" style={{ background: COLOR[run.level] }} aria-hidden />
                      {view.models?.[m] ?? m}: {label(run.level, lang)}{run.risk !== undefined && run.risk !== null ? ` (risk ${run.risk})` : ""}
                      {run.hours !== undefined ? ` · ${s.hours(run.hours)}` : ""}
                    </li>
                  ))}
                </ul>
                <p className="mt-0.5">{s.modelNote}</p>
              </div>
            )}
            {d.flags.length > 0 && <p><b className="text-ink">{s.flags}:</b> {d.flags.map((f) => FLAG_TEXT[f]?.[lang] ?? f).join(" · ")}</p>}
            <p><b className="text-ink">{s.engine}:</b> {view.engine_model}. {view.source}
              {live && view.issued_at ? ` · ${s.issued} ${fmtIst(view.issued_at, lang)}` : ""}
              {live && view.fetched_at ? ` · ${s.fetched} ${fmtIst(view.fetched_at, lang)}` : ""}
              {!live ? ` · ${s.replay} ${view.date}` : ""}</p>
            <p>{s.notProb}</p>
          </div>
        </details>
      )}
      {view && <p className={`mt-2 text-[11.5px] ${live ? "text-muted" : "font-semibold text-saffron-ink"}`}>{live ? s.expLive : s.replayNote}</p>}
    </section>
  );
}
