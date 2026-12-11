"use client";

import {
  AlertCircle,
  AlertTriangle,
  Award,
  Box,
  Leaf,
  Lightbulb,
  MapPin,
  PencilLine,
  Recycle,
  Scale,
  ShieldAlert,
  X,
} from "lucide-react";

import { BinShapeIcon } from "@/components/shared/BinShapeIcon";
import type { TrackedDetection, WasteCategoryRule } from "@/types/ecovision";

interface ResidueDetectionCardProps {
  detection: TrackedDetection;
  rule: WasteCategoryRule;
  stabilizationSeconds: number;
  compact?: boolean;
  onRequestCorrection: (det: TrackedDetection) => void;
  /** Oculta esta tarjeta hasta que aparezca un objeto nuevo. */
  onClose?: () => void;
}

function pickMicroTip(rule: WasteCategoryRule, seed: string): string {
  if (rule.micro_tips_es.length === 0) return "";
  let hash = 0;
  for (let i = 0; i < seed.length; i++) {
    hash = (hash * 31 + seed.charCodeAt(i)) | 0;
  }
  const idx = Math.abs(hash) % rule.micro_tips_es.length;
  return rule.micro_tips_es[idx];
}

function resolveItemName(
  det: TrackedDetection,
  rule: WasteCategoryRule
): string {
  const custom = det.detected_item_es?.trim();
  return custom && custom.length > 0 ? custom : rule.display_name;
}

