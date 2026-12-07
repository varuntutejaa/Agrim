// Pages live in the URL hash (#/map, #/about/method ...), so links can be shared.
import { useEffect, useState } from "react";
import type { AboutTab, View } from "./types";

const VIEWS: View[] = ["home", "forecast", "ops", "field", "about", "login", "community"];
const ABOUT: AboutTab[] = ["about", "method", "data", "sensors", "sources"];
// The Map page is the "forecast" view (#/map). Old #/drainage and #/simulator links land on the Map;
// old About links (#/about/backtest, #/about/overrides) land on "How risk is worked out".
const ALIAS: Record<string, View> = { desk: "ops", map: "forecast", drainage: "forecast", simulator: "forecast", "": "home" };
const ABOUT_ALIAS: Record<string, AboutTab> = { backtest: "method", overrides: "method", engine: "method" };

export type Route = { view: View; tab: AboutTab };

function parse(hash: string): Route {
  const [a = "", b = ""] = hash.replace(/^#\/?/, "").split("/");
  const view = (ALIAS[a] ?? (VIEWS.includes(a as View) ? a : "home")) as View;
  const tab = (ABOUT_ALIAS[b] ?? (ABOUT.includes(b as AboutTab) ? b : "about")) as AboutTab;
  return { view, tab };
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
