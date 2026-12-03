import type { ReactNode } from "react";
import type { Loaded } from "@/lib/useApi";

/** An article section: a thin rule and a plain heading, then flowing text and figures. */
export function Section({ id, title, children }: { id?: string; title: string; children: ReactNode }) {
  return (
    <section id={id} className="space-y-8 border-t border-line pt-8">
      <h2 className={`${READING_COLUMN} text-[24px] font-bold leading-tight tracking-tight sm:text-[30px]`}>{title}</h2>
      {children}
    </section>
  );
}

/** The centred reading column shared by the title, headings, running text and controls; charts and the
 *  day player use the full page width around it. */
export const READING_COLUMN = "mx-auto w-full max-w-4xl";

/** Running text in the reading column. */
export function Prose({ children }: { children: ReactNode }) {
  return <div className={`${READING_COLUMN} space-y-4 text-[18px] leading-relaxed`}>{children}</div>;
}

/** Class for a button in a segmented choice: a pill, outlined, ink when selected. */
export function segment(current: boolean): string {
  return `rounded-full border px-3.5 py-1.5 text-sm transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
    current ? "border-ink bg-ink font-semibold text-page" : "border-line hover:border-ink"
  }`;
}

/** Render loaded data, or a loading line / the API's error. */
export function Show<T>({ loaded, children }: { loaded: Loaded<T>; children: (data: T) => ReactNode }) {
  if (loaded.state === "loading") return <p className="text-sm text-ink-2">Loading…</p>;
  if (loaded.state === "error") return <ErrorBox reasons={loaded.error.reasons} />;
  return <>{children(loaded.data)}</>;
}

export function ErrorBox({ reasons }: { reasons: string[] }) {
  return (
    <div role="alert" className="border-l-2 border-bad py-1 pl-3 text-sm text-bad">
      {reasons.map((r) => (
        <p key={r}>{r}</p>
      ))}
    </div>
  );
}

/** A colour key: a short swatch (solid or dashed line, or a block) and a name. */
export function Key({ items }: { items: { name: string; color: string; dashed?: boolean; block?: boolean }[] }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-ink-2">
      {items.map((i) => (
        <li key={i.name} className="flex items-center gap-1.5">
          {i.block ? (
            <span className="inline-block h-3 w-3" style={{ background: i.color }} />
          ) : (
            <svg width="18" height="6" aria-hidden>
              <line x1="0" y1="3" x2="18" y2="3" stroke={i.color} strokeWidth="2" strokeDasharray={i.dashed ? "4 3" : undefined} />
            </svg>
          )}
          {i.name}
        </li>
      ))}
    </ul>
  );
}
