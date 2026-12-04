/** Build-time reads of the static export (`make export` → `public/data/`), for server components: the
 *  page's text and headline numbers are written into the HTML instead of being fetched by the browser. */

import fs from "node:fs";
import path from "node:path";
import type { RunSummary, StaticIndex } from "@/api/client";

const DATA_DIR = path.join(process.cwd(), "public", "data");

function readExport<T>(file: string): T {
  const full = path.join(DATA_DIR, file);
  if (!fs.existsSync(full)) {
    throw new Error(`${full} is missing: run \`make export\` before building the site.`);
  }
  return JSON.parse(fs.readFileSync(full, "utf-8")) as T;
}

/** The export's index and the headline run's summary: everything the page's prose quotes. */
export function pageData(): { idx: StaticIndex; summary: RunSummary } {
  const idx = readExport<StaticIndex>("index.json");
  const summary = readExport<RunSummary>(`runs/${idx.headline.run.id}/summary.json`);
  return { idx, summary };
}
