// Pages live in the URL hash (#/map, #/about/method ...), so links can be shared.
import { useEffect, useState } from "react";
import type { WindowKey } from "./engine";
import type { AboutTab, View } from "./types";

const VIEWS: View[] = ["home", "forecast", "ops", "field", "field-collection", "about", "login", "community", "spot"];
const ABOUT: AboutTab[] = ["about", "method", "data", "sensors", "sources"];
// The Map page is the "forecast" view (#/map). Old #/drainage and #/simulator links land on the Map;
// old About links (#/about/backtest, #/about/overrides) land on "How risk is worked out".
const ALIAS: Record<string, View> = { desk: "ops", map: "forecast", drainage: "forecast", simulator: "forecast", "": "home" };
const ABOUT_ALIAS: Record<string, AboutTab> = { backtest: "method", overrides: "method", engine: "method" };

export type Route = { view: View; tab: AboutTab; pointId?: string; window?: WindowKey; replay?: boolean };

function parse(hash: string): Route {
  const [path, query] = hash.replace(/^#\/?/, "").split("?");
  const [a = "", b = ""] = path.split("/");
  const view = (ALIAS[a] ?? (VIEWS.includes(a as View) ? a : "home")) as View;
  const tab = (ABOUT_ALIAS[b] ?? (ABOUT.includes(b as AboutTab) ? b : "about")) as AboutTab;
  if ((view === "spot" || view === "forecast") && /^MCG-\d{3}[a-z]?$/.test(b)) {
    const params = new URLSearchParams(query);
    const mode = params.get("mode");
    return { view, tab, pointId: b, window: params.get("window") === "day_2" ? "day_2" : "next_24h",
      replay: mode === "replay" ? true : mode === "live" ? false : undefined };
  }
  return { view, tab };
}

export function pointHref(page: "spot" | "map", pointId: string, window: WindowKey, replay: boolean) {
  return `#/${page}/${encodeURIComponent(pointId)}?window=${window}&mode=${replay ? "replay" : "live"}`;
}

export function href(view: View, tab?: AboutTab) {
  const v = view === "ops" ? "desk" : view === "home" ? "" : view === "forecast" ? "map" : view;
  return `#/${v}${view === "about" && tab && tab !== "about" ? `/${tab}` : ""}`;
}

export function useRoute(): [Route, (view: View, tab?: AboutTab) => void] {
  const [route, setRoute] = useState<Route>(() => parse(window.location.hash));
  useEffect(() => {
    const on = () => setRoute(parse(window.location.hash));
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const go = (view: View, tab?: AboutTab) => {
    window.location.hash = href(view, tab);
    window.scrollTo(0, 0);
  };
  return [route, go];
}
