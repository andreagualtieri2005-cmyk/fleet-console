import type { ReactNode } from "react";
import type { Loaded } from "@/lib/useApi";

export function Card({ title, note, children }: { title?: string; note?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-line bg-surface p-5">
      {title && <h2 className="text-lg font-semibold">{title}</h2>}
      {note && <p className="mt-1 text-sm text-ink-2">{note}</p>}
      <div className={title || note ? "mt-4" : ""}>{children}</div>
    </section>
  );
}

/** Render loaded data, or a loading line / the API's error. */
export function Show<T>({ loaded, children }: { loaded: Loaded<T>; children: (data: T) => ReactNode }) {
  if (loaded.state === "loading") return <p className="text-sm text-ink-2">Loading…</p>;
  if (loaded.state === "error") return <ErrorBox reasons={loaded.error.reasons} />;
  return <>{children(loaded.data)}</>;
}

export function ErrorBox({ reasons }: { reasons: string[] }) {
  return (
    <div role="alert" className="rounded-lg border border-line p-3 text-sm text-bad">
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
            <span className="inline-block h-3 w-3 rounded-sm" style={{ background: i.color }} />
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

/** The numbers behind a chart, folded away (for screen readers and anyone who prefers a table). */
export function DataTable({
  columns,
  rows,
}: {
  columns: { key: string; label: string; format?: (v: never) => string }[];
  rows: Record<string, unknown>[];
}) {
  return (
    <details className="mt-3 text-sm">
      <summary className="cursor-pointer text-ink-2 hover:text-ink">Show as table</summary>
      <div className="mt-2 max-h-80 overflow-auto">
        <table className="tabular w-full text-right">
          <thead className="sticky top-0 bg-surface text-ink-2">
            <tr>
              {columns.map((c) => (
                <th key={c.key} className="px-2 py-1 font-normal first:text-left">
                  {c.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={i} className="border-t border-line">
                {columns.map((c) => (
                  <td key={c.key} className="px-2 py-1 first:text-left">
                    {c.format ? c.format(row[c.key] as never) : String(row[c.key])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
