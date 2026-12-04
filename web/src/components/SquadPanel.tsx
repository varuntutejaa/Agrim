// Simulator mode: where to send the pump squads for the simulated storm.
import type { Assignment, SquadData } from "../squads";
import { LEVEL_BG } from "../risk";

type Props = {
  assignments: Assignment[];
  data: SquadData | null;
  squads: number;
  onSquads: (n: number) => void;
  onSelect: (hotspotId: string) => void;
  hasResult: boolean;
};

const LEVEL_WORD = { red: "High", amber: "Medium", green: "Low" } as const;

export default function SquadPanel({ assignments, data, squads, onSquads, onSelect, hasResult }: Props) {
  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <h3 className="h-sub">Pump squads</h3>
        <div className="flex gap-1" role="group" aria-label="Number of squads">
          {[2, 4, 6, 8].map((n) => (
            <button key={n} type="button" aria-pressed={squads === n} onClick={() => onSquads(n)}
              className={`btn btn--sm ${squads === n ? "btn--primary" : ""}`}>{n}</button>
          ))}
        </div>
      </div>
      {!data && <p className="text-[14px] text-muted">Loading routes…</p>}
      {data && hasResult && assignments.length === 0 && (
        <p className="text-[14px] text-ink-2">No hotspot reaches Medium or High in this storm, so no squads are sent.</p>
      )}
      {assignments.length > 0 && (
        <ol className="m-0 list-none space-y-2 p-0">
          {assignments.map((a) => (
            <li key={a.hotspotId}>
              <button type="button" onClick={() => onSelect(a.hotspotId)}
                className="row-btn flex w-full items-start gap-3 rounded-inner border border-rule bg-paper px-3 py-2.5 text-left">
                <span className="mt-0.5 inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-ink text-[13px] font-bold text-paper">{a.n}</span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-2">
                    <span className="font-semibold text-ink">{a.name}</span>
                    <span className={`inline-block h-2.5 w-2.5 rounded-full ${LEVEL_BG[a.level]}`} aria-hidden />
                    <span className="text-[13px] text-muted">{LEVEL_WORD[a.level]}</span>
                  </span>
                  <span className="block text-[13px] text-ink-2">
                    From {a.baseName}: {a.km.toFixed(1)} km by road, about {a.min} min
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ol>
      )}
      {data && (
        <p className="text-[12px] leading-snug text-muted">
          <span className="tag mr-1.5">Illustrative bases</span>
          {data.meta.note}
        </p>
      )}
    </section>
  );
}
