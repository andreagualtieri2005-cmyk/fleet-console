"use client";

/** Charts (Recharts). One axis per chart; colours by meaning (see globals.css). */

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ReactNode } from "react";
import { gbp } from "@/lib/format";

const tick = { fill: "var(--ink-2)", fontSize: 11 };
const axis = { stroke: "var(--axis)" };
/** Axis money: "£9" on whole pounds, "£0.50" otherwise. */
const axisGbp = (v: number) => (Number.isInteger(v) ? `£${v}` : gbp(v));
const grid = <CartesianGrid stroke="var(--grid)" vertical={false} />;
/** Half-hour charts label every 6 hours: every 3 hours overlapped at phone width. */
const HALF_HOUR_TICKS = ["00:00", "06:00", "12:00", "18:00"];

function TooltipBox({ title, rows }: { title: ReactNode; rows: { name: string; value: string; color?: string }[] }) {
  return (
    <div className="border border-ink bg-page px-3 py-2 text-sm">
      <div className="mb-1 font-semibold">{title}</div>
      {rows.map((r) => (
        <div key={r.name} className="tabular flex items-center justify-between gap-4">
          <span className="flex items-center gap-1.5 text-ink-2">
            {r.color && <span className="inline-block h-2 w-2" style={{ background: r.color }} />}
            {r.name}
          </span>
          <span>{r.value}</span>
        </div>
      ))}
    </div>
  );
}

export type SplitRow = { key: string; label: string; saving: number; regret: number };

/** Stacked bars: saving (blue) and regret (pale blue) add up to what perfect hindsight would save.
 *  Clicking a bar calls `onSelect` with its key; `selected` stays highlighted. */
