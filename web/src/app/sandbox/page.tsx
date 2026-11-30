import { Suspense } from "react";
import { Sandbox } from "@/components/Sandbox";

export default function SandboxPage() {
  return (
    <Suspense>
      <Sandbox />
    </Suspense>
  );
}
