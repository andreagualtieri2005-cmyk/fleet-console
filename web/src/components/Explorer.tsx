"use client";

/** The three zoom levels over one run: the period, one day across the fleet, one home's half-hours.
 *  The chosen day and home live in the URL (?day=…&home=…), so a view can be shared.
 *  `halfHours`: "all" when every home-day has half-hours, else the (sample) days that do. */

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { runData, type DayTotals, type HomeDay, type HomeDayTotals, type Homes } from "@/api/client";
import { BillTiles } from "@/components/Bills";
import { HalfHourLines, SavingRegretBars, ValueBars, type LineSpec } from "@/components/charts";
import { Card, DataTable, Key, Show } from "@/components/ui";
import { clock, gbp, longDate, pct, shortDate } from "@/lib/format";
import { useApi } from "@/lib/useApi";

export function Explorer({ runId, halfHours }: { runId: string; halfHours: "all" | string[] }) {
  const api = runData(runId);
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const day = params.get("day");
  const home = params.get("home");

  const go = (next: { day?: string | null; home?: string | null }) => {
    const p = new URLSearchParams(params.toString());
    for (const [k, v] of Object.entries(next)) {
      if (v) p.set(k, v);
      else p.delete(k);
    }
    router.replace(`${pathname}?${p.toString()}`, { scroll: false });
  };

  const summary = useApi(`${runId}/summary`, api.summary);
  const days = useApi(`${runId}/days`, api.days);
  const homes = useApi(`${runId}/homes`, api.homes);

  return (
    <div className="space-y-6">
      <nav aria-label="Zoom level" className="flex flex-wrap items-center gap-2 text-sm">
        <button className={crumb(!day)} onClick={() => go({ day: null, home: null })}>
          Whole period
        </button>
        {day && (
          <>
            <span className="text-ink-2">›</span>
            <button className={crumb(!home)} onClick={() => go({ home: null })}>
              {longDate(day)}
            </button>
          </>
        )}
        {day && home && (
          <>
            <span className="text-ink-2">›</span>
            <span className={crumb(true)}>Home {home}</span>
          </>
        )}
      </nav>

      {!day && (
        <>
          <Card title="Whole period" note="All homes together.">
            <Show loaded={summary}>
              {(s) => (
                <>
                  <BillTiles bills={s.groups[0]} />
                  <GroupRows groups={s.groups.slice(1)} />
                </>
              )}
            </Show>
          </Card>
          {halfHours !== "all" && <SampleDays days={halfHours} onSelect={(day) => go({ day })} />}
          <Show loaded={days}>{(d) => <PeriodDays days={d} onSelect={(day) => go({ day })} />}</Show>
          {halfHours === "all" && (
            <Show loaded={homes}>
              {(h) => <CostliestDay homes={h} onGo={(home, day) => go({ day, home })} />}
            </Show>
          )}
        </>
      )}

      {day && !home && (
        <DayLevel
          runId={runId}
          day={day}
          days={days}
          onHome={halfHours === "all" || halfHours.includes(day) ? (home) => go({ home }) : undefined}
          sampleDays={halfHours === "all" ? [] : halfHours}
          onDay={(day) => go({ day })}
        />
      )}
      {day && home && <HalfHourLevel runId={runId} day={day} home={home} />}
    </div>
  );
}

/** What a sample day shows (the export keeps half-hours for these days in every scenario). */
const SAMPLE_DAY_NOTES: Record<string, string> = {
  "2025-01-10": "winter price spike",
  "2025-05-25": "lowest prices, negative in the afternoon",
  "2025-06-19": "sunniest day of the year",
};

export function sampleDayName(day: string): string {
  const note = SAMPLE_DAY_NOTES[day];
  return note ? `${shortDate(day)}: ${note}` : shortDate(day);
}

function SampleDays({ days, onSelect }: { days: string[]; onSelect: (day: string) => void }) {
  return (
    <Card
      title="Sample days, half-hour by half-hour"
      note="This scenario keeps every home's half-hours on three telling days. Pick one, then a home."
    >
      <ul className="flex flex-wrap gap-2 text-sm">
        {days.map((d) => (
          <li key={d}>
            <button className="rounded-lg border border-line px-3 py-1.5 text-accent hover:bg-page" onClick={() => onSelect(d)}>
              {sampleDayName(d)}
            </button>
          </li>
        ))}
      </ul>
    </Card>
  );
}

const crumb = (current: boolean) =>
  `rounded-md px-2 py-1 ${current ? "bg-surface border border-line font-semibold" : "text-accent hover:underline"}`;

function GroupRows({ groups }: { groups: { label: string; homes: number; saving_gbp: number; regret_share: number | null }[] }) {
  return (
    <ul className="mt-4 grid gap-2 text-sm sm:grid-cols-2">
      {groups.map((g) => (
        <li key={g.label} className="rounded-lg border border-line px-3 py-2">
          <span className="font-semibold">{g.label}</span> ({g.homes} homes): saved {gbp(g.saving_gbp)},
          missed {pct(g.regret_share)} of what was possible
        </li>
      ))}
    </ul>
  );
}

