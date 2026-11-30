"use client";

/** Results page: the full-year headline run, its baseline, months, and the fleet comparison. */

import Link from "next/link";
import { get, runEndpoints, type FleetComparison, type Headline as HeadlineRun, type RunSummary } from "@/api/client";
import { BillTiles } from "@/components/Bills";
import { RangeDots, SavingRegretBars } from "@/components/charts";
import { Card, DataTable, Key, Show } from "@/components/ui";
import { gbp, monthName, pct, points, setupName } from "@/lib/format";
import { useApi } from "@/lib/useApi";

export function Headline() {
  const headline = useApi("/headline", () => get<HeadlineRun>("/headline"));
  return (
    <Show loaded={headline}>
      {(h) => <Results headline={h} />}
    </Show>
  );
}

function Results({ headline }: { headline: HeadlineRun }) {
  const run = headline.run;
  const api = runEndpoints(`/runs/${run.id}`);
  const summary = useApi(`${run.id}/summary`, api.summary);
  const months = useApi(`${run.id}/months`, api.months);
  const baselineId = headline.baseline?.id ?? null;
  const baseline = useApi(baselineId, () => get<RunSummary>(`/runs/${baselineId}/summary`));
  const fleets = useApi("/comparisons/fleets", () => get<FleetComparison>("/comparisons/fleets"));

  return (
    <div className="space-y-6">
      <Show loaded={summary}>
        {(s) => {
          const fleet = s.groups[0];
          const perHomeMonth = fleet.saving_gbp / fleet.homes / (run.days / (365.25 / 12));
          return (
            <header className="space-y-3">
              <p className="text-sm text-ink-2">
                {fleet.homes} simulated London homes, {run.start_date} to {run.end_date}, on real Octopus Agile prices
              </p>
              <h1 className="max-w-3xl text-3xl font-semibold leading-tight sm:text-4xl">
                A home battery saved about £{Math.round(perHomeMonth)} per home per month, and got{" "}
                {pct(fleet.regret_share === null ? null : 1 - fleet.regret_share, 0)} of what perfect foresight would
                have saved.
              </h1>
              <p className="max-w-3xl text-ink-2">
                Each day the battery plans its 48 half-hours from a forecast of the home&apos;s use and solar, then
                meets the real day. We compare three bills: no battery, our plan, and the best possible plan with
                hindsight. The gap to hindsight is the <em>regret</em>: what forecast errors cost.
              </p>
            </header>
          );
        }}
      </Show>

      <Card title="The year in three bills" note={`All homes together. Setup: ${setupName(run.label)}.`}>
        <Show loaded={summary}>
          {(s) => (
            <>
              <BillTiles bills={s.groups[0]} />
              <ul className="mt-4 grid gap-2 text-sm sm:grid-cols-2">
                {s.groups.slice(1).map((g) => (
                  <li key={g.group} className="rounded-lg border border-line px-3 py-2">
                    <span className="font-semibold">{g.label}</span> ({g.homes} homes): saved {gbp(g.saving_gbp)},
                    missed {pct(g.regret_share)} of what was possible
                  </li>
                ))}
              </ul>
            </>
          )}
        </Show>
        <Show loaded={baseline}>
          {(b) => (
            <Show loaded={summary}>
              {(s) => (
                <p className="mt-4 text-sm text-ink-2">
                  The simplest setup ({setupName(b.run.label)}) on the same homes saved {gbp(b.groups[0].saving_gbp)}{" "}
                  and missed {pct(b.groups[0].regret_share)}: this setup saves{" "}
                  {gbp(s.groups[0].saving_gbp - b.groups[0].saving_gbp)} more.
                </p>
              )}
            </Show>
          )}
        </Show>
        <p className="mt-4">
          <Link href={`/explore?run=${encodeURIComponent(run.id)}`} className="font-semibold text-accent hover:underline">
            Explore the year day by day, down to each half-hour →
          </Link>
        </p>
      </Card>

      <Card
        title="Month by month, per home"
        note="Each bar is what perfect hindsight would have saved one home that month: what the plan saved, and what it missed."
      >
        <Show loaded={months}>
          {(m) => (
            <Show loaded={summary}>
              {(s) => {
                const homes = s.groups[0].homes;
                const rows = m.map((x) => ({
                  key: String(x.month),
                  label: monthName(x.month),
                  saving: x.saving_gbp / homes,
                  regret: x.regret_gbp / homes,
                }));
                return (
                  <>
                    <Key
                      items={[
                        { name: "Saved", color: "var(--plan)", block: true },
                        { name: "Missed (regret)", color: "var(--hindsight)", block: true },
                      ]}
                    />
                    <SavingRegretBars rows={rows} />
                    <DataTable
                      columns={[
                        { key: "label", label: "Month" },
                        { key: "saving", label: "Saved per home", format: gbp },
                        { key: "regret", label: "Missed per home", format: gbp },
                      ]}
                      rows={rows}
                    />
                  </>
                );
              }}
            </Show>
          )}
        </Show>
      </Card>

      <Card
        title="What makes the forecast better"
        note="Regret as a share of what was possible, on several made-up fleets of the same size. The dot is the average; the line runs from the best fleet to the worst. Lower is better."
      >
        <Show loaded={fleets}>{(f) => <Comparison fleets={f} />}</Show>
      </Card>

      <Card title="What we found">
        <ul className="list-disc space-y-2 pl-5 text-sm leading-relaxed">
          <li>
            <strong>The battery pays all year</strong>, most in winter (big loads, wide price gaps) and least in summer.
          </li>
          <li>
            <strong>Forecast errors cost about a fifth of the possible saving.</strong> The costliest days are evening
            surprises: more use, or use at a different time, than forecast, right when prices peak.
          </li>
          <li>
            <strong>Use at least 4 weeks of history</strong> to forecast a home&apos;s use: one week is clearly worse;
            eight is slightly better than four.
          </li>
          <li>
            <strong>Re-planning every 2 hours</strong> with the day&apos;s latest forecast error is a small but
            consistent gain, and <strong>combined with the 8-week history</strong> it is the best setup we tried.
          </li>
        </ul>
      </Card>
    </div>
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
      <RangeDots rows={rows} format={(v) => pct(v)} />
      <p className="mt-2 text-xs text-ink-2">
        Grey dot: the baseline, {setupName(fleets.baseline)}. {fleets.seeds.length} fleets of homes.
      </p>
      <table className="tabular mt-4 w-full text-right text-sm">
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
    </>
  );
}
