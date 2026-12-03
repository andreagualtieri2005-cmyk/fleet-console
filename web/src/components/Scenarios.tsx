"use client";

/** Scenario explorer: pick a battery, a solar share and a planning setup, compare two scenarios,
 *  see all of them at once, and watch the same sample day play out in both.
 *  Every scenario is the same 20 homes over 2025; only the chosen settings differ.
 *  State lives in the URL (?a=…&b=…&day=…&home=…), so any view can be shared. */

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { runData, type HomeDay, type ScenarioRun, type StaticIndex } from "@/api/client";
import { BillTiles } from "@/components/Bills";
import { HalfHourLines, type LineSpec } from "@/components/charts";
import { sampleDayName } from "@/components/Explorer";
import { Card, DataTable, ErrorBox, Key, Show, segment } from "@/components/ui";
import { batteryName, clock, gbp, pct, policyName, scenarioName, solarName } from "@/lib/format";
import { useApi } from "@/lib/useApi";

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
  const a = byId(params.get("a")) ?? headlineLike ?? all[0];
  const otherPolicy = find(all, { policy: a.policy === "replan" ? "follow_plan" : "replan" }, a);
  const b = byId(params.get("b")) ?? otherPolicy ?? all.find((s) => s.id !== a.id) ?? a;
  const day = params.get("day") && idx.sample_days.includes(params.get("day")!) ? params.get("day")! : idx.sample_days[0];
  const home = params.get("home") ?? "H01";

  const go = (next: Record<string, string>) => {
    const p = new URLSearchParams(params.toString());
    for (const [k, v] of Object.entries(next)) p.set(k, v);
    router.replace(`${pathname}?${p.toString()}`, { scroll: false });
  };

  return (
    <div className="space-y-14">
      <header className="space-y-4">
        <h1 className="max-w-[22ch] text-[28px] font-bold leading-[1.08] tracking-[-0.025em] sm:text-[40px]">
          What if the homes had a different battery?
        </h1>
        <p className="max-w-3xl text-ink-2">
          Every scenario is the same {a.summary.groups[0].homes} London homes through 2025, on real Agile prices and
          weather, planned from an {idx.scenario_window_weeks}-week forecast. Only the settings you pick change, so any
          difference between two scenarios comes from those settings alone.
        </p>
        <p className="max-w-3xl text-sm text-ink-2">
          The homes buy and sell at 2025&apos;s prices without changing them, which is fair for a small fleet. If every
          home in the country had solar and a battery, midday and export prices would fall and the gap between cheap and
          expensive half-hours would narrow, so each home would save less than shown here, and earn much less from
          exports.
        </p>
      </header>

      <div className="grid gap-x-10 gap-y-12 lg:grid-cols-2">
        <Picker title="Scenario A" scenario={a} all={all} onPick={(s) => go({ a: s.id })} />
        <Picker title="Scenario B" scenario={b} all={all} onPick={(s) => go({ b: s.id })} />
      </div>

      <Compare a={a} b={b} />

      <Card
        title="All scenarios at a glance"
        note="Stronger colour means more. Click a cell to make it scenario A."
      >
        <Overview all={all} a={a} b={b} onPick={(s) => go({ a: s.id })} />
      </Card>

      <SampleDay idx={idx} a={a} b={b} day={day} home={home} onDay={(d) => go({ day: d })} onHome={(h) => go({ home: h })} />
    </div>
  );
}

