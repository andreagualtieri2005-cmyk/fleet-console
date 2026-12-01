"use client";

/** Results page: the full-year headline run in a few numbers, the year's three bills, the months,
 *  what we learned (with the cross-fleet test folded underneath), and where to go next. */

import Link from "next/link";
import type { ReactNode } from "react";
import {
  index,
  runData,
  type FleetComparison,
  type GroupTotals,
  type MonthTotals,
  type RunSummary,
  type StaticIndex,
} from "@/api/client";
import { RangeDots, SavingRegretBars } from "@/components/charts";
import { DataTable, Key, Show } from "@/components/ui";
import { gbp, monthName, pct, points, setupName } from "@/lib/format";
import { useApi } from "@/lib/useApi";

const DAYS_PER_MONTH = 365.25 / 12;
/** The part of a bill that is paid either way: a quiet grey, so saving and regret stand out. */
const BAR_GREY = "color-mix(in oklab, var(--neutral) 50%, var(--surface))";
/** The setups the takeaways quote (labels as written by the engine). */
const BEST_SETUP = "replan every 2 h, 8 wk";
const SHORT_WINDOW = "follow_plan, 1 wk";
const LONG_WINDOW = "follow_plan, 8 wk";

export function Headline() {
  const loaded = useApi("index", index);
  return <Show loaded={loaded}>{(idx) => <Results idx={idx} />}</Show>;
}

/** A page section: small label, title, optional lead, then content. No box, just space. */
function Section({ label, title, lead, children }: { label: string; title: string; lead?: ReactNode; children: ReactNode }) {
  return (
    <section className="border-t border-line pt-10">
      <p className="text-xs font-semibold uppercase tracking-wider text-accent">{label}</p>
      <h2 className="mt-1 text-2xl font-semibold">{title}</h2>
      {lead && <p className="mt-2 max-w-3xl text-ink-2">{lead}</p>}
      <div className="mt-6">{children}</div>
    </section>
  );
}

function Results({ idx }: { idx: StaticIndex }) {
  const run = idx.headline.run;
  const api = runData(run.id);
  const summary = useApi(`${run.id}/summary`, api.summary);
  const months = useApi(`${run.id}/months`, api.months);
  const baselineId = idx.headline.baseline?.id ?? null;
  const baseline = useApi(baselineId, () => runData(baselineId!).summary());

  return (
    <Show loaded={summary}>
      {(s) => {
        const fleet = s.groups[0];
        const perHomeMonth = fleet.saving_gbp / fleet.homes / (run.days / DAYS_PER_MONTH);
        return (
          <div className="space-y-12">
            <Hero fleet={fleet} perHomeMonth={perHomeMonth} start={run.start_date} />
            <HowItWorks />

            <Section
              label="The year"
              title="Three bills for the same homes"
              lead={
                <>
                  {fleet.homes} homes together, energy only (no standing charge), {setupName(run.label)}.{" "}
                  <strong className="text-ink">Regret</strong> is the gap between our plan and perfect hindsight: what
                  forecast errors cost.
                </>
              }
            >
              <ThreeBills bills={fleet} />
              <details className="mt-6 text-sm">
                <summary className="cursor-pointer text-ink-2 hover:text-ink">Details: solar and the simplest setup</summary>
                <ul className="mt-3 space-y-2">
                  {s.groups.slice(1).map((g) => (
                    <li key={g.group}>
                      <span className="font-semibold">{g.label}</span> ({g.homes} homes): saved {gbp(g.saving_gbp)}, regret{" "}
                      {pct(g.regret_share)} of the possible saving.
                    </li>
                  ))}
                  <Show loaded={baseline}>
                    {(b) => <BaselineLine baseline={b} fleet={fleet} />}
                  </Show>
                </ul>
              </details>
            </Section>

            <Section
              label="Seasons"
              title="Month by month, per home"
              lead="What one home saved each month, and what it missed against perfect hindsight. A battery on Agile is paid by price swings, not by the season alone."
            >
              <Show loaded={months}>{(m) => <Months months={m} homes={fleet.homes} />}</Show>
            </Section>

            <Section
              label="Findings"
              title="What we learned"
              lead="Tested on 5 made-up fleets of 20 homes each, full year 2025, so a finding does not hang on one set of households."
            >
              <Show loaded={months}>
                {(m) => <Takeaways months={m} fleet={fleet} homes={fleet.homes} comparison={idx.comparison} />}
              </Show>
              {idx.comparison && (
                <details className="mt-6">
                  <summary className="cursor-pointer text-sm text-ink-2 hover:text-ink">
                    The test across fleets: every setup, best to worst fleet
                  </summary>
                  <div className="mt-4">
                    <Comparison fleets={idx.comparison} />
                  </div>
                </details>
              )}
            </Section>

            <Next runId={run.id} />
          </div>
        );
      }}
    </Show>
  );
}

