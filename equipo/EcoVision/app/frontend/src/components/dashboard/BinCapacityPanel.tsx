"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, Clock, Trash2 } from "lucide-react";

import { BinShapeIcon } from "@/components/shared/BinShapeIcon";
import type {
  BinStatusRead,
  WasteCategoryId,
  WasteCategoryRule,
} from "@/types/ecovision";

interface BinCapacityPanelProps {
  bins: BinStatusRead[];
  categoryMap: Partial<Record<WasteCategoryId, WasteCategoryRule>>;
  alertThresholdPct: number;
  onEmptyBin: (categoryId: WasteCategoryId) => Promise<void>;
}

export function BinCapacityPanel({
  bins,
  categoryMap,
  alertThresholdPct,
  onEmptyBin,
}: BinCapacityPanelProps) {
  const [emptyingId, setEmptyingId] = useState<WasteCategoryId | null>(null);
  const alertedBins = bins.filter((b) => b.alert_active);

  const handleEmpty = async (categoryId: WasteCategoryId) => {
    setEmptyingId(categoryId);
    try {
      await onEmptyBin(categoryId);
    } finally {
      setEmptyingId(null);
    }
  };

  return (
    <section
      aria-label="Predicción de llenado y ETA de contenedores"
      className="eco-glass-light rounded-3xl p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-extrabold text-slate-900">
            Predicción de llenado y ETA de vaciado
          </h2>
          <p className="text-xs text-slate-500">
            Alerta operativa automática al alcanzar {alertThresholdPct}% de
            capacidad
          </p>
        </div>

        {alertedBins.length > 0 ? (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-rose-300 bg-rose-50 px-3 py-1 text-xs font-extrabold text-rose-900">
            <AlertTriangle className="h-3.5 w-3.5 text-rose-700" />
            <span>
              {alertedBins.length}{" "}
              {alertedBins.length === 1
                ? "contenedor requiere vaciado"
                : "contenedores requieren vaciado"}
            </span>
          </span>
        ) : (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-900">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-700" />
            <span>Todos los contenedores en nivel normal</span>
          </span>
        )}
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
        {bins.map((bin) => {
          const rule = categoryMap[bin.category_id];
          if (!rule) return null;
          const isBusy = emptyingId === bin.category_id;
          const barColor =
            bin.status === "critical"
              ? "#DC2626"
              : bin.status === "warning"
                ? "#D97706"
                : rule.accessibility.color_hex;

          return (
            <article
              key={bin.category_id}
              className={`flex flex-col justify-between rounded-xl border-2 p-4 transition ${
                bin.alert_active
                  ? "border-rose-400 bg-rose-50/40"
                  : "border-slate-200 bg-slate-50/50"
              }`}
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-2">
                    <span
                      className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg"
                      style={{
                        backgroundColor: rule.accessibility.color_hex,
                        color: rule.accessibility.text_on_color_hex,
                      }}
                    >
                      <BinShapeIcon
                        shape={rule.accessibility.shape}
                        size={18}
                        fill="transparent"
                        stroke={rule.accessibility.text_on_color_hex}
                        label={rule.accessibility.shape_label_es}
                      />
                    </span>
                    <div className="min-w-0">
                      <h3 className="truncate text-sm font-extrabold text-slate-900">
                        {rule.display_name}
                      </h3>
                    </div>
                  </div>
                  <span
                    className={`text-lg font-black tabular-nums ${
                      bin.alert_active ? "text-rose-700" : "text-slate-900"
                    }`}
                  >
                    {bin.fill_percentage.toFixed(0)}%
                  </span>
                </div>

                {bin.alert_active && (
                  <div className="mt-2.5 flex items-center gap-1.5 rounded-lg bg-rose-600 px-2.5 py-1 text-[11px] font-bold text-white">
                    <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                    <span>Alerta &gt;= {alertThresholdPct}% · Programar vaciado</span>
                  </div>
                )}

                <div className="mt-3 h-2.5 w-full overflow-hidden rounded-full bg-slate-200">
                  <div
                    className="h-full rounded-full transition-all duration-300"
                    style={{
                      width: `${Math.min(100, bin.fill_percentage)}%`,
                      backgroundColor: barColor,
                    }}
                  />
                </div>

                <dl className="mt-3 space-y-1 text-xs tabular-nums">
                  <div className="flex justify-between text-slate-600">
                    <dt>Ocupación:</dt>
                    <dd className="font-bold text-slate-900">
                      {bin.current_items_count} / {bin.max_capacity_items} ítems
                    </dd>
                  </div>
                  <div className="flex justify-between text-slate-600">
                    <dt>Ritmo:</dt>
                    <dd className="font-semibold text-slate-800">
                      {bin.items_per_hour_rate.toFixed(1)} ítems/h
                    </dd>
                  </div>
                  <div className="flex items-center justify-between text-slate-600">
                    <dt className="inline-flex items-center gap-1">
                      <Clock className="h-3 w-3" />
                      <span>ETA vaciado:</span>
                    </dt>
                    <dd className="font-bold text-slate-900">{bin.eta_label}</dd>
                  </div>
                </dl>
              </div>

              <button
                type="button"
                disabled={isBusy}
                onClick={() => void handleEmpty(bin.category_id)}
                className={`mt-4 inline-flex w-full items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-xs font-bold transition disabled:opacity-60 ${
                  bin.alert_active
                    ? "bg-rose-700 text-white hover:bg-rose-800"
                    : "border border-slate-300 bg-white text-slate-800 hover:bg-slate-100"
                }`}
              >
                <Trash2 className="h-3.5 w-3.5" />
                <span>{isBusy ? "Vaciando..." : "Registrar vaciado"}</span>
              </button>
            </article>
          );
        })}
      </div>
    </section>
  );
}
