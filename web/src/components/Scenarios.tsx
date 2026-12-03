"use client";

/** Scenario explorer: pick a battery, a solar share and a planning setup, see its year, watch a
 *  sample day play out for every home, and see all scenarios at once.
 *  Every scenario is the same 20 homes over 2025; only the chosen settings differ.
 *  State lives in the URL (?s=…&day=…&home=…), so any view can be shared. */

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import type { ScenarioRun, StaticIndex } from "@/api/client";
import { BillTiles } from "@/components/Bills";
import { DayPlayer } from "@/components/DayPlayer";
import { Card, DataTable, ErrorBox, segment } from "@/components/ui";
import { batteryName, gbp, pct, policyName, scenarioName, solarName } from "@/lib/format";

const DAYS_PER_MONTH = 365.25 / 12;

/** Saving per home per month, the number people compare batteries by. */
function perHomeMonth(s: ScenarioRun): number {
  const fleet = s.summary.groups[0];
  return fleet.saving_gbp / fleet.homes / (s.summary.run.days / DAYS_PER_MONTH);
}

const regretShare = (s: ScenarioRun) => s.summary.groups[0].regret_share;

type Settings = Pick<ScenarioRun, "battery_capacity_kwh" | "battery_power_kw" | "solar_share" | "policy">;

const unique = <T,>(values: T[]) => [...new Set(values)];

/** The grid's values, in export order (mixed battery first, smallest to largest). */
function axes(scenarios: ScenarioRun[]) {
  return {
    batteries: unique(scenarios.map((s) => s.battery_capacity_kwh)),
    solar: unique(scenarios.map((s) => s.solar_share)),
    policies: unique(scenarios.map((s) => s.policy)),
  };
}

function find(scenarios: ScenarioRun[], want: Partial<Settings>, from: Settings): ScenarioRun | undefined {
  const s = { ...from, ...want };
  return scenarios.find(
    (x) => x.battery_capacity_kwh === s.battery_capacity_kwh && x.solar_share === s.solar_share && x.policy === s.policy,
  );
}

export function Scenarios({ idx }: { idx: StaticIndex }) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const all = idx.scenarios;
  if (!all.length) return <ErrorBox reasons={["No scenarios in the exported data (run make scenarios, then make export)."]} />;

  const byId = (id: string | null) => all.find((s) => s.id === id);
  const headlineLike = find(all, {}, { battery_capacity_kwh: null, battery_power_kw: null, solar_share: 0.5, policy: "replan" });
  // `a` is the old A/B link format, still accepted so shared links keep working.
  const scenario = byId(params.get("s")) ?? byId(params.get("a")) ?? headlineLike ?? all[0];
  const day = params.get("day") && idx.sample_days.includes(params.get("day")!) ? params.get("day")! : idx.sample_days[0];
  const home = params.get("home") ?? "H01";

  const go = (next: Record<string, string>) => {
    const p = new URLSearchParams(params.toString());
    p.delete("a");
    p.delete("b");
    for (const [k, v] of Object.entries(next)) p.set(k, v);
    router.replace(`${pathname}?${p.toString()}`, { scroll: false });
  };
  const fleet = scenario.summary.groups[0];

  return (
    <div className="space-y-14">
      <header className="space-y-4">
        <h1 className="max-w-[22ch] text-[28px] font-bold leading-[1.08] tracking-[-0.025em] sm:text-[40px]">
          What if the homes had a different battery?
        </h1>
        <p className="max-w-3xl text-ink-2">
          Every scenario is the same {fleet.homes} London homes through 2025, on real Agile prices and weather, planned
          from an {idx.scenario_window_weeks}-week forecast. Only the settings you pick change, so any difference between
          two scenarios comes from those settings alone.
        </p>
        <p className="max-w-3xl text-sm text-ink-2">
          The homes buy and sell at 2025&apos;s prices without changing them, which is fair for a small fleet. If every
          home in the country had solar and a battery, midday and export prices would fall and the gap between cheap and
          expensive half-hours would narrow, so each home would save less than shown here, and earn much less from
          exports.
        </p>
      </header>

      <Card title="Choose a scenario">
        <Picker scenario={scenario} all={all} onPick={(s) => go({ s: s.id })} />
      </Card>

      <Card title="Over the year" note="All homes together, energy bills only (no standing charge).">
        <p className="mb-6 text-xl font-medium tracking-tight">
          The battery saves <strong>{gbp(perHomeMonth(scenario))}</strong> per home per month, and misses{" "}
          <strong>{pct(regretShare(scenario))}</strong> of what perfect hindsight would have saved.
        </p>
        <BillTiles bills={fleet} />
        <p className="mt-4 text-sm">
          <Link href={`/explore?run=${encodeURIComponent(scenario.id)}`} className="font-semibold text-accent hover:underline">
            Explore this scenario day by day →
          </Link>
        </p>
      </Card>

      <Card
        title="Watch a day"
        note="Play a sample day half-hour by half-hour and watch all 20 batteries charge when power is cheap and discharge when it is dear. Change the scenario while it plays to see the same moment with different settings. Times in London time."
      >
        <DayPlayer
          idx={idx}
          scenario={scenario}
          day={day}
          home={home}
          onDay={(d) => go({ day: d })}
          onHome={(h) => go({ home: h })}
        />
      </Card>

      <Card title="All scenarios at a glance" note="Stronger colour means more. The outlined cell is the scenario you chose above.">
        <Overview all={all} current={scenario} />
      </Card>
    </div>
  );
}

