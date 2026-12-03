"use client";

/** "Watch a day": one sample day played half-hour by half-hour for every home in a scenario.
 *  One home is shown large (its battery, what it uses, makes, buys and sells); the 20 homes fill and
 *  empty in step beside it; the charts below draw themselves up to the clock. The time is shared, so
 *  switching scenario, day or home keeps the same half-hour on screen. */

import { useEffect, useState } from "react";
import { runData, type Home, type HomeDay, type ScenarioRun, type Slot, type StaticIndex } from "@/api/client";
import { HalfHourLines, type LineSpec } from "@/components/charts";
import { sampleDayName } from "@/components/Explorer";
import { DataTable, Key, Show, segment } from "@/components/ui";
import { clock, gbp } from "@/lib/format";
import { useApi } from "@/lib/useApi";

/** Playback speeds: milliseconds per half-hour (a whole day takes 48 steps). */
const SPEEDS = [
  { ms: 1000, label: "1×" },
  { ms: 500, label: "2×" },
  { ms: 250, label: "4×" },
] as const;
const DEFAULT_SPEED_MS = 500;
/** Below this a half-hour's charge or discharge counts as idle (solver noise, well under 1 Wh). */
const IDLE_KWH = 0.001;
const SLOT_HOURS = 0.5;

const PRICE_LINES: LineSpec[] = [
  { key: "import", name: "Import price", color: "var(--price)", step: true },
  { key: "export", name: "Export price", color: "var(--price)", dashed: true, step: true },
];
const SOC_LINES: LineSpec[] = [
  { key: "actual", name: "Our plan", color: "var(--plan)" },
  { key: "hindsight", name: "Perfect hindsight", color: "var(--hindsight)" },
];
const USE_LINES: LineSpec[] = [
  { key: "use", name: "Home use", color: "var(--load)" },
  { key: "solar", name: "Solar", color: "var(--solar)" },
];

type Activity = "charging" | "discharging" | "idle";

function activity(s: Slot): Activity {
  if (s.charge_kwh > IDLE_KWH) return "charging";
  if (s.discharge_kwh > IDLE_KWH) return "discharging";
  return "idle";
}

const ACTIVITY_TEXT: Record<Activity, string> = { charging: "Charging", discharging: "Discharging", idle: "Idle" };
const ACTIVITY_GLYPH: Record<Activity, string> = { charging: "▲", discharging: "▼", idle: "" };

