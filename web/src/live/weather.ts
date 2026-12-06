// Weather for any point: Open-Meteo (free, no key), fetched from the browser.
// Now, the next 12 hours and the next 3 days. Live, or in simulator mode the weather recorded
// on the simulator's day (Open-Meteo archive). Real data either way, labelled with what it is.
import { SIM_DATE, simNow, simOn } from "../sim";
export type Weather = {
  now: { time: string; temp: number; feels: number; humidity: number; precip: number; code: number; wind: number };
  hours: { time: string; temp: number; prob: number | null; precip: number; code: number }[];
  days: { date: string; tmax: number; tmin: number; precip: number; prob: number | null; code: number }[];
  fetchedAt: string;
  recorded: string | null;        // the date of recorded (archive) weather, or null for live
};

const URL = "https://api.open-meteo.com/v1/forecast";

const ARCHIVE = "https://archive-api.open-meteo.com/v1/archive";
const plusDays = (iso: string, n: number) => new Date(new Date(`${iso}T12:00:00+05:30`).getTime() + n * 86_400_000).toISOString().slice(0, 10);

/** Simulator mode: the weather recorded on SIM_DATE, "now" being today's clock time on that day. */
async function recordedWeather(lat: number, lon: number, signal?: AbortSignal): Promise<Weather> {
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
  return {
    now: { time: h.time[k0], temp: h.temperature_2m[k0], feels: h.apparent_temperature[k0], humidity: h.relative_humidity_2m[k0],
      precip: h.precipitation[k0], code: h.weather_code[k0], wind: h.wind_speed_10m[k0] },
    hours: (h.time as string[]).slice(k0, k0 + 12).map((t, i) => ({ time: t, temp: h.temperature_2m[k0 + i], prob: null,
      precip: h.precipitation[k0 + i], code: h.weather_code[k0 + i] })),
    days: (j.daily.time as string[]).map((d, i) => ({ date: d, tmax: j.daily.temperature_2m_max[i], tmin: j.daily.temperature_2m_min[i],
      precip: j.daily.precipitation_sum[i], prob: null, code: j.daily.weather_code[i] })),
    fetchedAt: new Date().toISOString(), recorded: SIM_DATE,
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
  const res = await fetch(`${URL}?${q}`, { signal });
  if (!res.ok) throw new Error(`weather failed (${res.status})`);
  const j = await res.json();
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
    hours, days, fetchedAt: new Date().toISOString(), recorded: null,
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
