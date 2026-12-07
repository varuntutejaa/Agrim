// MCG staff sign-in. Credentials are issued by MCG, so there is no sign-up, no account screen
// and no password change here (see api/auth.py). The server also offers one public demo
// account (a read-only desk preview), shown in a box below
// the form with a one-click sign-in.
import { useEffect, useRef, useState } from "react";
import { type DemoAccount, SignInError, fetchDemo, signIn, takeEndedNote } from "../auth";
import type { Lang } from "../i18n";

const TEXT = {
  en: {
    panelTitle: "Waterlogging operations",
    panelLead: "Review risk by zone, manage response checklists, and submit field reports.",
    title: "MCG staff sign in", lead: "Use the credentials issued by your MCG administrator.",
    username: "Username", password: "Password", show: "Show password", hide: "Hide password",
    submit: "Sign in", busy: "Signing in…",
    help: "Forgot your password? Ask your MCG administrator for a reset.",
    demoTitle: "Try the demo", demoLead: "Explore the operations desk. The demo can verify residents' reports; everything else is read-only.",
    demoUse: "Open demo dashboard", copy: "Copy", copied: "Copied",
    offline: "Can't reach the sign-in service. Try again in a moment.",
    credentials: "Check your username and password, or contact your MCG administrator.",
    limited: "Too many sign-in attempts. Try again in 15 minutes.",
  },
  hi: {
    panelTitle: "जलभराव प्रबंधन",
    panelLead: "ज़ोन का जोखिम देखें, कार्रवाई की सूची सँभालें और फ़ील्ड रिपोर्ट जमा करें।",
    title: "MCG स्टाफ़ साइन इन", lead: "अपने MCG एडमिन से मिला यूज़रनेम और पासवर्ड इस्तेमाल करें।",
    username: "यूज़रनेम", password: "पासवर्ड", show: "पासवर्ड दिखाएँ", hide: "पासवर्ड छिपाएँ",
    submit: "साइन इन करें", busy: "साइन इन हो रहा है…",
    help: "पासवर्ड भूल गए? अपने MCG एडमिन से रीसेट करवाएँ।",
    demoTitle: "डेमो आज़माएँ", demoLead: "डेमो में ऑपरेशन डेस्क देखें। डेमो निवासियों की रिपोर्ट जाँच सकता है; बाकी सब केवल देखने के लिए है।",
    demoUse: "डेमो डैशबोर्ड खोलें", copy: "कॉपी", copied: "कॉपी हुआ",
    offline: "साइन इन सेवा से संपर्क नहीं हो सका। कुछ देर में फिर कोशिश करें।",
    credentials: "यूज़रनेम और पासवर्ड जाँचें या अपने MCG एडमिन से संपर्क करें।",
    limited: "बहुत बार साइन इन की कोशिश की गई। 15 मिनट बाद फिर कोशिश करें।",
  },
};

function CopyField({ label, value, copyText, copiedText }: { label: string; value: string; copyText: string; copiedText: string }) {
  const [done, setDone] = useState(false);
  const copy = () => {
    navigator.clipboard?.writeText(value).then(() => { setDone(true); setTimeout(() => setDone(false), 1500); }).catch(() => {});
  };
  return (
    <div className="flex items-center justify-between gap-3 rounded-inner border border-rule bg-paper px-3 py-1.5">
      <span className="min-w-0">
        <span className="block text-[11.5px] font-medium text-muted">{label}</span>
        <code className="block break-all font-mono text-[13px] font-semibold leading-snug text-ink">{value}</code>
      </span>
      <button type="button" onClick={copy} className="shrink-0 rounded-[6px] px-2 py-1 text-[12px] font-semibold text-accent hover:bg-accent-soft"
        aria-label={`${copyText} ${label}`}>
        {done ? copiedText : copyText}
      </button>
    </div>
  );
}

