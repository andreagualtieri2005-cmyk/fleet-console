"use client";

/** "Watch a day": one sample day played half-hour by half-hour for one home of a scenario, picked
 *  with a toggle: its battery (what it uses, makes, buys and sells) beside the price, battery and
 *  use charts, which draw themselves up to the clock. The time is shared, so switching scenario,
 *  day or home keeps the same half-hour on screen. */

import { useEffect, useState } from "react";
import { runData, type Home, type HomeDay, type ScenarioRun, type Slot, type StaticIndex } from "@/api/client";
import { HalfHourLines, type LineSpec } from "@/components/charts";
import { sampleDayName } from "@/components/Explorer";
import { DataTable, Key, Show, segment } from "@/components/ui";
import { clock, gbp } from "@/lib/format";
import { splitFlows, type Flows } from "@/lib/flows";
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
                  <Day all={all} info={info} ids={ids} home={current} t={t} speedMs={speedMs} running={running} onHome={onHome} />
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
  running,
  onHome,
}: {
  all: Record<string, HomeDay>;
  info: Record<string, Home>;
  ids: string[];
  home: string;
  t: number;
  speedMs: number;
  running: boolean;
  onHome: (home: string) => void;
}) {
  const d = all[home];
  const capacity = info[home]?.battery_capacity_kwh ?? Math.max(...d.slots.map((s) => s.soc_kwh));
  const i = Math.min(t, d.slots.length - 1);
  const slot = d.slots[i];
  const now = clock(slot.start_local);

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
    <div className="space-y-6">
      <fieldset>
        <legend className="mb-1 text-sm text-ink-2">Home to follow (☀ has solar)</legend>
        <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Home to follow">
          {ids.map((id) => {
            const kwp = info[id]?.solar_kwp ?? 0;
            return (
              <button
                key={id}
                role="radio"
                aria-checked={id === home}
                title={`${id}: ${info[id]?.battery_capacity_kwh ?? "?"} kWh battery${kwp > 0 ? `, ${kwp} kWp solar` : ", no solar"}`}
                onClick={() => onHome(id)}
                className={segment(id === home)}
              >
                <span className="tabular">{id}</span>
                {kwp > 0 && <span style={{ color: id === home ? undefined : "var(--solar)" }}> ☀</span>}
              </button>
            );
          })}
        </div>
      </fieldset>

      <div className="grid gap-x-10 gap-y-8 border-t border-line pt-6 lg:grid-cols-[22rem_minmax(0,1fr)]">
        <div className="lg:sticky lg:top-4 lg:self-start">
          <HomePanel d={d} i={i} capacity={capacity} solarKwp={info[home]?.solar_kwp ?? 0} speedMs={speedMs} running={running} />
        </div>
        <div className="min-w-0 space-y-6">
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
            <HalfHourLines rows={rows} lines={SOC_LINES} unit="kWh" syncId={sync} height={170} yMax={capacity} now={now} />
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
  running,
}: {
  d: HomeDay;
  i: number;
  capacity: number;
  solarKwp: number;
  speedMs: number;
  running: boolean;
}) {
  const s = d.slots[i];
  const a = activity(s);
  const share = s.soc_kwh / capacity;
  const billSoFar = d.slots
    .slice(0, i + 1)
    .reduce((sum, x) => sum + (x.import_kwh * x.import_price_p_per_kwh - x.export_kwh * x.export_price_p_per_kwh) / 100, 0);
  const kw = (kwh: number) => `${(kwh / SLOT_HOURS).toFixed(1)} kW`;
  const f = splitFlows(s);
  const parts =
    a === "charging"
      ? [
          { kwh: f.solarToBattery, text: "from solar" },
          { kwh: f.gridToBattery, text: "from the grid" },
        ]
      : a === "discharging"
        ? [
            { kwh: f.batteryToHome, text: "to the home" },
            { kwh: f.batteryToGrid, text: "sold to the grid" },
          ]
        : [];
  const scale = Math.max(...d.slots.flatMap((x) => Object.values(splitFlows(x))), FLOW_MIN_SCALE_KWH);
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
            {parts.some((p) => p.kwh > 0) && (
              <div className="tabular text-sm font-medium" style={{ color: "var(--plan)" }}>
                {parts
                  .filter((p) => p.kwh > 0)
                  .map((p) => `${kw(p.kwh)} ${p.text}`)
                  .join(", ")}
              </div>
            )}
            <div className="tabular text-sm text-ink-2">
              {s.soc_kwh.toFixed(1)} of {capacity} kWh ({Math.round(share * 100)}%)
            </div>
          </div>
          <dl className="tabular grid grid-cols-[auto_auto] gap-x-4 gap-y-0.5 text-sm">
            <dt className="text-ink-2">Import price</dt>
            <dd className="text-right">{s.import_price_p_per_kwh.toFixed(1)} p/kWh</dd>
            <dt className="text-ink-2">Export price</dt>
            <dd className="text-right">{s.export_price_p_per_kwh.toFixed(1)} p/kWh</dd>
          </dl>
        </div>
      </div>
      <FlowDiagram
        flows={f}
        solarKwh={s.solar_actual_kwh - s.curtailed_kwh}
        hasSolar={solarKwp > 0}
        useKwh={s.load_actual_kwh}
        importKwh={s.import_kwh}
        exportKwh={s.export_kwh}
        socKwh={s.soc_kwh}
        share={share}
        scale={scale}
        running={running}
      />
      <div className="mt-4 border-t border-line pt-2 text-sm">
        <span className="text-ink-2">Bill so far today</span>{" "}
        <strong className="tabular">{gbp(billSoFar)}</strong>
        <div className="text-xs text-ink-2">
          Whole day {gbp(d.bill_plan_gbp)} with the battery, {gbp(d.bill_no_battery_gbp)} without.
        </div>
      </div>
    </div>
  );
}