function Hero({ fleet, perHomeMonth, start }: { fleet: GroupTotals; perHomeMonth: number; start: string }) {
  const captured = fleet.regret_share === null ? null : 1 - fleet.regret_share;
  return (
    <header className="pt-4">
      <p className="text-sm text-ink-2">
        {fleet.homes} simulated London homes · {start.slice(0, 4)} · real Octopus Agile prices and weather
      </p>
      <h1 className="mt-2 max-w-3xl text-2xl font-semibold leading-snug sm:text-3xl">
        What a home battery earns on Agile, and what imperfect forecasts cost it.
      </h1>
      <div className="mt-8 grid max-w-3xl gap-8 sm:grid-cols-2">
        <div>
          <p className="tabular text-6xl font-semibold tracking-tight" style={{ color: "var(--plan)" }}>
            £{Math.round(perHomeMonth)}
          </p>
          <p className="mt-2 text-ink-2">saved per home, per month</p>
        </div>
        <div>
          <p className="tabular text-6xl font-semibold tracking-tight">{pct(captured, 0)}</p>
          <p className="mt-2 text-ink-2">of what perfect foresight would have saved</p>
        </div>
      </div>
      <p className="mt-8">
        <Link
          href="/scenarios"
          className="inline-block rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-surface hover:opacity-90"
        >
          Try other batteries, solar and setups →
        </Link>
      </p>
    </header>
  );
}

const STEPS = [
  { title: "Forecast", text: "Each home's use and solar for tomorrow, from past weeks and a weather forecast." },
  { title: "Plan", text: "An optimiser schedules the battery's 48 half-hours against tomorrow's Agile prices." },
  { title: "Meet the real day", text: "The plan runs against real use and sun, re-planning every 2 hours." },
  { title: "Score", text: "Three bills: no battery, our plan, and the best plan with perfect hindsight." },
];

function HowItWorks() {
  return (
    <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {STEPS.map((s, i) => (
        <li key={s.title} className="rounded-xl bg-surface p-4">
          <p className="text-sm font-semibold">
            <span className="tabular mr-2 text-accent">{i + 1}</span>
            {s.title}
          </p>
          <p className="mt-1 text-sm text-ink-2">{s.text}</p>
        </li>
      ))}
    </ol>
  );
}

/** Three bars on one scale: the plan's gap to "no battery" is the saving, hindsight's gap to the
 *  plan is the regret. Labels sit beside the bars, values in text inks. */
