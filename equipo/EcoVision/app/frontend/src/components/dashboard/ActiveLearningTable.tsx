"use client";

import { useState } from "react";
import { Check, Download, FolderCheck, Lock, Sparkles, X } from "lucide-react";

import { BinShapeIcon } from "@/components/shared/BinShapeIcon";
import {
  exportActiveLearningYolo,
  getActiveLearningCropUrl,
  reviewActiveLearningItem,
} from "@/lib/api";
import type {
  ActiveLearningExportResponse,
  ActiveLearningItemRead,
  WasteCategoryId,
  WasteCategoryRule,
} from "@/types/ecovision";

interface ActiveLearningTableProps {
  items: ActiveLearningItemRead[];
  categoryMap: Partial<Record<WasteCategoryId, WasteCategoryRule>>;
  activePrototypesCount?: number;
  onChanged: () => Promise<void>;
}

const STATUS_STYLES: Record<
  ActiveLearningItemRead["status"],
  { label: string; cls: string }
> = {
  pending: {
    label: "Pendiente",
    cls: "bg-amber-100 text-amber-900 border-amber-200",
  },
  verified: {
    label: "Aprobada",
    cls: "bg-emerald-100 text-emerald-900 border-emerald-200",
  },
  exported: {
    label: "Exportada",
    cls: "bg-blue-100 text-blue-900 border-blue-200",
  },
  discarded: {
    label: "Descartada",
    cls: "bg-slate-200 text-slate-700 border-slate-300",
  },
};

