"use client";

import { Suspense } from "react";
import { index } from "@/api/client";
import { Scenarios } from "@/components/Scenarios";
import { Show } from "@/components/ui";
import { useApi } from "@/lib/useApi";

function ScenariosPage() {
  const loaded = useApi("index", index);
  return <Show loaded={loaded}>{(idx) => <Scenarios idx={idx} />}</Show>;
}

export default function Page() {
  return (
    <Suspense>
      <ScenariosPage />
    </Suspense>
  );
}
