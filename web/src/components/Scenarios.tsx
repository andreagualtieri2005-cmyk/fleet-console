"use client";

/** "Watch a battery work", the simulation: pick a battery, a solar share and a planning setup, watch a sample day play
 *  out for one home, and see every case's full year in one table (the chosen one outlined).
 *  Every scenario is the same homes over 2025; only the chosen settings differ.
 *  State lives in the URL (?s=…&day=…&home=…), so any view can be shared. */

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import type { ScenarioRun, StaticIndex } from "@/api/client";
import { DayPlayer } from "@/components/DayPlayer";
import { ErrorBox, Prose, READING_COLUMN, Section, segment } from "@/components/ui";
import { batteryName, gbp, policyName, scenarioName, solarName } from "@/lib/format";

/** What the whole fleet saved over the year: the number section 1 shows for the main setup. */
const yearSaving = (s: ScenarioRun) => s.summary.groups[0].saving_gbp;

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

/** Prerendered with the default case (the URL is unknown at build time), then replaced by the case in the URL. */
export function Simulation({ idx }: { idx: StaticIndex }) {
  return (
    <Suspense fallback={<SimulationView idx={idx} params={null} />}>
      <SimulationFromUrl idx={idx} />
    </Suspense>
  );
}

function SimulationFromUrl({ idx }: { idx: StaticIndex }) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const go = (next: Record<string, string>) => {
    const p = new URLSearchParams(params.toString());
    for (const old of ["a", "b", "metric"]) p.delete(old);
    for (const [k, v] of Object.entries(next)) p.set(k, v);
    router.replace(`${pathname}?${p.toString()}`, { scroll: false });
  };
  return <SimulationView idx={idx} params={params} go={go} />;
}

/** The section for the chosen case; `params` null = defaults, `go` absent = controls not live yet. */
function SimulationView({
  idx,
  params,
  go = () => {},
}: {
  idx: StaticIndex;
  params: { get: (key: string) => string | null } | null;
  go?: (next: Record<string, string>) => void;
}) {
  const param = (key: string) => params?.get(key) ?? null;
  const all = idx.scenarios;
  if (!all.length) return <ErrorBox reasons={["No scenarios in the exported data (run make scenarios, then make export)."]} />;

  const byId = (id: string | null) => all.find((s) => s.id === id);
  const headlineLike = find(all, {}, { battery_capacity_kwh: null, battery_power_kw: null, solar_share: 0.5, policy: "replan" });
  // `a` is the old A/B link format, still accepted so shared links keep working.
  const scenario = byId(param("s")) ?? byId(param("a")) ?? headlineLike ?? all[0];
  const wanted = param("day");
  const day = wanted && idx.sample_days.includes(wanted) ? wanted : idx.sample_days[0];
  const home = param("home") ?? ""; // none: the day player follows the first home

  const homes = scenario.summary.groups[0].homes;
  return (
    <Section id="simulation" title="Watch a battery work">
      <Prose>
        <p>
          Here you can change the setup and watch what happens. Choose the size of the batteries, how many of the homes
          have solar panels, and whether each battery plans once a day or re-plans every two hours. All {all.length} combinations
          use the same {homes} homes, prices and weather, so any difference comes from your choice alone.
        </p>
      </Prose>
      <div className={READING_COLUMN}>
        <Picker scenario={scenario} all={all} onPick={(s) => go({ s: s.id })} />
      </div>

      <Prose>
        <p>
          Then pick one of three telling days of 2025 and press play: a winter day when evening prices spiked, a spring
          Sunday when prices stayed below zero from midnight to mid-afternoon, and the sunniest day of the year. The battery on the left fills and
          empties half-hour by half-hour, the diagram beneath it shows where its energy comes from and goes to (solar
          serves the home first, then the battery, then the grid), and the charts on the right draw the day as it
          unfolds. You can follow any of the {homes} homes. Times are London time.
        </p>
      </Prose>
      <DayPlayer
        idx={idx}
        scenario={scenario}
        day={day}
        home={home}
        onDay={(d) => go({ day: d })}
        onHome={(h) => go({ home: h })}
      />

      <Prose>
        <p>
          Finally, the table shows what the {homes} homes saved together over the whole of 2025 in every combination,
          with your choice outlined; the stronger the colour, the bigger the saving. Bigger batteries save more, solar
          adds a little, and re-planning every two hours beats planning once a day in every case.
        </p>
      </Prose>
      <Overview all={all} current={scenario} />
    </Section>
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

/** Heatmap of the grid: rows = battery, columns = solar share x planning, coloured by the year's
 *  saving (blue mixed toward the page for small values, so it works in light and dark mode). */
function Overview({ all, current }: { all: ScenarioRun[]; current: ScenarioRun }) {
  const { batteries, solar, policies } = axes(all);
  const values = all.map(yearSaving);
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const columns = solar.flatMap((share) => policies.map((policy) => ({ share, policy })));

  return (
    <>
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
                  const t = hi > lo ? (yearSaving(s) - lo) / (hi - lo) : 1;
                  const mix = Math.round(12 + t * 88);
                  const chosen = s.id === current.id;
                  return (
                    <td key={s.id} className="p-0">
                      <div
                        aria-current={chosen ? "true" : undefined}
                        title={`${scenarioName(s)}: the ${s.summary.groups[0].homes} homes saved ${gbp(yearSaving(s))} in 2025`}
                        className={`relative w-full min-w-20 px-2 py-3 text-center font-semibold ${chosen ? "outline-[3px] -outline-offset-[3px] outline-[var(--ink)]" : ""}`}
                        style={{
                          background: `color-mix(in oklab, var(--plan) ${mix}%, var(--page))`,
                          color: mix > 60 ? "var(--page)" : "var(--ink)",
                        }}
                      >
                        {gbp(yearSaving(s))}
                        {chosen && (
                          <span className="absolute right-1.5 top-0.5 text-[10px] font-bold uppercase tracking-wide">You</span>
                        )}
                        {chosen && <span className="sr-only"> (your case)</span>}
                      </div>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
