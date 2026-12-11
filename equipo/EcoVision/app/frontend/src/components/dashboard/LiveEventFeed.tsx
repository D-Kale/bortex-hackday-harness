"use client";

import { Activity, ShieldAlert } from "lucide-react";

import { BinShapeIcon } from "@/components/shared/BinShapeIcon";
import type {
  WasteCategoryId,
  WasteCategoryRule,
  WasteEventRead,
} from "@/types/ecovision";

interface LiveEventFeedProps {
  events: WasteEventRead[];
  categoryMap: Partial<Record<WasteCategoryId, WasteCategoryRule>>;
}

function formatEventTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleTimeString("es-MX", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
}

const SOURCE_LABELS: Record<WasteEventRead["detection_source"], string> = {
  live_yolo: "Cámara Edge AI",
  mock_vision: "Simulador Visión",
  manual_kiosk: "Manual Kiosco",
  demo_seed: "Escenario Demo",
};

export function LiveEventFeed({ events, categoryMap }: LiveEventFeedProps) {
  return (
    <section
      aria-label="Feed de telemetría en vivo"
      className="eco-glass-light flex h-full flex-col rounded-3xl p-5"
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-emerald-100 text-emerald-700">
            <Activity className="h-4 w-4" />
          </span>
          <div>
            <h2 className="text-base font-extrabold text-slate-900">
              Telemetría en Vivo
            </h2>
            <p className="text-xs text-slate-500">
              Últimos {Math.min(events.length, 10)} descartes confirmados en la estación
            </p>
          </div>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-[11px] font-bold text-emerald-900">
          <span className="h-2 w-2 rounded-full bg-emerald-500" />
          <span>Stream SQLite</span>
        </span>
      </div>

      {events.length === 0 ? (
        <div className="mt-4 flex flex-1 items-center justify-center rounded-xl border border-dashed border-slate-300 bg-slate-50 p-6 text-center text-xs text-slate-500">
          Aún no hay descartes registrados en este alcance. Clasifica un residuo
          en el Kiosco o activa el Escenario Demo.
        </div>
      ) : (
        <div className="mt-4 space-y-2 overflow-y-auto pr-0.5">
          {events.slice(0, 10).map((ev) => {
            const rule = categoryMap[ev.category_id];
            const confPct = Math.round(ev.confidence * 100);
            return (
              <div
                key={ev.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-100 bg-slate-50/90 px-3 py-2 text-xs transition hover:border-slate-200 hover:bg-slate-50"
              >
                <div className="flex min-w-0 items-center gap-2.5">
                  <span className="font-mono text-[11px] font-semibold text-slate-500 tabular-nums">
                    {formatEventTime(ev.created_at)}
                  </span>

                  {rule ? (
                    <span
                      className="inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-bold"
                      style={{
                        backgroundColor: rule.accessibility.color_hex,
                        color: rule.accessibility.text_on_color_hex,
                      }}
                    >
                      <BinShapeIcon
                        shape={rule.accessibility.shape}
                        size={12}
                        fill="transparent"
                        stroke={rule.accessibility.text_on_color_hex}
                        label={rule.accessibility.shape_label_es}
                      />
                      <span>{rule.short_label}</span>
                    </span>
                  ) : (
                    <span className="font-bold text-slate-800">
                      {ev.category_id}
                    </span>
                  )}

                  <span className="hidden text-[11px] text-slate-500 sm:inline">
                    {SOURCE_LABELS[ev.detection_source]}
                  </span>

                  {ev.is_contamination_prevented && (
                    <span className="inline-flex items-center gap-1 rounded bg-rose-100 px-1.5 py-0.5 text-[10px] font-bold text-rose-800">
                      <ShieldAlert className="h-3 w-3" />
                      <span>Contam. evitada</span>
                    </span>
                  )}
                </div>

                <div className="flex items-center gap-2.5 tabular-nums">
                  <span className="font-mono text-[11px] font-bold text-slate-700">
                    {confPct}%
                  </span>
                  <span className="text-[11px] text-slate-600">
                    {ev.estimated_weight_g.toFixed(0)} g
                  </span>
                  <span className="font-semibold text-emerald-700">
                    +{ev.co2_saved_g.toFixed(0)} g CO₂
                  </span>
                  {ev.team_code && (
                    <span className="rounded bg-slate-200/80 px-1.5 py-0.5 font-mono text-[10px] font-bold text-slate-700">
                      {ev.team_code}
                    </span>
                  )}
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] font-extrabold ${
                      ev.is_demo
                        ? "bg-amber-100 text-amber-900"
                        : "bg-emerald-100 text-emerald-900"
                    }`}
                  >
                    {ev.is_demo ? "DEMO" : "EN VIVO"}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