function PeriodDays({ days, onSelect }: { days: DayTotals[]; onSelect: (day: string) => void }) {
  const rows = days.map((d) => ({ key: d.date, label: shortDate(d.date), saving: d.saving_gbp, regret: d.regret_gbp }));
  const prices = days.map((d) => ({ key: d.date, label: shortDate(d.date), value: d.avg_import_price_p_per_kwh }));
  return (
    <Card
      title="Day by day"
      note="Each bar is what perfect hindsight would have saved that day, split into what the plan saved and what it missed. Click a day to zoom in."
    >
      <Key
        items={[
          { name: "Saved", color: "var(--plan)", block: true },
          { name: "Missed (regret)", color: "var(--hindsight)", block: true },
        ]}
      />
      <SavingRegretBars rows={rows} onSelect={onSelect} tooltipTitle={(r) => longDate(r.key)} />
      <h3 className="mt-4 text-sm font-semibold">Average import price that day</h3>
      <ValueBars rows={prices} color="var(--price)" name="Average import price" format={(v) => `${v.toFixed(1)}p`} onSelect={onSelect} />
      <DataTable
        columns={[
          { key: "date", label: "Day", format: (v: string) => longDate(v) },
          { key: "bill_no_battery_gbp", label: "No battery", format: gbp },
          { key: "bill_plan_gbp", label: "Our plan", format: gbp },
          { key: "bill_hindsight_gbp", label: "Hindsight", format: gbp },
          { key: "saving_gbp", label: "Saved", format: gbp },
          { key: "regret_gbp", label: "Missed", format: gbp },
          { key: "avg_import_price_p_per_kwh", label: "Avg price (p/kWh)", format: (v: number) => v.toFixed(1) },
        ]}
        rows={days}
      />
      <p className="mt-2 text-xs text-ink-2">
        Daily bills credit the energy left in the battery at the end of the day, so days do not add up exactly to the
        period totals.
      </p>
    </Card>
  );
}

function CostliestDay({ homes, onGo }: { homes: Homes; onGo: (home: string, day: string) => void }) {
  const worst = homes.highest_regret_day;
  return (
    <Card title="Where the forecast cost most">
      <p className="text-sm">
        Home {worst.home_id} on {longDate(worst.date)} missed {gbp(worst.regret_gbp)}, more than any other home on any
        day.{" "}
        <button className="text-accent hover:underline" onClick={() => onGo(worst.home_id, worst.date)}>
          See its half-hours →
        </button>
      </p>
    </Card>
  );
}

function DayLevel({
  runId,
  day,
  days,
  onHome,
  sampleDays,
  onDay,
}: {
  runId: string;
  day: string;
  days: ReturnType<typeof useApi<DayTotals[]>>;
  onHome?: (home: string) => void;
  sampleDays: string[];
  onDay: (day: string) => void;
}) {
  const api = runData(runId);
  const homes = useApi(`${runId}/days/${day}/homes`, () => api.dayHomes(day));
  return (
    <>
      <Card title={longDate(day)} note="All homes that day.">
        <Show loaded={days}>
          {(d) => {
            const total = d.find((x) => x.date === day);
            return total ? <BillTiles bills={total} compact /> : <p className="text-sm text-ink-2">Not in this run.</p>;
          }}
        </Show>
      </Card>
      <Card
        title="Each home that day"
        note={
          onHome ? (
            "Click a home to see its half-hours."
          ) : (
            <>
              Half-hours for this scenario are kept on the sample days only:{" "}
              {sampleDays.map((d, i) => (
                <span key={d}>
                  {i > 0 && ", "}
                  <button className="text-accent hover:underline" onClick={() => onDay(d)}>
                    {sampleDayName(d)}
                  </button>
                </span>
              ))}
              .
            </>
          )
        }
      >
        <Show loaded={homes}>{(rows) => <HomesTable rows={rows} onHome={onHome} />}</Show>
      </Card>
    </>
  );
}

