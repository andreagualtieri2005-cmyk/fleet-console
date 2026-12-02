"use client";

/** Top navigation; the current page is marked (bold, with a rule underneath). */

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "Results", match: (p: string) => p === "/" || p.startsWith("/explore") },
  { href: "/scenarios", label: "Scenarios", match: (p: string) => p.startsWith("/scenarios") },
];

export function NavLinks() {
  const pathname = usePathname();
  return (
    <nav className="mx-auto flex max-w-6xl items-center gap-6 px-4 text-[15px]">
      <Link href="/" className="py-3.5 font-bold tracking-tight">
        Fleet Console
      </Link>
      {LINKS.map((l) => {
        const current = l.match(pathname);
        return (
          <Link
            key={l.href}
            href={l.href}
            aria-current={current ? "page" : undefined}
            className={`-mb-px border-b-2 py-3.5 ${current ? "border-rule font-semibold text-ink" : "border-transparent text-ink-2 hover:text-ink"}`}
          >
            {l.label}
          </Link>
        );
      })}
    </nav>
  );
}