/** Three button groups; a choice that would leave the grid is disabled. */
function Picker({
  title,
  scenario,
  all,
  onPick,
}: {
  title: string;
  scenario: ScenarioRun;
  all: ScenarioRun[];
  onPick: (s: ScenarioRun) => void;
}) {
  const { batteries, solar, policies } = axes(all);
  const option = (want: Partial<Settings>) => find(all, want, scenario);
  return (
    <Card title={title}>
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
    </Card>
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

function signedGbp(value: number): string {
  return `${value > 0 ? "+" : value < 0 ? "−" : ""}${gbp(Math.abs(value))}`;
}

function Compare({ a, b }: { a: ScenarioRun; b: ScenarioRun }) {
  const fa = a.summary.groups[0];
  const fb = b.summary.groups[0];
  const diff = perHomeMonth(b) - perHomeMonth(a);
  const rows: { name: string; a: string; b: string; d: string; better?: boolean | null }[] = [
    { name: "No battery", a: gbp(fa.bill_no_battery_gbp), b: gbp(fb.bill_no_battery_gbp), d: signedGbp(fb.bill_no_battery_gbp - fa.bill_no_battery_gbp) },
    { name: "With our plan", a: gbp(fa.bill_plan_gbp), b: gbp(fb.bill_plan_gbp), d: signedGbp(fb.bill_plan_gbp - fa.bill_plan_gbp), better: fb.bill_plan_gbp === fa.bill_plan_gbp ? null : fb.bill_plan_gbp < fa.bill_plan_gbp },
    { name: "Perfect hindsight", a: gbp(fa.bill_hindsight_gbp), b: gbp(fb.bill_hindsight_gbp), d: signedGbp(fb.bill_hindsight_gbp - fa.bill_hindsight_gbp) },
    { name: "Saved by the battery", a: gbp(fa.saving_gbp), b: gbp(fb.saving_gbp), d: signedGbp(fb.saving_gbp - fa.saving_gbp), better: fb.saving_gbp === fa.saving_gbp ? null : fb.saving_gbp > fa.saving_gbp },
    { name: "Saved per home per month", a: gbp(perHomeMonth(a)), b: gbp(perHomeMonth(b)), d: signedGbp(diff), better: diff === 0 ? null : diff > 0 },
    { name: "Missed (regret)", a: gbp(fa.regret_gbp), b: gbp(fb.regret_gbp), d: signedGbp(fb.regret_gbp - fa.regret_gbp), better: fb.regret_gbp === fa.regret_gbp ? null : fb.regret_gbp < fa.regret_gbp },
    {
      name: "Missed, share of possible",
      a: pct(fa.regret_share),
      b: pct(fb.regret_share),
      d: fa.regret_share === null || fb.regret_share === null ? "–" : `${fb.regret_share > fa.regret_share ? "+" : fb.regret_share < fa.regret_share ? "−" : ""}${Math.abs((fb.regret_share - fa.regret_share) * 100).toFixed(1)} pts`,
      better: fa.regret_share === null || fb.regret_share === null || fb.regret_share === fa.regret_share ? null : fb.regret_share < fa.regret_share,
    },
  ];
  const same = a.id === b.id;
  return (
    <Card title="A and B, over the year" note="All homes together, energy bills only (no standing charge).">
      <div className="grid gap-x-10 gap-y-6 lg:grid-cols-2">
        {[
          { label: "A", s: a, f: fa },
          { label: "B", s: b, f: fb },
        ].map(({ label, s, f }) => (
          <div key={label} className="space-y-2">
            <p className="text-sm">
              <span className="font-semibold">{label}:</span> {scenarioName(s)}
            </p>
            <BillTiles bills={f} compact />
          </div>
        ))}
      </div>
      <p className="mt-8 text-xl font-medium tracking-tight">
        {same ? (
          "A and B are the same scenario: change one of them to compare."
        ) : (
          <>
            {diff === 0 ? (
              "A and B save the same"
            ) : (
              <>
                {diff > 0 ? "B" : "A"} saves <strong>{gbp(Math.abs(diff))}</strong> more
              </>
            )}{" "}
            per home per month (A {gbp(perHomeMonth(a))}, B {gbp(perHomeMonth(b))}).
          </>
        )}
      </p>
      <div className="mt-3 overflow-x-auto">
        <table className="tabular w-full text-right text-sm">
          <thead className="text-ink-2">
            <tr>
              <th className="px-2 py-1 text-left font-normal">Over the year</th>
              <th className="px-2 py-1 font-normal">A</th>
              <th className="px-2 py-1 font-normal">B</th>
              <th className="whitespace-nowrap px-2 py-1 font-normal">B − A</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.name} className="border-t border-line">
                <td className="px-2 py-1.5 text-left">{r.name}</td>
                <td className="whitespace-nowrap px-2 py-1.5">{r.a}</td>
                <td className="whitespace-nowrap px-2 py-1.5">{r.b}</td>
                <td className={`whitespace-nowrap px-2 py-1.5 ${same || r.better == null ? "" : r.better ? "text-good" : "text-bad"}`}>
                  {same ? "–" : r.d}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-2 text-xs text-ink-2">
          Green: B is better for the homes. Solar changes the no-battery bill too, since it lowers what the homes buy.
        </p>
      </div>
      <p className="mt-4 flex flex-wrap gap-x-6 gap-y-1 text-sm">
        {[a, ...(same ? [] : [b])].map((s, i) => (
          <Link key={s.id} href={`/explore?run=${encodeURIComponent(s.id)}`} className="font-semibold text-accent hover:underline">
            Explore {i === 0 ? "A" : "B"} day by day →
          </Link>
        ))}
      </p>
    </Card>
  );
}

type Metric = "saving" | "regret";

/** Heatmap of the grid: rows = battery, columns = solar share x planning. One hue per metric,
 *  mixed toward the surface for small values (works in light and dark mode). */
function Overview({ all, a, b, onPick }: { all: ScenarioRun[]; a: ScenarioRun; b: ScenarioRun; onPick: (s: ScenarioRun) => void }) {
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
                  const marks = [s.id === a.id && "A", s.id === b.id && "B"].filter(Boolean).join(" ");
                  return (
                    <td key={s.id} className="p-0">
                      <button
                        onClick={() => onPick(s)}
                        title={`${scenarioName(s)}: saved ${gbp(perHomeMonth(s))} per home per month, missed ${pct(regretShare(s))} of what was possible`}
                        className={`relative w-full min-w-20 px-2 py-3 text-center font-semibold ${marks ? "outline-2 -outline-offset-2 outline-[var(--ink)]" : ""}`}
                        style={{
                          background: `color-mix(in oklab, ${color} ${mix}%, var(--page))`,
                          color: mix > 60 ? "var(--page)" : "var(--ink)",
                        }}
                      >
                        {format(s)}
                        {marks && (
                          <span className="absolute right-1 top-0.5 text-[10px] font-bold">{marks}</span>
                        )}
                      </button>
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
        Outlined cells are A and B.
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

const PRICE_LINES: LineSpec[] = [
  { key: "import", name: "Import price", color: "var(--price)", step: true },
  { key: "export", name: "Export price", color: "var(--price)", dashed: true, step: true },
];
const SOC_LINES: LineSpec[] = [
  { key: "actual", name: "Our plan", color: "var(--plan)" },
  { key: "hindsight", name: "Perfect hindsight", color: "var(--hindsight)" },
];

function halfHourRows(day: HomeDay) {
  return day.slots.map((s) => ({
    time: clock(s.start_local),
    import: s.import_price_p_per_kwh,
    export: s.export_price_p_per_kwh,
    actual: s.soc_kwh,
    hindsight: s.hindsight_soc_kwh,
  }));
}

/** One sample day, one home, in A and B side by side: same prices, same use, different battery. */
function SampleDay({
  idx,
  a,
  b,
  day,
  home,
  onDay,
  onHome,
}: {
  idx: StaticIndex;
  a: ScenarioRun;
  b: ScenarioRun;
  day: string;
  home: string;
  onDay: (day: string) => void;
  onHome: (home: string) => void;
}) {
  const dayA = useApi(`${a.id}/homes/${home}/days/${day}`, () => runData(a.id).homeDay(home, day));
  const dayB = useApi(`${b.id}/homes/${home}/days/${day}`, () => runData(b.id).homeDay(home, day));
  const homes = useApi(`${a.id}/homes`, () => runData(a.id).homes());
  const sync = `sample-${day}-${home}`;
  return (
    <Card
      title="The same day in A and B"
      note="Pick a sample day and a home: same prices, same household, the battery's choices side by side. Times in London time; hover a chart to read all of them at that half-hour."
    >
      <div className="flex flex-wrap items-center gap-1.5 text-sm" role="radiogroup" aria-label="Sample day">
        {idx.sample_days.map((d) => (
          <button
            key={d}
            role="radio"
            aria-checked={d === day}
            onClick={() => onDay(d)}
            className={segment(d === day)}
          >
            {sampleDayName(d)}
          </button>
        ))}
      </div>
      <label className="mt-3 flex items-center gap-2 text-sm">
        <span className="text-ink-2">Home</span>
        <Show loaded={homes}>
          {(h) => (
            <select
              value={home}
              onChange={(e) => onHome(e.target.value)}
              className="rounded-[3px] border border-line bg-page px-2 py-1.5"
            >
              {h.homes.map((x) => (
                <option key={x.home_id} value={x.home_id}>
                  {x.home_id}
                </option>
              ))}
            </select>
          )}
        </Show>
      </label>

      <Show loaded={dayA}>
        {(d) => (
          <>
            <h3 className="mt-6 text-sm font-bold">Agile prices that day (p/kWh)</h3>
            <Key items={PRICE_LINES} />
            <HalfHourLines rows={halfHourRows(d)} lines={PRICE_LINES} unit="p/kWh" syncId={sync} height={160} />
          </>
        )}
      </Show>

      <h3 className="mt-8 text-sm font-bold">Energy in the battery (kWh, end of each half-hour)</h3>
      <Key items={SOC_LINES} />
      <div className="mt-2 grid gap-6 lg:grid-cols-2">
        {[
          { label: "A", s: a, loaded: dayA },
          { label: "B", s: b, loaded: dayB },
        ].map(({ label, s, loaded }) => (
          <div key={label}>
            <p className="text-sm">
              <span className="font-semibold">{label}:</span> {scenarioName(s)}
            </p>
            <Show loaded={loaded}>
              {(d) => {
                const other = label === "A" ? dayB : dayA;
                const cap = (x: HomeDay) => Math.max(...x.slots.map((t) => Math.max(t.soc_kwh, t.hindsight_soc_kwh)));
                const yMax = Math.ceil(Math.max(cap(d), other.state === "ok" ? cap(other.data) : 0));
                return (
                  <>
                    <HalfHourLines rows={halfHourRows(d)} lines={SOC_LINES} unit="kWh" syncId={sync} yMax={yMax} />
                    <BillTiles bills={d} compact />
                  </>
                );
              }}
            </Show>
          </div>
        ))}
      </div>
    </Card>
  );
}
