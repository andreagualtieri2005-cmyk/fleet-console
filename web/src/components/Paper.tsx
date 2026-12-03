"use client";

/** The page's framing, written like a short paper: title and abstract, then 1 the problem, 2 the data,
 *  3 the approach (before the results in Headline.tsx and the simulation in Scenarios.tsx), and
 *  6 the limitations at the end. Figures quoted in the text come from the headline run's summary. */

import type { ReactNode } from "react";
import { runData, type StaticIndex } from "@/api/client";
import { Chapter, Prose, Show } from "@/components/ui";
import { gbp } from "@/lib/format";
import { useApi } from "@/lib/useApi";

export function Intro({ idx }: { idx: StaticIndex }) {
  const run = idx.headline.run;
  const summary = useApi(`${run.id}/summary`, runData(run.id).summary);
  return (
    <Show loaded={summary}>
      {(s) => {
        const fleet = s.groups[0];
        const withSolar = s.groups.find((g) => g.group === "solar" || g.label === "With solar")?.homes;
        return (
          <div className="space-y-16">
            <header className="space-y-4">
              <h1 className="text-[34px] font-bold leading-none tracking-[-0.03em] sm:text-[56px]">Fleet Console</h1>
              <p className="text-[19px] font-semibold leading-tight tracking-[-0.02em] sm:text-[32px]">
                What {fleet.homes} home batteries saved in 2025
              </p>
              <div className="max-w-3xl pt-2">
                <p className="mb-1 text-sm font-bold">Abstract</p>
                <p className="text-ink-2">
                  A home battery on a half-hourly tariff can buy power when it is cheap and use it when it is dear, but it
                  has to plan a day ahead, before anyone knows what the home will use or how much the sun will shine. We
                  simulated {fleet.homes} London homes through 2025 on real Octopus Agile prices and real weather.
                  Planning each day from simple forecasts, the batteries cut the homes&apos; energy bills from{" "}
                  <strong className="text-ink">{gbp(fleet.bill_no_battery_gbp)}</strong> to{" "}
                  <strong className="text-ink">{gbp(fleet.bill_plan_gbp)}</strong>, a saving of{" "}
                  <strong className="text-ink">{gbp(fleet.saving_gbp)}</strong>. Knowing each day perfectly in advance
                  would have saved <strong className="text-ink">{gbp(fleet.saving_gbp + fleet.regret_gbp)}</strong>:
                  forecast errors cost the other {gbp(fleet.regret_gbp)}.
                </p>
              </div>
            </header>

            <Chapter number="1" title="The problem">
              <Prose>
                <p>
                  Octopus Agile is a UK electricity tariff whose price changes every half-hour, following the wholesale
                  market. Tomorrow&apos;s prices are published at about 4pm today, and they swing widely: cheap overnight
                  and on sunny middays, sometimes below zero, and expensive in the early evening, when everyone is cooking
                  and the sun has set.
                </p>
                <p>
                  A home battery can use those swings. It charges when power is cheap, then runs the home, or sells back
                  to the grid, when power is dear. The catch is timing: tomorrow&apos;s plan has to be made today. The
                  prices are known by then, but what the home will use and how much sun the panels will get are not; they
                  can only be forecast.
                </p>
                <p>
                  Two questions follow, and the rest of the page answers them: how much does a battery planned from
                  forecasts actually save, and how much do the forecasting errors cost against a battery that knew the
                  day in advance?
                </p>
              </Prose>
            </Chapter>

            <Chapter number="2" title="The data">
              <Prose>
                <p>
                  Answering them takes a year of prices, a year of homes using power and a year of weather. All three
                  come from public sources:
                </p>
                <dl className="space-y-3">
                  <Item term="Electricity prices">
                    Octopus Agile import prices and Agile Outgoing export prices for London, every half-hour of 2025.
                  </Item>
                  <Item term="How homes use power">
                    Half-hourly smart-meter readings from London homes in 2013 (Low Carbon London, UK Power Networks),
                    cleaned. Each day of 2025 borrows the 2013 day with the same weekday and the closest date, so weekly
                    routines and seasons line up.
                  </Item>
                  <Item term="Weather">
                    The sunshine that actually reached central London, and the forecast for it that was available the
                    afternoon before (the ECMWF model, via Open-Meteo).
                  </Item>
                  <Item term="The fleet">
                    {fleet.homes} homes, each built on one of those households and given a battery of between 5 and 13.5
                    kWh{withSolar ? `; ${withSolar} of them also have 3 to 5 kWp of solar panels` : ""}.
                  </Item>
                </dl>
                <p className="text-sm text-ink-2">
                  Prices, weather and the meter readings are real. The fleet itself is simulated, and no real customer
                  data is used.
                </p>
              </Prose>
            </Chapter>

            <Chapter number="3" title="The approach">
              <Prose>
                <p>With the data in place, the simulation repeats the same loop for every home, on every day of 2025:</p>
              </Prose>
              <DailyLoop />
              <Prose>
                <Para head="Forecasts">
                  Deliberately simple. A home&apos;s use in each half-hour is forecast as its average for the same weekday
                  and half-hour over the previous {run.window_weeks} weeks. Solar output is the forecast sunshine times
                  the size of the panels, times 0.8 for losses in the inverter and wiring.
                </Para>
                <Para head="The optimiser">
                  Each plan is a small mathematical optimisation (a mixed-integer linear program). For each of the
                  day&apos;s 48 half-hours it chooses how much to charge or discharge, to make the day&apos;s cost (power
                  bought minus power sold) as small as possible. It must respect the battery&apos;s limits: its power,
                  a charge kept between 10% and 100%, a 90% round-trip efficiency, the 3.68 kW limit on exporting to the
                  grid, and not ending the day emptier than it started, so it cannot win by draining itself at midnight.
                  The HiGHS solver finds the best plan in a few hundredths of a second.
                </Para>
                <Para head="Three bills">
                  Every home-day ends with three bills: <em>no battery</em>, <em>with our battery</em> and{" "}
                  <em>perfect hindsight</em>. The gap between the first two is what the battery saved; the gap between
                  the last two is what forecast errors cost.
                </Para>
                <p>Here is what that loop produced over the year.</p>
              </Prose>
            </Chapter>
          </div>
        );
      }}
    </Show>
  );
}

