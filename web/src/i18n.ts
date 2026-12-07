// English / Hindi wording for the public views (masthead, map, home). Officer tools stay in English.
// Risk words (Low, Moderate, High, Severe, Information unavailable) live in engine.ts, with the
// MCG risk engine. Hindi text should be reviewed by a native speaker before launch.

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
    subtitle: "Gurugram waterlogging risk",
    pilot: "A SustainX 2026 pilot. Not an official website of MCG or the Government of India.",
    pilotShort: "Pilot. Not an official MCG or Government website.",
    skip: "Skip to main content",
    textSize: "Text size",
    textSmaller: "Smaller text",
    textNormal: "Normal text",
    textLarger: "Larger text",
    homeLabel: "Agrim home",
    flag: "Flag of India",
    tabs: { home: "Home", forecast: "Map", simulator: "Simulator", ops: "MCG desk", field: "Field check", about: "About", login: "MCG staff login", community: "Community" },
    staff: { login: "MCG staff login", signOut: "Sign out", area: "MCG staff", signedInAs: "Signed in as", simOff: "Off", simOn: "On", simOffNote: "Simulator off: the site shows today. Click for a historical storm replay of 23 Aug 2026, on the rain recorded then.", simOnNote: "Simulator on: a historical storm replay of 23 Aug 2026, on the rain recorded then (not a forecast available at the time). Click to go back to today.", simPill: "Simulator" },
    nav: { aboutMenu: "About pages", liveShort: "Live", unavailable: "Risk unavailable" },
    waking: "Connecting to the live server. The free server can take up to a minute to wake.",
    down: "Can't reach the live server right now.",
    retry: "Try again",
    ago: (hours: number) => hours < 1 ? `${Math.max(1, Math.round(hours * 60))} minutes ago`
      : hours < 48 ? `${Math.round(hours)} hour${Math.round(hours) === 1 ? "" : "s"} ago` : `${Math.round(hours / 24)} days ago`,
  },
  hi: {
    subtitle: "गुरुग्राम जलभराव जोखिम",
    pilot: "SustainX 2026 का एक पायलट। यह MCG या भारत सरकार की आधिकारिक वेबसाइट नहीं है।",
    pilotShort: "पायलट। MCG या सरकार की आधिकारिक वेबसाइट नहीं।",
    skip: "मुख्य सामग्री पर जाएँ",
    textSize: "अक्षर का आकार",
    textSmaller: "छोटे अक्षर",
    textNormal: "सामान्य अक्षर",
    textLarger: "बड़े अक्षर",
    homeLabel: "Agrim होम",
    flag: "भारत का राष्ट्रीय ध्वज",
    tabs: { home: "होम", forecast: "नक्शा", simulator: "सिम्युलेटर", ops: "MCG डेस्क", field: "फ़ील्ड जाँच", about: "परिचय", login: "MCG स्टाफ़ लॉगिन", community: "समुदाय" },
    staff: { login: "MCG स्टाफ़ लॉगिन", signOut: "साइन आउट", area: "MCG स्टाफ़", signedInAs: "साइन इन:", simOff: "बंद", simOn: "चालू", simOffNote: "सिम्युलेटर बंद: साइट आज का दिन दिखा रही है। 23 अगस्त 2026 के तूफ़ान का ऐतिहासिक रीप्ले (उस समय दर्ज बारिश पर) देखने के लिए क्लिक करें।", simOnNote: "सिम्युलेटर चालू: 23 अगस्त 2026 के तूफ़ान का ऐतिहासिक रीप्ले, उस समय दर्ज बारिश पर (उस समय उपलब्ध पूर्वानुमान नहीं)। आज पर लौटने के लिए क्लिक करें।", simPill: "सिम्युलेटर" },
    nav: { aboutMenu: "परिचय के पन्ने", liveShort: "लाइव", unavailable: "जोखिम उपलब्ध नहीं" },
    waking: "लाइव सर्वर से जुड़ रहे हैं। मुफ़्त सर्वर को चालू होने में एक मिनट तक लग सकता है।",
    down: "अभी लाइव सर्वर से संपर्क नहीं हो पा रहा।",
    retry: "फिर कोशिश करें",
    ago: (hours: number) => hours < 1 ? `${Math.max(1, Math.round(hours * 60))} मिनट पहले`
      : hours < 48 ? `${Math.round(hours)} घंटे पहले` : `${Math.round(hours / 24)} दिन पहले`,
  },
};

export const t = (l: Lang) => STR[l];
