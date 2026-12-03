/** Typed reads of the static export (`make export` → `public/data/`). Shapes come from the API's
 *  models (`schema.ts`, `make web-types`); tables written as columns are turned back into rows here. */

import type { components } from "./schema";

type S = components["schemas"];
export type RunInfo = S["RunInfo"];
export type GroupTotals = S["GroupTotals"];
export type RunSummary = S["RunSummary"];
export type MonthTotals = S["MonthTotals"];
export type DayTotals = S["DayTotals"];
export type Homes = S["Homes"];
export type Home = S["Home"];
export type HomeDayTotals = S["HomeDayTotals"];
export type HomeDay = S["HomeDay"];
export type Slot = S["Slot"];
export type Headline = S["Headline"];
export type FleetComparison = S["FleetComparison"];
export type SetupDifference = S["SetupDifference"];
export type ScenarioRun = S["ScenarioRun"];
export type StaticIndex = S["StaticIndex"];

/** Where the exported JSON is served from (next to the pages). */
export const DATA_URL = "/data";

/** A file that could not be read, or a view the export does not hold: `reasons` are shown to the visitor. */
export class ApiError extends Error {
  constructor(
    public status: number,
    public reasons: string[],
  ) {
    super(reasons.join("; ") || `Data error ${status}`);
  }
}

const cache = new Map<string, Promise<unknown>>();

/** One exported file, fetched once per page load (month files serve many views). */
function file<T>(path: string): Promise<T> {
  if (!cache.has(path)) {
    const load = fetch(`${DATA_URL}${path}`).then(
      async (response) => {
        if (!response.ok) {
          throw new ApiError(response.status, [
            response.status === 404 ? "This view is not in the exported data." : `Could not load ${path}.`,
          ]);
        }
        return response.json();
      },
      () => {
        throw new ApiError(0, ["Could not load the data. Check your connection and reload."]);
      },
    );
    load.catch(() => cache.delete(path)); // a failed read can be retried
    cache.set(path, load);
  }
  return cache.get(path) as Promise<T>;
}

type Columns = Record<string, unknown[]>;

/** {a: [1, 3], b: [2, 4]} → [{a: 1, b: 2}, {a: 3, b: 4}] (the export writes tables as columns). */
export function rows<T>(columns: Columns): T[] {
  const fields = Object.keys(columns);
  const length = fields.length ? columns[fields[0]].length : 0;
  return Array.from({ length }, (_, i) => Object.fromEntries(fields.map((f) => [f, columns[f][i]])) as T);
}

type ColumnHomeDay = Omit<HomeDay, "slots"> & { slots: Columns };
const homeDayRows = (d: ColumnHomeDay): HomeDay => ({ ...d, slots: rows<Slot>(d.slots) });

/** The export's index: headline, comparison, scenarios and which views exist. */
export const index = () => file<StaticIndex>("/index.json");

/** Which days of a run have half-hours: every day, or only the sample days. */
export function halfHourDays(idx: StaticIndex, runId: string): "all" | string[] {
  return idx.full_detail.includes(runId) ? "all" : idx.sample_days;
}

/** Every view of one run, read from its files. */
export function runData(runId: string) {
  const base = `/runs/${encodeURIComponent(runId)}`;
  return {
    summary: () => file<RunSummary>(`${base}/summary.json`),
    months: () => file<MonthTotals[]>(`${base}/months.json`),
    days: () => file<DayTotals[]>(`${base}/days.json`),
    homes: () => file<Homes>(`${base}/homes.json`),
    dayHomes: async (day: string): Promise<HomeDayTotals[]> => {
      const month = await file<Record<string, Columns>>(`${base}/day-homes/${day.slice(0, 7)}.json`);
      if (!month[day]) throw new ApiError(404, [`No ${day} in this run.`]);
      return rows<HomeDayTotals>(month[day]);
    },
    /** Every home's half-hours on one sample day (scenario runs only), keyed by home id. */
    sampleDay: async (day: string): Promise<Record<string, HomeDay>> => {
      const homes = await file<Record<string, ColumnHomeDay>>(`${base}/sample-days/${day}.json`);
      return Object.fromEntries(Object.entries(homes).map(([home, d]) => [home, homeDayRows(d)]));
    },
    homeDay: async (home: string, day: string): Promise<HomeDay> => {
      const days = halfHourDays(await index(), runId);
      let found: ColumnHomeDay | undefined;
      if (days === "all") {
        const month = await file<Record<string, ColumnHomeDay>>(`${base}/home-days/${home}/${day.slice(0, 7)}.json`);
        found = month[day];
      } else if (days.includes(day)) {
        found = (await file<Record<string, ColumnHomeDay>>(`${base}/sample-days/${day}.json`))[home];
      } else {
        throw new ApiError(404, ["Half-hours for this scenario are kept on the sample days only."]);
      }
      if (!found) throw new ApiError(404, [`No half-hours for home ${home} on ${day}.`]);
      return homeDayRows(found);
    },
  };
}
