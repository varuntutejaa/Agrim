// English / Hindi wording for the public views (Forecast view, masthead, map).
// The officer and jury tools (Simulator, Drainage, MCG desk, Data) stay in
// English. Hindi text should be reviewed by a native speaker before launch.
import type { RiskLevel, WindowRisk } from "./types";

export type Lang = "en" | "hi";

const LANG_KEY = "agrim.lang";
export const savedLang = (): Lang => {
  try { return localStorage.getItem(LANG_KEY) === "hi" ? "hi" : "en"; } catch { return "en"; }
};
export const saveLang = (l: Lang) => {
  try { localStorage.setItem(LANG_KEY, l); } catch { /* private mode */ }
};

export const locale = (l: Lang) => (l === "hi" ? "hi-IN" : "en-IN");

const STR = {
  en: {
    subtitle: "Gurugram waterlogging forecast",
    pilot: "A SustainX 2026 pilot. Not an official website of MCG or the Government of India.",
    pilotShort: "Pilot. Not an official MCG or Government website.",
    skip: "Skip to main content",
    textSize: "Text size",
    textSmaller: "Smaller text",
    textNormal: "Normal text",
    textLarger: "Larger text",
    homeLabel: "Agrim home",
    flag: "Flag of India",
    storedLabel: "Stored copy",
    tabs: { home: "Home", forecast: "Map", simulator: "Simulator", drainage: "Drainage", ops: "MCG desk", field: "Field check", about: "About", login: "MCG staff login", community: "Community" },
    staff: { login: "MCG staff login", signOut: "Sign out", area: "MCG staff", signedInAs: "Signed in as", simOff: "Off", simOn: "On", simOffNote: "Simulator off: the site shows today. Click to replay 23 Aug 2026 with the rain recorded then.", simOnNote: "Simulator on: the site replays 23 Aug 2026 with the rain recorded then (not a forecast available at the time). Click to go back to today.", simPill: "Simulator" },
    showDrainage: "Show drainage",
    nav: {
      mapMenu: "Map views", aboutMenu: "About pages", live: "Live forecast", liveShort: "Live", old: "Old forecast",
      liveNote: "Red, Amber or Green for every hotspot, next 24 h and day 2",
      drainage: "Drainage", drainageNote: "Where the water goes, and the outfalls to clear first",
      sim: "Simulator", simNote: "Design a storm and route pump squads to the riskiest spots",
      xfactor: "X-factor heatmap", xfactorNote: "How prone the ground is, every 100 m of the city",
    },
    layer: {
      title: "Layers", basemap: "Base map", satellite: "Satellite", street: "Street map",
      mode: "Map mode", live: "Live forecast", simulator: "Simulator",
      xFactor: "X-factor (ground proneness)", xFactorNote: "Model output from terrain, drains and land use, 100 m cells. Only the city's top quarter is drawn: pale = top 25%, deep red = top 1%.",
      drains: "Drains and culverts (OSM)", lostWater: "Water bodies built over since 1984", underpasses: "Underpasses (OSM)",
    },
    xTitle: "Ground (X-factor)",
    xLine: (x: number, pct: number | null) => `${Math.round(x)} / 100${pct !== null ? `, higher than ${Math.min(99, Math.floor(pct))}% of the city` : ""}`,
    xNote: "From terrain, drains and land use, on a newer ground model than the figures above, so their numbers can differ. Weights are starting values, not yet fitted to floods.",
    drainsArea: (km2: number) => `${km2} km² of land drains towards it.`,
    updated: "Updated",
    forecast: "Forecast",
    next24: "Next 24 h",
    day2: "Day 2",
    allHotspots: "All hotspots, highest risk first",
    rainLayer: "Rain layer",
    off: "Off",
    past72: "Past 72 h",
    rainLayerNote: "Average of the three forecast models on a 2 km grid. The models themselves are about 9 to 25 km across, so neighbouring points often match.",
    wettest: (mm: number) => `Wettest hotspot: ${mm} mm forecast.`,
    noRain: "No rain forecast at any hotspot.",
    fetched: (d: string, t: string) => `Forecast from ECMWF, GFS and ICON, fetched ${d} at ${t} IST.`,
    methodNote: "Each forecast is compared with ECMWF's 2018 to 2026 monsoon record at that hotspot, then combined with terrain (Copernicus DEM), drains (OpenStreetMap) and built-up land (ESA WorldCover). Method in docs/MODEL.md; sources in docs/SOURCES.md.",
    rulesNote: null as string | null, // English uses the server's note
    confidenceNote: "Confidence (the three dots) shows how many of the three weather models agree that the spot will flood. It is agreement between models, not a calibrated probability.",
    imdNote: "Why not IMD yet: Agrim needs free, hourly, machine-readable rain for every hotspot, plus a 2018 to 2026 record at the same points to judge it against. Open-Meteo serves that for ECMWF, GFS and ICON. IMD gauge and nowcast data are the next input to add.",
    level: { red: "High", amber: "Medium", green: "Low" } as Record<RiskLevel, string>,
    levelLong: { red: "High, flooding likely", amber: "Medium, flooding possible", green: "Low risk" } as Record<RiskLevel, string>,
    countLabel: { red: "High, likely", amber: "Medium, possible", green: "Low" } as Record<RiskLevel, string>,
    col: { hotspot: "Hotspot", rain: "Rain 24h", status: "Status" },
    mm: "mm",
    needsPin: "Needs a pin",
    action: "What MCG should do",
    why: "Why",
    whyWatched: "Why it is watched",
    modelEstimate: "Model estimate",
    chance: "chance of flooding",
    wettestAt: "Wettest",
    pinUnchecked: "Map pin not yet checked by the team.",
    adjusted: "Adjusted by MCG",
    adjustedText: (who: string, from: string) => `${who} changed this from ${from}`,
    confidence: { high: "High confidence", medium: "Medium confidence", low: "Low confidence" },
    downstream: "Risk travels downstream",
    downstreamNote: "Clearing drains at the first hotspot also eases the second.",
    avoid: "Roads to avoid",
    avoidLevel: { red: "Avoid", amber: "Take care" } as Record<"red" | "amber", string>,
    avoidNote: "From Agrim's forecast (a pilot, not an official MCG warning).",
    underpasses: "Underpasses near a High-risk hotspot (not scored on their own)",
    underpassNear: (km: number, name: string) => `${km.toFixed(1)} km from ${name}. Check before driving through.`,
    headline: (c: Record<RiskLevel, number>, lead: string) => {
      const total = c.red + c.amber + c.green;
      const plural = (n: number) => `${n} hotspot${n === 1 ? "" : "s"}`;
      const start = lead ? `${lead} f` : "F";
      if (c.red + c.amber === 0) return `${lead ? `${lead} n` : "N"}o waterlogging expected at any of the ${total} hotspots.`;
      if (c.red === 0) return `${start}looding possible at ${plural(c.amber)}.`;
      return `${start}looding likely at ${plural(c.red)}${c.amber ? `, possible at ${c.amber} more` : ""}.`;
    },
    key: { red: "High, flooding likely", amber: "Medium, flooding possible", green: "Low risk", flow: "Risk flowing downstream" },
    models: (n: number, total: number) => `${n} of ${total} weather models show flooding`,
    coverage: "21 listed, 19 on the map, out of MCG's 159 hotspots. Taken from public reports; the full list needs MCG data.",
    stale: (ago: string, when: string) => `Last updated ${ago} (${when}). The forecast refresh is delayed; treat this as old.`,
    storedTitle: "Stored copy.",
    stored: (ago: string, when: string) => `Last updated ${ago} (${when}). Live data replaces it as soon as the server answers.`,
    waking: "Connecting to the live server. The free server can take up to a minute to wake.",
    down: "Can't reach the live server right now.",
    storedNote: (ago: string) => `Showing the stored copy from ${ago}.`,
    retry: "Try again",
    ago: (hours: number) => hours < 1 ? `${Math.max(1, Math.round(hours * 60))} minutes ago`
      : hours < 48 ? `${Math.round(hours)} hour${Math.round(hours) === 1 ? "" : "s"} ago` : `${Math.round(hours / 24)} days ago`,
    popupRain: (mm: number, peak: number | null) => peak === null ? `${mm} mm in 24 h (IMD rain gauges)` : `${mm} mm in 24 h, peak ${peak} mm/h`,
    flowsTo: (names: string) => `Water flows on to ${names}.`,
    receivesFrom: (names: string) => `Receives water from ${names}.`,
  },
  hi: {
    subtitle: "गुरुग्राम जलभराव पूर्वानुमान",
    pilot: "SustainX 2026 का एक पायलट। यह MCG या भारत सरकार की आधिकारिक वेबसाइट नहीं है।",
    pilotShort: "पायलट। MCG या सरकार की आधिकारिक वेबसाइट नहीं।",
    skip: "मुख्य सामग्री पर जाएँ",
    textSize: "अक्षर का आकार",
    textSmaller: "छोटे अक्षर",
    textNormal: "सामान्य अक्षर",
    textLarger: "बड़े अक्षर",
    homeLabel: "Agrim होम",
    flag: "भारत का राष्ट्रीय ध्वज",
    storedLabel: "सहेजी गई प्रति",
    tabs: { home: "होम", forecast: "नक्शा", simulator: "सिम्युलेटर", drainage: "जल निकासी", ops: "MCG डेस्क", field: "फ़ील्ड जाँच", about: "परिचय", login: "MCG स्टाफ़ लॉगिन", community: "समुदाय" },
    staff: { login: "MCG स्टाफ़ लॉगिन", signOut: "साइन आउट", area: "MCG स्टाफ़", signedInAs: "साइन इन:", simOff: "बंद", simOn: "चालू", simOffNote: "सिम्युलेटर बंद: साइट आज का दिन दिखा रही है। उस समय दर्ज बारिश के साथ 23 अगस्त 2026 का रीप्ले देखने के लिए क्लिक करें।", simOnNote: "सिम्युलेटर चालू: साइट उस समय दर्ज बारिश के साथ 23 अगस्त 2026 का रीप्ले दिखा रही है (उस समय उपलब्ध पूर्वानुमान नहीं)। आज पर लौटने के लिए क्लिक करें।", simPill: "सिम्युलेटर" },
    showDrainage: "जल निकासी दिखाएँ",
    nav: {
      mapMenu: "नक्शे के दृश्य", aboutMenu: "परिचय के पन्ने", live: "लाइव पूर्वानुमान", liveShort: "लाइव", old: "पुराना पूर्वानुमान",
      liveNote: "हर हॉटस्पॉट के लिए लाल, पीला या हरा, अगले 24 घंटे और दूसरा दिन",
      drainage: "जल निकासी", drainageNote: "पानी कहाँ जाता है, और पहले कौन-से निकास साफ़ करें",
      sim: "सिम्युलेटर", simNote: "तूफ़ान बनाएँ और पंप दलों को सबसे जोखिम वाली जगहों पर भेजें",
      xfactor: "X-फ़ैक्टर हीटमैप", xfactorNote: "शहर के हर 100 मीटर पर ज़मीन कितनी जोखिम वाली है",
    },
    layer: {
      title: "परतें", basemap: "आधार नक्शा", satellite: "उपग्रह", street: "सड़क नक्शा",
      mode: "नक्शे का मोड", live: "लाइव पूर्वानुमान", simulator: "सिम्युलेटर",
      xFactor: "X-फ़ैक्टर (ज़मीन का जोखिम)", xFactorNote: "ज़मीन, नालों और उपयोग से बना मॉडल, 100 मी. के खाने। सिर्फ़ शहर का सबसे ऊपर का चौथाई हिस्सा दिखाया है: हल्का = ऊपर के 25%, गहरा लाल = ऊपर के 1%।",
      drains: "नाले और पुलिया (OSM)", lostWater: "1984 के बाद पाटे गए जलाशय", underpasses: "अंडरपास (OSM)",
    },
    xTitle: "ज़मीन (X-फ़ैक्टर)",
    xLine: (x: number, pct: number | null) => `${Math.round(x)} / 100${pct !== null ? `, शहर के ${Math.min(99, Math.floor(pct))}% इलाकों से ज़्यादा` : ""}`,
    xNote: "ज़मीन, नालों और ज़मीन के उपयोग से, ऊपर के आँकड़ों से नए ज़मीनी मॉडल पर, इसलिए संख्याएँ अलग हो सकती हैं। भार अभी शुरुआती हैं, बाढ़ के आँकड़ों पर जाँचे नहीं गए।",
    drainsArea: (km2: number) => `${km2} वर्ग किमी इलाके का पानी इस ओर बहता है।`,
    updated: "अपडेट",
    forecast: "पूर्वानुमान",
    next24: "अगले 24 घंटे",
    day2: "दूसरा दिन",
    allHotspots: "सभी हॉटस्पॉट, सबसे ज़्यादा जोखिम पहले",
    rainLayer: "बारिश की परत",
    off: "बंद",
    past72: "पिछले 72 घंटे",
    rainLayerNote: "तीन मौसम मॉडलों का औसत, लगभग 2 किमी के ग्रिड पर। मॉडल खुद 9 से 25 किमी के होते हैं, इसलिए पास-पास के बिंदु अक्सर एक जैसे दिखते हैं।",
    wettest: (mm: number) => `सबसे ज़्यादा बारिश वाला हॉटस्पॉट: ${mm} मिमी अनुमानित।`,
    noRain: "किसी भी हॉटस्पॉट पर बारिश का अनुमान नहीं।",
    fetched: (d: string, t: string) => `ECMWF, GFS और ICON का पूर्वानुमान, ${d} को ${t} बजे (IST) लिया गया।`,
    methodNote: "हर पूर्वानुमान की तुलना उस हॉटस्पॉट के 2018 से 2026 के मानसूनी रिकॉर्ड से की जाती है, फिर ज़मीन की ऊँचाई, नालों और पक्की ज़मीन के आँकड़े जोड़े जाते हैं। तरीका: docs/MODEL.md; स्रोत: docs/SOURCES.md।",
    confidenceNote: "भरोसा (तीन बिंदु) बताता है कि तीन में से कितने मौसम मॉडल इस जगह जलभराव दिखाते हैं। यह मॉडलों की आपसी सहमति है, जाँची हुई संभावना नहीं।",
    imdNote: "IMD का डेटा अभी क्यों नहीं: Agrim को हर हॉटस्पॉट के लिए मुफ़्त, घंटेवार और मशीन से पढ़ी जा सकने वाली बारिश चाहिए, और उन्हीं जगहों का 2018 से 2026 का रिकॉर्ड भी, ताकि उससे तुलना हो सके। Open-Meteo यह ECMWF, GFS और ICON के लिए देता है। IMD के रेन गेज और नाउकास्ट डेटा अगला कदम हैं।",
    rulesNote: "ये स्कोर लिखित नियमों से बनते हैं; इन्हें अभी पिछली बाढ़ की घटनाओं से जाँचा नहीं गया है। ये संभावना का प्रतिशत नहीं हैं।",
    level: { red: "उच्च", amber: "मध्यम", green: "कम" } as Record<RiskLevel, string>,
    levelLong: { red: "उच्च, जलभराव की प्रबल संभावना", amber: "मध्यम, जलभराव की संभावना", green: "कम जोखिम" } as Record<RiskLevel, string>,
    countLabel: { red: "उच्च, प्रबल", amber: "मध्यम, संभव", green: "कम" } as Record<RiskLevel, string>,
    col: { hotspot: "हॉटस्पॉट", rain: "24 घं. बारिश", status: "स्थिति" },
    mm: "मिमी",
    needsPin: "स्थान तय नहीं",
    action: "MCG को क्या करना चाहिए",
    why: "क्यों",
    whyWatched: "इस पर नज़र क्यों",
    modelEstimate: "मॉडल का अनुमान",
    chance: "जलभराव की संभावना",
    wettestAt: "सबसे तेज़ बारिश",
    pinUnchecked: "नक्शे पर स्थान की जाँच अभी बाकी है।",
    adjusted: "MCG ने बदला",
    adjustedText: (who: string, from: string) => `${who} ने इसे ${from} से बदला`,
    confidence: { high: "भरोसा: ऊँचा", medium: "भरोसा: मध्यम", low: "भरोसा: कम" },
    downstream: "जोखिम नीचे की ओर बहता है",
    downstreamNote: "पहले हॉटस्पॉट पर नाले साफ़ करने से दूसरे पर भी राहत मिलती है।",
    avoid: "इन रास्तों से बचें",
    avoidLevel: { red: "बचें", amber: "सावधानी रखें" } as Record<"red" | "amber", string>,
    avoidNote: "Agrim के पूर्वानुमान से (यह एक पायलट है, MCG की आधिकारिक चेतावनी नहीं)।",
    underpasses: "उच्च जोखिम वाले हॉटस्पॉट के पास के अंडरपास (इनका अलग से आकलन नहीं होता)",
    underpassNear: (km: number, name: string) => `${name} से ${km.toFixed(1)} किमी। गुज़रने से पहले देख लें।`,
    headline: (c: Record<RiskLevel, number>, _lead: string) => {
      const total = c.red + c.amber + c.green;
      if (c.red + c.amber === 0) return `${total} में से किसी भी हॉटस्पॉट पर जलभराव की आशंका नहीं।`;
      if (c.red === 0) return `${c.amber} हॉटस्पॉट पर जलभराव की संभावना।`;
      return `${c.red} हॉटस्पॉट पर जलभराव की प्रबल संभावना${c.amber ? `, ${c.amber} और पर संभावना` : ""}।`;
    },
    key: { red: "उच्च, जलभराव की प्रबल संभावना", amber: "मध्यम, जलभराव की संभावना", green: "कम जोखिम", flow: "जोखिम नीचे की ओर" },
    models: (n: number, total: number) => `${total} में से ${n} मौसम मॉडल जलभराव दिखाते हैं`,
    coverage: "MCG के 159 में से 21 हॉटस्पॉट सार्वजनिक रिपोर्टों से सूची में हैं, इनमें से 19 नक्शे पर। पूरी सूची के लिए MCG का डेटा चाहिए।",
    stale: (ago: string, when: string) => `आखिरी अपडेट ${ago} (${when})। पूर्वानुमान अपडेट होने में देरी है; इसे पुराना मानें।`,
    storedTitle: "सहेजी गई प्रति।",
    stored: (ago: string, when: string) => `आखिरी अपडेट ${ago} (${when})। सर्वर के जवाब देते ही लाइव डेटा दिखेगा।`,
    waking: "लाइव सर्वर से जुड़ रहे हैं। मुफ़्त सर्वर को चालू होने में एक मिनट तक लग सकता है।",
    down: "अभी लाइव सर्वर से संपर्क नहीं हो पा रहा।",
    storedNote: (ago: string) => `${ago} की सहेजी गई प्रति दिखाई जा रही है।`,
    retry: "फिर कोशिश करें",
    ago: (hours: number) => hours < 1 ? `${Math.max(1, Math.round(hours * 60))} मिनट पहले`
      : hours < 48 ? `${Math.round(hours)} घंटे पहले` : `${Math.round(hours / 24)} दिन पहले`,
    popupRain: (mm: number, peak: number | null) => peak === null ? `24 घंटे में ${mm} मिमी (IMD रेन गेज)` : `24 घंटे में ${mm} मिमी, सबसे तेज़ ${peak} मिमी/घंटा`,
    flowsTo: (names: string) => `यहाँ से पानी ${names} की ओर जाता है।`,
    receivesFrom: (names: string) => `यहाँ ${names} से पानी आता है।`,
  },
};

