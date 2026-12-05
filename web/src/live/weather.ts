// Live weather for any point: Open-Meteo (free, no key), fetched from the browser.
// Now, the next 12 hours and the next 3 days. Real model data, labelled with when it was fetched.
export type Weather = {
  now: { time: string; temp: number; feels: number; humidity: number; precip: number; code: number; wind: number };
  hours: { time: string; temp: number; prob: number | null; precip: number; code: number }[];
  days: { date: string; tmax: number; tmin: number; precip: number; prob: number | null; code: number }[];
  fetchedAt: string;
};

const URL = "https://api.open-meteo.com/v1/forecast";

export async function fetchWeather(lat: number, lon: number, signal?: AbortSignal): Promise<Weather> {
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
    hours, days, fetchedAt: new Date().toISOString(),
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
