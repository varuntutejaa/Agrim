// Footer for the full pages (Home, MCG desk, About), in the style of government
// portals: what Agrim is, useful links, a clear disclaimer, and when the data was updated.
import type { AboutTab, View } from "../types";

type Go = (v: View, tab?: AboutTab) => void;

export default function GovFooter({ go, updated }: { go: Go; updated?: string }) {
  const links: [string, () => void][] = [
    ["About Agrim", () => go("about", "about")],
    ["How risk is worked out", () => go("about", "method")],
    ["Data & assumptions", () => go("about", "data")],
    ["Sensors & infrastructure", () => go("about", "sensors")],
    ["Sources & credits", () => go("about", "sources")],
  ];
  return (
    <footer className="mt-16 bg-accent-deep text-accent-ink">
      <div aria-hidden className="flex h-1"><div className="flex-1 bg-accent-2" /><div className="flex-1 bg-paper" /><div className="flex-1 bg-india-green" /></div>
      <div className="mx-auto grid max-w-[1360px] grid-cols-[minmax(0,1fr)] gap-10 px-4 py-10 md:grid-cols-3 md:px-10">
        <section>
          <h2 className="text-[16px] font-bold text-light">Agrim</h2>
          <p className="mt-2 text-[14px] leading-relaxed text-light/85">
            Live waterlogging map for all of Gurugram: a 48-hour risk outlook for MCG's waterlogging points from one
            risk engine, live weather for any place, residents' reports and safer routes, with a desk for MCG crews.
          </p>
        </section>
        <section>
          <h2 className="text-[16px] font-bold text-light">Useful links</h2>
          <ul className="m-0 mt-2 grid list-none grid-cols-2 gap-x-4 gap-y-1.5 p-0 text-[14px]">
            {links.map(([label, onClick]) => (
              <li key={label}>
                <button type="button" onClick={onClick} className="text-left text-light/90 underline decoration-1 underline-offset-[0.2em] hover:text-light">{label}</button>
              </li>
            ))}
            <li><a className="text-light/90 underline decoration-1 underline-offset-[0.2em] hover:text-light" href="https://agrim-api.onrender.com/docs" target="_blank" rel="noreferrer">API documentation</a></li>
            <li><a className="text-light/90 underline decoration-1 underline-offset-[0.2em] hover:text-light" href="https://github.com/varuntutejaa/Agrim" target="_blank" rel="noreferrer">Code on GitHub</a></li>
          </ul>
        </section>
        <section>
          <h2 className="text-[16px] font-bold text-light">Disclaimer</h2>
          <p className="mt-2 text-[14px] leading-relaxed text-light/85">
            Agrim is a pilot built by Varun Tuteja for SustainX 2026. It is not an official website of the Municipal
            Corporation of Gurugram or the Government of India, and its risk levels are not official warnings. The live
            outlook is experimental: it has not yet been validated against enough real flooding.
          </p>
        </section>
      </div>
      <div className="border-t border-light/20">
        <div className="mx-auto flex max-w-[1360px] flex-wrap justify-between gap-2 px-4 py-4 text-[13px] text-light/80 md:px-10">
          <span>{updated ? `Risk engine: ${updated}` : "Risk engine: no current forecast"}</span>
          <span>Agrim pilot, Gurugram, 2026</span>
        </div>
      </div>
    </footer>
  );
}
