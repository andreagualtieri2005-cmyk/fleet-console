/** Where a half-hour's energy came from and went to.
 *
 *  The engine balances each half-hour as
 *    solar used + import + discharge = home use + charge + export   (all kWh)
 *  but energy inside a half-hour carries no label, so the split is a convention (docs/decisions.md):
 *  solar serves the home first, then the battery, then the grid; the battery serves the home first
 *  and sells the rest. The engine never imports and exports in the same half-hour, so the split is
 *  usually unambiguous. */

export type Flows = {
  solarToHome: number;
  solarToBattery: number;
  solarToGrid: number;
  gridToHome: number;
  gridToBattery: number;
  batteryToHome: number;
  batteryToGrid: number;
};

export type FlowInputs = {
  solar_actual_kwh: number;
  curtailed_kwh: number;
  load_actual_kwh: number;
  charge_kwh: number;
  discharge_kwh: number;
};

/** Below this a flow is shown as zero (exported values have 3 decimals). */
export const FLOW_EPS_KWH = 0.001;

const clean = (kwh: number) => (kwh < FLOW_EPS_KWH ? 0 : kwh);

/** Split one half-hour into the seven flows between solar, grid, home and battery (kWh). */
export function splitFlows(s: FlowInputs): Flows {
  const solar = Math.max(0, s.solar_actual_kwh - s.curtailed_kwh);
  const load = s.load_actual_kwh;
  const solarToHome = Math.min(solar, load);
  const solarToBattery = Math.min(solar - solarToHome, s.charge_kwh);
  const batteryToHome = Math.min(s.discharge_kwh, load - solarToHome);
  return {
    solarToHome: clean(solarToHome),
    solarToBattery: clean(solarToBattery),
    solarToGrid: clean(solar - solarToHome - solarToBattery),
    gridToHome: clean(load - solarToHome - batteryToHome),
    gridToBattery: clean(s.charge_kwh - solarToBattery),
    batteryToHome: clean(batteryToHome),
    batteryToGrid: clean(s.discharge_kwh - batteryToHome),
  };
}