export function Limitations() {
  return (
    <Chapter
      number="6"
      title="Limitations"
      lead="A simulation is only as good as its simplifications. These are the ones that matter most, and which way they push the results."
    >
      <Prose>
        <dl className="space-y-3">
          <Item term="The homes don't move prices">
            20 homes are far too few to affect the market, so they buy and sell at 2025&apos;s prices as they were. If
            every home in the country had solar and a battery, midday and export prices would fall and the gap between
            cheap and expensive half-hours would narrow, so each home would save less than shown here, and earn much
            less from exports.
          </Item>
          <Item term="A simplified battery">
            Full power at any level of charge (real batteries slow down when nearly full), a fixed 90% efficiency, and
            no standby losses or wear. Together they flatter the battery slightly.
          </Item>
          <Item term="One place, modelled weather">
            Every home shares central London&apos;s weather, and the &ldquo;actual&rdquo; sunshine is the weather
            model&apos;s best estimate rather than a ground measurement, so solar forecast errors are probably a little
            understated.
          </Item>
          <Item term="Homes from 2013">
            Households today may have heat pumps or electric cars that change when and how much they use, and bank
            holidays do not line up between the two years.
          </Item>
          <Item term="Simple forecasts">
            A better forecaster would close part of the gap to perfect hindsight. That is the natural next step.
          </Item>
        </dl>
      </Prose>
    </Chapter>
  );
}

function Item({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div>
      <dt className="font-bold">{term}</dt>
      <dd className="text-ink-2">{children}</dd>
    </div>
  );
}

function Para({ head, children }: { head: string; children: ReactNode }) {
  return (
    <p>
      <strong>{head}.</strong> {children}
    </p>
  );
}

const LOOP_STEPS = [
  { name: "Forecast", text: "At 16:30 the day before: tomorrow's prices are known; use and sunshine are forecast." },
  { name: "Plan", text: "The optimiser sets the battery's charge or discharge for each of the 48 half-hours." },
  { name: "Run", text: "The plan meets the real day, and is re-planned every 2 hours with what has happened so far." },
  { name: "Hindsight", text: "The same optimiser again, this time knowing the real day in advance." },
  { name: "Score", text: "Three bills: no battery, with our battery, and perfect hindsight." },
];

/** The daily loop as five boxes with arrows: a row on wide screens, a column on phones. */
function DailyLoop() {
  return (
    <ol className="flex flex-col gap-2 md:ml-[12.5rem] lg:flex-row lg:items-stretch lg:gap-0">
      {LOOP_STEPS.map((step, i) => (
        <li key={step.name} className="flex flex-col items-stretch lg:flex-1 lg:flex-row">
          <div className="flex-1 rounded-2xl border border-ink px-4 py-3">
            <p className="text-sm font-bold">
              <span className="tabular mr-1.5 text-ink-2">{i + 1}</span>
              {step.name}
            </p>
            <p className="mt-1 text-sm text-ink-2">{step.text}</p>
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