export function ResidueDetectionCard({
  detection,
  rule,
  stabilizationSeconds,
  compact = false,
  onRequestCorrection,
  onClose,
}: ResidueDetectionCardProps) {
  const itemName = resolveItemName(detection, rule);
  const pct = Math.round(detection.stabilization_progress * 100);
  const confidencePct = Math.round(detection.confidence * 100);
  const tip = pickMicroTip(rule, detection.track_id);
  const isConfirmedOrCooldown =
    detection.status === "confirmed" || detection.status === "cooldown";
  const remainingSec = Math.max(
    0,
    stabilizationSeconds - detection.stabilization_elapsed_s
  );

  return (
    <article
      aria-label={`Residuo #${detection.display_index}: ${itemName}, ${rule.bin_name}, peso aproximado ${rule.metrics.estimated_weight_g} gramos, +${rule.metrics.eco_points} Eco-Puntos`}
      className="eco-glass-dark flex flex-col justify-between overflow-hidden rounded-3xl border-2"
      style={{ borderColor: rule.accessibility.color_hex }}
    >
      {/* Top Wayfinding Band: WCAG Color + Geometric Shape */}
      <div
        className={compact ? "p-3.5" : "p-5"}
        style={{
          backgroundColor: rule.accessibility.color_hex,
          color: rule.accessibility.text_on_color_hex,
        }}
      >
        <div className="flex flex-wrap items-center justify-between gap-1.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="rounded-md bg-black/25 px-2 py-0.5 text-xs font-black tabular-nums">
              #{detection.display_index}
            </span>
            <span className="inline-flex items-center gap-1 rounded-md bg-black/20 px-2 py-0.5 text-[11px] font-bold">
              {rule.is_recyclable ? (
                <Recycle className="h-3 w-3" />
              ) : (
                <ShieldAlert className="h-3 w-3" />
              )}
              <span>{rule.is_recyclable ? "Reciclable" : "No reciclable"}</span>
            </span>
          </div>
          <span className="inline-flex items-center gap-1.5">
            <span className="rounded-md bg-black/25 px-2.5 py-0.5 font-mono text-xs font-bold tabular-nums">
              {confidencePct}% confianza
            </span>
            {onClose && (
              <button
                type="button"
                onClick={onClose}
                aria-label="Cerrar tarjeta"
                title="Cerrar"
                className="rounded-md bg-black/30 p-1 transition hover:bg-black/50"
              >
                <X className="h-4 w-4" />
              </button>
            )}
          </span>
        </div>

        <div
          className={`flex items-center ${compact ? "mt-2.5 gap-3" : "mt-4 gap-4"}`}
        >
          <BinShapeIcon
            shape={rule.accessibility.shape}
            size={compact ? 50 : 78}
            fill="transparent"
            stroke={rule.accessibility.text_on_color_hex}
            label={`${rule.display_name} — ${rule.accessibility.shape_label_es}`}
            className="shrink-0"
          />
          <div className="min-w-0 flex-1">
            <p className="text-[11px] font-bold tracking-wider uppercase opacity-85">
              {rule.display_name}
            </p>
            <h3
              className={`font-black leading-tight tracking-tight ${
                compact ? "text-lg" : "text-2xl sm:text-3xl"
              }`}
            >
              {itemName}
            </h3>
            <p
              className={`mt-1 flex items-center gap-1 font-bold opacity-95 ${
                compact ? "text-xs" : "text-sm sm:text-base"
              }`}
            >
              <MapPin className="h-4 w-4 shrink-0" />
              <span className="truncate">{rule.bin_name}</span>
            </p>
            <p className="text-[11px] font-semibold opacity-90">
              Símbolo: {rule.accessibility.shape_label_es}
            </p>
          </div>
        </div>
      </div>

      {/* Bottom Dark Glass Data Sheet */}
      <div
        className={`flex flex-1 flex-col justify-between ${
          compact ? "gap-2.5 p-3.5" : "gap-3.5 p-4 sm:p-5"
        }`}
      >
        {isConfirmedOrCooldown && (
          <div
            role="status"
            className="flex items-center justify-between gap-3 rounded-2xl bg-emerald-500 px-4 py-2.5 text-slate-950 shadow-lg shadow-emerald-500/30"
          >
            <span className="inline-flex items-center gap-2 text-sm font-black">
              <Award className="h-5 w-5" />
              <span>¡Ganaste!</span>
            </span>
            <span
              className={`font-black tabular-nums ${compact ? "text-xl" : "text-3xl"}`}
            >
              +{rule.metrics.eco_points} Eco-Puntos
            </span>
          </div>
        )}

        <div className="grid grid-cols-2 gap-2">
          <div className="min-w-0 rounded-xl border border-white/10 bg-white/[0.06] px-2.5 py-2">
            <p className="flex items-center gap-1 font-mono text-[10px] font-semibold uppercase text-slate-400">
              <Scale className="h-3.5 w-3.5 shrink-0 text-slate-400" />
              <span className="truncate">Peso aprox.</span>
            </p>
            <p className="mt-0.5 truncate text-sm font-black text-white tabular-nums sm:text-base">
              ~{rule.metrics.estimated_weight_g} g
            </p>
          </div>

          <div className="min-w-0 rounded-xl border border-white/10 bg-white/[0.06] px-2.5 py-2">
            <p className="flex items-center gap-1 font-mono text-[10px] font-semibold uppercase text-slate-400">
              <Box className="h-3.5 w-3.5 shrink-0 text-slate-400" />
              <span className="truncate">Volumen aprox.</span>
            </p>
            <p className="mt-0.5 truncate text-sm font-black text-white tabular-nums sm:text-base">
              ~{rule.metrics.estimated_volume_ml} ml
            </p>
          </div>

          <div className="min-w-0 rounded-xl border border-white/10 bg-white/[0.06] px-2.5 py-2">
            <p className="flex items-center gap-1 font-mono text-[10px] font-semibold uppercase text-slate-400">
              <Leaf className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
              <span className="truncate">CO₂ evitado est.</span>
            </p>
            <p className="mt-0.5 truncate text-sm font-black text-emerald-300 tabular-nums sm:text-base">
              {rule.metrics.co2_saved_g > 0
                ? `${rule.metrics.co2_saved_g} g CO₂`
                : "Evita contam."}
            </p>
          </div>

          <div className="min-w-0 rounded-xl border border-emerald-400/35 bg-emerald-500/15 px-2.5 py-2">
            <p className="flex items-center gap-1 font-mono text-[10px] font-bold uppercase text-emerald-200">
              <Award className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
              <span className="truncate">
                {isConfirmedOrCooldown ? "Puntaje ganado" : "Puntaje"}
              </span>
            </p>
            <p className="mt-0.5 truncate text-sm font-black text-emerald-300 tabular-nums sm:text-base">
              +{rule.metrics.eco_points} {compact ? "pts" : "Eco-Puntos"}
            </p>
          </div>
        </div>

        {/* Calm stabilization progress & saved badge */}
        <div>
          <div className="flex items-center justify-between text-xs font-bold text-slate-200 tabular-nums">
            <span
              className={
                isConfirmedOrCooldown ? "text-emerald-300 font-extrabold" : ""
              }
            >
              {isConfirmedOrCooldown
                ? "✓ Objeto guardado"
                : `Enfocando · ${remainingSec.toFixed(1)}s`}
            </span>
            <span className="font-mono text-emerald-300">{pct}%</span>
          </div>
          <div className="mt-1.5 h-2.5 w-full overflow-hidden rounded-full bg-white/10">
            <div
              className="h-full rounded-full transition-all duration-150"
              style={{
                width: `${pct}%`,
                backgroundColor: isConfirmedOrCooldown
                  ? "#10B981"
                  : rule.accessibility.color_hex,
              }}
            />
          </div>
        </div>

        {/* Micro-tip & warning */}
        <div className="space-y-1.5">
          <div className="flex items-start gap-2 rounded-xl border border-white/10 bg-white/[0.05] px-3 py-2 text-xs text-slate-200">
            <Lightbulb className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <p className="font-medium leading-snug">{tip}</p>
          </div>
          {!compact && (
            <div className="flex items-start gap-2 text-xs text-slate-400">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-slate-500" />
              <p>{rule.contamination_warning_es}</p>
            </div>
          )}
        </div>

        <button
          type="button"
          onClick={() => onRequestCorrection(detection)}
          className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-white/15 bg-white/8 px-3 py-2 text-xs font-bold text-slate-100 transition hover:bg-white/15"
        >
          <PencilLine className="h-3.5 w-3.5 text-sky-400" />
          <span>
            {compact
              ? `Corregir #${detection.display_index}`
              : "¿Error de clasificación? Corregir"}
          </span>
        </button>
      </div>
    </article>
  );
}

