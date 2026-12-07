// Agrim Sathi: the chat helper at the bottom right of the public pages.
// Questions go to the Agrim API (api/sathi.py), which asks a Groq model to answer from the
// MCG risk engine's levels and MCG's hotspot list only. The Groq key stays on the server.
// In simulator mode the answers come from the historical storm replay, and say so.
import { useEffect, useRef, useState } from "react";
import { API_URL } from "../api";
import type { Lang } from "../i18n";
import { type Trip, setTrip } from "../live/store";
import { SIM_LABEL, simDate } from "../sim";
import { LogoMark } from "./Logo";

type Msg = { role: "user" | "assistant"; content: string; trip?: Trip };
const KEY = "agrim.sathi";

const TEXT = {
  en: {
    open: "Agrim Sathi", openLabel: "Open Agrim Sathi, the waterlogging helper", close: "Close", title: "Agrim Sathi",
    sub: "Ask about waterlogging and roads to avoid",
    hello: "Namaste! I'm Agrim Sathi. Ask me which roads to avoid, or about a place and a time (\"Subhash Chowk tomorrow evening\"). I answer from the MCG risk engine's levels and MCG's list of waterlogging points.",
    try: ["Which roads should I avoid today?", "From Rajiv Chowk to Sohna Road: any problems?", "Is Sector 15 a waterlogging spot?", "Is it raining in Gurugram now?"],
    placeholder: "Type your question…", send: "Send", typing: "Sathi is typing…", clear: "New chat",
    note: "AI answers from the MCG risk engine's levels and MCG's hotspot list; they can be wrong. Not an official MCG service. Emergency: 112.",
    privacy: "Your question is sent to an AI service (Groq) to write the answer. Don't type names or phone numbers.",
    off: "Agrim Sathi isn't switched on yet: the server needs its AI key.",
    tipTag: "AI helper", tipBody: "Agrim's chat assistant. Ask which roads to avoid, or whether a place may waterlog, in English or Hindi.", tipCta: "Click to start a chat",
    failed: "Couldn't get an answer. Please try again.", forecast: "Risk engine run on the forecast of", replay: "Historical storm replay of", showRoutes: "Show routes on map",
  },
  hi: {
    open: "अग्रिम साथी", openLabel: "अग्रिम साथी खोलें, जलभराव सहायक", close: "बंद करें", title: "अग्रिम साथी",
    sub: "जलभराव और किन सड़कों से बचें, पूछें",
    hello: "नमस्ते! मैं अग्रिम साथी हूँ। पूछिए किन सड़कों से बचना है, या किसी जगह और समय के बारे में (\"सुभाष चौक कल शाम\")। मैं MCG रिस्क इंजन के जोखिम स्तरों और MCG की जलभराव सूची से जवाब देता हूँ।",
    try: ["आज किन सड़कों से बचूँ?", "राजीव चौक से सोहना रोड तक जाना है, कोई दिक्कत?", "क्या सेक्टर 15 जलभराव वाली जगह है?", "क्या अभी गुरुग्राम में बारिश हो रही है?"],
    placeholder: "अपना सवाल लिखें…", send: "भेजें", typing: "साथी लिख रहा है…", clear: "नई बातचीत",
    note: "जवाब AI से, MCG रिस्क इंजन के जोखिम स्तरों और MCG की सूची के आधार पर; गलत भी हो सकते हैं। यह MCG की आधिकारिक सेवा नहीं है। आपातकाल: 112।",
    privacy: "जवाब लिखने के लिए आपका सवाल एक AI सेवा (Groq) को भेजा जाता है। नाम या फ़ोन नंबर न लिखें।",
    off: "अग्रिम साथी अभी चालू नहीं है: सर्वर को AI कुंजी चाहिए।",
    tipTag: "AI सहायक", tipBody: "अग्रिम का चैट सहायक। पूछिए किन सड़कों से बचें, या कहीं जलभराव हो सकता है क्या, हिंदी या अंग्रेज़ी में।", tipCta: "चैट शुरू करने के लिए क्लिक करें",
    failed: "जवाब नहीं मिला। फिर से कोशिश करें।", forecast: "रिस्क इंजन, इस पूर्वानुमान पर:", replay: "तूफ़ान का ऐतिहासिक रीप्ले:", showRoutes: "नक्शे पर रास्ते देखें",
  },
};

function load(): Msg[] {
  try { return JSON.parse(sessionStorage.getItem(KEY) ?? "[]") as Msg[]; } catch { return []; }
}

const fmt = (iso: string) => new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });

export default function SathiChat({ lang, onShowRoutes }: { lang: Lang; onShowRoutes?: () => void }) {
  const s = TEXT[lang];
  const [open, setOpen] = useState(false);
  const [msgs, setMsgs] = useState<Msg[]>(load);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [available, setAvailable] = useState<boolean | null>(null);
  // When the last answer's risk data is from, and whether it was the storm replay.
  const [forecastAt, setForecastAt] = useState<{ at: string; replay: boolean } | null>(null);
  // On every page load the intro card shows and stays until the first click elsewhere; then it
  // folds into a badge on the button, which goes once the chat is opened.
  const [intro, setIntro] = useState(true);
  const [badge, setBadge] = useState(false);
  const launcher = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);

  useEffect(() => { if (open) { setIntro(false); setBadge(false); } }, [open]);
  useEffect(() => {
    if (!intro) return;
    const away = (e: PointerEvent) => {
      if (launcher.current?.contains(e.target as Node)) return;
      setIntro(false); setBadge(true);
    };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") { setIntro(false); setBadge(true); } };
    document.addEventListener("pointerdown", away);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("pointerdown", away); document.removeEventListener("keydown", esc); };
  }, [intro]);
  useEffect(() => { try { sessionStorage.setItem(KEY, JSON.stringify(msgs.slice(-20))); } catch { /* private mode */ } }, [msgs]);
  // Other parts of the page (the home page's "Ask Agrim Sathi") open the chat with this event.
  useEffect(() => {
    const show = () => setOpen(true);
    window.addEventListener("agrim:open-sathi", show);
    return () => window.removeEventListener("agrim:open-sathi", show);
  }, []);
  useEffect(() => { list.current?.scrollTo({ top: list.current.scrollHeight, behavior: "smooth" }); }, [msgs, busy, open]);
  useEffect(() => {
    if (!open) return;
    field.current?.focus();
    if (available === null) {
      fetch(`${API_URL}/sathi/status`).then((r) => r.json()).then((j) => setAvailable(!!j.available)).catch(() => setAvailable(true));
    }
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  }, [open, available]);

  const ask = async (text: string) => {
    const q = text.trim().slice(0, 600);
    if (!q || busy) return;
    const next: Msg[] = [...msgs, { role: "user", content: q }];
    setMsgs(next);
    setInput("");
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`${API_URL}/sathi/chat`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages: next.slice(-13).map(({ role, content }) => ({ role, content })), lang, sim_date: simDate() }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : s.failed);
      setMsgs((m) => [...m, { role: "assistant", content: body.reply, ...(body.trip ? { trip: body.trip as Trip } : {}) }]);
      if (body.forecast_time) setForecastAt({ at: body.forecast_time, replay: simDate() !== null });
    } catch (e) {
      setError(e instanceof Error && e.message !== "Failed to fetch" ? e.message : s.failed);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      {open && (
        <section role="dialog" aria-label={s.title}
          className="fixed bottom-[88px] right-5 z-[60] flex h-[min(600px,calc(100vh-120px))] w-[min(390px,calc(100vw-40px))] flex-col overflow-hidden rounded-card border border-rule bg-paper shadow-2xl">
          <header className="flex items-center gap-3 bg-accent px-4 py-3 text-accent-ink">
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-white/15" aria-hidden><SathiIcon /></span>
            <div className="min-w-0">
              <h2 className="text-[16px] font-bold leading-tight">{s.title}</h2>
              <p className="truncate text-[12px] opacity-85">{s.sub}</p>
            </div>
            <div className="ml-auto flex items-center gap-1">
              {msgs.length > 0 && (
                <button type="button" className="whitespace-nowrap rounded-inner px-2 py-1 text-[12px] font-semibold hover:bg-white/15" onClick={() => { setMsgs([]); setError(null); }}>{s.clear}</button>
              )}
              <button type="button" aria-label={s.close} className="grid h-8 w-8 place-items-center rounded-inner hover:bg-white/15" onClick={() => setOpen(false)}>
                <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden><path d="M6 6l12 12M18 6 6 18" /></svg>
              </button>
            </div>
          </header>

          <div ref={list} className="min-h-0 flex-1 space-y-3 overflow-y-auto bg-paper-2 px-3 py-3" aria-live="polite">
            <Bubble role="assistant" text={s.hello} />
            {msgs.length === 0 && (
              <div className="flex flex-wrap gap-1.5 pl-1">
                {s.try.map((t) => (
                  <button key={t} type="button" onClick={() => ask(t)} disabled={busy || available === false}
                    className="rounded-full border border-accent bg-paper px-3 py-1 text-[12.5px] font-semibold text-accent hover:bg-accent-soft disabled:opacity-50">{t}</button>
                ))}
              </div>
            )}
            {msgs.map((m, i) => (
              <div key={i}>
                <Bubble role={m.role} text={m.content} />
                {m.trip && (
                  <button type="button" onClick={() => { setTrip(m.trip!); onShowRoutes?.(); }}
                    className="ml-1 mt-1.5 inline-flex items-center gap-1.5 rounded-full bg-accent px-3 py-1.5 text-[12.5px] font-bold text-white shadow hover:bg-accent-deep">
                    🗺 {s.showRoutes} ({m.trip.routes.length})
                  </button>
                )}
              </div>
            ))}
            {busy && <p className="pl-2 text-[12.5px] italic text-muted">{s.typing}</p>}
            {available === false && <p role="status" className="rounded-inner border border-accent-2 bg-saffron-soft px-3 py-2 text-[13px] text-saffron-ink">{s.off}</p>}
            {error && <p role="alert" className="rounded-inner border border-risk-red bg-paper px-3 py-2 text-[13px] font-semibold text-risk-red">{error}</p>}
            {forecastAt && msgs.length > 0 && <p className="pl-2 text-[11.5px] text-muted">
              {forecastAt.replay ? `${s.replay} ${SIM_LABEL[lang]}` : `${s.forecast} ${fmt(forecastAt.at)} IST`}</p>}
          </div>

          <form className="border-t border-rule bg-paper p-2.5" onSubmit={(e) => { e.preventDefault(); ask(input); }}>
            <div className="flex items-end gap-2">
              <textarea ref={field} rows={1} value={input} maxLength={600} placeholder={s.placeholder} aria-label={s.placeholder}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(input); } }}
                className="field max-h-28 min-h-[40px] flex-1 resize-none py-2 text-[14px]" disabled={available === false} />
              <button type="submit" className="btn btn--primary h-10 shrink-0" disabled={busy || !input.trim() || available === false}>{s.send}</button>
            </div>
            <p className="mt-1.5 text-[10.5px] leading-snug text-muted">{s.note} {s.privacy}</p>
          </form>
        </section>
      )}

      {/* The launcher, with a branded card on hover or keyboard focus so people know what it is. */}
      <div ref={launcher} className="sathi-launch group fixed bottom-5 right-5 z-[60]">
      {!open && (
        <div role="tooltip" id="sathi-tip" onClick={intro ? () => setOpen(true) : undefined}
          className={`absolute bottom-full right-0 mb-3 w-[min(272px,calc(100vw-40px))] rounded-card border border-rule bg-paper p-3.5 shadow-[var(--shadow-pop)] transition duration-150 ${intro
            ? "pointer-events-auto cursor-pointer translate-y-0 opacity-100"
            : "pointer-events-none translate-y-1 opacity-0 group-hover:translate-y-0 group-hover:opacity-100 group-focus-within:translate-y-0 group-focus-within:opacity-100"}`}>
          <div className="flex items-center gap-2.5">
            <LogoMark className="h-9 w-9 shrink-0" />
            <div className="min-w-0">
              <p className="text-[15px] font-bold leading-tight text-ink">{s.title}</p>
              <span className="mt-0.5 inline-block rounded-full bg-accent-soft px-2 py-px text-[11px] font-semibold text-accent">{s.tipTag}</span>
            </div>
          </div>
          <p className="mt-2.5 text-[13px] leading-snug text-ink-2">{s.tipBody}</p>
          <p className="mt-2 text-[12px] font-semibold text-accent">{s.tipCta} →</p>
          <span className="absolute -bottom-[7px] right-7 h-3 w-3 rotate-45 border-b border-r border-rule bg-paper" aria-hidden />
        </div>
      )}
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-label={badge && !open ? `${s.openLabel} (${s.tipTag})` : s.openLabel} aria-describedby={open ? undefined : "sathi-tip"}
        className="relative flex h-12 w-12 items-center justify-center gap-2.5 rounded-full bg-accent text-accent-ink shadow-xl ring-4 ring-white/70 transition-transform hover:scale-[1.03] focus-visible:outline-offset-4 sm:h-14 sm:w-auto sm:pl-3 sm:pr-5">
        <span className="grid h-9 w-9 place-items-center rounded-full bg-white/15" aria-hidden>
          {open
            ? <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><path d="M6 6l12 12M18 6 6 18" /></svg>
            : <SathiIcon />}
        </span>
        <span className="hidden text-[15px] font-bold sm:inline">{s.open}</span>
        {badge && !open && (
          <span className="absolute -right-1 -top-1 grid h-5 min-w-5 place-items-center rounded-full bg-accent-2 px-1 text-[11px] font-bold leading-none text-white ring-2 ring-white" aria-hidden>
            1
            <span className="absolute inset-0 animate-ping rounded-full bg-accent-2 opacity-40 motion-reduce:hidden" />
          </span>
        )}
      </button>
      </div>
    </>
  );
}

function SathiIcon() {
  return (
    <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
      <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v8a2.5 2.5 0 0 1-2.5 2.5H10l-4.5 4v-4H6.5A2.5 2.5 0 0 1 4 13.5v-8Z" />
      <path d="M8.5 9.5c1.2-1.6 2.4-1.6 3.5 0s2.3 1.6 3.5 0" />
    </svg>
  );
}

function Bubble({ role, text }: { role: Msg["role"]; text: string }) {
  const mine = role === "user";
  return (
    <div className={`flex ${mine ? "justify-end" : "justify-start"}`}>
      <p className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-3.5 py-2 text-[14px] leading-snug shadow-sm ${mine ? "rounded-br-sm bg-accent text-accent-ink" : "rounded-bl-sm border border-rule bg-paper text-ink"}`}>
        {text}
      </p>
    </div>
  );
}
