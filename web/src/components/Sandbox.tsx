"use client";

/** Live sandbox: pick a fleet and settings, run the engine, then explore the result.
 *  The run id goes in the URL (?run=sb-…), so a result can be shared or reloaded. */

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ApiError,
  get,
  post,
  type RunInfo,
  type SandboxLimits,
  type SandboxRequest,
  type SandboxStatus,
} from "@/api/client";
import { Explorer } from "@/components/Explorer";
import { Card, ErrorBox, Show } from "@/components/ui";
import { longDate, setupName } from "@/lib/format";
import { useApi } from "@/lib/useApi";

const POLL_MS = 1000;

export function Sandbox() {
  const limits = useApi("/sandbox/limits", () => get<SandboxLimits>("/sandbox/limits"));
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const runId = params.get("run");
  const [attempt, setAttempt] = useState(0); // a resubmitted run (same id, e.g. after a failure) polls again

  const start = (id: string) => {
    setAttempt((a) => a + 1);
    router.replace(`${pathname}?run=${encodeURIComponent(id)}`, { scroll: false });
  };

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-2xl font-semibold">Sandbox</h1>
        <p className="max-w-3xl text-ink-2">
          Make up your own fleet and run the same engine on real 2025 prices and weather. Small runs take a couple of
          seconds; the largest about 15.
        </p>
      </header>
      <Show loaded={limits}>{(l) => <RunForm limits={l} onStarted={start} />}</Show>
      {runId && <RunResult key={`${runId}-${attempt}`} runId={runId} />}
    </div>
  );
}

function RunForm({ limits, onStarted }: { limits: SandboxLimits; onStarted: (id: string) => void }) {
  const defaults = limits.defaults as unknown as SandboxRequest;
  const [form, setForm] = useState<SandboxRequest>(defaults);
  const [fixedBattery, setFixedBattery] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const [sending, setSending] = useState(false);
  const maxHomes = form.policy === "replan" ? limits.max_homes_replan : limits.max_homes_follow_plan;
  const set = (change: Partial<SandboxRequest>) => setForm((f) => ({ ...f, ...change }));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSending(true);
    setErrors([]);
    const body: SandboxRequest = fixedBattery
      ? {
          ...form,
          battery_capacity_kwh: form.battery_capacity_kwh ?? limits.battery_capacity_kwh_min,
          battery_power_kw: form.battery_power_kw ?? limits.battery_power_kw_min,
        }
      : { ...form, battery_capacity_kwh: null, battery_power_kw: null };
    try {
      const status = await post<SandboxStatus>("/sandbox/runs", body);
      onStarted(status.id);
    } catch (error) {
      setErrors(error instanceof ApiError ? error.reasons : [String(error)]);
    } finally {
      setSending(false);
    }
  };

  const field = "mt-1 w-full rounded-md border border-line bg-page px-2 py-1.5";
  return (
    <Card title="Your fleet">
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <label className="text-sm">
          Homes (up to {maxHomes})
          <input
            type="number"
            min={1}
            max={maxHomes}
            value={form.homes}
            onChange={(e) => set({ homes: Number(e.target.value) })}
            className={field}
          />
        </label>
        <label className="text-sm">
          From
          <input
            type="date"
            min={limits.first_date}
            max={limits.last_date}
            value={form.start_date}
            onChange={(e) => set({ start_date: e.target.value })}
            className={field}
          />
        </label>
        <label className="text-sm">
          To (up to {limits.max_days} days)
          <input
            type="date"
            min={form.start_date}
            max={limits.last_date}
            value={form.end_date}
            onChange={(e) => set({ end_date: e.target.value })}
            className={field}
          />
        </label>
        <label className="text-sm">
          Homes with solar: {Math.round((form.solar_share ?? 0) * 100)}%
          <input
            type="range"
            min={0}
            max={1}
            step={0.1}
            value={form.solar_share}
            onChange={(e) => set({ solar_share: Number(e.target.value) })}
            className="mt-3 w-full accent-[var(--plan)]"
          />
        </label>
        <fieldset className="text-sm">
          <legend>During the day, the battery…</legend>
          {(["follow_plan", "replan"] as const).map((p) => (
            <label key={p} className="mt-1 flex items-center gap-2">
              <input
                type="radio"
                name="policy"
                checked={form.policy === p}
                onChange={() =>
                  set({ policy: p, homes: Math.min(form.homes ?? 1, p === "replan" ? limits.max_homes_replan : limits.max_homes_follow_plan) })
                }
              />
              {p === "follow_plan"
                ? "follows the morning plan"
                : `re-plans every ${(limits.replan_every_slots * 30) / 60} h (slower)`}
            </label>
          ))}
        </fieldset>
        <label className="text-sm">
          Forecast from the last
          <select
            value={form.window_weeks}
            onChange={(e) => set({ window_weeks: Number(e.target.value) })}
            className={field}
          >
            {limits.windows_weeks.map((w) => (
              <option key={w} value={w}>
                {w} week{w > 1 ? "s" : ""} of use
              </option>
            ))}
          </select>
        </label>
        <fieldset className="text-sm">
          <legend>Batteries</legend>
          <label className="mt-1 flex items-center gap-2">
            <input type="radio" name="battery" checked={!fixedBattery} onChange={() => setFixedBattery(false)} />
            a realistic mix of sizes
          </label>
          <label className="mt-1 flex items-center gap-2">
            <input type="radio" name="battery" checked={fixedBattery} onChange={() => setFixedBattery(true)} />
            all the same size
          </label>
        </fieldset>
        {fixedBattery ? (
          <div className="grid grid-cols-2 gap-2 text-sm">
            <label>
              kWh
              <input
                type="number"
                step={0.1}
                min={limits.battery_capacity_kwh_min}
                max={limits.battery_capacity_kwh_max}
                value={form.battery_capacity_kwh ?? limits.battery_capacity_kwh_min}
                onChange={(e) => set({ battery_capacity_kwh: Number(e.target.value) })}
                className={field}
              />
            </label>
            <label>
              kW
              <input
                type="number"
                step={0.1}
                min={limits.battery_power_kw_min}
                max={limits.battery_power_kw_max}
                value={form.battery_power_kw ?? limits.battery_power_kw_min}
                onChange={(e) => set({ battery_power_kw: Number(e.target.value) })}
                className={field}
              />
            </label>
          </div>
        ) : (
          <label className="text-sm">
            Fleet number (different homes)
            <input
              type="number"
              min={0}
              value={form.seed}
              onChange={(e) => set({ seed: Number(e.target.value) })}
              className={field}
            />
          </label>
        )}
        <div className="flex items-end gap-3 sm:col-span-2 lg:col-span-4">
          <button
            type="submit"
            disabled={sending}
            className="rounded-md px-4 py-2 font-semibold disabled:opacity-60"
            style={{ background: "var(--accent)", color: "var(--surface)" }}
          >
            {sending ? "Sending…" : "Run simulation"}
          </button>
          <span className="text-xs text-ink-2">
            Dates from {longDate(limits.first_date)} to {longDate(limits.last_date)}.
          </span>
        </div>
      </form>
      {errors.length > 0 && (
        <div className="mt-4">
          <ErrorBox reasons={errors} />
        </div>
      )}
    </Card>
  );
}

