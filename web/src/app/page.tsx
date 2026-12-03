"use client";

import { Suspense } from "react";
import { index } from "@/api/client";
import { Results } from "@/components/Headline";
import { Simulation } from "@/components/Scenarios";
import { Show } from "@/components/ui";
import { useApi } from "@/lib/useApi";

/** The whole site on one page: section 1 the main setup's results, section 2 the simulation. */
function OnePage() {
  const loaded = useApi("index", index);
  return (
    <Show loaded={loaded}>
      {(idx) => (
        <div className="space-y-24">
          <Results idx={idx} />
          <section id="simulation" className="border-t-4 border-rule pt-10">
            <Simulation idx={idx} />
          </section>
        </div>
      )}
    </Show>
  );
}

export default function Page() {
  return (
    <Suspense>
      <OnePage />
    </Suspense>
  );
}