type Point = [number, number];

/** Node boxes of the flow diagram (viewBox 320 x 200): solar and home on top, grid and battery below. */
const BOX = { w: 92, h: 46 };
const NODES = {
  solar: { x: 6, y: 6 },
  home: { x: 222, y: 6 },
  grid: { x: 6, y: 148 },
  battery: { x: 222, y: 148 },
} as const;
const SOURCE_COLOR = { solar: "var(--solar)", grid: "var(--ink)", battery: "var(--plan)" } as const;
/** Flows are drawn at most this thick (px in the viewBox); the scale is the day's largest flow. */
const FLOW_MAX_WIDTH = 9;
const FLOW_MIN_WIDTH = 2;
/** The day's largest flow, but at least this, so a quiet day's trickles stay thin. */
const FLOW_MIN_SCALE_KWH = 0.25;
/** Distance of a flow's kWh label from its line. */
const FLOW_LABEL_OFFSET = 11;
/** Smallest arrowhead (px in the viewBox). */
const ARROW_MIN_SIZE = 9;

/** Solar, grid, home and battery as four boxes, with an arrow for each flow this half-hour: thickness
 *  follows the energy, colour the source (amber solar, ink grid, blue battery). */
function FlowDiagram({
  flows,
  solarKwh,
  hasSolar,
  useKwh,
  importKwh,
  exportKwh,
  socKwh,
  share,
  scale,
  running,
}: {
  flows: Flows;
  solarKwh: number;
  hasSolar: boolean;
  useKwh: number;
  importKwh: number;
  exportKwh: number;
  socKwh: number;
  share: number;
  scale: number;
  running: boolean;
}) {
  const { w, h } = BOX;
  const mid = (n: keyof typeof NODES): Point => [NODES[n].x + w / 2, NODES[n].y + h / 2];
  const batteryOut = flows.batteryToGrid > 0;
  // [key, from, to, start, end, kWh, source]; the grid-battery pair is one line, drawn the way energy moves.
  const edges: [string, Point, Point, number, keyof typeof SOURCE_COLOR, string][] = [
    ["solarToHome", [NODES.solar.x + w, mid("solar")[1]], [NODES.home.x, mid("home")[1]], flows.solarToHome, "solar", "Solar to home"],
    ["solarToGrid", [mid("solar")[0], NODES.solar.y + h], [mid("grid")[0], NODES.grid.y], flows.solarToGrid, "solar", "Solar to grid"],
    ["solarToBattery", [NODES.solar.x + w, NODES.solar.y + h], [NODES.battery.x, NODES.battery.y], flows.solarToBattery, "solar", "Solar to battery"],
    ["gridToHome", [NODES.grid.x + w, NODES.grid.y], [NODES.home.x, NODES.home.y + h], flows.gridToHome, "grid", "Grid to home"],
    batteryOut
      ? ["batteryToGrid", [NODES.battery.x, mid("battery")[1]], [NODES.grid.x + w, mid("grid")[1]], flows.batteryToGrid, "battery", "Battery to grid"]
      : ["gridToBattery", [NODES.grid.x + w, mid("grid")[1]], [NODES.battery.x, mid("battery")[1]], flows.gridToBattery, "grid", "Grid to battery"],
    ["batteryToHome", [mid("battery")[0], NODES.battery.y], [mid("home")[0], NODES.home.y + h], flows.batteryToHome, "battery", "Battery to home"],
  ];
  const active = edges.filter((e) => e[3] > 0);
  const label = active.length
    ? active.map((e) => `${e[5]} ${e[3].toFixed(2)} kWh`).join(", ")
    : "No energy moving this half-hour";
  const nodes: { key: keyof typeof NODES; name: string; value: string; dim?: boolean }[] = [
    { key: "solar", name: "Solar", value: hasSolar ? `${solarKwh.toFixed(2)} kWh` : "no panels", dim: !hasSolar },
    { key: "home", name: "Home", value: `uses ${useKwh.toFixed(2)} kWh` },
    {
      key: "grid",
      name: "Grid",
      value: importKwh > 0 ? `buys ${importKwh.toFixed(2)}` : exportKwh > 0 ? `sells ${exportKwh.toFixed(2)}` : "–",
    },
    { key: "battery", name: "Battery", value: `${socKwh.toFixed(1)} kWh, ${Math.round(share * 100)}%` },
  ];
  return (
    <div className="mt-5">
      <p className="mb-1 text-xs text-ink-2">Energy this half-hour (kWh)</p>
      <svg viewBox="0 0 320 200" className="w-full max-w-sm" role="img" aria-label={label}>
        {edges.map(([key, from, to, kwh, source]) => {
          const on = kwh > 0;
          const width = FLOW_MIN_WIDTH + (FLOW_MAX_WIDTH - FLOW_MIN_WIDTH) * Math.min(1, kwh / scale);
          // Each arrowhead is sized to its line, so it stays visible on the thickest flows.
          const head = Math.max(ARROW_MIN_SIZE, width * 2.2);
          return (
            <g key={key}>
              {on && (
                <defs>
                  <marker
                    id={`arrow-${key}`}
                    viewBox="0 0 10 10"
                    refX="9"
                    refY="5"
                    markerWidth={head}
                    markerHeight={head}
                    markerUnits="userSpaceOnUse"
                    orient="auto"
                  >
                    <path d="M0,0 L10,5 L0,10 z" fill={SOURCE_COLOR[source]} />
                  </marker>
                </defs>
              )}
              <line
                x1={from[0]}
                y1={from[1]}
                x2={to[0]}
                y2={to[1]}
                stroke={on ? SOURCE_COLOR[source] : "var(--grid)"}
                strokeWidth={on ? width : 1.5}
                strokeLinecap="butt"
                markerEnd={on ? `url(#arrow-${key})` : undefined}
                className={on && running ? "flow-dash" : undefined}
              />
            </g>
          );
        })}
        {active.map(([key, from, to, kwh]) => {
          // Labels sit 35% along each arrow (the diagonals' labels then miss each other), beside the line.
          const [dx, dy] = [to[0] - from[0], to[1] - from[1]];
          const len = Math.hypot(dx, dy);
          const side = FLOW_LABEL_OFFSET * (dx < 0 || (dx === 0 && dy > 0) ? 1 : -1);
          const shiftX = (-dy / len) * side;
          const x = from[0] + dx * 0.35 + shiftX;
          const y = from[1] + dy * 0.35 + (dx / len) * side;
          // Beside a vertical line, anchor the text's near edge so it never reaches the line.
          const anchor = dx === 0 ? (shiftX < 0 ? "end" : "start") : "middle";
          return (
            <text
              key={`${key}-label`}
              x={x}
              y={y}
              dy="0.35em"
              textAnchor={anchor}
              className="tabular"
              fontSize="11"
              fontWeight="600"
              fill="var(--ink)"
              stroke="var(--page)"
              strokeWidth="4"
              paintOrder="stroke"
            >
              {kwh.toFixed(2)}
            </text>
          );
        })}
        {nodes.map((n) => (
          <g key={n.key} opacity={n.dim ? 0.45 : 1}>
            <rect x={NODES[n.key].x} y={NODES[n.key].y} width={w} height={h} rx="12" fill="var(--page)" stroke="var(--ink)" strokeWidth="1.5" />
            <text x={mid(n.key)[0]} y={NODES[n.key].y + 19} textAnchor="middle" fontSize="12" fontWeight="700" fill="var(--ink)">
              {n.name}
            </text>
            <text x={mid(n.key)[0]} y={NODES[n.key].y + 35} textAnchor="middle" fontSize="10.5" fill="var(--ink-2)" className="tabular">
              {n.value}
            </text>
          </g>
        ))}
      </svg>
      <p className="text-xs text-ink-2">
        Arrow colour shows where the energy comes from: <span style={{ color: "var(--solar)" }}>■</span> solar,{" "}
        <span style={{ color: "var(--ink)" }}>■</span> grid, <span style={{ color: "var(--plan)" }}>■</span> battery.
      </p>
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
