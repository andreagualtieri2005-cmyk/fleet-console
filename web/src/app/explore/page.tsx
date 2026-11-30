"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { Explorer } from "@/components/Explorer";
import { ErrorBox } from "@/components/ui";

function ExploreRun() {
  const run = useSearchParams().get("run");
  if (!run) return <ErrorBox reasons={["No run chosen: open it from the results page."]} />;
  return (
    <>
      <p className="mb-2 text-sm">
        <Link href="/" className="text-accent hover:underline">
          ← Results
        </Link>
      </p>
      <h1 className="mb-6 text-2xl font-semibold">The year, day by day</h1>
      <Explorer base={`/runs/${encodeURIComponent(run)}`} />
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
