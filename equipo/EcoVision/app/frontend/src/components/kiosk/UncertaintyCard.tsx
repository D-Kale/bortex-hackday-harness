"use client";

import { AlertTriangle, PencilLine, ShieldAlert } from "lucide-react";

import type { TrackedDetection } from "@/types/ecovision";

interface UncertaintyCardProps {
  detection: TrackedDetection;
  confidenceMin: number;
  submitting: boolean;
  onRedirectNonRecyclable: (det: TrackedDetection) => Promise<void>;
  onRequestCorrection: (det: TrackedDetection) => void;
}

export function UncertaintyCard({
  detection,
  confidenceMin,
  submitting,
  onRedirectNonRecyclable,
  onRequestCorrection,
}: UncertaintyCardProps) {
  const confidencePct = Math.round(detection.confidence * 100);
  const thresholdPct = Math.round(confidenceMin * 100);
  const suspectedItem = detection.detected_item_es?.trim();

  return (
    <section
      aria-label="Detección con baja confianza"
      className="eco-glass-dark-elevated flex h-full flex-col justify-between rounded-3xl border-2 border-amber-400/65 p-6"
    >
      <div>
        <div className="inline-flex items-center gap-2 rounded-full border border-amber-400/45 bg-amber-500/20 px-3.5 py-1 font-mono text-xs font-bold text-amber-200 tabular-nums">
          <AlertTriangle className="h-4 w-4 text-amber-400" />
          <span>
            Confianza baja ({confidencePct}% &lt; {thresholdPct}%)
          </span>
        </div>

        <h2 className="mt-4 text-3xl font-black tracking-tight text-white">
          Gira el residuo frente a la cámara
        </h2>

        {suspectedItem && (
          <p className="mt-2 inline-flex rounded-lg border border-white/15 bg-white/10 px-3 py-1 text-xs font-bold text-amber-100">
            Posible residuo: {suspectedItem} ({confidencePct}%)
          </p>
        )}

        <p className="mt-3 text-base leading-relaxed text-slate-300">
          No estamos seguros de la categoría de este objeto. Para proteger la
          pureza de los contenedores reciclables, no lo registraremos
          automáticamente.
        </p>

        <div className="mt-5 rounded-2xl border border-amber-400/30 bg-amber-500/10 p-4 text-sm text-amber-100">
          <p className="font-bold text-white">
            Si el residuo está sucio, húmedo o con grasa:
          </p>
          <p className="mt-1 text-amber-100/90">
            Envíalo al{" "}
            <strong className="text-white">
              Contenedor Gris (No Reciclable · Rombo)
            </strong>{" "}
            para registrar una contaminación evitada.
          </p>
        </div>
      </div>

      <div className="mt-6 flex flex-col gap-3">
        <button
          type="button"
          disabled={submitting}
          onClick={() => void onRedirectNonRecyclable(detection)}
          className="inline-flex w-full items-center justify-center gap-2 rounded-2xl bg-slate-600 px-5 py-3.5 text-sm font-extrabold text-white shadow-md transition hover:bg-slate-500 disabled:opacity-60"
        >
          <ShieldAlert className="h-5 w-5 text-amber-300" />
          <span>
            {submitting
              ? "Registrando..."
              : "Enviar a No Reciclable (+5 Eco-Puntos · Evitar contaminación)"}
          </span>
        </button>

        <button
          type="button"
          disabled={submitting}
          onClick={() => onRequestCorrection(detection)}
          className="inline-flex w-full items-center justify-center gap-2 rounded-2xl border border-white/20 bg-white/10 px-5 py-3 text-sm font-bold text-white transition hover:bg-white/20 disabled:opacity-60"
        >
          <PencilLine className="h-4 w-4 text-sky-400" />
          <span>¿Error? Corregir categoría</span>
        </button>
      </div>
    </section>
  );
}
