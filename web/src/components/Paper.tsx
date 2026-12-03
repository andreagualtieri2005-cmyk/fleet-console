"use client";

/** The page's framing, written as a short article: title and summary, then the problem, the data and
 *  the approach (before the results in Headline.tsx and the simulation in Scenarios.tsx), and what the
 *  simulation leaves out, at the end. Figures quoted in the text come from the headline run. */

import { runData, type StaticIndex } from "@/api/client";
import { Prose, READING_COLUMN, Section, Show } from "@/components/ui";
import { gbp } from "@/lib/format";
import { useApi } from "@/lib/useApi";

export function Intro({ idx }: { idx: StaticIndex }) {
  const run = idx.headline.run;
  const summary = useApi(`${run.id}/summary`, runData(run.id).summary);
  return (
    <Show loaded={summary}>
      {(s) => {
        const fleet = s.groups[0];
        const withSolar = s.groups.find((g) => g.label === "With solar")?.homes;
        return (
          <div className="space-y-16">
            <header className={`${READING_COLUMN} space-y-4`}>
              <h1 className="text-[34px] font-bold leading-none tracking-[-0.03em] sm:text-[56px]">Fleet Console</h1>
              <p className="pt-2 text-[18px] leading-relaxed text-ink-2">
                A home battery on a half-hourly tariff can buy power when it is cheap and use it when it is dear, but it
                has to plan a day ahead, before anyone knows what the home will use or how much the sun will shine. I
                simulated {fleet.homes} London homes through 2025 on real Octopus Agile prices and real weather.
                Planning each day from simple forecasts, the batteries cut the homes&apos; energy bills from{" "}
                {gbp(fleet.bill_no_battery_gbp)} to {gbp(fleet.bill_plan_gbp)}, a saving of {gbp(fleet.saving_gbp)}.
                Knowing each day perfectly in advance would have saved {gbp(fleet.saving_gbp + fleet.regret_gbp)}, so
                forecasting errors cost the other {gbp(fleet.regret_gbp)}.
              </p>
            </header>

            <Section title="The problem">
              <Prose>
                <p>
                  Octopus Agile is a UK electricity tariff whose price changes every half-hour, following the wholesale
                  market. Tomorrow&apos;s prices are published at about four in the afternoon, and they swing widely
                  through the day: cheap overnight and on sunny middays, sometimes even below zero, and expensive in the
                  early evening, when everyone is cooking and the sun has set.
                </p>
                <p>
                  A home battery can make money from those swings. It charges when power is cheap, then runs the home,
                  or sells back to the grid, when power is dear. The catch is timing. Tomorrow&apos;s plan has to be made
                  today, and while the prices are already known by then, what the home will use and how much sun its
                  panels will get are not. They can only be forecast.
                </p>
                <p>
                  That raises two questions, which the rest of this page answers. How much does a battery planned from
                  forecasts actually save? And how much do the forecasting errors cost, compared with a battery that
                  knew the day in advance?
                </p>
              </Prose>
            </Section>

            <Section title="The data">
              <Prose>
                <p>
                  Answering them takes a year of electricity prices, a year of homes using power and a year of weather,
                  and all three come from public sources. The prices are Octopus Agile&apos;s import and export prices
                  for London, for every half-hour of 2025. How the homes use power comes from half-hourly smart-meter
                  readings taken in London households in 2013 for the Low Carbon London project, run by UK Power
                  Networks. Each day of 2025 borrows the 2013 day with the same weekday and the closest date, so that
                  weekly routines and the seasons line up. The weather is the sunshine that actually reached central
                  London, together with the forecast for it that was available the afternoon before, both from the
                  ECMWF weather model through Open-Meteo.
                </p>
                <p>
                  On top of this sits a fleet of {fleet.homes} homes. Each one is one of those households, given a
                  battery of between 5 and 13.5 kWh
                  {withSolar ? `, and ${withSolar} of them also have 3 to 5 kWp of solar panels on the roof` : ""}. The
                  prices, the weather and the meter readings are real; the fleet itself is simulated, and no real
                  customer data is involved.
                </p>
              </Prose>
            </Section>

            <Section title="The approach">
              <Prose>
                <p>The simulation repeats the same loop for every home, on every day of 2025.</p>
              </Prose>
              <DailyLoop />
              <Prose>
                <p>
                  At half past four the day before, tomorrow&apos;s prices are already published, but the home&apos;s
                  consumption and its solar output have to be forecast. The forecasts are deliberately simple: a
                  home&apos;s use in each half-hour is its average for the same weekday and half-hour over the previous{" "}
                  {run.window_weeks} weeks, and its solar output is the forecast sunshine multiplied by the size of the
                  panels, less 20% lost in the inverter and wiring.
                </p>
                <p>
                  The plan itself comes from an optimiser, a small mathematical program (a mixed-integer linear program,
                  which the HiGHS solver settles in a few hundredths of a second). For each of the day&apos;s 48
                  half-hours it decides how much the battery should charge or discharge so that the day&apos;s cost,
                  power bought minus power sold, is as low as possible. It has to respect what a real battery can do:
                  its maximum power, a charge kept between 10% and 100%, the 10% of energy lost on the way in and out,
                  the 3.68 kW limit on how fast a home may export, and finishing the day no emptier than it began, so
                  that it cannot simply drain itself at midnight to look good.
                </p>
                <p>
                  The plan then meets the real day. Every two hours the rest of the day is planned again from the
                  battery&apos;s actual charge, so it can react when the home uses more than expected or a cloud passes
                  over. Finally the same optimiser runs once more, this time knowing the real day in advance. That is
                  perfect hindsight, the best any battery could have done. Each home-day therefore ends with three
                  bills: without a battery, with my battery, and with perfect hindsight. The gap between the first two
                  is what the battery saved; the gap between the last two is what forecasting errors cost.
                </p>
              </Prose>
            </Section>
          </div>
        );
      }}
    </Show>
  );
}

