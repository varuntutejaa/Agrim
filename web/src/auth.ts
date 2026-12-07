// MCG staff sign-in (api/auth.py). The public site needs none of this.
// Credentials are issued by MCG: there is no sign-up and no account screen here. One public
// demo account offers a desk preview and a private Field Data Collection workspace.
// The session token lives in this tab's sessionStorage, so it ends when the browser closes.
import { useSyncExternalStore } from "react";

export type Role = "admin" | "officer" | "crew" | "viewer";
export type Perm = "dashboard:view" | "ops:write" | "field:submit" | "field:read" | "field:review" | "community:review" | "collection:inspect" | "collection:demo";
export type StaffUser = { username: string; role: Role; zone: string | null; permissions: Perm[]; demo?: boolean };
type Session = { token: string; expires_at: number; user: StaffUser };

const KEY = "agrim.session";
const API = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const listeners = new Set<() => void>();
let session: Session | null = load();
let endedNote: string | null = null;      // why the last session ended, shown on the sign-in page

function load(): Session | null {
  try {
    const raw = sessionStorage.getItem(KEY);
    const s = raw ? (JSON.parse(raw) as Session) : null;
    return s && s.expires_at * 1000 > Date.now() ? s : null;
  } catch {
    return null;
  }
}

function save(s: Session | null) {
  session = s;
  try {
    if (s) sessionStorage.setItem(KEY, JSON.stringify(s));
    else sessionStorage.removeItem(KEY);
  } catch { /* private mode: the session lasts until the page reloads */ }
  listeners.forEach((f) => f());
}

function subscribe(f: () => void) {
  listeners.add(f);
  return () => { listeners.delete(f); };
}

/** The signed-in staff member (null for the public), re-rendering on sign-in and sign-out. */
export function useStaff(): StaffUser | null {
  return useSyncExternalStore(subscribe, () => session?.user ?? null);
}

export const currentStaff = () => (session && session.expires_at * 1000 > Date.now() ? session.user : null);

export function can(user: StaffUser | null, perm: Perm): boolean {
  return !!user && user.permissions.includes(perm);
}

/** Authorization header for API calls (empty for the public). */
export function authHeaders(): Record<string, string> {
  return currentStaff() && session ? { Authorization: `Bearer ${session.token}` } : {};
}

export const ROLE_LABEL: Record<Role, string> = { admin: "Admin", officer: "Officer", crew: "Field crew", viewer: "Viewer" };

export class SignInError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export async function signIn(username: string, password: string): Promise<StaffUser> {
  let res: Response;
  try {
    res = await fetch(`${API}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: username.trim(), password }),
    });
  } catch {
    throw new SignInError(0, "Can't reach the server. Check the connection and try again.");
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new SignInError(res.status, typeof body.detail === "string" ? body.detail : `Sign-in failed (${res.status}).`);
  endedNote = null;
  save(body as Session);
  return (body as Session).user;
}

export type DemoAccount = { username: string; password: string; role: Role };

/** The public demo account the server offers on the sign-in page (null if switched off or unreachable). */
export async function fetchDemo(): Promise<DemoAccount | null> {
  try {
    const res = await fetch(`${API}/auth/demo`);
    if (!res.ok) return null;
    const d = await res.json();
    return d.enabled ? { username: d.username, password: d.password, role: d.role } : null;
  } catch {
    return null;
  }
}

export function signOut() {
  save(null);
}

/** Called when the server answers 401 to a signed-in request: the session has ended. */
export function sessionEnded() {
  if (!session) return;
  endedNote = "Your session has ended. Sign in again.";
  save(null);
}

export function takeEndedNote(): string | null {
  const n = endedNote;
  endedNote = null;
  return n;
}

/** Re-check the stored session with the server (role changes and switched-off accounts apply at once). */
export async function refreshStaff(): Promise<void> {
  if (!session) return;
  try {
    const res = await fetch(`${API}/auth/me`, { headers: authHeaders() });
    if (res.status === 401) sessionEnded();
    else if (res.ok) {
      const { user } = (await res.json()) as { user: StaffUser };
      if (session) save({ ...session, user });
    }
  } catch { /* offline: keep the session; the server checks every request anyway */ }
}