export function ActiveLearningTable({
  items,
  categoryMap,
  activePrototypesCount = 0,
  onChanged,
}: ActiveLearningTableProps) {
  const [busyId, setBusyId] = useState<number | null>(null);
  const [exporting, setExporting] = useState<boolean>(false);
  const [includeDemoExport, setIncludeDemoExport] = useState<boolean>(true);
  const [exportResult, setExportResult] =
    useState<ActiveLearningExportResponse | null>(null);
  const [calibrationNote, setCalibrationNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const verifiedCount = items.filter((i) => i.status === "verified").length;

  const handleReview = async (
    itemId: number,
    status: "verified" | "discarded"
  ) => {
    setBusyId(itemId);
    setError(null);
    setCalibrationNote(null);
    try {
      const updated = await reviewActiveLearningItem(itemId, { status });
      if (status === "verified") {
        const label =
          categoryMap[updated.corrected_category_id]?.display_name ??
          updated.corrected_category_id;
        setCalibrationNote(
          `Muestra #${itemId} aprobada (${label}) y cargada al instante en la memoria Deep Few-Shot 768-D del Kiosco.`
        );
      }
      await onChanged();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Error al actualizar la muestra."
      );
    } finally {
      setBusyId(null);
    }
  };

  const handleExport = async () => {
    setExporting(true);
    setError(null);
    try {
      const res = await exportActiveLearningYolo(includeDemoExport);
      setExportResult(res);
      await onChanged();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Error al exportar lote YOLO."
      );
    } finally {
      setExporting(false);
    }
  };

  return (
    <section
      aria-label="Cola de Aprendizaje Activo Human-in-the-Loop"
      className="eco-glass-light rounded-3xl p-5"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-extrabold text-slate-900">
              Aprendizaje Activo (Human-in-the-Loop)
            </h2>
            {activePrototypesCount > 0 && (
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-[11px] font-bold text-emerald-900">
                <Sparkles className="h-3 w-3 text-emerald-600" />
                <span>
                  {activePrototypesCount}{" "}
                  {activePrototypesCount === 1
                    ? "prototipo vivo en Kiosco"
                    : "prototipos vivos en Kiosco"}
                </span>
              </span>
            )}
          </div>
          <p className="mt-0.5 flex items-center gap-1.5 text-xs text-slate-500">
            <Lock className="h-3.5 w-3.5" />
            <span>
              Recortes estrictamente acotados al bounding box del residuo (Regla
              12) · Calibración instantánea al aprobar
            </span>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <label className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-700">
            <input
              type="checkbox"
              checked={includeDemoExport}
              onChange={(e) => setIncludeDemoExport(e.target.checked)}
              className="rounded border-slate-300"
            />
            <span>Incluir demo al exportar</span>
          </label>

          <button
            type="button"
            disabled={exporting || verifiedCount === 0}
            onClick={() => void handleExport()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-bold text-white transition hover:bg-slate-800 disabled:opacity-50"
          >
            <Download className="h-3.5 w-3.5" />
            <span>
              {exporting
                ? "Exportando..."
                : `Exportar lote YOLO (${verifiedCount})`}
            </span>
          </button>
        </div>
      </div>

      {calibrationNote && (
        <div className="mt-3 flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs font-semibold text-emerald-950">
          <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
          <span>{calibrationNote}</span>
        </div>
      )}

      {exportResult && (
        <div className="mt-3 flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs text-emerald-950">
          <FolderCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
          <div>
            <p className="font-bold">
              Exportación YOLO completada ({exportResult.exported_count}{" "}
              {exportResult.exported_count === 1 ? "muestra" : "muestras"}).
            </p>
            <p className="mt-0.5 font-mono text-[11px] break-all text-emerald-800">
              {exportResult.export_dir}
            </p>
          </div>
        </div>
      )}

      {error && (
        <p className="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-800">
          {error}
        </p>
      )}

      {items.length === 0 ? (
        <div className="mt-4 rounded-xl border border-dashed border-slate-300 bg-slate-50 p-6 text-center text-xs text-slate-600">
          No hay muestras en cola para el alcance seleccionado. Usa{" "}
          <strong>&quot;¿Error? Corregir&quot;</strong> en el Kiosco o carga el
          Escenario Demo 24h.
        </div>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[640px] border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-[11px] font-bold uppercase tracking-wide text-slate-500">
                <th className="py-2 pr-3">Recorte (BBox)</th>
                <th className="py-2 pr-3">Predicción original</th>
                <th className="py-2 pr-3">Etiqueta corregida</th>
                <th className="py-2 pr-3">Notas / Origen</th>
                <th className="py-2 pr-3">Estado</th>
                <th className="py-2 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.slice(0, 12).map((item) => {
                const origRule = categoryMap[item.original_category_id];
                const corrRule = categoryMap[item.corrected_category_id];
                const st = STATUS_STYLES[item.status];
                const isBusy = busyId === item.id;

                return (
                  <tr key={item.id} className="align-middle">
                    <td className="py-2.5 pr-3">
                      <div className="h-12 w-12 overflow-hidden rounded-lg border border-slate-200 bg-slate-900">
                        {/* eslint-disable-next-line @next/next/no-img-element -- Local dynamic crop served by FastAPI */}
                        <img
                          src={getActiveLearningCropUrl(item.crop_filename)}
                          alt={`Recorte #${item.id}`}
                          className="h-full w-full object-cover"
                        />
                      </div>
                    </td>

                    <td className="py-2.5 pr-3">
                      <span className="font-semibold text-slate-700">
                        {origRule?.display_name ?? item.original_category_id}
                      </span>
                      <p className="font-mono text-[11px] text-slate-500 tabular-nums">
                        {Math.round(item.original_confidence * 100)}% conf.
                      </p>
                    </td>

                    <td className="py-2.5 pr-3">
                      {corrRule ? (
                        <span
                          className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-[11px] font-bold"
                          style={{
                            backgroundColor: corrRule.accessibility.color_hex,
                            color: corrRule.accessibility.text_on_color_hex,
                          }}
                        >
                          <BinShapeIcon
                            shape={corrRule.accessibility.shape}
                            size={13}
                            fill="transparent"
                            stroke={corrRule.accessibility.text_on_color_hex}
                            label={corrRule.accessibility.shape_label_es}
                          />
                          <span>{corrRule.display_name}</span>
                        </span>
                      ) : (
                        item.corrected_category_id
                      )}
                    </td>

                    <td className="max-w-[200px] py-2.5 pr-3 text-slate-600">
                      <p className="truncate">{item.notes ?? "—"}</p>
                      {item.is_demo && (
                        <span className="mt-0.5 inline-block rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold text-amber-900">
                          DEMO
                        </span>
                      )}
                    </td>

                    <td className="py-2.5 pr-3">
                      <span
                        className={`inline-block rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${st.cls}`}
                      >
                        {st.label}
                      </span>
                    </td>

                    <td className="py-2.5 text-right">
                      {item.status === "pending" ? (
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => void handleReview(item.id, "verified")}
                            className="inline-flex items-center gap-1 rounded-lg bg-emerald-700 px-2.5 py-1 text-[11px] font-bold text-white transition hover:bg-emerald-800 disabled:opacity-50"
                          >
                            <Check className="h-3.5 w-3.5" />
                            <span>Aprobar</span>
                          </button>
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() =>
                              void handleReview(item.id, "discarded")
                            }
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-bold text-slate-700 transition hover:bg-slate-100 disabled:opacity-50"
                          >
                            <X className="h-3.5 w-3.5" />
                            <span>Descartar</span>
                          </button>
                        </div>
                      ) : (
                        <span className="text-[11px] text-slate-400">
                          Revisada
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