function ThreeBills({ bills }: { bills: GroupTotals }) {
  const max = Math.max(bills.bill_no_battery_gbp, bills.bill_plan_gbp, bills.bill_hindsight_gbp, 1);
  const w = (v: number) => `${(Math.max(0, v) / max) * 100}%`;
  const rows = [
    {
      name: "No battery",
      value: bills.bill_no_battery_gbp,
      segments: [{ width: w(bills.bill_no_battery_gbp), color: BAR_GREY }],
      note: null,
    },
    {
      name: "Our plan",
      value: bills.bill_plan_gbp,
      segments: [
        { width: w(bills.bill_plan_gbp), color: BAR_GREY },
        { width: w(bills.saving_gbp), color: "var(--plan)" },
      ],
      note: (
        <>
          <Swatch color="var(--plan)" /> saved <strong>{gbp(bills.saving_gbp)}</strong>
        </>
      ),
    },
    {
      name: "Perfect hindsight",
      value: bills.bill_hindsight_gbp,
      segments: [
        { width: w(bills.bill_hindsight_gbp), color: BAR_GREY },
        { width: w(bills.regret_gbp), color: "var(--hindsight)" },
      ],
      note: (
        <>
          <Swatch color="var(--hindsight)" /> regret <strong>{gbp(bills.regret_gbp)}</strong>
          <span className="text-ink-2"> ({pct(bills.regret_share)} of the possible saving)</span>
        </>
      ),
    },
  ];
  return (
    <div>
      <div className="space-y-5">
        {rows.map((r) => (
          <div key={r.name} className="grid items-center gap-x-4 gap-y-1 sm:grid-cols-[9rem_1fr]">
            <div>
              <div className="text-sm text-ink-2">{r.name}</div>
              <div className="tabular text-xl font-semibold">{gbp(r.value)}</div>
            </div>
            <div>
              <div className="flex h-4 gap-0.5" aria-hidden>
                {r.segments.map((seg, i) => (
                  <div
                    key={i}
                    style={{ width: seg.width, background: seg.color }}
                    className={`${i === 0 ? "rounded-l" : ""} ${i === r.segments.length - 1 ? "rounded-r" : ""}`}
                  />
                ))}
              </div>
              {r.note && <p className="mt-1.5 text-sm">{r.note}</p>}
            </div>
          </div>
        ))}
      </div>
      <DataTable
        columns={[
          { key: "name", label: "Bill" },
          { key: "value", label: "Amount", format: gbp },
        ]}
        rows={[
          ...rows.map((r) => ({ name: r.name, value: r.value })),
          { name: "Saved (no battery − our plan)", value: bills.saving_gbp },
          { name: "Regret (our plan − hindsight)", value: bills.regret_gbp },
        ]}
      />
    </div>
  );
}

function Swatch({ color }: { color: string }) {
  return <span className="mr-1 inline-block h-2.5 w-2.5 rounded-sm align-baseline" style={{ background: color }} />;
}

function BaselineLine({ baseline, fleet }: { baseline: RunSummary; fleet: GroupTotals }) {
  const b = baseline.groups[0];
  return (
    <li>
      The simplest setup ({setupName(baseline.run.label)}) on the same homes saved {gbp(b.saving_gbp)} with regret{" "}
      {pct(b.regret_share)}: this setup saves {gbp(fleet.saving_gbp - b.saving_gbp)} more.
    </li>
  );
}

function Months({ months, homes }: { months: MonthTotals[]; homes: number }) {
  const rows = months.map((x) => ({
    key: String(x.month),
    label: monthName(x.month),
    saving: x.saving_gbp / homes,
    regret: x.regret_gbp / homes,
  }));
  const best = rows.reduce((a, r) => (r.saving > a.saving ? r : a), rows[0]);
  return (
    <>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <Key
          items={[
            { name: "Saved", color: "var(--plan)", block: true },
            { name: "Regret", color: "var(--hindsight)", block: true },
          ]}
        />
        {best?.label === "Jan" && (
          <p className="text-sm text-ink-2">
            <strong className="text-ink">Jan:</strong> a cold, still spell pushed evening prices to the ~100p cap.
          </p>
        )}
      </div>
      <SavingRegretBars rows={rows} height={240} />
      <DataTable
        columns={[
          { key: "label", label: "Month" },
          { key: "saving", label: "Saved per home", format: gbp },
          { key: "regret", label: "Regret per home", format: gbp },
        ]}
        rows={rows}
      />
    </>
  );
}

function Takeaways({
  months,
  fleet,
  homes,
  comparison,
}: {
  months: MonthTotals[];
  fleet: GroupTotals;
  homes: number;
  comparison: FleetComparison | null;
}) {
  const best = months.reduce((a, m) => (m.saving_gbp > a.saving_gbp ? m : a), months[0]);
  const diff = (setup: string) => comparison?.differences.find((d) => d.setup === setup);
  const shortW = diff(SHORT_WINDOW);
  const longW = diff(LONG_WINDOW);
  const bestSetup = diff(BEST_SETUP);
  const baseline = comparison ? setupName(comparison.baseline) : "";
  const cards: { figure: string; title: string; text: string }[] = [
    {
      figure: `£${Math.round(best.saving_gbp / homes)}`,
      title: `per home in ${monthName(best.month)}, the best month`,
      text: "The battery pays all year; it earns most when the gap between cheap night and expensive evening prices is widest.",
    },
    {
      figure: pct(fleet.regret_share, 0),
      title: "of the possible saving lost to forecast errors",
      text: "The costliest days are evening surprises: more use, or use at a different time, than forecast, right at the price peak.",
    },
  ];
  if (shortW && longW) {
    cards.push({
      figure: points(shortW.regret_share_mean),
      title: "regret with 1 week of history instead of 4",
      text: `8 weeks is slightly better still (${points(longW.regret_share_mean)}, better in ${longW.fleets_lower_regret} of ${longW.fleets} fleets). Use at least 4 weeks.`,
    });
  }
  if (bestSetup) {
    cards.push({
      figure: points(bestSetup.regret_share_mean),
      title: "regret: re-plan every 2 h on 8 weeks of history",
      text: `The best setup we tried, better than ${baseline} in ${bestSetup.fleets_lower_regret} of ${bestSetup.fleets} fleets (${bestSetup.saving_mean_gbp >= 0 ? "+" : "−"}£${Math.round(Math.abs(bestSetup.saving_mean_gbp))} per fleet per year).`,
    });
  }
  return (
    <ul className="grid gap-4 sm:grid-cols-2">
      {cards.map((c) => (
        <li key={c.title} className="rounded-xl bg-surface p-5">
          <p className="tabular text-3xl font-semibold tracking-tight">{c.figure}</p>
          <p className="mt-1 font-semibold">{c.title}</p>
          <p className="mt-2 text-sm text-ink-2">{c.text}</p>
        </li>
      ))}
    </ul>
  );
}

