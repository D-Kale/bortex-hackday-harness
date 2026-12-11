"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Lock, X } from "lucide-react";

import { BinShapeIcon } from "@/components/shared/BinShapeIcon";
import { submitActiveLearningCorrection } from "@/lib/api";
import type {
  NormalizedBBox,
  WasteCategoryId,
  WasteCategoryRule,
} from "@/types/ecovision";

export interface CorrectionTarget {
  eventId?: number | null;
  trackId?: string | null;
  cameraId?: string | null;
  originalCategoryId: WasteCategoryId;
  originalConfidence: number;
  bbox: NormalizedBBox;
}

interface CorrectionModalProps {
  target: CorrectionTarget | null;
  categories: WasteCategoryRule[];
  onClose: () => void;
  onSuccess?: (correctedCategory: WasteCategoryId) => void;
}

export function CorrectionModal({
  target,
  categories,
  onClose,
  onSuccess,
}: CorrectionModalProps) {
  const [selectedCategory, setSelectedCategory] =
    useState<WasteCategoryId | null>(null);
  const [notes, setNotes] = useState<string>("");
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<boolean>(false);

  useEffect(() => {
    if (!target) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [target, onClose]);

  if (!target) return null;

  const handleSubmit = async (categoryId: WasteCategoryId) => {
    setSelectedCategory(categoryId);
    setSubmitting(true);
    setError(null);
    try {
      await submitActiveLearningCorrection({
        event_id: target.eventId ?? null,
        track_id: target.trackId ?? null,
        camera_id: target.cameraId ?? null,
        original_category_id: target.originalCategoryId,
        original_confidence: target.originalConfidence,
        corrected_category_id: categoryId,
        bbox: target.bbox,
        notes: notes.trim() || null,
      });
      setSaved(true);
      onSuccess?.(categoryId);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo guardar la corrección."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="correction-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-md"
    >
      <div className="eco-glass-dark-elevated w-full max-w-xl rounded-3xl border-sky-400/40 p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="font-mono text-[10px] font-extrabold tracking-wider text-sky-400 uppercase">
              Active Learning · Human-in-the-Loop
            </p>
            <h2
              id="correction-modal-title"
              className="mt-1 text-xl font-black text-white"
            >
              Corregir clasificación (Aprendizaje Activo)
            </h2>
            <p className="mt-1 text-sm text-slate-300">
              Selecciona la categoría real del residuo para calibrar el modelo
              local en vivo al aprobarse en el Dashboard.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Cerrar ventana"
            className="rounded-xl border border-white/10 bg-white/8 p-1.5 text-slate-300 transition hover:bg-white/15 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {saved ? (
          <div className="mt-6 rounded-2xl border border-emerald-400/40 bg-emerald-500/15 p-5 text-center">
            <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-400" />
            <p className="mt-2 text-base font-extrabold text-white">
              ¡Gracias! Corrección guardada
            </p>
            <p className="mt-1 text-xs text-emerald-200">
              Se almacenó únicamente el recorte del residuo en la cola local de
              entrenamiento y calibración instantánea.
            </p>
            <button
              type="button"
              onClick={onClose}
              className="mt-4 rounded-xl bg-emerald-500 px-5 py-2.5 text-sm font-extrabold text-slate-950 transition hover:bg-emerald-400"
            >
              Continuar en Kiosco
            </button>
          </div>
        ) : (
          <>
            <div className="mt-5 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              {categories.map((cat) => {
                const isSelected = selectedCategory === cat.id;
                return (
                  <button
                    key={cat.id}
                    type="button"
                    disabled={submitting}
                    onClick={() => void handleSubmit(cat.id)}
                    className="flex items-center gap-3 rounded-2xl border-2 px-3.5 py-3 text-left shadow-md transition hover:brightness-105 disabled:opacity-60"
                    style={{
                      backgroundColor: cat.accessibility.color_hex,
                      borderColor: isSelected
                        ? "#FFFFFF"
                        : cat.accessibility.color_hex,
                      color: cat.accessibility.text_on_color_hex,
                    }}
                  >
                    <BinShapeIcon
                      shape={cat.accessibility.shape}
                      size={34}
                      fill="transparent"
                      stroke={cat.accessibility.text_on_color_hex}
                      label={cat.accessibility.shape_label_es}
                      className="shrink-0"
                    />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-extrabold">
                        {cat.display_name}
                      </p>
                      <p className="truncate text-xs opacity-90">
                        {cat.accessibility.shape_label_es}
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>

            <div className="mt-4">
              <label
                htmlFor="al-notes"
                className="block text-xs font-bold text-slate-300"
              >
                Nota opcional (ej. &quot;envase con grasa&quot;)
              </label>
              <input
                id="al-notes"
                type="text"
                maxLength={200}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Detalle breve del residuo..."
                className="mt-1.5 w-full rounded-xl border border-white/15 bg-white/8 px-3.5 py-2.5 text-sm text-white placeholder:text-slate-400 focus:border-sky-400 focus:outline-none"
              />
            </div>

            {error && (
              <p className="mt-3 rounded-xl border border-rose-400/40 bg-rose-500/15 px-3 py-2 text-xs font-semibold text-rose-200">
                {error}
              </p>
            )}

            <div className="mt-4 flex items-center gap-2 rounded-xl border border-emerald-400/25 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
              <Lock className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
              <span>
                Privacidad Edge AI: solo se recorta la caja del residuo; nunca
                se guarda el video completo.
              </span>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