export function DayPlayer({
  idx,
  scenario,
  day,
  home,
  onDay,
  onHome,
}: {
  idx: StaticIndex;
  scenario: ScenarioRun;
  day: string;
  home: string;
  onDay: (day: string) => void;
  onHome: (home: string) => void;
}) {
  const days = useApi(`${scenario.id}/sample/${day}`, () => runData(scenario.id).sampleDay(day));
  const homes = useApi(`${scenario.id}/homes`, () => runData(scenario.id).homes());
  const n = days.state === "ok" ? Math.max(...Object.values(days.data).map((d) => d.slots.length)) : 48;

  // The clock starts at the end, so the whole day shows until someone presses play.
  const [rawT, setT] = useState(Number.POSITIVE_INFINITY);
  const [playing, setPlaying] = useState(false);
  const [speedMs, setSpeedMs] = useState(DEFAULT_SPEED_MS);
  const t = Math.min(rawT, n - 1);
  const atEnd = t >= n - 1;
  const running = playing && !atEnd;

  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => setT((x) => Math.min(x, n - 1) + 1), speedMs);
    return () => clearInterval(id);
  }, [running, speedMs, n]);

  const toggle = () => {
    if (running) return setPlaying(false);
    if (atEnd) setT(0);
    setPlaying(true);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-1.5 text-sm" role="radiogroup" aria-label="Sample day">
        {idx.sample_days.map((d) => (
          <button key={d} role="radio" aria-checked={d === day} onClick={() => onDay(d)} className={segment(d === day)}>
            {sampleDayName(d)}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-3 border-y border-line py-3">
        <button
          onClick={toggle}
          className="min-w-24 rounded-full border border-ink bg-ink px-4 py-1.5 text-sm font-semibold text-page"
        >
          {running ? "❚❚ Pause" : atEnd ? "▶ Play the day" : "▶ Play"}
        </button>
        <span className="tabular text-2xl font-bold tracking-tight" aria-live="off">
          {days.state === "ok" ? clock(Object.values(days.data)[0].slots[t].start_local) : "--:--"}
        </span>
        <input
          type="range"
          min={0}
          max={n - 1}
          value={t}
          onChange={(e) => setT(Number(e.target.value))}
          aria-label="Half-hour of the day"
          className="min-w-40 flex-1 accent-[var(--ink)]"
        />
        <div className="flex gap-1" role="radiogroup" aria-label="Speed">
          {SPEEDS.map((s) => (
            <button
              key={s.ms}
              role="radio"
              aria-checked={speedMs === s.ms}
              title={`${s.ms / 1000} s per half-hour`}
              onClick={() => setSpeedMs(s.ms)}
              className={segment(speedMs === s.ms)}
            >
              {s.label}
            </button>
          ))}
        </div>
      </div>

      <div className="min-h-96">
        <Show loaded={days}>
          {(all) => (
            <Show loaded={homes}>
              {(h) => {
                const info = Object.fromEntries(h.homes.map((x) => [x.home_id, x]));
                const ids = Object.keys(all).sort();
                const current = all[home] ? home : ids[0];
                return (
                  <Day all={all} info={info} ids={ids} home={current} t={t} speedMs={speedMs} onHome={onHome} />
                );
              }}
            </Show>
          )}
        </Show>
      </div>
    </div>
  );
}

function Day({
  all,
  info,
  ids,
  home,
  t,
  speedMs,
  onHome,
}: {
  all: Record<string, HomeDay>;
  info: Record<string, Home>;
  ids: string[];
  home: string;
  t: number;
  speedMs: number;
  onHome: (home: string) => void;
}) {
  const d = all[home];
  const capacity = info[home]?.battery_capacity_kwh ?? Math.max(...d.slots.map((s) => s.soc_kwh));
  const i = Math.min(t, d.slots.length - 1);
  const slot = d.slots[i];
  const now = clock(slot.start_local);
  const counts = { charging: 0, discharging: 0, idle: 0 };
  for (const id of ids) counts[activity(all[id].slots[Math.min(t, all[id].slots.length - 1)])] += 1;

  const prices = d.slots.flatMap((s) => [s.import_price_p_per_kwh, s.export_price_p_per_kwh]);
  const shown = (k: number) => k <= i;
  const rows = d.slots.map((s, k) => ({
    time: clock(s.start_local),
    import: s.import_price_p_per_kwh,
    export: s.export_price_p_per_kwh,
    actual: shown(k) ? s.soc_kwh : null,
    hindsight: shown(k) ? s.hindsight_soc_kwh : null,
    use: shown(k) ? s.load_actual_kwh : null,
    solar: shown(k) ? s.solar_actual_kwh : null,
  }));
  const hasSolar = (info[home]?.solar_kwp ?? 0) > 0;
  const useMax = Math.max(...d.slots.map((s) => Math.max(s.load_actual_kwh, s.solar_actual_kwh)));
  const sync = `player-${home}`;

  return (
    <div className="space-y-10">
      <div className="grid gap-x-10 gap-y-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <HomePanel d={d} i={i} capacity={capacity} solarKwp={info[home]?.solar_kwp ?? 0} speedMs={speedMs} />
        <div>
          <p className="text-sm font-bold">All {ids.length} homes at {now}</p>
          <p className="mb-3 text-sm text-ink-2">
            {counts.charging} charging, {counts.discharging} discharging, {counts.idle} idle. Click a home to follow it.
          </p>
          <div className="grid grid-cols-5 gap-2">
            {ids.map((id) => {
              const s = all[id].slots[Math.min(t, all[id].slots.length - 1)];
              const cap = info[id]?.battery_capacity_kwh ?? capacity;
              const a = activity(s);
              return (
                <button
                  key={id}
                  onClick={() => onHome(id)}
                  aria-pressed={id === home}
                  title={`${id}: ${s.soc_kwh.toFixed(1)} of ${cap} kWh, ${ACTIVITY_TEXT[a].toLowerCase()}${
                    (info[id]?.solar_kwp ?? 0) > 0 ? `, ${info[id].solar_kwp} kWp solar` : ""
                  }`}
                  className={`flex flex-col items-center gap-1 rounded-xl border px-1 py-2 text-xs transition-colors ${
                    id === home ? "border-ink" : "border-transparent hover:border-line"
                  }`}
                >
                  <MiniBattery share={s.soc_kwh / cap} speedMs={speedMs} />
                  <span className="tabular">
                    {id}
                    {(info[id]?.solar_kwp ?? 0) > 0 && <span style={{ color: "var(--solar)" }}> ☀</span>}
                  </span>
                  <span className="h-3 leading-3" style={{ color: "var(--plan)" }} aria-hidden>
                    {ACTIVITY_GLYPH[a]}
                  </span>
                </button>
              );
            })}
          </div>
          <p className="mt-2 text-xs text-ink-2">
            Each battery shows how full it is. ▲ charging, ▼ discharging, ☀ has solar.
          </p>
        </div>
      </div>

      <div>
        <h3 className="text-sm font-bold">Agile prices that day (p/kWh)</h3>
        <p className="text-xs text-ink-2">Known the day before, so the plan sees the whole day from the start.</p>
        <Key items={PRICE_LINES} />
        <HalfHourLines
          rows={rows}
          lines={PRICE_LINES}
          unit="p/kWh"
          syncId={sync}
          height={160}
          yMin={Math.min(0, Math.floor(Math.min(...prices)))}
          yMax={Math.ceil(Math.max(...prices))}
          now={now}
        />
      </div>
      <div>
        <h3 className="text-sm font-bold">Energy in {home}&apos;s battery (kWh, end of each half-hour)</h3>
        <Key items={SOC_LINES} />
        <HalfHourLines rows={rows} lines={SOC_LINES} unit="kWh" syncId={sync} yMax={capacity} now={now} />
      </div>
      <div>
        <h3 className="text-sm font-bold">What {home} used{hasSolar ? " and made" : ""} (kWh per half-hour)</h3>
        <Key items={hasSolar ? USE_LINES : USE_LINES.slice(0, 1)} />
        <HalfHourLines
          rows={rows}
          lines={hasSolar ? USE_LINES : USE_LINES.slice(0, 1)}
          unit="kWh"
          syncId={sync}
          height={160}
          yMax={Math.ceil(useMax * 2) / 2}
          now={now}
        />
        <DataTable
          columns={[
            { key: "time", label: "Half-hour" },
            { key: "import", label: "Import p/kWh", format: (v: number) => v.toFixed(2) },
            { key: "export", label: "Export p/kWh", format: (v: number) => v.toFixed(2) },
            { key: "use", label: "Use kWh", format: (v: number) => v.toFixed(2) },
            { key: "solar", label: "Solar kWh", format: (v: number) => v.toFixed(2) },
            { key: "soc", label: "Battery kWh", format: (v: number) => v.toFixed(2) },
            { key: "what", label: "Battery" },
          ]}
          rows={d.slots.map((s) => ({
            time: clock(s.start_local),
            import: s.import_price_p_per_kwh,
            export: s.export_price_p_per_kwh,
            use: s.load_actual_kwh,
            solar: s.solar_actual_kwh,
            soc: s.soc_kwh,
            what: ACTIVITY_TEXT[activity(s)],
          }))}
        />
      </div>
    </div>
  );
}

/** The followed home at the current half-hour: a large battery, its flows, and the bill so far. */
function HomePanel({
  d,
  i,
  capacity,
  solarKwp,
  speedMs,
}: {
  d: HomeDay;
  i: number;
  capacity: number;
  solarKwp: number;
  speedMs: number;
}) {
  const s = d.slots[i];
  const a = activity(s);
  const share = s.soc_kwh / capacity;
  const billSoFar = d.slots
    .slice(0, i + 1)
    .reduce((sum, x) => sum + (x.import_kwh * x.import_price_p_per_kwh - x.export_kwh * x.export_price_p_per_kwh) / 100, 0);
  const kw = (kwh: number) => `${(kwh / SLOT_HOURS).toFixed(1)} kW`;
  const flows = [
    { name: "Home uses", value: s.load_actual_kwh },
    ...(solarKwp > 0 ? [{ name: "Solar makes", value: s.solar_actual_kwh }] : []),
    { name: "Buys from grid", value: s.import_kwh },
    { name: "Sells to grid", value: s.export_kwh },
  ];
  return (
    <div>
      <p className="text-sm font-bold">
        {d.home_id}: {capacity} kWh battery{solarKwp > 0 ? `, ${solarKwp} kWp solar` : ", no solar"}
      </p>
      <div className="mt-4 flex items-start gap-6">
        <BigBattery share={share} hindsightShare={s.hindsight_soc_kwh / capacity} speedMs={speedMs} />
        <div className="min-w-0 flex-1 space-y-3">
          <div>
            <div className="text-xl font-bold tracking-tight" style={{ color: a === "idle" ? "var(--ink-2)" : "var(--plan)" }}>
              {ACTIVITY_GLYPH[a]} {ACTIVITY_TEXT[a]}
              {a !== "idle" && (
                <span className="tabular ml-2 text-base font-medium">
                  {kw(a === "charging" ? s.charge_kwh : s.discharge_kwh)}
                </span>
              )}
            </div>
            <div className="tabular text-sm text-ink-2">
              {s.soc_kwh.toFixed(1)} of {capacity} kWh ({Math.round(share * 100)}%)
            </div>
          </div>
          <dl className="tabular grid grid-cols-[auto_auto] gap-x-4 gap-y-0.5 text-sm">
            <dt className="text-ink-2">Import price</dt>
            <dd className="text-right">{s.import_price_p_per_kwh.toFixed(1)} p/kWh</dd>
            <dt className="text-ink-2">Export price</dt>
            <dd className="text-right">{s.export_price_p_per_kwh.toFixed(1)} p/kWh</dd>
            {flows.map((f) => (
              <div key={f.name} className="contents">
                <dt className="text-ink-2">{f.name}</dt>
                <dd className="text-right">{f.value.toFixed(2)} kWh</dd>
              </div>
            ))}
          </dl>
          <div className="border-t border-line pt-2 text-sm">
            <span className="text-ink-2">Bill so far today</span>{" "}
            <strong className="tabular">{gbp(billSoFar)}</strong>
            <div className="text-xs text-ink-2">
              Whole day {gbp(d.bill_plan_gbp)} with the battery, {gbp(d.bill_no_battery_gbp)} without.
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

const fillTransition = (speedMs: number) => ({ transition: `height ${Math.round(speedMs * 0.9)}ms linear` });

/** A tall battery: blue fill for the charge, a thin ink mark where perfect hindsight would be. */
function BigBattery({ share, hindsightShare, speedMs }: { share: number; hindsightShare: number; speedMs: number }) {
  const pct = (x: number) => `${Math.max(0, Math.min(1, x)) * 100}%`;
  return (
    <div className="flex flex-col items-center" aria-hidden>
      <div className="h-2 w-8 rounded-t-md bg-ink" />
      <div className="relative h-48 w-24 overflow-hidden rounded-2xl border-[3px] border-ink">
        <div
          className="absolute inset-x-0 bottom-0 motion-reduce:!transition-none"
          style={{ height: pct(share), background: "var(--plan)", ...fillTransition(speedMs) }}
        />
        <div
          className="absolute inset-x-0 h-0.5 bg-ink motion-reduce:!transition-none"
          style={{ bottom: pct(hindsightShare), transition: `bottom ${Math.round(speedMs * 0.9)}ms linear` }}
          title="Perfect hindsight"
        />
      </div>
      <span className="mt-1 text-[10px] text-ink-2">— hindsight</span>
    </div>
  );
}

function MiniBattery({ share, speedMs }: { share: number; speedMs: number }) {
  return (
    <div className="flex flex-col items-center" aria-hidden>
      <div className="h-1 w-3 rounded-t-sm bg-ink" />
      <div className="relative h-12 w-7 overflow-hidden rounded-md border-2 border-ink">
        <div
          className="absolute inset-x-0 bottom-0 motion-reduce:!transition-none"
          style={{ height: `${Math.max(0, Math.min(1, share)) * 100}%`, background: "var(--plan)", ...fillTransition(speedMs) }}
        />
      </div>
    </div>
  );
}
