// Totals for the proposed sensor network, computed from costs.json (sourced
// figures and labelled assumptions). One place, so the Sensors page and the
// Critical points "leverage per rupee" view always agree.
import COSTS from "./costs.json";

export type CostLine = (typeof COSTS.capital)[number];
export { COSTS };

/** Indian style: ₹2.03 crore, ₹99.76 lakh, ₹35,000. */
export function inr(n: number): string {
  if (n >= 1e7) return `₹${(n / 1e7).toFixed(2)} crore`;
  if (n >= 1e5) return `₹${(n / 1e5).toFixed(2)} lakh`;
  return `₹${Math.round(n).toLocaleString("en-IN")}`;
}

const line = (id: string) => COSTS.capital.find((c) => c.id === id)!;
export const total = (c: CostLine) => c.unit_inr * c.qty;

export const equipment = COSTS.equipment_ids.reduce((s, id) => s + total(line(id)), 0);
export const installation = (equipment * COSTS.installation_pct_of_equipment) / 100;
export const software = total(line("software"));
export const capital = equipment + installation + software;
export const maintenancePerYear = (equipment * COSTS.yearly.maintenance_pct_of_equipment) / 100;

/** One drain-level station at an outfall: the cost of watching that outfall. */
export const DRAIN_SENSOR = line("drain_sensor");