export function Limitations() {
  return (
    <Section title="What the simulation leaves out and what could be improved">
      <Prose>
        <p>
          Like any simulation, this one rests on simplifications, and it is worth knowing which way they push the
          numbers. The biggest is that the homes do not move prices. Twenty homes are far too few to affect the market,
          so they buy and sell at 2025&apos;s prices as they were. If every home in the country had solar and a
          battery, midday and export prices would fall and the gap between cheap and expensive half-hours would narrow,
          so each home would save less than shown here, and earn much less from exports.
        </p>
        <p>
          The battery is simplified too. It charges at full power whatever its level, where real batteries slow down
          when nearly full; its efficiency is fixed at 90%; and it never wears out or loses charge standing still. All
          of this flatters it slightly. Every home shares central London&apos;s weather, and the &ldquo;actual&rdquo;
          sunshine is the weather model&apos;s best estimate rather than a measurement, so solar forecasting errors are
          probably a little understated. The households come from 2013, before heat pumps and electric cars changed
          when and how much many homes use, and bank holidays do not line up between the two years.
        </p>
        <p>
          The forecasts are deliberately simple, and they are where I would go next. I would start by measuring how
          much of the gap to hindsight comes from the household forecast and how much from the sunshine forecast, by
          handing the planner one of them perfectly. The household forecast lags the seasons, expecting too much use in
          spring, so I would scale it by the latest trend and then try a model trained on all the homes together, using
          temperature, daylight and holidays. Since expecting too much turned out to be the cheaper mistake, I would
          judge each forecaster by the money it loses rather than by its accuracy, and try aiming slightly high on
          purpose. For sunshine, I would correct the weather model&apos;s habitual errors and give each re-plan the
          latest forecast rather than yesterday&apos;s.
        </p>
        <p>
          The planner itself could hedge. Instead of trusting a single forecast, it would look for the plan that does
          best across many plausible days, value the energy left in the battery at night by tomorrow&apos;s prices, and
          re-plan every half-hour rather than every two hours. A more honest battery, one that slows down when nearly
          full, leaks charge and wears out, would lower the savings but make them more believable. A model of how
          prices respond when many homes have batteries would show whether those savings survive at scale.
        </p>
      </Prose>
    </Section>
  );
}

const LOOP_STEPS = [
  { name: "Forecast", text: "tomorrow's use and sunshine" },
  { name: "Plan", text: "48 half-hours of charging and discharging" },
  { name: "Run", text: "against the real day, re-planning every 2 hours" },
  { name: "Hindsight", text: "the best plan, knowing the day" },
  { name: "Score", text: "three bills" },
];

/** The daily loop as five boxes with arrows: a row on wide screens, a column on phones. */
function DailyLoop() {
  return (
    <ol className={`${READING_COLUMN} flex flex-col gap-2 lg:flex-row lg:items-stretch lg:gap-0`}>
      {LOOP_STEPS.map((step, i) => (
        <li key={step.name} className="flex flex-col items-stretch lg:flex-1 lg:flex-row">
          <div className="flex-1 rounded-2xl border border-line px-4 py-3">
            <p className="text-sm font-semibold">{step.name}</p>
            <p className="text-sm text-ink-2">{step.text}</p>
          </div>
          {i < LOOP_STEPS.length - 1 && (
            <span className="self-center px-1.5 py-0.5 text-ink-2" aria-hidden>
              <span className="lg:hidden">↓</span>
              <span className="hidden lg:inline">→</span>
            </span>
          )}
        </li>
      ))}
    </ol>
  );
}
