import { gbp, pct } from "@/lib/format";

export type Bills = {
  bill_no_battery_gbp: number;
  bill_plan_gbp: number;
  bill_hindsight_gbp: number;
  saving_gbp: number;
  regret_gbp: number;
};

/** The three bills, then the saving the plan made and what it missed, as one split bar. */
export function BillTiles({ bills, compact = false }: { bills: Bills; compact?: boolean }) {
  const possible = bills.saving_gbp + bills.regret_gbp;
  const share = possible > 0 ? bills.regret_gbp / possible : null;
  const savedWidth = possible > 0 ? Math.max(0, Math.min(1, bills.saving_gbp / possible)) * 100 : 0;
  const tiles = [
    { name: "No battery", value: bills.bill_no_battery_gbp, note: "what the homes would pay" },
    { name: "With our plan", value: bills.bill_plan_gbp, note: "forecast, plan, then real life" },
    { name: "Perfect hindsight", value: bills.bill_hindsight_gbp, note: "the best plan, knowing everything" },
  ];
  return (
    <div>
      <div className="grid gap-3 sm:grid-cols-3">
        {tiles.map((t) => (
          <div key={t.name} className="rounded-lg border border-line p-3">
            <div className="text-sm text-ink-2">{t.name}</div>
            <div className={compact ? "text-xl font-semibold" : "text-3xl font-semibold"}>{gbp(t.value)}</div>
            {!compact && <div className="text-xs text-ink-2">{t.note}</div>}
          </div>
        ))}
      </div>
      <div className="mt-4">
        <div className="flex h-3 gap-0.5 overflow-hidden rounded" aria-hidden>
          <div style={{ width: `${savedWidth}%`, background: "var(--plan)" }} className="rounded-l" />
          <div style={{ flex: 1, background: "var(--hindsight)" }} className="rounded-r" />
        </div>
        <p className="mt-2 text-sm">
          <span className="font-semibold" style={{ color: "var(--plan)" }}>■</span> Saved{" "}
          <strong>{gbp(bills.saving_gbp)}</strong>
          <span className="ml-4 font-semibold" style={{ color: "var(--hindsight)" }}>■</span> Missed (regret){" "}
          <strong>{gbp(bills.regret_gbp)}</strong>
          {share !== null && <span className="text-ink-2">, {pct(share)} of what was possible</span>}
        </p>
        {tiles.some((t) => t.value < 0) && (
          <p className="mt-1 text-xs text-ink-2">A negative bill means the solar export earned more than the imports cost.</p>
        )}
      </div>
    </div>
  );
}