export const t = (l: Lang) => STR[l];

// The public Forecast view says what MCG should do in plain words; crew timings
// (T-12, T-3) stay on the officer tools (Simulator, MCG desk), which are English.
const PUBLIC_ACTIONS: Record<Lang, Record<RiskLevel, string>> = {
  en: {
    red: "Before the rain, MCG crews should place a pump here and clear the drains.",
    amber: "Before the rain, MCG crews should clear the drains here and keep a pump nearby.",
    green: "No action needed.",
  },
  hi: {
    red: "बारिश से पहले MCG की टीम यहाँ पंप लगाए और नालियाँ साफ़ करे।",
    amber: "बारिश से पहले MCG की टीम यहाँ नालियाँ साफ़ करे और पास में पंप तैयार रखे।",
    green: "कोई कार्रवाई ज़रूरी नहीं।",
  },
};
export const actionText = (w: WindowRisk, l: Lang, publicView: boolean) =>
  (publicView || l === "hi" ? PUBLIC_ACTIONS[l][w.level] : w.action);

/** "about once in 11 monsoons" in Hindi, from the rarity value e (see model/rules.how_often). */
function howOftenHi(e: number | null): string {
  if (e == null || e <= 0) return "आम मानसूनी दिन";
  if (e >= 3.5) return "2018 से अब तक के रिकॉर्ड से ज़्यादा";
  const days = 10 ** -e * 122;
  if (days >= 1.5) return `हर मानसून में लगभग ${Math.round(days)} दिन`;
  if (days >= 0.75) return "हर मानसून में लगभग एक बार";
  return `लगभग ${Math.round(1 / days)} मानसून में एक बार`;
}

