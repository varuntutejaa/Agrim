// Offline queue for field reports: when there's no signal, the report waits on
// the phone (IndexedDB) and is sent later with its ORIGINAL observation time.
// The server stores a report once per client_id, so a resend after a dropped
// connection can't create a duplicate.
import type { Payload } from "./logic";

export type Queued = { id: string; payload: Payload; queuedAt: string; attempts: number; error?: string };

/** Where queued reports live. IndexedDB in the browser; a Map in tests. */
export interface QueueStore {
  all(): Promise<Queued[]>;
  put(item: Queued): Promise<void>;
  remove(id: string): Promise<void>;
}

/** The send function: resolves on success, throws SendError. */
export type Sender = (p: Payload) => Promise<unknown>;

export class SendError extends Error {
  constructor(public status: number, message: string) { super(message); }
  /** No connection, a timeout or a server hiccup: try again later. A 4xx means the report itself needs fixing. */
  // No connection, signed out, rate-limited or a server hiccup: keep the report and try again later.
  get retry(): boolean { return this.status === 0 || this.status === 401 || this.status === 429 || this.status >= 500; }
}

export async function enqueue(store: QueueStore, payload: Payload): Promise<Queued> {
  const item: Queued = { id: payload.client_id, payload, queuedAt: new Date().toISOString(), attempts: 0 };
  await store.put(item);
  return item;
}

/**
 * Send everything waiting, oldest first. Stops at the first network failure
 * (no point trying the rest without a signal). A report the server rejects
 * (4xx) stays on the phone with the reason, so the crew can see and fix it.
 */
export async function flush(store: QueueStore, send: Sender): Promise<{ sent: number; waiting: number; failed: number }> {
  const items = (await store.all()).sort((a, b) => a.queuedAt.localeCompare(b.queuedAt));
  let sent = 0;
  for (const item of items) {
    if (item.error) continue;                    // needs the crew's attention first
    try {
      await send(item.payload);
      await store.remove(item.id);
      sent++;
    } catch (e) {
      const err = e instanceof SendError ? e : new SendError(0, String(e));
      if (err.retry) {
        await store.put({ ...item, attempts: item.attempts + 1 });
        break;
      }
      await store.put({ ...item, attempts: item.attempts + 1, error: err.message });
    }
  }
  const left = await store.all();
  return { sent, waiting: left.filter((x) => !x.error).length, failed: left.filter((x) => x.error).length };
}

/** IndexedDB-backed store (database "agrim-field", object store "queue"). */
export function idbStore(): QueueStore {
  const open = () => new Promise<IDBDatabase>((resolve, reject) => {
    const req = indexedDB.open("agrim-field", 1);
    req.onupgradeneeded = () => { req.result.createObjectStore("queue", { keyPath: "id" }); };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
  const run = async <T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>) => {
    const db = await open();
    return new Promise<T>((resolve, reject) => {
      const tx = db.transaction("queue", mode);
      const r = fn(tx.objectStore("queue"));
      r.onsuccess = () => resolve(r.result);
      r.onerror = () => reject(r.error);
      tx.oncomplete = () => db.close();
    });
  };
  return {
    all: () => run<Queued[]>("readonly", (s) => s.getAll() as IDBRequest<Queued[]>),
    put: async (item) => { await run("readwrite", (s) => s.put(item)); },
    remove: async (id) => { await run("readwrite", (s) => s.delete(id)); },
  };
}

/** In-memory store, for tests and browsers without IndexedDB. */
export function memoryStore(): QueueStore {
  const m = new Map<string, Queued>();
  return {
    all: async () => [...m.values()].map((x) => ({ ...x })),
    put: async (item) => { m.set(item.id, { ...item }); },
    remove: async (id) => { m.delete(id); },
  };
}