export function SavingRegretBars({
  rows,
  height = 260,
  onSelect,
  selected,
  tooltipTitle,
}: {
  rows: SplitRow[];
  height?: number;
  onSelect?: (key: string) => void;
  selected?: string | null;
  tooltipTitle?: (row: SplitRow) => ReactNode;
}) {
  const dim = (key: string) => (selected && key !== selected ? 0.35 : 1);
  const click = onSelect ? (_: unknown, i: number) => onSelect(rows[i].key) : undefined;
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={rows} barCategoryGap={rows.length > 60 ? 0 : "20%"} margin={{ left: 8, right: 8 }}>
        {grid}
        <XAxis dataKey="label" tick={tick} {...axis} minTickGap={24} />
        <YAxis tick={tick} {...axis} tickFormatter={axisGbp} width={64} />
        <ReferenceLine y={0} stroke="var(--axis)" />
        <Tooltip
          cursor={{ fill: "var(--grid)", opacity: 0.6 }}
          content={({ active, payload }) => {
            if (!active || !payload?.length) return null;
            const row = payload[0].payload as SplitRow;
            return (
              <TooltipBox
                title={tooltipTitle ? tooltipTitle(row) : row.label}
                rows={[
                  { name: "Saved", value: gbp(row.saving), color: "var(--plan)" },
                  { name: "Could also have saved", value: gbp(row.regret), color: "var(--regret)" },
                  { name: "Perfect hindsight saved", value: gbp(row.saving + row.regret) },
                ]}
              />
            );
          }}
        />
        <Bar dataKey="saving" stackId="a" fill="var(--plan)" isAnimationActive={false} onClick={click} cursor={onSelect ? "pointer" : undefined}>
          {rows.map((r) => (
            <Cell key={r.key} fillOpacity={dim(r.key)} />
          ))}
        </Bar>
        <Bar
          dataKey="regret"
          stackId="a"
          isAnimationActive={false}
          fill="var(--regret)"
          onClick={click}
          cursor={onSelect ? "pointer" : undefined}
        >
          {rows.map((r) => (
            <Cell key={r.key} fillOpacity={dim(r.key)} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export type RunningRow = { date: string } & Record<string, number | string>;

/** First day of each month, for the running-bills x-axis ("2025-01-01" → ticks labelled "Jan"). */
const monthTicks = (rows: RunningRow[]) => rows.map((r) => r.date).filter((d) => d.endsWith("-01"));
/** A running total this little below £0 is drawn on a £0 axis. */
const RUNNING_AXIS_SLACK_GBP = 100;
const MONTHS_SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** Running totals over the year's days, one line per bill. */
export function RunningBills({
  rows,
  lines,
  height = 300,
}: {
  rows: RunningRow[];
  lines: LineSpec[];
  height?: number;
}) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={rows} margin={{ left: 8, right: 8 }}>
        {grid}
        <XAxis
          dataKey="date"
          tick={tick}
          {...axis}
          ticks={monthTicks(rows)}
          interval={0}
          tickFormatter={(d: string) => MONTHS_SHORT[Number(d.slice(5, 7)) - 1]}
        />
        <YAxis
          tick={tick}
          {...axis}
          // Start at £0 unless a bill really goes below it (day 1 can sit a few pence under, from solar export).
          domain={[(min: number) => (min > -RUNNING_AXIS_SLACK_GBP ? 0 : min), "auto"]}
          allowDataOverflow
          tickFormatter={(v: number) => `£${Math.round(v).toLocaleString("en-GB")}`}
          width={64}
        />
        <Tooltip
          cursor={{ stroke: "var(--axis)" }}
          content={({ active, payload }) => {
            if (!active || !payload?.length) return null;
            const r = payload[0].payload as RunningRow;
            const v = (k: string) => Number(r[k]);
            return (
              <TooltipBox
                title={`By ${new Date(`${r.date}T12:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" })}`}
                rows={[
                  ...lines.map((l) => ({ name: l.name, value: gbp(v(l.key)), color: l.color })),
                  { name: "Saved so far", value: gbp(v("noBattery") - v("plan")) },
                ]}
              />
            );
          }}
        />
        {lines.map((l) => (
          <Line
            key={l.key}
            dataKey={l.key}
            name={l.name}
            stroke={l.color}
            strokeWidth={2}
            strokeDasharray={l.dashed ? "5 4" : undefined}
            dot={false}
            isAnimationActive={false}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

export type LineSpec = { key: string; name: string; color: string; dashed?: boolean; step?: boolean };

/** Lines over the day's half-hours; charts with the same `syncId` share the hover.
 *  A null value is not drawn yet (the day player draws the lines up to its clock, marked by `now`). */
export function HalfHourLines({
  rows,
  lines,
  unit,
  syncId,
  height = 200,
  yMin,
  yMax,
  now,
}: {
  rows: Record<string, number | string | null>[];
  lines: LineSpec[];
  unit: string;
  syncId: string;
  height?: number;
  /** Fixed top of the y-axis, so side-by-side charts share a scale. */
  yMax?: number;
  /** Fixed bottom of the y-axis (default 0 when `yMax` is set), e.g. for negative prices. */
  yMin?: number;
  /** The half-hour ("HH:MM") to mark with a vertical line. */
  now?: string;
}) {
  const fmt = (v: number | null) => (v === null ? "–" : `${v.toFixed(unit === "p/kWh" ? 1 : 2)} ${unit}`);
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={rows} syncId={syncId} margin={{ left: 8, right: 8 }}>
        {grid}
        <XAxis dataKey="time" tick={tick} {...axis} ticks={HALF_HOUR_TICKS} interval={0} />
        <YAxis
          tick={tick}
          {...axis}
          width={64}
          tickFormatter={(v) => `${v}`}
          unit={` ${unit === "p/kWh" ? "p" : "kWh"}`}
          domain={yMax === undefined && yMin === undefined ? undefined : [yMin ?? 0, yMax ?? "auto"]}
          allowDataOverflow={false}
        />
        <Tooltip
          cursor={{ stroke: "var(--axis)" }}
          content={({ active, payload, label }) =>
            active && payload?.length ? (
              <TooltipBox
                title={label}
                rows={lines.map((l) => ({
                  name: l.name,
                  value: fmt((payload[0].payload as Record<string, number | null>)[l.key] ?? null),
                  color: l.color,
                }))}
              />
            ) : null
          }
        />
        {now && <ReferenceLine x={now} stroke="var(--ink)" strokeWidth={1} />}
        {yMin !== undefined && yMin < 0 && <ReferenceLine y={0} stroke="var(--axis)" />}
        {lines.map((l) => (
          <Line
            key={l.key}
            dataKey={l.key}
            name={l.name}
            stroke={l.color}
            strokeWidth={2}
            strokeDasharray={l.dashed ? "5 4" : undefined}
            dot={false}
            type={l.step ? "stepAfter" : "linear"}
            isAnimationActive={false}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}
