// MCG staff sign-in. A preset page: credentials are issued by MCG, so there is no
// sign-up, no account screen and no password change here (see api/auth.py).
import { useEffect, useRef, useState } from "react";
import { ROLE_LABEL, type Role, type StaffUser, SignInError, signIn, takeEndedNote } from "../auth";
import type { Lang } from "../i18n";

const TEXT = {
  en: {
    title: "MCG staff sign-in",
    lead: "For MCG officers and field crews. The public site (Home, Map, About) needs no sign-in.",
    username: "Username", password: "Password", show: "Show", hide: "Hide", submit: "Sign in", busy: "Signing in…",
    issued: "Usernames and passwords are issued by MCG. There is no sign-up.",
    forgot: "Forgot your password or locked out? Ask MCG to reset it.",
    shared: "Don't sign in on a shared computer without signing out after.",
    roles: "What each role can do",
    roleText: {
      officer: "The MCG desk: overrides, SOP checklist, feedback, alerts; approve field reports.",
      crew: "Send field reports from the spot.",
      viewer: "See the desk and field reports, and run drills. No live actions.",
      admin: "Everything an officer can do.",
    } as Record<Role, string>,
  },
  hi: {
    title: "MCG स्टाफ़ साइन-इन",
    lead: "MCG अधिकारियों और फ़ील्ड क्रू के लिए। सार्वजनिक साइट (होम, नक्शा, परिचय) के लिए साइन-इन नहीं चाहिए।",
    username: "यूज़रनेम", password: "पासवर्ड", show: "दिखाएँ", hide: "छिपाएँ", submit: "साइन इन करें", busy: "साइन इन हो रहा है…",
    issued: "यूज़रनेम और पासवर्ड MCG देता है। खुद खाता नहीं बनाया जा सकता।",
    forgot: "पासवर्ड भूल गए या खाता रुक गया? MCG से रीसेट करवाएँ।",
    shared: "साझा कंप्यूटर पर काम के बाद साइन आउट ज़रूर करें।",
    roles: "हर भूमिका क्या कर सकती है",
    roleText: {
      officer: "MCG डेस्क: ओवरराइड, SOP चेकलिस्ट, फ़ीडबैक, अलर्ट; फ़ील्ड रिपोर्ट मंज़ूर करना।",
      crew: "मौके से फ़ील्ड रिपोर्ट भेजना।",
      viewer: "डेस्क और फ़ील्ड रिपोर्ट देखना, अभ्यास चलाना। कोई लाइव काम नहीं।",
      admin: "अधिकारी जितना सब कुछ।",
    } as Record<Role, string>,
  },
};

export default function StaffLogin({ lang, reason, onSignedIn }: { lang: Lang; reason?: string; onSignedIn?: (u: StaffUser) => void }) {
  const s = TEXT[lang];
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [reveal, setReveal] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(() => takeEndedNote());
  const first = useRef<HTMLInputElement>(null);
  useEffect(() => { first.current?.focus(); }, []);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password) return;
    setBusy(true);
    setError(null);
    try {
      const u = await signIn(username, password);
      setPassword("");
      onSignedIn?.(u);
    } catch (err) {
      setError(err instanceof SignInError ? err.message : "Sign-in failed. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto grid max-w-[980px] gap-6 px-4 py-10 md:grid-cols-[minmax(0,1fr)_320px] md:px-6 md:py-14">
      <section aria-labelledby="signin-title" className="rounded-card border border-rule bg-paper p-6 shadow-sm md:p-8">
        <div className="flex items-center gap-3">
          <span className="grid h-11 w-11 place-items-center rounded-full bg-accent-soft text-accent" aria-hidden>
            <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <rect x="5" y="10.5" width="14" height="10" rx="2" /><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3" />
            </svg>
          </span>
          <h1 id="signin-title" className="text-[24px] font-bold text-accent">{s.title}</h1>
        </div>
        <p className="mt-3 text-[15px] text-ink-2">{reason ?? s.lead}</p>

        <form className="mt-6 space-y-4" onSubmit={submit} noValidate>
          <label className="block">
            <span className="label">{s.username}</span>
            <input ref={first} className="field mt-1 w-full text-[16px]" value={username} onChange={(e) => setUsername(e.target.value)}
              name="username" autoComplete="username" autoCapitalize="none" spellCheck={false} maxLength={64} required />
          </label>
          <label className="block">
            <span className="label">{s.password}</span>
            <span className="mt-1 flex gap-2">
              <input className="field w-full text-[16px]" type={reveal ? "text" : "password"} value={password}
                onChange={(e) => setPassword(e.target.value)} name="password" autoComplete="current-password" maxLength={256} required />
              <button type="button" className="btn btn--sm shrink-0" onClick={() => setReveal((r) => !r)} aria-pressed={reveal}>
                {reveal ? s.hide : s.show}
              </button>
            </span>
          </label>
          {error && <p role="alert" className="rounded-inner border-2 border-risk-red px-3 py-2 text-[14px] font-semibold text-risk-red">{error}</p>}
          <button type="submit" className="btn btn--primary btn--lg w-full" disabled={busy || !username.trim() || !password}>
            {busy ? s.busy : s.submit}
          </button>
        </form>

        <ul className="mt-6 space-y-1.5 border-t border-rule pt-4 text-[13px] text-ink-2">
          <li>• {s.issued}</li>
          <li>• {s.forgot}</li>
          <li>• {s.shared}</li>
        </ul>
      </section>

      <aside aria-label={s.roles} className="rounded-card border border-rule bg-paper-2 p-5">
        <h2 className="text-[15px] font-bold">{s.roles}</h2>
        <dl className="mt-3 space-y-3 text-[13.5px]">
          {(["officer", "crew", "viewer", "admin"] as Role[]).map((r) => (
            <div key={r}>
              <dt className="font-semibold">{ROLE_LABEL[r]}</dt>
              <dd className="m-0 text-ink-2">{s.roleText[r]}</dd>
            </div>
          ))}
        </dl>
      </aside>
    </div>
  );
}
