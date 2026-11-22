// Costs of the proposed sensor network, computed from costs.json so every page
// shows the same figures as the team's financial model (Base case, FY2026-27
// prices, in ₹ lakh to one decimal, as in the model).
import COSTS from "./costs.json";

export { COSTS };
type Running = (typeof COSTS.running)[number];

/** ₹ lakh to one decimal, as in the financial model: ₹200.8 lakh. */
export const lakh = (n: number) => `₹${(n / 1e5).toFixed(1)} lakh`;
/** A unit price in lakh, keeping a second decimal only when it matters: ₹2.32 lakh, ₹1.0 lakh. */
export const unitLakh = (n: number) => {
  const two = (n / 1e5).toFixed(2);
  return `₹${two.endsWith("0") ? (n / 1e5).toFixed(1) : two} lakh`;
};
/** Indian style for other amounts: ₹2.01 crore, ₹9.28 lakh, ₹38,667. */
export function inr(n: number): string {
  if (n >= 1e7) return `₹${(n / 1e7).toFixed(2)} crore`;
  if (n >= 1e5) return `₹${(n / 1e5).toFixed(2)} lakh`;
  return `₹${Math.round(n).toLocaleString("en-IN")}`;
}

export const lineTotal = (c: (typeof COSTS.capital)[number]) => c.unit_inr * c.qty;
export const hardware = COSTS.capital.reduce((s, c) => s + lineTotal(c), 0);
export const installation = (hardware * COSTS.installation.pct_of_hardware) / 100;
export const software = COSTS.software.inr;
export const capital = hardware + installation + software;

/** One running line: its yearly amount and how it is worked out. */
export function runningLine(r: Running): { amount: number; how: string } {
  if ("pct_of_hardware" in r && r.pct_of_hardware) {
    return { amount: (hardware * r.pct_of_hardware) / 100, how: `${r.pct_of_hardware}% of hardware (${lakh(hardware)})` };
  }
  if ("red_hotspots" in r && r.red_hotspots) {
    const days = r.flood_days! + r.false_alarm_days!;
    return { amount: days * r.red_hotspots * r.inr_per_hotspot_day!,
      how: `(${r.flood_days} flood days + ${r.false_alarm_days} false-alarm days) × ${r.red_hotspots} Red hotspots × ${inr(r.inr_per_hotspot_day!)}` };
  }
  if ("messages" in r && r.messages) {
    return { amount: r.messages * r.inr_per_sms!, how: `${r.messages / 1e5} lakh SMS × ₹${r.inr_per_sms!.toFixed(2)}` };
  }
  return { amount: r.inr ?? 0, how: "" };
}
export const running = COSTS.running.reduce((s, r) => s + runningLine(r).amount, 0);

/** One drain-level sensor at an outfall: the cost of watching that outfall. */
export const DRAIN_SENSOR = COSTS.capital.find((c) => c.id === "drain_sensor")!;
