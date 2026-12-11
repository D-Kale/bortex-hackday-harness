"use client";

import Link from "next/link";
import {
  Award,
  CheckCircle2,
  ClipboardCheck,
  ExternalLink,
  Leaf,
  PencilLine,
  QrCode,
  Scale,
  Trash2,
} from "lucide-react";

import { BinShapeIcon } from "@/components/shared/BinShapeIcon";
import type {
  BatchConfirmedMessage,
  ProcessedChecklistEntry,
  WasteCategoryId,
  WasteCategoryRule,
} from "@/types/ecovision";

interface ProcessedChecklistPanelProps {
  entries: ProcessedChecklistEntry[];
  lastBatch: BatchConfirmedMessage | null;
  categoryMap: Partial<Record<WasteCategoryId, WasteCategoryRule>>;
  latestFlashBatchId: string | null;
  onOpenQrModal: () => void;
  onClearChecklist: () => void;
  onRequestEntryCorrection: (entry: ProcessedChecklistEntry) => void;
}

function formatShortTime(iso: string): string {
  try {
    const dt = new Date(iso);
    if (Number.isNaN(dt.getTime())) return "--:--:--";
    return dt.toLocaleTimeString("es-MX", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    });
  } catch {
    return "--:--:--";
  }
}

export function ProcessedChecklistPanel({
  entries,
  lastBatch,
  categoryMap,
  latestFlashBatchId,
  onOpenQrModal,
  onClearChecklist,
  onRequestEntryCorrection,
}: ProcessedChecklistPanelProps) {
  const totalPoints = entries.reduce((acc, e) => acc + e.eco_points_awarded, 0);
  const totalCo2 = entries.reduce((acc, e) => acc + e.co2_saved_g, 0);
  const totalWeight = entries.reduce(
    (acc, e) =>
      acc + (categoryMap[e.category_id]?.metrics.estimated_weight_g ?? 0),
    0
  );

  return (
    <section
      aria-label="Checklist rápido de productos procesados"
      className="eco-glass-dark flex flex-col gap-3 rounded-3xl p-4"
    >
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-2.5">
        <div className="flex items-center gap-2">
          <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl border border-emerald-400/35 bg-emerald-500/15 text-emerald-300">
            <ClipboardCheck className="h-4 w-4" />
          </span>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-black tracking-tight text-white">
                Checklist en vivo
              </h2>
              <span className="rounded-full border border-emerald-400/35 bg-emerald-500/20 px-2 py-0.5 font-mono text-[11px] font-extrabold text-emerald-200 tabular-nums">
                {entries.length}{" "}
                {entries.length === 1 ? "procesado" : "procesados"}
              </span>
            </div>
            <p className="text-[11px] text-slate-400">
              Registro ordenado uno por uno sin solapamientos.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          {lastBatch && (
            <button
              type="button"
              onClick={onOpenQrModal}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-3 py-1.5 text-xs font-black text-slate-950 shadow-md shadow-emerald-500/25 transition hover:bg-emerald-400"
            >
              <QrCode className="h-3.5 w-3.5" />
              <span>Ver QR</span>
            </button>
          )}
          {entries.length > 0 && (
            <button
              type="button"
              onClick={onClearChecklist}
              title="Limpiar lista de esta sesión"
              className="inline-flex items-center gap-1 rounded-xl border border-white/12 bg-white/6 px-2.5 py-1.5 text-xs font-bold text-slate-300 transition hover:bg-white/14 hover:text-white"
            >
              <Trash2 className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Limpiar</span>
            </button>
          )}
        </div>
      </div>

      {/* Session totals strip */}
      {entries.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <span className="inline-flex items-center gap-1 rounded-lg border border-white/10 bg-white/[0.06] px-2.5 py-1 font-bold text-slate-200 tabular-nums">
            <Scale className="h-3.5 w-3.5 text-slate-400" />
            <span>~{totalWeight.toFixed(0)} g</span>
          </span>
          <span className="inline-flex items-center gap-1 rounded-lg border border-white/10 bg-white/[0.06] px-2.5 py-1 font-bold text-emerald-200 tabular-nums">
            <Leaf className="h-3.5 w-3.5 text-emerald-400" />
            <span>{totalCo2.toFixed(0)} g CO₂</span>
          </span>
          <span className="inline-flex items-center gap-1 rounded-lg border border-emerald-400/35 bg-emerald-500/15 px-2.5 py-1 font-extrabold text-emerald-300 tabular-nums">
            <Award className="h-3.5 w-3.5 text-emerald-400" />
            <span>+{totalPoints} Eco-Puntos</span>
          </span>
        </div>
      )}

      {/* Checklist items */}
      {entries.length === 0 ? (
        <div className="flex items-center gap-2.5 rounded-2xl border border-dashed border-white/15 bg-white/[0.03] px-3.5 py-3 text-xs text-slate-400">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-slate-500" />
          <span>
            Cada producto clasificado aparecerá aquí al instante marcado con{" "}
            <strong className="text-emerald-300">✓ Guardado</strong>.
          </span>
        </div>
      ) : (
        <ul className="flex max-h-[250px] flex-col gap-2 overflow-y-auto pr-1">
          {entries.map((entry, index) => {
            const rule = categoryMap[entry.category_id];
            const isJustAdded =
              index === 0 && latestFlashBatchId === entry.batch_id;
            const label =
              entry.detected_item_es?.trim() ||
              rule?.display_name ||
              entry.category_id;

            return (
              <li
                key={entry.id}
                className={`flex items-center justify-between gap-2.5 rounded-2xl border px-3 py-2 transition ${
                  isJustAdded
                    ? "border-emerald-400/65 bg-emerald-500/18 shadow-md shadow-emerald-500/15"
                    : "border-white/10 bg-white/[0.05] hover:bg-white/[0.08]"
                }`}
              >
                <div className="flex min-w-0 items-center gap-2.5">
                  <CheckCircle2
                    className={`h-4 w-4 shrink-0 ${
                      isJustAdded ? "text-emerald-300" : "text-emerald-400"
                    }`}
                  />
                  {rule && (
                    <span
                      className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg shadow-sm"
                      style={{
                        backgroundColor: rule.accessibility.color_hex,
                        color: rule.accessibility.text_on_color_hex,
                      }}
                    >
                      <BinShapeIcon
                        shape={rule.accessibility.shape}
                        size={16}
                        fill="transparent"
                        stroke={rule.accessibility.text_on_color_hex}
                        label={`${rule.display_name} — ${rule.accessibility.shape_label_es}`}
                      />
                    </span>
                  )}
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <p className="truncate text-xs font-extrabold text-white">
                        {label}
                      </p>
                      {isJustAdded && (
                        <span className="shrink-0 rounded-md bg-emerald-400 px-1.5 py-0.5 text-[10px] font-black uppercase text-slate-950">
                          Guardado
                        </span>
                      )}
                    </div>
                    <p className="truncate text-[11px] text-slate-400 tabular-nums">
                      {formatShortTime(entry.timestamp)} ·{" "}
                      {rule?.display_name ?? entry.category_id} ·{" "}
                      {Math.round(entry.confidence * 100)}%
                    </p>
                  </div>
                </div>

                <div className="flex shrink-0 items-center gap-1.5">
                  <span className="rounded-lg border border-emerald-400/35 bg-emerald-500/15 px-2 py-0.5 font-mono text-xs font-black text-emerald-300 tabular-nums">
                    +{entry.eco_points_awarded} pts
                  </span>
                  {entry.bbox && (
                    <button
                      type="button"
                      onClick={() => onRequestEntryCorrection(entry)}
                      title="Corregir clasificación (Active Learning)"
                      className="rounded-lg border border-white/12 bg-white/6 p-1.5 text-slate-300 transition hover:bg-white/15 hover:text-sky-300"
                    >
                      <PencilLine className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}

      {/* Non-blocking quick QR claim bar for the latest confirmed batch */}
      {lastBatch && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-emerald-400/25 bg-emerald-500/10 px-3 py-2 text-xs">
          <span className="font-semibold text-emerald-100">
            Ticket QR listo:{" "}
            <strong className="text-emerald-300 tabular-nums">
              +{lastBatch.total_points_awarded} Eco-Puntos
            </strong>
          </span>
          <div className="flex items-center gap-2">
            <Link
              href={lastBatch.qr_claim_path}
              className="inline-flex items-center gap-1 font-bold text-sky-300 underline decoration-sky-400/40 underline-offset-2 hover:text-sky-200"
            >
              <span>Reclamar</span>
              <ExternalLink className="h-3 w-3" />
            </Link>
          </div>
        </div>
      )}
    </section>
  );
}
