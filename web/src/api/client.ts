/** Typed calls to the Fleet Console API. Types come from `schema.ts` (`make web-types`). */

import type { components } from "./schema";

type S = components["schemas"];
export type RunInfo = S["RunInfo"];
export type GroupTotals = S["GroupTotals"];
export type RunSummary = S["RunSummary"];
export type MonthTotals = S["MonthTotals"];
export type DayTotals = S["DayTotals"];
export type Homes = S["Homes"];
export type HomeDayTotals = S["HomeDayTotals"];
export type HomeDay = S["HomeDay"];
export type Slot = S["Slot"];
export type Headline = S["Headline"];
export type FleetComparison = S["FleetComparison"];
export type SetupDifference = S["SetupDifference"];
export type SandboxLimits = S["SandboxLimits"];
export type SandboxRequest = S["SandboxRequest"];
export type SandboxStatus = S["SandboxStatus"];

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** An API answer that is not 2xx: `reasons` holds the API's messages (one per broken limit). */
export class ApiError extends Error {
  constructor(
    public status: number,
    public reasons: string[],
  ) {
    super(reasons.join("; ") || `API error ${status}`);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, init);
  } catch {
    throw new ApiError(0, [`Can't reach the API at ${API_URL}. Is it running (make api)?`]);
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    const reasons = Array.isArray(detail)
      ? detail.map((d: unknown) => (typeof d === "string" ? d : (d as { msg: string }).msg))
      : [String(detail ?? response.statusText)];
    throw new ApiError(response.status, reasons);
  }
  return response.json() as Promise<T>;
}

export const get = <T>(path: string) => request<T>(path);

export const post = <T>(path: string, body: unknown) =>
  request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

/** Result endpoints shared by saved runs (`/runs/{id}`) and sandbox runs (`/sandbox/runs/{id}`). */
export function runEndpoints(base: string) {
  return {
    summary: () => get<RunSummary>(`${base}/summary`),
    months: () => get<MonthTotals[]>(`${base}/months`),
    days: () => get<DayTotals[]>(`${base}/days`),
    homes: () => get<Homes>(`${base}/homes`),
    dayHomes: (day: string) => get<HomeDayTotals[]>(`${base}/days/${day}/homes`),
    homeDay: (home: string, day: string) => get<HomeDay>(`${base}/homes/${home}/days/${day}`),
  };
}
