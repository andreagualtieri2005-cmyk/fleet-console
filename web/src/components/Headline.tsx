"use client";

/** "What happened in 2025", the results: the main setup's year for the 20 homes. The three bills, how they build up
 *  through the year, and what one home saved each month. Always the headline run (the case choices
 *  in the simulation do not change it). */

import { runData, type DayTotals, type GroupTotals, type MonthTotals, type StaticIndex } from "@/api/client";
import { RunningBills, SavingRegretBars } from "@/components/charts";
import { Key, Prose, Section, Show } from "@/components/ui";
import { gbp, monthName } from "@/lib/format";

const MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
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
          <Section title="What happened in 2025">
            <Prose>
              <p>
                Over the whole year, with every battery re-planning every two hours, the {fleet.homes} homes would have
                paid {gbp(fleet.bill_no_battery_gbp)} for their electricity without batteries. With them they paid{" "}
                {gbp(fleet.bill_plan_gbp)}, a saving of {gbp(fleet.saving_gbp)}. Had every battery known each day in
                advance, the bill would have been {gbp(fleet.bill_hindsight_gbp)}: forecasting errors cost{" "}
                {gbp(fleet.regret_gbp)} of the {gbp(fleet.saving_gbp + fleet.regret_gbp)} that was possible. These are
                energy costs only, without the standing charge.
              </p>
            </Prose>
            <ThreeBills bills={fleet} />

            <Prose>
              <p>
                The saving builds up steadily rather than arriving on a few lucky days. Adding up the three bills day by
                day shows it: the gap between the grey and blue lines is what the batteries have saved so far, and the
                gap down to the dashed line is what perfect hindsight would have saved on top. In summer the blue line
                hardly climbs at all, because solar exports pay for most of what the homes buy.
              </p>
            </Prose>
            <div>
              <Key items={RUNNING_LINES} />
              <Show loaded={days}>{(d) => <RunningBills rows={running(d)} lines={RUNNING_LINES} />}</Show>
            </div>

            <Show loaded={months}>
              {(m) => {
                const best = m.reduce((a, x) => (x.saving_gbp > a.saving_gbp ? x : a), m[0]);
                return (
                  <>
                    <Prose>
                      <p>
                        Month by month, the savings follow the swings in price more than the seasons. The best month was{" "}
                        {MONTH_NAMES[best.month - 1]}, when one home saved {gbp(best.saving_gbp / fleet.homes)} on
                        average
                        {best.month === 1
                          ? ": a cold, still spell pushed evening prices up to the 100p cap, so every kilowatt-hour moved from the night to the evening was worth more"
                          : ""}
                        . The pale part of each bar is what perfect hindsight would have saved as well.
                      </p>
                    </Prose>
                    <Months months={m} homes={fleet.homes} />
                  </>
                );
              }}
            </Show>

            <Prose>
              <p>
                Totals like these hide what a battery actually does from one half-hour to the next. That is what the
                simulation below shows.
              </p>
            </Prose>
          </Section>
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
              <div className="tabular text-[26px] font-semibold tracking-tight">{gbp(r.value)}</div>
            </div>
            <div className="flex h-6" aria-hidden>
              {r.segments.map((seg, i) => (
                <div key={i} style={{ width: seg.width, background: seg.color }} />
              ))}
            </div>
          </div>
        ))}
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
