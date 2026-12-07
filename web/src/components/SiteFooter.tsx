import type { AboutTab, View } from "../types";
import { type Lang, t } from "../i18n";
import { ZOOMS } from "../textZoom";
import Logo from "./Logo";

const TEXT = {
  en: {
    nav: "Footer", map: "Risk map", community: "Community reports", method: "How risk is estimated",
    sources: "Data sources", signIn: "Staff sign in",
    notice: "Risk estimates are experimental and cover listed waterlogging points. Follow official advisories when travelling.",
  },
  hi: {
    nav: "नीचे के लिंक", map: "जोखिम नक्शा", community: "निवासियों की रिपोर्ट", method: "जोखिम का अनुमान कैसे लगता है",
    sources: "डेटा स्रोत", signIn: "स्टाफ़ साइन इन",
    notice: "जोखिम के अनुमान प्रायोगिक हैं और सूचीबद्ध जलभराव स्थलों के लिए हैं। यात्रा के दौरान आधिकारिक सलाह का पालन करें।",
  },
};

export default function SiteFooter({ go, lang, zoom, onZoom, onSignIn }: {
  go: (v: View, tab?: AboutTab) => void; lang: Lang; zoom: number; onZoom: (z: number) => void; onSignIn?: () => void;
}) {
  const s = TEXT[lang];
  const i = t(lang);
  const links: [string, () => void][] = [
    [s.map, () => go("forecast")],
    [s.community, () => go("community")],
    [s.method, () => go("about", "method")],
    [s.sources, () => go("about", "sources")],
  ];
  if (onSignIn) links.push([s.signIn, onSignIn]);

  return (
    <footer className="mt-10 border-t border-rule bg-paper-2 pb-12 md:mt-14">
      <div className="mx-auto max-w-[1280px] px-5 py-7 sm:px-8">
        <div className="flex flex-wrap items-center justify-between gap-5">
          <Logo />
          <nav aria-label={s.nav} className="flex flex-wrap gap-x-5 gap-y-2">
            {links.map(([label, onClick]) => (
              <button key={label} type="button" onClick={onClick} className="text-left text-sm font-semibold text-ink-2 hover:text-accent hover:underline">
                {label}
              </button>
            ))}
          </nav>
        </div>
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-rule pt-4 text-[12.5px] text-muted">
          <p>{s.notice}</p>
          <div role="group" aria-label={i.textSize} className="flex items-center gap-1">
            <span className="mr-1">{i.textSize}</span>
            {ZOOMS.map((z, k) => (
              <button key={z} type="button" onClick={() => onZoom(z)} aria-pressed={zoom === z}
                aria-label={[i.textSmaller, i.textNormal, i.textLarger][k]}
                className={`h-8 min-w-8 rounded-inner border px-1.5 font-semibold ${zoom === z ? "border-accent bg-accent text-accent-ink" : "border-rule bg-paper text-ink-2 hover:bg-paper-3"}`}>
                {["A−", "A", "A+"][k]}
              </button>
            ))}
          </div>
        </div>
      </div>
    </footer>
  );
}
