// Weather for any point: Open-Meteo (free, no key), fetched from the browser.
// Now, the next 12 hours and the next 3 days. Live, or in simulator mode the simulator's day:
// rain from IMD's rain gauges (daily totals, 08:30 to 08:30 IST, GET /rain/imd), temperature,
// humidity, wind and sky from the Open-Meteo archive. Real data either way, labelled with what it is.
import { API_URL, fetchImdRain, imdCategory, imdCellOf } from "../api";
import { SIM_DATE, simNow, simOn } from "../sim";
export type Weather = {
  now: { time: string; temp: number; feels: number; humidity: number; precip: number; code: number; wind: number };
  hours: { time: string; temp: number; prob: number | null; precip: number; code: number }[];
  days: { date: string; tmax: number; tmin: number; precip: number | null; prob: number | null; code: number;
    category?: { en: string; hi: string } }[];   // simulator: IMD's rain category for the day's gauge total
  fetchedAt: string;
  recorded: string | null;        // the date of recorded (archive) weather, or null for live
  gauge: Gauge | null;            // simulator: IMD rain-gauge rain for the point's 0.25° cell
};
export type Gauge = {
  past24: number | null;          // the 24 h to 08:30 IST on the simulator's day
  next24: number | null;          // the 24 h from 08:30 IST on it
  cell: [number, number]; provisional: boolean;
};
/** A WMO code that matches a gauge total, for the icon (sky from the archive when it was dry). */
const codeFor = (mm: number | null, sky: number) => mm === null || mm <= 0 ? (sky < 51 ? sky : 3) : mm < 15.6 ? 61 : mm < 64.5 ? 63 : 65;

// Open-Meteo's forecast, from its main host, else from its historical-forecast host (the same
// answer; it also has IPv6, for networks whose IPv4 route to Open-Meteo drops), else fetched
// for us by the Agrim server (GET /weather/point) when this network can't reach Open-Meteo at all.
const HOSTS = ["https://api.open-meteo.com/v1/forecast", "https://historical-forecast-api.open-meteo.com/v1/forecast"];
const TRY_MS = 4500;        // a healthy answer takes well under a second

/** fetch with its own time limit, still cancelled by the caller's signal. */
async function fetchWithin(url: string, ms: number, signal?: AbortSignal): Promise<Response> {
  const ctrl = new AbortController();
  const stop = () => ctrl.abort();
  signal?.addEventListener("abort", stop);
  const timer = setTimeout(stop, ms);
  try {
    return await fetch(url, { signal: ctrl.signal });
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", stop);
  }
}

async function liveForecast(q: URLSearchParams, lat: number, lon: number, signal?: AbortSignal) {
  for (const host of HOSTS) {
    try {
      const res = await fetchWithin(`${host}?${q}`, TRY_MS, signal);
      if (res.ok) return await res.json();
    } catch (e) {
      if (signal?.aborted) throw e;      // the caller gave up; otherwise try the next host
    }
  }
  const res = await fetchWithin(`${API_URL}/weather/point?lat=${lat.toFixed(4)}&lon=${lon.toFixed(4)}`, 75_000, signal);
  if (!res.ok) throw new Error(`weather failed (${res.status})`);
  return res.json();
}

const ARCHIVE = "https://archive-api.open-meteo.com/v1/archive";
const plusDays = (iso: string, n: number) => new Date(new Date(`${iso}T12:00:00+05:30`).getTime() + n * 86_400_000).toISOString().slice(0, 10);

