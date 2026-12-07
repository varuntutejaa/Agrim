// Right-hand column of the desk: the order sheet / crew SMS, and the alert log.
import { useState } from "react";
import type { AlertRecord, Orders } from "../../types";
import { type Level, STATUS, label } from "../../engine";
import { TextTabs } from "../ui";

const when = (iso: string) =>
  new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });

/** A level as a small status plate; tolerant of a missing level. */
function LevelTag({ level }: { level?: Level | null }) {
  if (!level || !(level in STATUS)) return <span className="text-muted">?</span>;
  return <span className={`status ${STATUS[level]}`}>{label(level)}</span>;
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className="link text-[13px]"
      onClick={() => navigator.clipboard?.writeText(text).then(() => {
        setCopied(true);
        setTimeout(() => setCopied(false), 1500);
      })}
    >
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

export function OrdersCard({ orders }: { orders: Orders | null }) {
  const [tab, setTab] = useState<"sheet" | "sms">("sheet");
  return (
    <section>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="h-sub">Orders</h2>
        <TextTabs label="Orders format" value={tab} onChange={setTab}
          options={[{ key: "sheet" as const, label: "Order sheet" }, { key: "sms" as const, label: `Crew SMS${orders ? ` (${orders.sms.length})` : ""}` }]} />
      </div>
      {!orders ? (
        <div className="mt-3 h-40 bg-paper-2" aria-label="Loading" />
      ) : tab === "sheet" ? (
        <div className="mt-3 rounded-card border border-rule bg-paper-3">
          <pre className="m-0 max-h-[360px] overflow-auto whitespace-pre-wrap p-3 text-[13px] leading-relaxed text-ink">{orders.text}</pre>
          <div className="flex justify-end border-t border-rule px-3 py-2"><CopyButton text={orders.text} /></div>
        </div>
      ) : orders.sms.length === 0 ? (
        <p className="mt-3 text-[14px] text-muted">No crew messages: no spot at Moderate risk or worse.</p>
      ) : (
        <ul className="m-0 mt-3 max-h-[400px] list-none overflow-auto border-y border-rule p-0">
          {orders.sms.map((s) => (
            <li key={s.hotspot_id} className="border-b border-rule py-2.5 last:border-b-0">
              <LevelTag level={s.level} />
              <p className="mt-2 rounded-inner bg-well px-3 py-2.5 text-[13px] leading-relaxed text-well-ink">{s.text}</p>
              <div className="mt-1 flex justify-between text-[13px] text-muted">
                <span>{s.text.length}/160</span>
                <CopyButton text={s.text} />
              </div>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-2 text-[13px] text-muted">Copy and send through your usual channel.</p>
    </section>
  );
}

export function AlertLog({ items, names }: { items: AlertRecord[]; names: Record<string, string> }) {
  return (
    <section>
      <h2 className="h-sub">Alert log</h2>
      {items.length === 0 ? (
        <p className="mt-2 text-[14px] text-muted">No alerts sent yet.</p>
      ) : (
        <ul className="m-0 mt-3 list-none border-y border-rule p-0">
          {items.slice(0, 10).map((a) => (
            <li key={a.id} className="border-b border-rule py-2.5 text-[13px] last:border-b-0">
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-[14px] font-semibold">{names[a.hotspot_id] ?? a.hotspot_id}</span>
                <span className="text-muted">{when(a.created_at)}</span>
              </div>
              <dl className="m-0 mt-1 grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 text-ink-2">
                <dt className="text-muted">Channel</dt><dd className="m-0">{a.channel}, to {a.recipient}</dd>
                <dt className="text-muted">Level</dt><dd className="m-0">{a.level in STATUS ? label(a.level as Level) : `${a.level} (earlier rules)`}</dd>
                <dt className="text-muted">Status</dt><dd className="m-0">{a.status}{a.is_exercise ? " (exercise)" : ""}</dd>
                <dt className="text-muted">Approved by</dt><dd className="m-0">{a.officer}</dd>
              </dl>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