/** Three button groups; a choice that would leave the grid is disabled. */
function Picker({
  scenario,
  all,
  onPick,
}: {
  scenario: ScenarioRun;
  all: ScenarioRun[];
  onPick: (s: ScenarioRun) => void;
}) {
  const { batteries, solar, policies } = axes(all);
  const option = (want: Partial<Settings>) => find(all, want, scenario);
  return (
    <div className="space-y-3">
      <Choice
        label="Battery"
        options={batteries.map((capacity) => {
          const s = all.find((x) => x.battery_capacity_kwh === capacity)!;
          return {
            key: String(capacity),
            text: capacity === null ? "Mixed" : `${capacity} kWh`,
            title: batteryName(s),
            target: option({ battery_capacity_kwh: capacity, battery_power_kw: s.battery_power_kw }),
            current: scenario.battery_capacity_kwh === capacity,
          };
        })}
        onPick={onPick}
      />
      <Choice
        label="Solar"
        options={solar.map((share) => ({
          key: String(share),
          text: share === 0 ? "None" : share === 1 ? "Every home" : `${Math.round(share * 100)}% of homes`,
          title: solarName(share),
          target: option({ solar_share: share }),
          current: scenario.solar_share === share,
        }))}
        onPick={onPick}
      />
      <Choice
        label="Planning"
        options={policies.map((policy) => ({
          key: policy,
          text: policyName(policy),
          title: policy === "replan" ? "Re-plan the rest of the day every 2 hours, with the latest forecast error" : "Plan once the day before and stick to it",
          target: option({ policy }),
          current: scenario.policy === policy,
        }))}
        onPick={onPick}
      />
    </div>
  );
}