function RunResult({ runId }: { runId: string }) {
  const [status, setStatus] = useState<SandboxStatus | null>(null);
  const [error, setError] = useState<string[] | null>(null);

  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const s = await get<SandboxStatus>(`/sandbox/runs/${encodeURIComponent(runId)}`);
        if (!live) return;
        setStatus(s);
        if (s.status === "queued" || s.status === "running") timer = setTimeout(poll, POLL_MS);
      } catch (e) {
        if (live) setError(e instanceof ApiError ? e.reasons : [String(e)]);
      }
    };
    poll();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [runId]);

  if (error) return <ErrorBox reasons={error} />;
  if (!status) return <p className="text-sm text-ink-2">Checking the run…</p>;
  if (status.status === "failed")
    return <ErrorBox reasons={[`The run failed: ${status.error}. Press Run simulation to try again.`]} />;
  if (status.status !== "done" || !status.run)
    return (
      <p role="status" className="text-sm">
        {status.status === "queued"
          ? `Waiting: ${status.queue_place} run${status.queue_place === 1 ? "" : "s"} ahead…`
          : "Running the simulation…"}
      </p>
    );
  return (
    <div className="space-y-4">
      <RunLine run={status.run} />
      <Explorer base={`/sandbox/runs/${encodeURIComponent(runId)}`} />
    </div>
  );
}

function RunLine({ run }: { run: RunInfo }) {
  return (
    <p className="text-sm text-ink-2">
      Result: {run.homes} homes, {longDate(run.start_date)} to {longDate(run.end_date)}, {setupName(run.label)},
      computed in {run.runtime_s.toFixed(1)} s.
    </p>
  );
}
