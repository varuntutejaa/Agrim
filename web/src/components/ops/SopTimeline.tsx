// The SOP as a route: T-24 orders, T-12 inlets and pumps, T-3 pumps running (Severe spots),
// the risk window, T+24 field reports. Each step is a bordered cell with its deadline and how much is done.
// The steps follow the MCG risk engine's levels (Moderate, High, Severe) in the orders.
import type { CheckTick, Orders } from "../../types";

const fmt = (iso: string) =>
  new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short", hour: "numeric", hour12: true }).replace(",", "");

type Step = { tag: string; title: string; who: string; when: string | null; done: number; total: number; note?: string };

export function done(ticks: CheckTick[], zone: string, hotspotId: string, item: CheckTick["item"]) {
  return ticks.some((t) => t.zone === zone && t.hotspot_id === hotspotId && t.item === item && t.done);
}

export default function SopTimeline({ orders, ticks, zoneKey }: {
  orders: Orders | null;
  ticks: CheckTick[];
  zoneKey: string;
}) {
  if (!orders) return <div className="h-[112px] bg-paper-2" aria-label="Loading" />;
  const items = orders.items;
  if (!items.length) {
    return (
      <p className="rounded-card border border-rule bg-paper-3 px-4 py-4 text-[15px] leading-relaxed text-ink-2">
        Nothing to prepare: no spot in this view is at Moderate risk or worse. The SOP steps appear here when one is.
      </p>
    );
  }
  const reds = items.filter((i) => i.level === "RED");
  const earliest = (key: "t12" | "t3" | "onset", list = items) =>
    list.length ? list.map((i) => i[key]).sort()[0] : null;
  const latestT24 = items.map((i) => i.t24).sort().at(-1) ?? null;
  const prepDone = items.filter((i) =>
    done(ticks, i.zone, i.hotspot_id, "gullies_cleared") && done(ticks, i.zone, i.hotspot_id, "pump_moved")).length;
  const tested = reds.filter((i) => done(ticks, i.zone, i.hotspot_id, "pump_tested")).length;

  const steps: Step[] = [
    { tag: "T-24 h", title: "Orders issued", who: "Zone control room", when: orders.issued_at, done: ticks.some((t) => t.zone === zoneKey && t.item === "list_issued" && t.done) ? 1 : 0, total: 1 },
    { tag: "T-12 h", title: "Inlets cleared, pumps and crews in place", who: "Zone JE and crews", when: earliest("t12"), done: prepDone, total: items.length },
    { tag: "T-3 h", title: "Pumps running (Severe spots)", who: "Pump operators", when: earliest("t3", reds), done: tested, total: reds.length, note: reds.length ? undefined : "No Severe spots" },
    { tag: "T 0", title: "Risk expected from", who: "", when: earliest("onset"), done: 0, total: 0 },
    { tag: "T+24 h", title: "Field reports in", who: "Zone JE (Field check form)", when: latestT24, done: 0, total: 0, note: "Field check form" },
  ];

  return (
    <ol className="m-0 grid list-none grid-cols-2 gap-2 p-0 md:grid-cols-5">
      {steps.map((s) => {
        const complete = s.total > 0 && s.done >= s.total;
        return (
          <li key={s.tag} className={`rounded-inner border bg-paper-2 px-3 py-3 ${complete ? "border-accent" : "border-rule"}`}>
            <div className="flex items-baseline justify-between gap-2">
              <span className="text-[18px] font-display font-medium tracking-[-0.02em]">{s.tag}</span>
              {s.when && <span className={`text-[13px] text-muted`}>{fmt(s.when)}</span>}
            </div>
            <div className={`mt-1 text-[14px] leading-snug text-ink-2`}>{s.title}</div>
            {s.who && <div className="mt-0.5 text-[13px] text-muted">{s.who}</div>}
            {s.total > 0 ? (
              <>
                <div className="mt-2.5 h-1 overflow-hidden rounded-full bg-rule" role="img" aria-label={`${s.done} of ${s.total} done`}>
                  <div className="h-full rounded-full bg-accent" style={{ width: `${(s.done / s.total) * 100}%` }} />
                </div>
                <div className={`mt-1.5 text-[13px] font-medium ${complete ? "text-accent" : "text-muted"}`}>
                  {complete ? "Done" : `${s.done} of ${s.total}`}
                </div>
              </>
            ) : (
              <div className="mt-[22px] text-[13px] text-muted">{s.note ?? "No checks"}</div>
            )}
          </li>
        );
      })}
    </ol>
  );
}
