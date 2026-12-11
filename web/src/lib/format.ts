/** Display helpers. The data has dates as YYYY-MM-DD and half-hours in London time. */

const gbp0 = new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP", maximumFractionDigits: 0 });
const gbp2 = new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP" });

/** £1,234 for large amounts, £1.23 for small ones. */
export function gbp(value: number): string {
  return Math.abs(value) >= 100 ? gbp0.format(value) : gbp2.format(value);
}

/** A share (0.194) as a percentage ("19.4%"); a dash when undefined. */
export function pct(share: number | null | undefined, digits = 1): string {
  return share == null ? "–" : `${(share * 100).toFixed(digits)}%`;
}

/** Percentage points with a sign ("−1.1 pts"). */
export function points(share: number): string {
  const value = share * 100;
  return `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(value).toFixed(1)} pts`;
}

/** "Tue 8 Apr 2025" from "2025-04-08". */
export function longDate(day: string): string {
  return new Date(`${day}T12:00:00Z`).toLocaleDateString("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

/** "8 Apr" from "2025-04-08". */
export function shortDate(day: string): string {
  return new Date(`${day}T12:00:00Z`).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
}

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

/** "Jan" (or "January" with `long`) for month 1. Written out, not from the browser's locale, which may give "Sept". */
export function monthName(month: number, width: "short" | "long" = "short"): string {
  const name = MONTHS[month - 1];
  return width === "long" ? name : name.slice(0, 3);
}

/** "14:30" from the API's London-time timestamp ("2025-04-08T14:30:00+01:00"). */
export function clock(startLocal: string): string {
  return startLocal.slice(11, 16);
}

/** Plain-language name of a setup: "replan every 2 h, 8 wk" → "re-plan every 2 h, 8 weeks of history". */
export function setupName(label: string): string {
  return label
    .replace("follow_plan", "plan once a day")
    .replace("replan every", "re-plan every")
    .replace(/(\d+) wk$/, (_, w) => `${w} ${w === "1" ? "week" : "weeks"} of history`);
}

/** The settings a scenario differs in (from the export's ScenarioRun). */
export type ScenarioSettings = {
  battery_capacity_kwh: number | null;
  battery_power_kw: number | null;
  solar_share: number;
  policy: string;
};

export function batteryName(s: Pick<ScenarioSettings, "battery_capacity_kwh" | "battery_power_kw">): string {
  return s.battery_capacity_kwh === null
    ? "Mixed batteries (5–13.5 kWh)"
    : `${s.battery_capacity_kwh} kWh, ${s.battery_power_kw} kW battery`;
}

export function solarName(share: number): string {
  return share === 0 ? "No solar" : share === 1 ? "Solar on every home" : `Solar on ${Math.round(share * 100)}% of homes`;
}

export function policyName(policy: string): string {
  return policy === "replan" ? "Re-plan every 2 hours" : "Plan once a day";
}

/** "9.5 kWh, 3.6 kW battery · Solar on every home · Re-plan every 2 hours". */
export function scenarioName(s: ScenarioSettings): string {
  return [batteryName(s), solarName(s.solar_share), policyName(s.policy)].join(" · ");
}

/** Why each sample day was picked (the engine's `scenario_sample_days`). */
const SAMPLE_DAY_NOTES: Record<string, string> = {
  "2025-01-10": "winter price spike",
  "2025-05-25": "lowest prices, negative until mid-afternoon",
  "2025-06-19": "sunniest day of the year",
};

/** "10 Jan: winter price spike" from "2025-01-10". */
export function sampleDayName(day: string): string {
  const note = SAMPLE_DAY_NOTES[day];
  return note ? `${shortDate(day)}: ${note}` : shortDate(day);
}
