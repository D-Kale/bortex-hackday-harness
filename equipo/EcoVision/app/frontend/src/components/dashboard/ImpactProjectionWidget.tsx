"use client";

import { useState } from "react";
import { Building2, Calculator, Info } from "lucide-react";

import type {
  AnalyticsInsightsResponse,
  AnalyticsSummary,
} from "@/types/ecovision";

interface ImpactProjectionWidgetProps {
  summary: AnalyticsSummary;
  insights: AnalyticsInsightsResponse;
}

const STATION_PRESETS = [1, 5, 10, 25];

export function ImpactProjectionWidget({
  summary,
  insights,
}: ImpactProjectionWidgetProps) {
  const [stations, setStations] = useState<number>(10);
  const [horizon, setHorizon] = useState<"monthly" | "annual">("annual");

  const daysMultiplier = horizon === "annual" ? 365 : 30;
  const windowFactor = 24 / Math.max(1, insights.hours);
  const scaleFactor = stations * daysMultiplier * windowFactor;

  const hasBaseline = summary.total_items > 0;
  const projectedItems = Math.round(summary.total_items * scaleFactor);
  const projectedWeightKg = summary.estimated_weight_kg * scaleFactor;
  const projectedCo2Kg = summary.estimated_co2_saved_kg * scaleFactor;
  const projectedCarKm = insights.equivalences.car_km_avoided * scaleFactor;
  const projectedWaterLiters =
    insights.equivalences.water_liters_saved * scaleFactor;
  const projectedValueMxn =
    insights.equivalences.estimated_circular_value_mxn * scaleFactor;

  return (
    <section
      aria-label="Simulador de escala corporativa"
      className="eco-glass-light-elevated flex h-full flex-col justify-between rounded-3xl p-5"
    >
      <div>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-center gap-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-blue-100 text-blue-700">
              <Building2 className="h-4 w-4" />
            </span>
            <div>
              <h2 className="text-base font-extrabold text-slate-900">
                Simulador de Escala Corporativa
              </h2>
              <p className="text-xs text-slate-500">
                Proyección ESG a partir de la tasa real de esta estación
              </p>
            </div>
          </div>

          <div
            role="group"
            aria-label="Horizonte de proyección"
            className="inline-flex rounded-xl border border-slate-200 bg-slate-100 p-0.5 text-xs font-bold"
          >
            <button
              type="button"
              onClick={() => setHorizon("monthly")}
              className={`rounded-lg px-2.5 py-1 transition ${
                horizon === "monthly"
                  ? "bg-white text-slate-900 shadow-2xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Mensual (30d)
            </button>
            <button
              type="button"
              onClick={() => setHorizon("annual")}
              className={`rounded-lg px-2.5 py-1 transition ${
                horizon === "annual"
                  ? "bg-white text-slate-900 shadow-2xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              Anual (365d)
            </button>
          </div>
        </div>

        {/* Station Count Slider & Presets */}
        <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50 p-3.5">
          <div className="flex items-center justify-between gap-2">
            <label
              htmlFor="ecovision-stations-slider"
              className="text-xs font-bold text-slate-700"
            >
              Estaciones desplegadas en planta / campus
            </label>
            <span className="rounded-lg bg-slate-900 px-2.5 py-0.5 font-mono text-sm font-black text-white tabular-nums">
              {stations} {stations === 1 ? "estación" : "estaciones"}
            </span>
          </div>

          <input
            id="ecovision-stations-slider"
            type="range"
            min={1}
            max={25}
            step={1}
            value={stations}
            onChange={(e) => setStations(Number(e.target.value))}
            className="mt-2.5 h-2 w-full cursor-pointer accent-emerald-700"
          />

          <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1.5">
              {STATION_PRESETS.map((preset) => (
                <button
                  key={preset}
                  type="button"
                  onClick={() => setStations(preset)}
                  className={`rounded-md border px-2 py-0.5 text-[11px] font-bold transition tabular-nums ${
                    stations === preset
                      ? "border-emerald-700 bg-emerald-700 text-white"
                      : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  {preset}x
                </button>
              ))}
            </div>
            <span className="text-[11px] text-slate-500 tabular-nums">
              Base 24h: {summary.total_items} ítems /{" "}
              {summary.estimated_co2_saved_kg.toFixed(2)} kg CO₂
            </span>
          </div>
        </div>

        {!hasBaseline ? (
          <div className="mt-4 rounded-xl border border-dashed border-slate-300 bg-slate-50 p-4 text-center text-xs text-slate-600">
            <Calculator className="mx-auto mb-1.5 h-5 w-5 text-slate-400" />
            Registra descartes en el Kiosco o carga el{" "}
            <strong>Escenario Demo 24h</strong> para proyectar el impacto a
            escala corporativa con datos observados.
          </div>
        ) : (
          <div className="mt-4 grid grid-cols-2 gap-2.5">
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-3">
              <p className="text-[11px] font-bold uppercase tracking-wide text-emerald-900">
                CO₂ Evitado Est.
              </p>
              <p className="mt-1 text-xl font-black text-emerald-950 tabular-nums">
                {projectedCo2Kg >= 1000
                  ? `${(projectedCo2Kg / 1000).toFixed(2)} t`
                  : `${projectedCo2Kg.toFixed(1)} kg`}
              </p>
              <p className="text-[11px] text-emerald-800 tabular-nums">
                ≈ {projectedCarKm.toLocaleString("es-MX", { maximumFractionDigits: 0 })} km auto
              </p>
            </div>

            <div className="rounded-xl border border-blue-200 bg-blue-50/60 p-3">
              <p className="text-[11px] font-bold uppercase tracking-wide text-blue-900">
                Material Recuperado
              </p>
              <p className="mt-1 text-xl font-black text-blue-950 tabular-nums">
                {projectedWeightKg >= 1000
                  ? `${(projectedWeightKg / 1000).toFixed(2)} t`
                  : `${projectedWeightKg.toFixed(1)} kg`}
              </p>
              <p className="text-[11px] text-blue-800 tabular-nums">
                {projectedItems.toLocaleString("es-MX")} ítems clasificados
              </p>
            </div>

            <div className="rounded-xl border border-cyan-200 bg-cyan-50/60 p-3">
              <p className="text-[11px] font-bold uppercase tracking-wide text-cyan-900">
                Agua Ahorrada Est.
              </p>
              <p className="mt-1 text-lg font-black text-cyan-950 tabular-nums">
                {projectedWaterLiters >= 1000
                  ? `${(projectedWaterLiters / 1000).toFixed(1)} m³`
                  : `${projectedWaterLiters.toFixed(0)} L`}
              </p>
            </div>

            <div className="rounded-xl border border-amber-200 bg-amber-50/60 p-3">
              <p className="text-[11px] font-bold uppercase tracking-wide text-amber-900">
                Valor Circular Est.
              </p>
              <p className="mt-1 text-lg font-black text-amber-950 tabular-nums">
                $
                {projectedValueMxn.toLocaleString("es-MX", {
                  maximumFractionDigits: 0,
                })}{" "}
                <span className="text-xs font-bold">MXN</span>
              </p>
            </div>
          </div>
        )}
      </div>

      <p className="mt-3.5 flex items-start gap-1.5 border-t border-slate-100 pt-2.5 text-[11px] text-slate-500">
        <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
        <span>
          Proyección lineal estimada multiplicando la tasa observada en esta
          estación por {stations}{" "}
          {stations === 1 ? "estación" : "estaciones"} y {daysMultiplier} días
          (factores públicos configurables).
        </span>
      </p>
    </section>
  );
}