function Choice({
  label,
  options,
  onPick,
}: {
  label: string;
  options: { key: string; text: string; title: string; target?: ScenarioRun; current: boolean }[];
  onPick: (s: ScenarioRun) => void;
}) {
  return (
    <fieldset>
      <legend className="mb-1 text-sm text-ink-2">{label}</legend>
      <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label={label}>
        {options.map((o) => (
          <button
            key={o.key}
            role="radio"
            aria-checked={o.current}
            title={o.target ? o.title : `${o.title}: not in the exported data`}
            disabled={!o.target}
            onClick={() => o.target && onPick(o.target)}
            className={segment(o.current)}
          >
            {o.text}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

type Metric = "saving" | "regret";

/** Heatmap of the grid: rows = battery, columns = solar share x planning. One hue per metric,
 *  mixed toward the surface for small values (works in light and dark mode). */
function Overview({ all, current }: { all: ScenarioRun[]; current: ScenarioRun }) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const metric: Metric = params.get("metric") === "regret" ? "regret" : "saving";
  const setMetric = (m: Metric) => {
    const p = new URLSearchParams(params.toString());
    p.set("metric", m);
    router.replace(`${pathname}?${p.toString()}`, { scroll: false });
  };
  const { batteries, solar, policies } = axes(all);
  const value = (s: ScenarioRun) => (metric === "saving" ? perHomeMonth(s) : (regretShare(s) ?? 0));
  const values = all.map(value);
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const color = metric === "saving" ? "var(--plan)" : "var(--ink)";
  const format = (s: ScenarioRun) => (metric === "saving" ? gbp(perHomeMonth(s)) : pct(regretShare(s)));
  const columns = solar.flatMap((share) => policies.map((policy) => ({ share, policy })));

  return (
    <>
      <div className="mb-3 flex flex-wrap items-center gap-1.5 text-sm" role="radiogroup" aria-label="Show">
        {(
          [
            ["saving", "Saved per home per month"],
            ["regret", "Missed, share of possible"],
          ] as const
        ).map(([m, text]) => (
          <button
            key={m}
            role="radio"
            aria-checked={metric === m}
            onClick={() => setMetric(m)}
            className={segment(metric === m)}
          >
            {text}
          </button>
        ))}
      </div>
      <p className="mb-1 text-xs text-ink-2 sm:hidden">Scroll sideways for more solar settings →</p>
      <div className="overflow-x-auto">
        <table className="tabular w-full border-separate text-sm" style={{ borderSpacing: 2 }}>
          <thead className="text-ink-2">
            <tr>
              <th />
              {solar.map((share) => (
                <th key={share} colSpan={policies.length} className="px-2 py-1 font-normal">
                  {solarName(share)}
                </th>
              ))}
            </tr>
            <tr>
              <th className="px-2 py-1 text-left font-normal">Battery</th>
              {columns.map((c) => (
                <th key={`${c.share}-${c.policy}`} className="px-2 py-1 text-xs font-normal">
                  {c.policy === "replan" ? "Re-plan" : "Plan once"}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {batteries.map((capacity) => (
              <tr key={String(capacity)}>
                <th className="whitespace-nowrap px-2 py-1 text-left font-normal">
                  {capacity === null ? "Mixed" : `${capacity} kWh`}
                </th>
                {columns.map((c) => {
                  const s = all.find((x) => x.battery_capacity_kwh === capacity && x.solar_share === c.share && x.policy === c.policy);
                  if (!s) return <td key={`${c.share}-${c.policy}`} className="border border-dashed border-line" />;
                  const t = hi > lo ? (value(s) - lo) / (hi - lo) : 1;
                  const mix = Math.round(12 + t * 88);
                  const chosen = s.id === current.id;
                  return (
                    <td key={s.id} className="p-0">
                      <div
                        aria-current={chosen ? "true" : undefined}
                        title={`${scenarioName(s)}: saved ${gbp(perHomeMonth(s))} per home per month, missed ${pct(regretShare(s))} of what was possible`}
                        className={`relative w-full min-w-20 px-2 py-3 text-center font-semibold ${chosen ? "outline-[3px] -outline-offset-[3px] outline-[var(--ink)]" : ""}`}
                        style={{
                          background: `color-mix(in oklab, ${color} ${mix}%, var(--page))`,
                          color: mix > 60 ? "var(--page)" : "var(--ink)",
                        }}
                      >
                        {format(s)}
                        {chosen && (
                          <span className="absolute right-1.5 top-0.5 text-[10px] font-bold uppercase tracking-wide">You</span>
                        )}
                        {chosen && <span className="sr-only"> (your scenario)</span>}
                      </div>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-xs text-ink-2">
        {metric === "saving"
          ? "What the battery saved, averaged over the homes and the 12 months."
          : "Regret: the share of the possible saving lost to forecast errors. Lower is better."}{" "}
        The outlined cell (“You”) is your scenario.
      </p>
      <DataTable
        columns={[
          { key: "name", label: "Scenario" },
          { key: "saving", label: "Saved per home per month", format: gbp },
          { key: "regret", label: "Missed, share", format: (v: number | null) => pct(v) },
        ]}
        rows={all.map((s) => ({ name: scenarioName(s), saving: perHomeMonth(s), regret: regretShare(s) }))}
      />
    </>
  );
}
