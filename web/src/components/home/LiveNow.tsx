// "Right now in Gurugram": three live cards on the home page, each with its source and time.
//   weather now and the next hours (Open-Meteo, fetched in the browser, city centre)
//   the MCG risk engine: how many MCG points are at each level, and when the forecast was issued
//   the latest resident report (or a plain "none yet"), from the Community page
// Nothing here is filled in when a source doesn't answer: the card says so instead.
import { useEffect, useState } from "react";
import { type EngineState, type Level, SHORT, countPoints, windowName } from "../../engine";
import { type McgPoint, type Post, fetchPosts, photoSrc } from "../../live/api";
import { type Weather, fetchWeather, weatherIcon, weatherText } from "../../live/weather";
import { SIM_LABEL } from "../../sim";

const CENTRE = { lat: 28.4595, lon: 77.0266 };     // Gurugram city centre (for the weather card)
const fmtIst = (iso: string) => new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });

const TONE: Record<Level, string> = { RED: "text-[#b71c1c]", ORANGE: "text-[#c2410c]", YELLOW: "text-[#854d0e]", GREEN: "text-[#2e7d32]", UNAVAILABLE: "text-[#4b5563]" };

export default function LiveNow({ engine, points, openMap, openCommunity }: {
  engine: EngineState; points: McgPoint[] | null; openMap: () => void; openCommunity: () => void;
}) {
  const [wx, setWx] = useState<Weather | null>(null);
  const [wxFail, setWxFail] = useState(false);
  const [posts, setPosts] = useState<Post[] | null>(null);
  const { view, error, sim } = engine;   // simulator mode: everything as of the simulator's day
  useEffect(() => {
    const ctrl = new AbortController();
    setWx(null); setWxFail(false);
    // Only this request may fill the card (a late answer from before the simulator switched is dropped).
    fetchWeather(CENTRE.lat, CENTRE.lon, ctrl.signal)
      .then((w) => { if (!ctrl.signal.aborted) setWx(w); })
      .catch(() => { if (!ctrl.signal.aborted) setWxFail(true); });
    fetchPosts(48).then(setPosts).catch(() => setPosts(null));
    return () => ctrl.abort();
  }, [sim]);
  const day = SIM_LABEL.en;
  const ids = (points ?? []).map((p) => p.id);
  const c = view && points ? countPoints(ids, view.windows.next_24h.hotspots) : null;
  const c2 = view && points ? countPoints(ids, view.windows.day_2.hotspots) : null;
  const flagged = (x: Record<Level, number>) => x.RED + x.ORANGE + x.YELLOW;
  const rainNext = wx ? Math.max(...wx.hours.slice(0, 6).map((h) => h.prob ?? 0)) : null;
  const latest = posts?.[0];

  return (
    <section aria-labelledby="now-title">
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="now-title" className="text-accent">{sim ? `Gurugram on ${day}` : "Right now in Gurugram"}</h2>
        <span className={`text-[13px] ${sim ? "font-semibold text-saffron-ink" : "text-muted"}`}>
          {sim ? "Simulator on: a historical storm replay on the rain recorded then, not a forecast from that day" : "Live data, each with its source and time"}
        </span>
      </div>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 md:grid-cols-3">
        {/* Weather */}
        <button type="button" onClick={openMap} className="lift row-btn flex flex-col rounded-card border border-rule bg-paper p-5 text-left">
          <span className="text-[12px] font-bold uppercase tracking-wide text-muted">{sim ? `Weather on ${day}, city centre` : "Weather, city centre"}</span>
          {wx ? (
            <>
              <span className="mt-2 flex items-center gap-3">
                <span className="text-[40px] leading-none" aria-hidden>{weatherIcon(wx.now.code)}</span>
                <span>
                  <span className="block text-[32px] font-bold leading-none tabular-nums text-ink">{Math.round(wx.now.temp)}°C</span>
                  <span className="mt-1 block text-[15px] font-semibold text-ink">{weatherText(wx.now.code)}</span>
                </span>
              </span>
              <span className="mt-3 text-[14px] text-ink-2">
                {wx.gauge ? <>Rain in the 24 h to 08:30: <b>{wx.gauge.past24 ?? "–"} mm</b> · in the 24 h from 08:30: <b>{wx.gauge.next24 ?? "–"} mm</b></>
                  : <>Rain in the last hour: <b>{wx.now.precip} mm</b> · chance of rain in the next 6 hours: <b>{rainNext ?? "–"}%</b></>}
              </span>
              <span className={`mt-auto pt-3 text-[11.5px] ${wx.recorded ? "font-semibold text-saffron-ink" : "text-muted"}`}>
                {wx.gauge ? `Rain: IMD rain gauges${wx.gauge.provisional ? " (provisional)" : ""}; temperature: Open-Meteo archive, ${day} · open the map for any place`
                  : `Open-Meteo, fetched ${fmtIst(wx.fetchedAt)} IST · open the map for any place`}
              </span>
            </>
          ) : (
            <span className="mt-3 text-[14px] text-muted">{wxFail ? "The weather service didn't answer. Open the map to try a place." : "Loading live weather…"}</span>
          )}
        </button>

        {/* The MCG risk engine */}
        <button type="button" onClick={openMap} className="lift row-btn flex flex-col rounded-card border border-rule bg-paper p-5 text-left">
          <span className="text-[12px] font-bold uppercase tracking-wide text-muted">{sim ? "Risk engine, storm replay" : "Flood risk, MCG risk engine"}</span>
          {c && c2 && view ? (
            <>
              <span className="mt-2 flex items-end gap-4 tabular-nums">
                {(["RED", "ORANGE", "YELLOW", "GREEN"] as const).map((l) => (
                  <span key={l}><span className={`block text-[30px] font-bold leading-none ${TONE[l]}`}>{c[l]}</span><span className="text-[13px] text-ink-2">{SHORT[l].en}</span></span>
                ))}
                <span><span className={`block text-[30px] font-bold leading-none ${TONE.UNAVAILABLE}`}>{c.UNAVAILABLE}</span><span className="text-[13px] text-ink-2">No data</span></span>
              </span>
              <span className="mt-3 text-[14px] text-ink-2">
                {!view.available ? "No usable forecast right now: every point is grey, which does not mean safe."
                  : flagged(c) === 0 ? `No MCG point at Moderate risk or worse ${sim ? `in the 24 h from 08:30 on ${day}` : "in the next 24 hours"}.`
                  : `${flagged(c)} MCG point${flagged(c) === 1 ? "" : "s"} at Moderate risk or worse ${sim ? `in the 24 h from 08:30 on ${day}` : "in the next 24 hours"}.`}
                {view.available && flagged(c2) > 0 && <> {windowName("day_2", sim)}: <b>{flagged(c2)}</b>{c2.RED ? ` (${c2.RED} Severe)` : c2.ORANGE ? ` (${c2.ORANGE} High)` : ""}.</>}
              </span>
              <span className={`mt-auto pt-3 text-[11.5px] ${sim || !view.available ? "font-semibold text-saffron-ink" : "text-muted"}`}>
                {sim ? `Replay on the satellite rain recorded then, not a forecast available on ${day}`
                  : view.available ? `Forecast issued ${fmtIst(view.issued_at!)} IST · experimental, levels are relative severity`
                  : view.unavailable_reason ?? "Forecast unavailable"}
              </span>
            </>
          ) : <span className="mt-3 text-[14px] text-muted">{error && !sim ? "The risk engine's results couldn't be loaded; no risk levels are shown (which does not mean safe)." : "Loading the risk engine's results… (the free server can take up to a minute to wake)"}</span>}
        </button>

        {/* Latest resident report */}
        <button type="button" onClick={openCommunity} className="lift row-btn flex flex-col rounded-card border border-rule bg-paper p-5 text-left">
          <span className="text-[12px] font-bold uppercase tracking-wide text-muted">{sim ? `Residents' reports, 48 hours to ${day}` : "Residents' reports, last 48 hours"}</span>
          {posts === null ? (
            <span className="mt-3 text-[14px] text-muted">Reports couldn't be loaded just now.</span>
          ) : latest ? (
            <>
              <span className="mt-2 flex gap-3">
                <img src={photoSrc(latest.photo_url)} alt="" className="h-16 w-16 shrink-0 rounded-inner object-cover" loading="lazy" />
                <span className="min-w-0 text-[14px]">
                  <span className="line-clamp-2 text-ink">{latest.note}</span>
                  {latest.place_name && <span className="mt-0.5 block truncate text-[12.5px] text-ink-2">📍 {latest.place_name}</span>}
                </span>
              </span>
              <span className="mt-3 text-[14px] text-ink-2"><b>{posts.length}</b> report{posts.length === 1 ? "" : "s"} in the last 48 hours</span>
              <span className="mt-auto pt-3 text-[11.5px] text-muted">Latest {fmtIst(latest.created_at)} IST · unverified</span>
            </>
          ) : (
            <>
              <span className="mt-2 text-[15px] font-semibold text-ink">{sim ? `No reports in the 48 hours to ${day}.` : "No reports in the last 48 hours."}</span>
              <span className="mt-1 text-[14px] text-ink-2">Seen water on a road? Post a photo and the exact spot.</span>
              <span className="mt-auto pt-3 text-[13px] font-semibold text-accent">Report waterlogging →</span>
            </>
          )}
        </button>
      </div>
    </section>
  );
}