interface LowConfidenceInlineCardProps {
  detection: TrackedDetection;
  onRequestCorrection: (det: TrackedDetection) => void;
}

export function LowConfidenceInlineCard({
  detection,
  onRequestCorrection,
}: LowConfidenceInlineCardProps) {
  const confidencePct = Math.round(detection.confidence * 100);
  const suspected = detection.detected_item_es?.trim() || "Objeto dudoso";

  return (
    <article
      aria-label={`Objeto dudoso #${detection.display_index}`}
      className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border-2 border-dashed border-amber-400/65 bg-amber-500/15 px-3.5 py-2.5 text-xs text-amber-100 backdrop-blur-md"
    >
      <div className="flex items-center gap-2">
        <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
        <div>
          <p className="font-extrabold text-amber-100">
            #{detection.display_index} Dudoso: {suspected} ({confidencePct}%)
          </p>
          <p className="text-[11px] text-amber-200/85">
            Gíralo frente a la cámara o corrígelo manualmente.
          </p>
        </div>
      </div>
      <button
        type="button"
        onClick={() => onRequestCorrection(detection)}
        className="inline-flex items-center gap-1 rounded-lg border border-amber-400/50 bg-amber-400/20 px-2.5 py-1.5 text-xs font-bold text-amber-100 transition hover:bg-amber-400/30"
      >
        <PencilLine className="h-3.5 w-3.5" />
        <span>Corregir</span>
      </button>
    </article>
  );
}
