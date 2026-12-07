// About: what Agrim is, how MCG works today versus with Agrim, and the team.
// The "today" column uses only the public reports cited on the Data page.
import type { ReactNode } from "react";

const TRIB_WATCH = "https://www.tribuneindia.com/news/gurugram/gurugram-municipal-corporation-puts-155-flood-points-under-24-hour-watch/";
const TRIB_159 = "https://www.tribuneindia.com/news/gurugram/gurugram-flags-159-waterlogging-hotspots-ahead-of-monsoon-haryana-pushes-zero-flood-plan/";
const TRIB_154 = "https://www.tribuneindia.com/news/haryana/rain-unmasks-civic-lapses-gurugram-reports-waterlogging-at-154-locations";
const LOK_SABHA = "https://www.tribuneindia.com/news/haryana/natural-gradient-between-aravallis-najafgarh-drain-behind-ggram-flooding-centre-in-ls";

const A = ({ href, children }: { href: string; children: ReactNode }) => (
  <a href={href} target="_blank" rel="noreferrer" className="link">{children}</a>
);

const TODAY_VS_AGRIM: { topic: string; today: ReactNode; agrim: string }[] = [
  { topic: "Where it floods",
    today: <>A graded list of 159 hotspots, made before the monsoon (<A href={TRIB_159}>Tribune, Apr 2026</A>)</>,
    agrim: "MCG's own list of 155 spots, each rated again before every storm by one risk engine: rain ahead times each spot's vulnerability" },
  { topic: "When to act",
    today: <>155 points watched round the clock, an officer for each; the control room learns of flooding from field reports and complaints (<A href={TRIB_WATCH}>Tribune, Jul 2026</A>)</>,
    agrim: "Spots at Moderate, High or Severe risk 24 to 48 hours ahead, with a T-24 to T+24 checklist per zone" },
  { topic: "Pumps",
    today: <>141 heavy-duty pumps and 77 suction tankers (<A href={LOK_SABHA}>Lok Sabha reply</A>)</>,
    agrim: "Orders follow the engine's level: pumps running at Severe spots, pre-positioned at High, confirmed at Moderate" },
  { topic: "Drains",
    today: <>544 km of drains desilted (<A href={LOK_SABHA}>Lok Sabha reply, Aug 2025</A>)</>,
    agrim: "MCG's recorded cause at each spot (silted or blocked drain, no drainage, low-lying) is part of its vulnerability" },
  { topic: "After the storm",
    today: <>Lists of waterlogged locations, such as 154 after one storm (<A href={TRIB_154}>Tribune, May 2025</A>)</>,
    agrim: "A field report per spot, flooded or clear: the ground truth the engine still needs to be validated against" },
];

export default function AboutPage() {
  return (
    <div className="mx-auto max-w-[1280px] px-5 pt-8 sm:px-8 md:pt-12">
      <h1 className="h-page">About Agrim</h1>
      <div className="mt-6 grid grid-cols-[minmax(0,1fr)] gap-8 md:grid-cols-[minmax(0,1fr)_320px]">
        <section className="max-w-[65ch] space-y-4 text-base leading-relaxed text-ink-2">
          <p>Agrim helps Gurugram residents check waterlogging risk, compare routes, and share reports from their neighbourhoods.</p>
          <p>The map estimates risk for the next 48 hours at waterlogging points listed by the Municipal Corporation of Gurugram (MCG). Staff can use the operations desk to review risk by zone, plan a response, and submit field reports.</p>
          <p>The forecast is experimental. Each level describes relative severity, and locations shown in grey have no assessment. Resident reports are unverified unless MCG staff mark them as verified. Follow official advisories when planning travel.</p>
        </section>
        <aside className="self-start rounded-card border border-rule bg-paper-2 p-5">
          <h2 className="text-base font-bold">Project information</h2>
          <p className="mt-2 text-sm text-muted">Built by Varun Tuteja as a SustainX 2026 pilot.</p>
          <div className="mt-4 flex flex-wrap gap-x-4 gap-y-2 text-sm">
            <a className="link" href="https://github.com/varuntutejaa/Agrim" target="_blank" rel="noreferrer">Source code</a>
            <a className="link" href="https://agrim-api.onrender.com/docs" target="_blank" rel="noreferrer">API documentation</a>
          </div>
        </aside>
      </div>

      <details className="mt-9 rounded-card border border-rule bg-paper p-5">
        <summary className="cursor-pointer text-[16px] font-bold text-ink">MCG operations and the Agrim pilot</summary>
        <div className="mt-4 hidden border-b border-rule pb-2 md:grid md:grid-cols-[180px_minmax(0,1fr)_minmax(0,1fr)] md:gap-x-6" role="presentation">
          <span className="label">Task</span><span className="label">Today</span><span className="label">With Agrim</span>
        </div>
        <ul className="m-0 mt-4 list-none border-t border-rule p-0 md:mt-0 md:border-t-0">
          {TODAY_VS_AGRIM.map((r) => (
            <li key={r.topic} className="grid gap-y-1.5 border-b border-rule py-4 text-[14px] leading-relaxed md:grid-cols-[180px_minmax(0,1fr)_minmax(0,1fr)] md:gap-x-6">
              <span className="font-semibold text-ink">{r.topic}</span>
              <span className="text-ink-2"><span className="label md:hidden">Today: </span>{r.today}</span>
              <span className="text-ink-2"><span className="label md:hidden">With Agrim: </span>{r.agrim}</span>
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