/** The reasons for a hotspot's level, in the chosen language. */
export function reasons(w: WindowRisk, l: Lang): string[] {
  if (l === "en" || !w.driver_facts) return w.drivers;
  return w.driver_facts.map(({ key, value: v, e }) => {
    switch (key) {
      case "rain_24h": return `24 घंटे में ${Math.round(v)} मिमी बारिश (${howOftenHi(e)})`;
      case "peak1h": return `सबसे तेज़ घंटे में ${Math.round(v)} मिमी (${howOftenHi(e)})`;
      case "upstream_rain": return `यहाँ बहकर आने वाले इलाके पर ${Math.round(v)} मिमी बारिश`;
      case "wet_ground": return `ज़मीन पहले से गीली: पिछले 3 दिनों में ${Math.round(v)} मिमी`;
      case "low_spot": return `आसपास की ज़मीन से ${v.toFixed(1)} मीटर नीचे`;
      case "drain_level": return v < 0.1 ? "नज़दीकी नाले के स्तर पर" : `नज़दीकी नाले से सिर्फ़ ${v.toFixed(1)} मीटर ऊपर`;
      case "built_up": return `आसपास की ${Math.round(v * 100)}% ज़मीन पक्की/निर्मित`;
      case "upstream_area": return `${v.toFixed(1)} वर्ग किमी इलाके का पानी इधर बहता है`;
      case "x_factor": return `जोखिम वाली ज़मीन: X-फ़ैक्टर ${Math.round(v)}/100`;
      case "blocked_outflow": return "आगे का एक नाला बंद है (अभ्यास)";
      default: return key;
    }
  });
}