/** Simulator mode: the weather recorded on SIM_DATE, "now" being today's clock time on that day. */
async function recordedWeather(lat: number, lon: number, signal?: AbortSignal): Promise<Weather> {
  const imd = fetchImdRain(SIM_DATE);
  const q = new URLSearchParams({
    latitude: lat.toFixed(4), longitude: lon.toFixed(4), timezone: "Asia/Kolkata", start_date: SIM_DATE, end_date: plusDays(SIM_DATE, 2),
    hourly: "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
    daily: "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum",
  });
  const res = await fetch(`${ARCHIVE}?${q}`, { signal });
  if (!res.ok) throw new Error(`weather failed (${res.status})`);
  const j = await res.json();
  const h = j.hourly;
  const nowHour = simNow().toLocaleString("en-CA", { timeZone: "Asia/Kolkata", hour12: false, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit" });
  const key = `${nowHour.slice(0, 10)}T${nowHour.slice(12, 14)}:00`;
  const k0 = Math.max(0, (h.time as string[]).indexOf(key));
  // Rain: IMD gauges. windows[0] ends 08:30 on SIM_DATE; windows[1..3] start 08:30 on each day shown.
  const g = await imd;
  const c = imdCellOf(g, lat, lon);
  const mm = (k: number) => g.windows[k]?.mm[c] ?? null;
  return {
    now: { time: h.time[k0], temp: h.temperature_2m[k0], feels: h.apparent_temperature[k0], humidity: h.relative_humidity_2m[k0],
      precip: mm(0) ?? 0, code: h.weather_code[k0], wind: h.wind_speed_10m[k0] },
    hours: (h.time as string[]).slice(k0, k0 + 12).map((t, i) => ({ time: t, temp: h.temperature_2m[k0 + i], prob: null,
      precip: 0, code: h.weather_code[k0 + i] })),
    days: (j.daily.time as string[]).map((d, i) => ({ date: d, tmax: j.daily.temperature_2m_max[i], tmin: j.daily.temperature_2m_min[i],
      precip: mm(i + 1), prob: null, code: codeFor(mm(i + 1), j.daily.weather_code[i]), category: imdCategory(mm(i + 1)) })),
    fetchedAt: new Date().toISOString(), recorded: SIM_DATE,
    gauge: { past24: mm(0), next24: mm(1), cell: g.cells[c], provisional: g.provisional },
  };
}

export async function fetchWeather(lat: number, lon: number, signal?: AbortSignal): Promise<Weather> {
  if (simOn()) return recordedWeather(lat, lon, signal);
  const q = new URLSearchParams({
    latitude: lat.toFixed(4), longitude: lon.toFixed(4), timezone: "Asia/Kolkata", forecast_days: "3",
    current: "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
    hourly: "temperature_2m,precipitation_probability,precipitation,weather_code",
    daily: "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max",
  });
  const j = await liveForecast(q, lat, lon, signal);
  const c = j.current;
  const start = Math.max(0, (j.hourly.time as string[]).findIndex((t) => t >= c.time.slice(0, 13)));
  const hours = (j.hourly.time as string[]).slice(start, start + 12).map((t, k) => ({
    time: t, temp: j.hourly.temperature_2m[start + k], prob: j.hourly.precipitation_probability?.[start + k] ?? null,
    precip: j.hourly.precipitation[start + k], code: j.hourly.weather_code[start + k],
  }));
  const days = (j.daily.time as string[]).map((d, k) => ({
    date: d, tmax: j.daily.temperature_2m_max[k], tmin: j.daily.temperature_2m_min[k], precip: j.daily.precipitation_sum[k],
    prob: j.daily.precipitation_probability_max?.[k] ?? null, code: j.daily.weather_code[k],
  }));
  return {
    now: { time: c.time, temp: c.temperature_2m, feels: c.apparent_temperature, humidity: c.relative_humidity_2m,
      precip: c.precipitation, code: c.weather_code, wind: c.wind_speed_10m },
    hours, days, fetchedAt: new Date().toISOString(), recorded: null, gauge: null,
  };
}

// WMO weather codes (the standard Open-Meteo uses).
const WMO: Record<number, [string, string]> = {
  0: ["Clear sky", "साफ़ आसमान"], 1: ["Mainly clear", "ज़्यादातर साफ़"], 2: ["Partly cloudy", "आंशिक बादल"], 3: ["Overcast", "घने बादल"],
  45: ["Fog", "कोहरा"], 48: ["Freezing fog", "जमता कोहरा"], 51: ["Light drizzle", "हल्की फुहार"], 53: ["Drizzle", "फुहार"],
  55: ["Heavy drizzle", "तेज़ फुहार"], 61: ["Light rain", "हल्की बारिश"], 63: ["Rain", "बारिश"], 65: ["Heavy rain", "तेज़ बारिश"],
  66: ["Freezing rain", "जमती बारिश"], 67: ["Heavy freezing rain", "तेज़ जमती बारिश"], 71: ["Light snow", "हल्की बर्फ़"],
  73: ["Snow", "बर्फ़"], 75: ["Heavy snow", "भारी बर्फ़"], 77: ["Snow grains", "बर्फ़ के कण"], 80: ["Light showers", "हल्की बौछारें"],
  81: ["Showers", "बौछारें"], 82: ["Violent showers", "तेज़ बौछारें"], 85: ["Snow showers", "बर्फ़ की बौछारें"],
  86: ["Heavy snow showers", "भारी बर्फ़ की बौछारें"], 95: ["Thunderstorm", "आंधी-तूफ़ान"], 96: ["Thunderstorm with hail", "ओलों के साथ तूफ़ान"],
  99: ["Thunderstorm with heavy hail", "भारी ओलों के साथ तूफ़ान"],
};
export const weatherText = (code: number, lang: "en" | "hi" = "en") => (WMO[code] ?? ["Unknown", "अज्ञात"])[lang === "hi" ? 1 : 0];
export const weatherIcon = (code: number) =>
  code === 0 || code === 1 ? "☀️" : code === 2 ? "⛅" : code === 3 ? "☁️" : code === 45 || code === 48 ? "🌫️"
  : code >= 95 ? "⛈️" : code >= 80 ? "🌦️" : code >= 71 && code <= 86 ? "🌨️" : code >= 51 ? "🌧️" : "🌡️";
