"use client";

import { useState } from "react";
import { CheckCircle2, FileSpreadsheet, FileText } from "lucide-react";

import { downloadEsgReport } from "@/lib/api";
import type { DataScope } from "@/types/ecovision";

interface EsgExportBarProps {
  dataScope: DataScope;
}

export function EsgExportBar({ dataScope }: EsgExportBarProps) {
  const [loadingFormat, setLoadingFormat] = useState<"pdf" | "csv" | null>(
    null
  );
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleDownload = async (format: "pdf" | "csv") => {
    setLoadingFormat(format);
    setFeedback(null);
    setError(null);
    try {
      const result = await downloadEsgReport(format, dataScope, 168);
      const kb = (result.bytes / 1024).toFixed(1);
      setFeedback(`Descargado ${result.filename} (${kb} KB)`);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo descargar el reporte ESG."
      );
    } finally {
      setLoadingFormat(null);
    }
  };

  return (
    <div className="flex flex-col items-start gap-2 sm:items-end">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={loadingFormat !== null}
          onClick={() => void handleDownload("pdf")}
          className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-emerald-700 to-emerald-600 px-4 py-2 text-xs font-extrabold text-white shadow-md shadow-emerald-700/20 transition hover:from-emerald-800 hover:to-emerald-700 disabled:opacity-60"
        >
          <FileText className="h-4 w-4" />
          <span>
            {loadingFormat === "pdf"
              ? "Generando PDF..."
              : "Descargar Reporte ESG (PDF)"}
          </span>
        </button>

        <button
          type="button"
          disabled={loadingFormat !== null}
          onClick={() => void handleDownload("csv")}
          className="inline-flex items-center gap-2 rounded-xl border border-slate-300/80 bg-white/85 px-4 py-2 text-xs font-extrabold text-slate-900 backdrop-blur-xs transition hover:bg-white disabled:opacity-60"
        >
          <FileSpreadsheet className="h-4 w-4 text-emerald-700" />
          <span>
            {loadingFormat === "csv"
              ? "Generando CSV..."
              : "Exportar Datos (CSV)"}
          </span>
        </button>
      </div>

      {feedback && (
        <p className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-800">
          <CheckCircle2 className="h-3.5 w-3.5" />
          <span>{feedback}</span>
        </p>
      )}
      {error && (
        <p className="text-xs font-semibold text-rose-700">{error}</p>
      )}
    </div>
  );
}
