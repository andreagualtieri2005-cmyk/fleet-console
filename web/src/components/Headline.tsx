"use client";

/** Section 1, results: the main setup's year for the 20 homes. The three bills, how they build up
 *  through the year, and what one home saved each month. Always the headline run (the scenario
 *  choices in section 2 do not change it). */

import { runData, type DayTotals, type GroupTotals, type MonthTotals, type StaticIndex } from "@/api/client";
import { RunningBills, SavingRegretBars } from "@/components/charts";
import { Card, Key, Show } from "@/components/ui";
import { gbp, monthName } from "@/lib/format";
import { useApi } from "@/lib/useApi";

/** The part of a bill that is paid either way: a quiet grey, so saving and regret stand out. */
const BAR_GREY = "var(--bar)";

export const RUNNING_LINES = [
  { key: "noBattery", name: "No battery", color: "var(--load)" },
  { key: "plan", name: "With our battery", color: "var(--plan)" },
  { key: "hindsight", name: "Perfect hindsight", color: "var(--hindsight)", dashed: true },
];

export function Results({ idx }: { idx: StaticIndex }) {
  const run = idx.headline.run;
  const api = runData(run.id);
  const summary = useApi(`${run.id}/summary`, api.summary);
  const days = useApi(`${run.id}/days`, api.days);
  const months = useApi(`${run.id}/months`, api.months);

  return (
    <Show loaded={summary}>
      {(s) => {
        const fleet = s.groups[0];
        return (
          <div className="space-y-14">
            <header className="space-y-4">
              <h1 className="text-[34px] font-bold leading-none tracking-[-0.03em] sm:text-[56px]">Fleet Console</h1>
              <p className="text-[19px] font-semibold leading-tight tracking-[-0.02em] sm:text-[32px]">
                What {fleet.homes} home batteries saved in 2025
              </p>
              <p className="max-w-3xl text-ink-2">
                {fleet.homes} London homes, each with a battery and half of them with solar panels, run every day of 2025
                on real Octopus Agile prices and real weather. Each day the battery is planned from forecasts, then
                meets what really happened. <strong className="text-ink">Perfect hindsight</strong> is the best the
                battery could have done had it known the day in advance: the gap to it is what forecast errors cost.
              </p>
            </header>

            <Card label="The year" title="What the 20 homes paid" note="All homes together, energy only (no standing charge).">
              <ThreeBills bills={fleet} />
            </Card>

            <Card
              label="Through the year"
              title="The bills adding up, day by day"
              note="What the 20 homes had paid so far on each day of 2025. The gap between the grey and blue lines is what the battery saved; the gap down to the dashed line is what perfect hindsight would have saved on top."
            >
              <Key items={RUNNING_LINES} />
              <Show loaded={days}>{(d) => <RunningBills rows={running(d)} lines={RUNNING_LINES} />}</Show>
            </Card>

            <Card
              label="Month by month"
              title="What one home saved each month"
              note="Averaged over the 20 homes. The pale part on top is what perfect hindsight would have saved as well."
            >
              <Show loaded={months}>{(m) => <Months months={m} homes={fleet.homes} />}</Show>
            </Card>
          </div>
        );
      }}
    </Show>
  );
}

/** Running totals of the three bills, one row per day. */
function running(days: DayTotals[]) {
  let noBattery = 0;
  let plan = 0;
  let hindsight = 0;
  return days.map((d) => {
    noBattery += d.bill_no_battery_gbp;
    plan += d.bill_plan_gbp;
    hindsight += d.bill_hindsight_gbp;
    return { date: d.date, noBattery, plan, hindsight };
  });
}

function ThreeBills({ bills }: { bills: GroupTotals }) {
  const max = Math.max(bills.bill_no_battery_gbp, bills.bill_plan_gbp, bills.bill_hindsight_gbp, 1);
  const w = (v: number) => `${(Math.max(0, v) / max) * 100}%`;
  const rows = [
    { name: "No battery", value: bills.bill_no_battery_gbp, segments: [{ width: w(bills.bill_no_battery_gbp), color: BAR_GREY }] },
    {
      name: "With our battery",
      value: bills.bill_plan_gbp,
      segments: [
        { width: w(bills.bill_plan_gbp), color: BAR_GREY },
        { width: w(bills.saving_gbp), color: "var(--plan)" },
      ],
    },
    {
      name: "Perfect hindsight",
      value: bills.bill_hindsight_gbp,
      segments: [
        { width: w(bills.bill_hindsight_gbp), color: BAR_GREY },
        { width: w(bills.regret_gbp), color: "var(--regret)" },
        { width: w(bills.saving_gbp), color: "var(--plan)" },
      ],
    },
  ];
  return (
    <div>
      <div className="space-y-5">
        {rows.map((r) => (
          <div key={r.name} className="grid items-center gap-x-6 gap-y-1 sm:grid-cols-[11rem_1fr] md:grid-cols-[13rem_1fr]">
            <div>
              <div className="text-sm text-ink-2">{r.name}</div>
              <div className="tabular text-[26px] font-bold tracking-tight">{gbp(r.value)}</div>
            </div>
            <div className="flex h-6" aria-hidden>
              {r.segments.map((seg, i) => (
                <div key={i} style={{ width: seg.width, background: seg.color }} />
              ))}
            </div>
          </div>
        ))}
      </div>
      <div className="mt-6 flex flex-col gap-1 text-lg sm:flex-row sm:gap-8">
        <p>
          <span className="mr-1.5 inline-block h-3 w-3" style={{ background: "var(--plan)" }} />
          The battery saved <strong className="tabular">{gbp(bills.saving_gbp)}</strong>
        </p>
        <p>
          <span className="mr-1.5 inline-block h-3 w-3" style={{ background: "var(--regret)" }} />
          Perfect hindsight would have saved <strong className="tabular">{gbp(bills.saving_gbp + bills.regret_gbp)}</strong>
        </p>
      </div>
    </div>
  );
}

function Months({ months, homes }: { months: MonthTotals[]; homes: number }) {
  const rows = months.map((x) => ({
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
          { name: "Could also have saved (perfect hindsight)", color: "var(--regret)", block: true },
        ]}
      />
      <SavingRegretBars rows={rows} height={260} />
    </>
  );
}
