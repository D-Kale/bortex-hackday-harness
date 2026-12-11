"use client";

import { AlertTriangle, CheckCircle2, FlaskConical } from "lucide-react";

import type { ReactNode } from "react";

import type { DataScope } from "@/types/ecovision";

interface DataScopeBadgeProps {
  scope: DataScope;
  hasDemoData: boolean;
  realCount: number;
  demoCount: number;
  onChangeScope: (nextScope: DataScope) => void;
  /** Contenido opcional junto al selector (ej. botón de controles Demo). */
  extra?: ReactNode;
}

const SCOPE_OPTIONS: ReadonlyArray<{ id: DataScope; label: string }> = [
  { id: "all", label: "Todo (Real + Demo)" },
  { id: "real_only", label: "Solo en Vivo" },
  { id: "demo_only", label: "Solo Demo" },
];

export function DataScopeBadge({
  scope,
  hasDemoData,
  realCount,
  demoCount,
  onChangeScope,
  extra,
}: DataScopeBadgeProps) {
  const showingDemo =
    scope === "demo_only" || (scope === "all" && hasDemoData);

  return (
    <div className="eco-glass-light flex flex-col gap-2.5 rounded-2xl px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
      <div
        className={`inline-flex items-center gap-2 rounded-xl border px-3.5 py-2 text-xs font-bold ${
          showingDemo
            ? "border-amber-300/90 bg-amber-50/90 text-amber-950"
            : "border-emerald-200/90 bg-emerald-50/90 text-emerald-950"
        }`}
      >
        {showingDemo ? (
          scope === "demo_only" ? (
            <FlaskConical className="h-4 w-4 shrink-0 text-amber-700" />
          ) : (
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-700" />
          )
        ) : (
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-700" />
        )}
        <span className="tabular-nums">
          {scope === "real_only"
            ? `Vista filtrada: Solo datos reales (${realCount})`
            : scope === "demo_only"
              ? `Vista filtrada: Solo datos simulados Demo (${demoCount})`
              : hasDemoData
                ? `Incluye datos simulados del Modo Demo (${realCount} reales · ${demoCount} demo)`
                : `Solo datos reales medidos en vivo (${realCount})`}
        </span>
      </div>

      <div className="flex flex-wrap items-center gap-2">
      <div
        role="group"
        aria-label="Selector de origen de datos"
        className="inline-flex rounded-xl border border-slate-200/80 bg-white/75 p-1 backdrop-blur-xs"
      >
        {SCOPE_OPTIONS.map((opt) => {
          const active = scope === opt.id;
          return (
            <button
              key={opt.id}
              type="button"
              onClick={() => onChangeScope(opt.id)}
              aria-pressed={active}
              className={`rounded-lg px-3 py-1.5 text-xs font-bold transition ${
                active
                  ? "bg-slate-900 text-white shadow-xs"
                  : "text-slate-700 hover:text-slate-950"
              }`}
            >
              {opt.label}
            </button>
          );
        })}
      </div>
      {extra}
      </div>
    </div>
  );
}