export default function StaffLogin({ lang }: { lang: Lang }) {
  const s = TEXT[lang];
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [reveal, setReveal] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(() => takeEndedNote());
  const [demo, setDemo] = useState<DemoAccount | null>(null);
  const first = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (window.matchMedia("(pointer: fine)").matches) first.current?.focus({ preventScroll: true });
  }, []);
  useEffect(() => { fetchDemo().then(setDemo); }, []);

  const go = async (u: string, p: string) => {
    if (busy || !u.trim() || !p) return;
    setBusy(true);
    setError(null);
    try {
      await signIn(u, p);
      setPassword("");
    } catch (err) {
      const status = err instanceof SignInError ? err.status : 0;
      setError(status === 401 ? s.credentials : status === 429 ? s.limited : s.offline);
    } finally {
      setBusy(false);
    }
  };
  const submit = (e: React.FormEvent) => { e.preventDefault(); go(username, password); };
  const useDemo = () => {
    if (!demo) return;
    setUsername(demo.username);
    setPassword(demo.password);
    go(demo.username, demo.password);
  };

  return (
    <div className="flex min-h-[calc(100dvh-100px)] items-center justify-center px-4 py-6 md:py-10">
      <div className="grid w-full max-w-[980px] overflow-hidden rounded-[16px] border border-rule bg-paper shadow-[var(--shadow-pop)] lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
        {/* What the desk is for (computers). */}
        <aside className="relative hidden flex-col justify-center overflow-hidden bg-gradient-to-br from-[#15232c] via-[#1b3a4b] to-[#1b5c7a] p-10 text-white lg:flex">
          <svg viewBox="0 0 400 200" className="pointer-events-none absolute -bottom-6 left-0 w-full opacity-20" aria-hidden>
            <path d="M0 120c50-30 100-30 150 0s100 30 150 0 100-30 100-30V200H0Z" fill="#fff" />
            <path d="M0 150c50-25 100-25 150 0s100 25 150 0 100-25 100-25V200H0Z" fill="#fff" />
          </svg>
          <div className="relative">
            <span className="inline-flex items-center gap-2.5 rounded-full bg-white/10 py-1 pl-1 pr-3 text-[13px] font-semibold ring-1 ring-white/20">
              <span className="grid h-7 w-7 place-items-center rounded-full bg-white text-accent" aria-hidden>
                <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                  <rect x="5" y="10.5" width="14" height="10" rx="2" /><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3" />
                </svg>
              </span>
              {lang === "hi" ? "MCG स्टाफ़" : "MCG staff"}
            </span>
            <h2 className="mt-6 max-w-none text-[28px] font-bold leading-tight text-white">{s.panelTitle}</h2>
            <p className="mt-3 max-w-[38ch] text-[15px] leading-relaxed text-white/85">{s.panelLead}</p>
          </div>
        </aside>

        {/* The form. */}
        <section aria-labelledby="signin-title" className="p-6 sm:p-10">
          <h1 id="signin-title" className="max-w-none text-[26px] font-bold text-ink">{s.title}</h1>
          <p className="mt-1.5 text-[15px] text-muted">{s.lead}</p>

          <form className="mt-7 space-y-4" onSubmit={submit} noValidate>
            <label className="block">
              <span className="text-[13.5px] font-semibold text-ink-2">{s.username}</span>
              <input ref={first} className="field mt-1.5 h-11 w-full text-[16px]" value={username} onChange={(e) => setUsername(e.target.value)}
                name="username" autoComplete="username" autoCapitalize="none" spellCheck={false} maxLength={64} required />
            </label>
            <label className="block">
              <span className="text-[13.5px] font-semibold text-ink-2">{s.password}</span>
              <span className="relative mt-1.5 block">
                <input className="field h-11 w-full pr-12 text-[16px]" type={reveal ? "text" : "password"} value={password}
                  onChange={(e) => setPassword(e.target.value)} name="password" autoComplete="current-password" maxLength={256} required />
                <button type="button" onClick={() => setReveal((r) => !r)} aria-pressed={reveal} aria-label={reveal ? s.hide : s.show}
                  className="absolute right-1 top-1/2 grid h-9 w-9 -translate-y-1/2 place-items-center rounded-[6px] text-muted hover:bg-paper-2 hover:text-ink">
                  <svg viewBox="0 0 24 24" className="h-[18px] w-[18px]" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                    <path d="M2.5 12s3.5-6.5 9.5-6.5 9.5 6.5 9.5 6.5-3.5 6.5-9.5 6.5S2.5 12 2.5 12Z" /><circle cx="12" cy="12" r="2.8" />
                    {reveal && <path d="M4 4l16 16" />}
                  </svg>
                </button>
              </span>
            </label>
            {error && (
              <p role="alert" className="flex items-start gap-2 rounded-inner border border-[#fecaca] bg-[#fef2f2] px-3 py-2.5 text-[14px] font-medium text-risk-red">
                <svg viewBox="0 0 24 24" className="mt-0.5 h-4 w-4 shrink-0" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden>
                  <circle cx="12" cy="12" r="9" /><path d="M12 7.5v5.5M12 16.5v.01" />
                </svg>
                {error}
              </p>
            )}
            <button type="submit" className="btn btn--primary btn--lg w-full" disabled={busy || !username.trim() || !password}>
              {busy ? s.busy : s.submit}
            </button>
          </form>
          <p className="mt-4 text-[13px] text-muted">{s.help}</p>

          {demo && (
            <div className="mt-6 rounded-card border border-rule bg-paper-2 p-4">
              <h2 className="max-w-none text-[15px] font-bold text-ink">{s.demoTitle}</h2>
              <p className="mt-1.5 text-[13px] text-ink-2">{s.demoLead}</p>
              <div className="mt-3 grid gap-2 sm:grid-cols-[minmax(0,4fr)_minmax(0,6fr)]">
                <CopyField label={s.username} value={demo.username} copyText={s.copy} copiedText={s.copied} />
                <CopyField label={s.password} value={demo.password} copyText={s.copy} copiedText={s.copied} />
              </div>
              <button type="button" className="btn mt-3 w-full border-accent text-accent hover:bg-paper" onClick={useDemo} disabled={busy}>
                {s.demoUse}
              </button>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
