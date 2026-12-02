"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { halfHourDays, index, type StaticIndex } from "@/api/client";
import { Explorer } from "@/components/Explorer";
import { ErrorBox, Show } from "@/components/ui";
import { scenarioName, setupName } from "@/lib/format";
import { useApi } from "@/lib/useApi";

function runTitle(idx: StaticIndex, runId: string): string | null {
  const scenario = idx.scenarios.find((s) => s.id === runId);
  if (scenario) return scenarioName(scenario);
  const run = idx.runs.find((r) => r.id === runId);
  return run ? setupName(run.label) : null;
}

function ExploreRun() {
  const run = useSearchParams().get("run");
  const loaded = useApi("index", index);
  if (!run) return <ErrorBox reasons={["No run chosen: open it from the results or scenarios page."]} />;
  const fromScenarios = loaded.state === "ok" && loaded.data.scenarios.some((s) => s.id === run);
  return (
    <>
      <p className="mb-2 text-sm">
        <Link href={fromScenarios ? `/scenarios?a=${encodeURIComponent(run)}` : "/"} className="text-accent hover:underline">
          ← {fromScenarios ? "Scenarios" : "Results"}
        </Link>
      </p>
      <Show loaded={loaded}>
        {(idx) => {
          const title = runTitle(idx, run);
          if (!title) return <ErrorBox reasons={[`No run ${run} in the exported data.`]} />;
          return (
            <>
              <h1 className="text-[28px] font-bold leading-tight tracking-[-0.025em] sm:text-[36px]">The year, day by day</h1>
              <p className="mb-10 mt-2 text-ink-2">{title}</p>
              <Explorer runId={run} halfHours={halfHourDays(idx, run)} />
            </>
          );
        }}
      </Show>
    </>
  );
}

export default function ExplorePage() {
  return (
    <Suspense>
      <ExploreRun />
    </Suspense>
  );
}
