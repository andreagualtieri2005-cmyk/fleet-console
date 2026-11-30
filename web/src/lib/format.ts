/** Display helpers. The API sends UTC dates as YYYY-MM-DD and half-hours in London time. */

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

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function monthName(month: number): string {
  return MONTHS[month - 1];
}

/** "14:30" from the API's London-time timestamp ("2025-04-08T14:30:00+01:00"). */
export function clock(startLocal: string): string {
  return startLocal.slice(11, 16);
}

/** Plain-language name of a setup ("replan every 2 h, 8 wk"). */
export function setupName(label: string): string {
  return label
    .replace("follow_plan", "follow the day's plan")
    .replace(/(\d+) wk$/, (_, w) => `${w}-week forecast`);
}
