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
    search: "Search", menu: "Menu", closeMenu: "Close menu", mode: "Show", live: "Live", replay: "Storm replay",
    liveTip: (when?: string) => when ? `Live risk, engine run ${when}` : "Live risk", unavailableTip: "Live risk is unavailable right now",
    updated: "Updated", language: "Language", otherLang: "हिन्दी",
    pilot: "Independent pilot. Not an official MCG or Government of India website.",
    pilotShort: "Pilot. Not an official MCG or Government website.",
    skip: "Skip to main content",
    textSize: "Text size",
    textSmaller: "Smaller text",
    textNormal: "Normal text",
    textLarger: "Larger text",
    homeLabel: "Agrim home",
    flag: "Flag of India",
    tabs: { home: "Home", forecast: "Map", simulator: "Simulator", ops: "MCG desk", field: "Field report", about: "About", login: "Staff sign in", community: "Community" },
    staff: { login: "Staff sign in", signOut: "Sign out", area: "MCG staff", signedInAs: "Signed in as", simOff: "Off", simOn: "On", simOffNote: "Simulator off: the site shows today. Click for a historical storm replay of 23 Aug 2026, on the rain recorded then.", simOnNote: "Simulator on: a historical storm replay of 23 Aug 2026, on the rain recorded then (not a forecast available at the time). Click to go back to today.", simPill: "Simulator" },
    nav: { aboutMenu: "About pages", liveShort: "Live", unavailable: "Risk unavailable" },
    waking: "Connecting to live updates…",
    down: "Live updates are temporarily unavailable.",
    retry: "Try again",
    ago: (hours: number) => hours < 1 ? `${Math.max(1, Math.round(hours * 60))} minutes ago`
      : hours < 48 ? `${Math.round(hours)} hour${Math.round(hours) === 1 ? "" : "s"} ago` : `${Math.round(hours / 24)} days ago`,
  },
  hi: {
    subtitle: "गुरुग्राम जलभराव जोखिम",
    search: "खोजें", menu: "मेन्यू", closeMenu: "मेन्यू बंद करें", mode: "दिखाएँ", live: "लाइव", replay: "तूफ़ान रीप्ले",
    liveTip: (when?: string) => when ? `लाइव जोखिम, इंजन रन ${when}` : "लाइव जोखिम", unavailableTip: "लाइव जोखिम अभी उपलब्ध नहीं",
    updated: "अपडेट", language: "भाषा", otherLang: "English",
    pilot: "स्वतंत्र पायलट। यह MCG या भारत सरकार की आधिकारिक वेबसाइट नहीं है।",
    pilotShort: "पायलट। MCG या सरकार की आधिकारिक वेबसाइट नहीं।",
    skip: "मुख्य सामग्री पर जाएँ",
    textSize: "अक्षर का आकार",
    textSmaller: "छोटे अक्षर",
    textNormal: "सामान्य अक्षर",
    textLarger: "बड़े अक्षर",
    homeLabel: "Agrim होम",
    flag: "भारत का राष्ट्रीय ध्वज",
    tabs: { home: "होम", forecast: "नक्शा", simulator: "सिम्युलेटर", ops: "MCG डेस्क", field: "फ़ील्ड रिपोर्ट", about: "परिचय", login: "स्टाफ़ साइन इन", community: "समुदाय" },
    staff: { login: "स्टाफ़ साइन इन", signOut: "साइन आउट", area: "MCG स्टाफ़", signedInAs: "साइन इन:", simOff: "बंद", simOn: "चालू", simOffNote: "सिम्युलेटर बंद: साइट आज का दिन दिखा रही है। 23 अगस्त 2026 के तूफ़ान का ऐतिहासिक रीप्ले (उस समय दर्ज बारिश पर) देखने के लिए क्लिक करें।", simOnNote: "सिम्युलेटर चालू: 23 अगस्त 2026 के तूफ़ान का ऐतिहासिक रीप्ले, उस समय दर्ज बारिश पर (उस समय उपलब्ध पूर्वानुमान नहीं)। आज पर लौटने के लिए क्लिक करें।", simPill: "सिम्युलेटर" },
    nav: { aboutMenu: "परिचय के पन्ने", liveShort: "लाइव", unavailable: "जोखिम उपलब्ध नहीं" },
    waking: "लाइव अपडेट से जुड़ रहे हैं…",
    down: "लाइव अपडेट अभी उपलब्ध नहीं हैं।",
    retry: "फिर कोशिश करें",
    ago: (hours: number) => hours < 1 ? `${Math.max(1, Math.round(hours * 60))} मिनट पहले`
      : hours < 48 ? `${Math.round(hours)} घंटे पहले` : `${Math.round(hours / 24)} दिन पहले`,
  },
};

export const t = (l: Lang) => STR[l];