function HomesTable({ rows, onHome }: { rows: HomeDayTotals[]; onHome?: (home: string) => void }) {
  const sorted = [...rows].sort((a, b) => b.regret_gbp - a.regret_gbp);
  const maxPossible = Math.max(...rows.map((r) => r.saving_gbp + r.regret_gbp), 0.01);
  return (
    <div className="overflow-x-auto">
      <table className="tabular w-full text-right text-sm">
        <thead className="text-ink-2">
          <tr>
            <th className="px-2 py-1 text-left font-normal">Home</th>
            <th className="px-2 py-1 font-normal">Battery</th>
            <th className="px-2 py-1 font-normal">Solar</th>
            <th className="px-2 py-1 font-normal">No battery</th>
            <th className="px-2 py-1 font-normal">Our plan</th>
            <th className="px-2 py-1 font-normal">Hindsight</th>
            <th className="px-2 py-1 font-normal">Saved</th>
            <th className="px-2 py-1 font-normal">Missed</th>
            <th className="w-40 px-2 py-1 text-left font-normal">Saved / missed</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((r) => (
            <tr
              key={r.home_id}
              className={`border-t border-line ${onHome ? "cursor-pointer hover:bg-page" : ""}`}
              onClick={onHome && (() => onHome(r.home_id))}
            >
              <td className="px-2 py-1.5 text-left">
                {onHome ? <button className="text-accent hover:underline">{r.home_id}</button> : r.home_id}
              </td>
              <td className="px-2 py-1.5">
                {r.battery_capacity_kwh} kWh · {r.battery_power_kw} kW
              </td>
              <td className="px-2 py-1.5">{r.solar_kwp ? `${r.solar_kwp} kWp` : "–"}</td>
              <td className="px-2 py-1.5">{gbp(r.bill_no_battery_gbp)}</td>
              <td className="px-2 py-1.5">{gbp(r.bill_plan_gbp)}</td>
              <td className="px-2 py-1.5">{gbp(r.bill_hindsight_gbp)}</td>
              <td className="px-2 py-1.5">{gbp(r.saving_gbp)}</td>
              <td className="px-2 py-1.5">{gbp(r.regret_gbp)}</td>
              <td className="px-2 py-1.5">
                <div className="flex h-2.5 gap-0.5" aria-hidden>
                  <div
                    className="rounded-l-sm"
                    style={{ width: `${(Math.max(0, r.saving_gbp) / maxPossible) * 100}%`, background: "var(--plan)" }}
                  />
                  <div
                    className="rounded-r-sm"
                    style={{ width: `${(Math.max(0, r.regret_gbp) / maxPossible) * 100}%`, background: "var(--hindsight)" }}
                  />
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-xs text-ink-2">Sorted by what the forecast cost (missed), highest first.</p>
    </div>
  );
}

const PRICE_LINES: LineSpec[] = [
  { key: "import", name: "Import price", color: "var(--price)", step: true },
  { key: "export", name: "Export price", color: "var(--price)", dashed: true, step: true },
];
const SOC_LINES: LineSpec[] = [
  { key: "planned", name: "Planned", color: "var(--plan)", dashed: true },
  { key: "actual", name: "Actual", color: "var(--plan)" },
  { key: "hindsight", name: "Perfect hindsight", color: "var(--hindsight)" },
];
const ENERGY_LINES: LineSpec[] = [
  { key: "loadForecast", name: "Use, forecast", color: "var(--load)", dashed: true, step: true },
  { key: "loadActual", name: "Use, actual", color: "var(--load)", step: true },
  { key: "solarForecast", name: "Solar, forecast", color: "var(--solar)", dashed: true, step: true },
  { key: "solarActual", name: "Solar, actual", color: "var(--solar)", step: true },
];

function HalfHourLevel({ runId, day, home }: { runId: string; day: string; home: string }) {
  const api = runData(runId);
  const loaded = useApi(`${runId}/homes/${home}/days/${day}`, () => api.homeDay(home, day));
  return <Show loaded={loaded}>{(d) => <HalfHours day={d} />}</Show>;
}

function HalfHours({ day }: { day: HomeDay }) {
  const rows = day.slots.map((s) => ({
    time: clock(s.start_local),
    import: s.import_price_p_per_kwh,
    export: s.export_price_p_per_kwh,
    planned: s.planned_soc_kwh,
    actual: s.soc_kwh,
    hindsight: s.hindsight_soc_kwh,
    loadForecast: s.load_forecast_kwh,
    loadActual: s.load_actual_kwh,
    solarForecast: s.solar_forecast_kwh,
    solarActual: s.solar_actual_kwh,
  }));
  const hasSolar = day.slots.some((s) => s.solar_actual_kwh > 0 || s.solar_forecast_kwh > 0);
  const energy = hasSolar ? ENERGY_LINES : ENERGY_LINES.slice(0, 2);
  const sync = `${day.home_id}-${day.date}`;
  return (
    <>
      <Card title={`Home ${day.home_id}, ${longDate(day.date)}`}>
        <BillTiles bills={day} compact />
      </Card>
      <Card
        title="Half-hour by half-hour"
        note="Times in London time. Hover one chart to read all three at that half-hour."
      >
        <h3 className="text-sm font-semibold">Agile prices (p/kWh)</h3>
        <Key items={PRICE_LINES} />
        <HalfHourLines rows={rows} lines={PRICE_LINES} unit="p/kWh" syncId={sync} height={180} />
        <h3 className="mt-6 text-sm font-semibold">Energy in the battery (kWh, end of each half-hour)</h3>
        <Key items={SOC_LINES} />
        <HalfHourLines rows={rows} lines={SOC_LINES} unit="kWh" syncId={sync} />
        <h3 className="mt-6 text-sm font-semibold">Home use{hasSolar ? " and solar" : ""} (kWh per half-hour)</h3>
        <Key items={energy} />
        <HalfHourLines rows={rows} lines={energy} unit="kWh" syncId={sync} />
        <DataTable
          columns={[
            { key: "time", label: "Time" },
            ...[...PRICE_LINES, ...SOC_LINES, ...energy].map((l) => ({
              key: l.key,
              label: l.name,
              format: (v: number) => v.toFixed(2),
            })),
          ]}
          rows={rows}
        />
      </Card>
    </>
  );
}
