"use client";

import { Suspense } from "react";
import { index } from "@/api/client";
import { Results } from "@/components/Headline";
import { Intro, Limitations } from "@/components/Paper";
import { Simulation } from "@/components/Scenarios";
import { Show } from "@/components/ui";
import { useApi } from "@/lib/useApi";

/** The whole site on one page, read like a short paper: abstract, 1 problem, 2 data, 3 approach,
 *  4 results (the main setup), 5 simulation (choose a case, watch a day), 6 limitations. */
function OnePage() {
  const loaded = useApi("index", index);
  return (
    <Show loaded={loaded}>
      {(idx) => (
        <div className="space-y-20">
          <Intro idx={idx} />
          <Results idx={idx} />
          <Simulation idx={idx} />
          <Limitations />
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