function Comparison({ fleets }: { fleets: FleetComparison }) {
  const bySetup = new Map<string, number[]>();
  for (const r of fleets.results) bySetup.set(r.setup, [...(bySetup.get(r.setup) ?? []), r.regret_share]);
  const rows = [...bySetup.entries()]
    .map(([setup, shares]) => ({
      name: setupName(setup),
      mean: shares.reduce((a, b) => a + b, 0) / shares.length,
      low: Math.min(...shares),
      high: Math.max(...shares),
      baseline: setup === fleets.baseline,
    }))
    .sort((a, b) => b.mean - a.mean);
  const diffs = [...fleets.differences].sort((a, b) => a.regret_share_mean - b.regret_share_mean);
  return (
    <>
      <p className="mb-2 text-sm text-ink-2">
        Regret as a share of the possible saving. Dot: average over {fleets.seeds.length} fleets; line: best to worst
        fleet. Lower is better. Grey: the baseline, {setupName(fleets.baseline)}.
      </p>
      <RangeDots rows={rows} format={(v) => pct(v)} />
      <div className="mt-4 overflow-x-auto">
        <table className="tabular w-full text-right text-sm">
          <thead className="text-ink-2">
            <tr>
              <th className="px-2 py-1 text-left font-normal">Compared with the baseline</th>
              <th className="px-2 py-1 font-normal">Regret</th>
              <th className="px-2 py-1 font-normal">Saving per fleet</th>
              <th className="px-2 py-1 font-normal">Fleets better</th>
            </tr>
          </thead>
          <tbody>
            {diffs.map((d) => (
              <tr key={d.setup} className="border-t border-line">
                <td className="px-2 py-1.5 text-left">{setupName(d.setup)}</td>
                <td className={`px-2 py-1.5 ${d.regret_share_mean < 0 ? "text-good" : "text-bad"}`}>
                  {points(d.regret_share_mean)}
                </td>
                <td className="px-2 py-1.5">
                  {d.saving_mean_gbp >= 0 ? "+" : "−"}
                  {gbp(Math.abs(d.saving_mean_gbp))}
                </td>
                <td className="px-2 py-1.5">
                  {d.fleets_lower_regret} of {d.fleets}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function Next({ runId }: { runId: string }) {
  const links = [
    {
      href: `/explore?run=${encodeURIComponent(runId)}`,
      title: "Explore the year",
      text: "Any day, any home, down to its 48 half-hours: prices, battery, use and solar.",
    },
    {
      href: "/scenarios",
      title: "Compare scenarios",
      text: "Same homes with other battery sizes, more or less solar, and either planning setup.",
    },
  ];
  return (
    <nav className="grid gap-4 border-t border-line pt-10 sm:grid-cols-2" aria-label="Next">
      {links.map((l) => (
        <Link key={l.href} href={l.href} className="group rounded-xl bg-surface p-5 hover:ring-1 hover:ring-[var(--accent)]">
          <p className="font-semibold text-accent">{l.title} →</p>
          <p className="mt-1 text-sm text-ink-2">{l.text}</p>
        </Link>
      ))}
    </nav>
  );
}
